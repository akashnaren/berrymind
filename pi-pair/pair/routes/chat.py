from __future__ import annotations

import threading
import time

from pair.core import runtime
from pair.core.cancel import Cancel, ClientGone, peer_closed
from pair.core.errors import ASK_FIRST, BUSY, FLASH_WARMING, MODEL_MISSING
from pair.core.timing import assemble, present
from pair.flywheel.miss_queue import node_role
from pair.ingest.docfit import fit_outbound
from pair.mesh.guard import may_generate, weak_brain_error
from pair.mesh.peers import pick
from pair.model.chat_once import llamacpp_model
from pair.model.knobs import decode_effort
from pair.model.knobs import tuned_knobs as _tuned_knobs
from pair.model.modes import (
    mode_table,
    pull_needed,
    resolve_auto,
    resolve_mode,
    tag_ready,
)
from pair.model.preload import resident_models, schedule_pro_warm, wait_for_resident
from pair.model.think import decode_plan
from pair.routes.memory import _memory_prompt
from pair.routes.public_api import stamp
from pair.routes.status import _claim_wait, listed_chat_models
from pair.search.answer import (
    identity_line,
    settle_search,
)
from pair.search.providers import answers_alone
from pair.search.tables import chart_reply
from pair.turn.abilities import tail_hints
from pair.turn.intent import CHAT, decide
from pair.turn.moderate import moderate
from pair.turn.route import route
from pair.turn.search_ask import preferred_sources, web_search_request
from pair.turn.shape import (
    GROUNDED_RULE,
    NO_RESULTS_RULE,
    SMALLTALK_PREDICT,
    SMALLTALK_TEMPERATURE,
    explanation_limit,
    grounded_messages,
    prompt_tokens,
    shape_messages,
    smalltalk_messages,
    structure_hint,
    turns_for_memory,
)

_CHAT_ROLES = {"system", "user", "assistant"}


def message_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text") or ""))
        return "\n".join(parts)
    return str(content or "")


def last_user_text(messages) -> str:
    for message in reversed(messages or []):
        if not isinstance(message, dict):
            continue
        if message.get("role", "user") == "user":
            return message_text(message.get("content"))
    return ""


def _block(text: str) -> str:
    """Replacement from `moderate`, or empty when that span is allowed."""
    verdict = moderate(text or "")
    return verdict.replacement if verdict.refused else ""


def release_decode_slot(slot: dict | None) -> None:
    """Free the gate before the response bytes are written.

    The handler finally runs after that write, and the client can finish
    reading in between. Clearing the flag here keeps a later release from
    dropping a slot the next chat has already taken.
    """
    if not slot:
        return
    if slot.get("held"):
        runtime.gate.release()
        slot["held"] = False
    elif slot.get("waiting"):
        runtime.gate.cancel_wait()
        slot["waiting"] = False


def _prompt_note(search_note) -> str:
    """Ground the answer when a lookup ran. No note when it did not."""
    if not isinstance(search_note, dict):
        return ""
    note = str(search_note.get("prompt_note") or "")
    if search_note.get("status") == "ok" and note:
        return note + "\n" + GROUNDED_RULE
    return NO_RESULTS_RULE


def _cap_temperature(temperature: float, searched: bool) -> float:
    if not searched:
        return temperature
    return min(float(temperature), 0.3)


def _apply_model_sample(handler, model: str, temperature: float, max_tokens: int):
    """Flash and Pro use different temperatures once the tag is final."""
    plan = getattr(handler, "_decode_plan", None)
    if plan is None:
        return temperature, max_tokens
    table = mode_table()
    pro_tag = str(table.get("pro") or "")
    flash_tag = str(table.get("flash") or "")
    name = str(model or "")
    pro = bool(pro_tag) and name == pro_tag and name != flash_tag
    tuned = decode_plan(getattr(plan, "name", ""), pro=pro)
    if tuned is None:
        return temperature, max_tokens
    handler._decode_plan = tuned
    keep_temp = getattr(handler, "_keep_caller_temperature", False)
    keep_max = getattr(handler, "_keep_caller_max_tokens", False)
    return (
        temperature if keep_temp else tuned.temperature,
        max_tokens if keep_max else tuned.num_predict,
    )


def apply_tier(handler, payload: dict) -> dict:
    """Keyed API keeps its public mode stamp. The LAN page adds pi_mode only."""
    public = getattr(handler, "public_mode", "") or ""
    stamp(payload, public)
    tier = getattr(handler, "pi_mode", "") or ""
    if tier and not public and isinstance(payload, dict):
        payload["pi_mode"] = tier
    return payload


def _recall_context(handler, messages, prompt: str) -> str:
    """Facts, the summary, and earlier turns. The current question is not a source."""
    facts, summary = _memory_prompt(handler._memory_scope())
    question = " ".join((prompt or "").split())
    parts = [facts, summary]
    for row in messages or []:
        if not isinstance(row, dict) or row.get("role") == "system":
            continue
        text = " ".join(str(row.get("content") or "").split())
        if not text or text == question:
            continue
        parts.append(text)
    return "\n".join(part for part in parts if part)


class ChatRoutes:
    _smalltalk = False

    def _validate_chat(self, data: dict) -> bool:
        """False after a 400. A chat needs one non-empty user message."""
        messages = data.get("messages")
        if not isinstance(messages, list) or not messages:
            self._error(ASK_FIRST, status=400)
            return False
        for message in messages:
            if not isinstance(message, dict):
                self._error(ASK_FIRST, status=400)
                return False
            role = message.get("role", "user")
            if role not in _CHAT_ROLES:
                self._error(ASK_FIRST, status=400)
                return False
            content = message.get("content")
            if not isinstance(content, (str, list)):
                self._error(ASK_FIRST, status=400)
                return False
        if not last_user_text(messages).strip():
            self._error(ASK_FIRST, status=400)
            return False
        return True

    def _reset_timing(self) -> None:
        self._queue_ms = 0
        self._search_ms = 0
        self._decide_source = ""
        self._decide_label = ""
        self._search_query = ""
        self._draft = None
        self._sources = ()
        self._usage = {}
        self._ttft_ms = 0
        self._queue_t0 = None
        self._smalltalk = False
        self._path = ""
        self._trace: dict = {}
        self._prompt_tokens = 0

    def _arm_search(self, decision, mesh: bool) -> bool:
        """Search a fresh fact or an explicit ask. Chat stays local."""
        if not mesh or not decision.search:
            return False
        self._decide_source = "user"
        self._decide_label = "search"
        self._search_query = decision.query
        return True

    def _shape(self, rows, prompt, knobs, effort, search_note, hints, facts, summary):
        """The prompt the model sees. Small talk gets only its own line."""
        shaped = self._shaped(
            rows, prompt, knobs, effort, search_note, hints, facts, summary
        )
        self._prompt_tokens = prompt_tokens(shaped)
        return shaped

    def _shaped(self, rows, prompt, knobs, effort, search_note, hints, facts, summary):
        if self._smalltalk:
            return smalltalk_messages(prompt)
        if self._searched:
            # Earlier turns are not a source of world facts for a lookup.
            return grounded_messages(
                self._search_query or prompt, _prompt_note(search_note)
            )
        return shape_messages(
            rows,
            prompt,
            knobs,
            effort,
            _prompt_note(search_note),
            hints=hints,
            facts=facts,
            summary=summary,
        )

    def _stamp_decide(self, payload: dict) -> None:
        if self._public():
            return
        payload["pi_trace"] = {
            "path": self._path or self._decide_label or "model",
            **self._trace,
            "prompt_tokens": 0 if self._path else self._prompt_tokens,
        }
        source = getattr(self, "_decide_source", "") or ""
        label = getattr(self, "_decide_label", "") or ""
        if not source or not label:
            return
        payload["pi_decide"] = label
        payload["pi_decide_source"] = source
        if label == "search":
            query = getattr(self, "_search_query", "") or ""
            if query:
                payload["pi_search_query"] = query

    def _mark_queue(self) -> None:
        started = getattr(self, "_queue_t0", None)
        if started is None:
            return
        self._queue_ms = int((time.perf_counter() - started) * 1000)

    def _attach_timing(self, payload: dict, started: float) -> None:
        timing = assemble(
            queue_ms=getattr(self, "_queue_ms", 0),
            search_ms=getattr(self, "_search_ms", 0),
            usage=getattr(self, "_usage", None),
            total_ms=int((time.time() - started) * 1000),
            ttft_ms=getattr(self, "_ttft_ms", 0),
        )
        payload["pi_timing"] = present(timing, self._public())
        self._stamp_decide(payload)

    def _chosen_mode(self, data: dict) -> str:
        """LAN mode word. Thinking levels are not model choices."""
        if getattr(self, "public_mode", ""):
            return ""
        chosen = (self.headers.get("X-Pi-Mode") or "").strip()
        if not chosen:
            body_mode = data.get("mode", None)
            if body_mode is None:
                body_mode = data.get("pi_mode", None)
            chosen = "" if body_mode is None else str(body_mode)
        picked = chosen.strip().lower()
        if picked in {"low", "medium", "high"}:
            return ""
        return picked

    def _bind_tier(self, data: dict, prompt: str, think_name: str = "") -> str:
        """LAN flash/pro/auto. The keyed API already pinned the Flash checkpoint.

        Empty and unknown modes clamp to the Flash or Pro tag from mode_table.
        Auto uses that same table. Nothing here unloads a resident tag.
        """
        picked = self._chosen_mode(data)
        data.pop("mode", None)
        data.pop("pi_mode", None)
        if getattr(self, "public_mode", ""):
            self.pi_mode = ""
            self.pi_route = ""
            return str(data.get("model") or runtime.MODEL)
        if picked == "auto":
            route, model, _reason = resolve_auto(prompt, listed_chat_models())
            # High is a longer Flash answer. Stay on Flash unless Pro was chosen.
            if think_name == "high":
                route, model = "flash", mode_table()["flash"]
            self.pi_mode = "auto"
            self.pi_route = route
            return model
        mode_name, model = resolve_mode(picked, data.get("model") or runtime.MODEL)
        self.pi_mode = mode_name
        self.pi_route = mode_name
        return model

    def _begin_cancel(self) -> None:
        """Watch the client socket, and replace any earlier turn with this id."""
        self._cancel = Cancel()
        self._watch_stop = threading.Event()
        request_id = (self.headers.get("X-Pi-Request-Id") or "").strip()
        self._request_id = request_id
        if request_id:
            previous = runtime.requests.get(request_id)
            if previous is not None and previous is not self._cancel:
                previous.set()
            runtime.requests[request_id] = self._cancel

        def watch() -> None:
            while not self._watch_stop.wait(1.0):
                try:
                    gone = peer_closed(self.connection)
                except Exception:
                    gone = True
                if gone:
                    self._cancel.set()
                    return

        threading.Thread(target=watch, name="client-watch", daemon=True).start()

    def _end_cancel(self) -> None:
        stop = getattr(self, "_watch_stop", None)
        if stop is not None:
            stop.set()
        request_id = getattr(self, "_request_id", "")
        cancel = getattr(self, "_cancel", None)
        if request_id and cancel is not None:
            if runtime.requests.get(request_id) is cancel:
                runtime.requests.pop(request_id, None)

    def _serve_chat(self, data: dict, raw: bytes) -> None:
        self._begin_cancel()
        try:
            self._serve_chat_body(data, raw)
        except ClientGone:
            return
        finally:
            self._end_cancel()

    def _serve_chat_body(self, data: dict, raw: bytes) -> None:  # noqa: C901
        if not isinstance(data, dict):
            self._error("chat body must be an object", status=400)
            return
        target = (
            self.headers.get("X-Pi-Target") or data.pop("pi_target", None) or "auto"
        ).strip()
        mesh = (
            self.headers.get("X-Pi-Mesh") or data.pop("pi_mesh", None) or "on"
        ).strip().lower() not in (
            "0",
            "off",
            "false",
            "no",
        )
        messages = data.get("messages") or []
        prompt = last_user_text(messages)
        think_raw = data.pop("think", None)
        caller_temperature = data.get("temperature")
        caller_max = data.get("max_tokens")
        if caller_max is None:
            caller_max = data.get("max_completion_tokens")
        named_think = think_raw is not None and str(think_raw).strip() != ""
        effort = decode_effort(str(think_raw) if named_think else "medium", prompt)
        self._decode_plan = effort
        self._last_reasoning = ""
        self._keep_caller_temperature = (
            not named_think
        ) and caller_temperature is not None
        self._keep_caller_max_tokens = (not named_think) and caller_max is not None
        if effort:
            think_name = effort.name
            temperature = (
                float(caller_temperature)
                if self._keep_caller_temperature
                else effort.temperature
            )
            max_tokens = (
                int(caller_max) if self._keep_caller_max_tokens else effort.num_predict
            )
            data.pop("temperature", None)
            data.pop("max_tokens", None)
            data.pop("max_completion_tokens", None)
        else:
            think_name = ""
            temperature = float(
                caller_temperature if caller_temperature is not None else 0.7
            )
            max_tokens = int(caller_max if caller_max is not None else 256)
        started = time.time()
        want_stream = bool(data.get("stream"))
        self._searched = False
        self._reset_timing()
        refused = _block(prompt)
        if refused:
            self._policy_refusal(prompt, want_stream, started, refused)
            return
        try:
            if target and target != "auto":
                named = next(
                    (peer for peer in runtime.PEERS if peer["name"] == target), None
                )
                if named is not None and not may_generate(named):
                    raise RuntimeError(weak_brain_error(named["name"]))
        except ClientGone:
            raise
        except Exception as error:
            self._error(str(error))
            return
        if node_role() != "brain":
            self._relay_to_brain(raw)
            return
        try:
            force_search = web_search_request(data)
            self._sources = preferred_sources(data)
        except ValueError as error:
            self._error(str(error), status=400)
            return
        # Pro must already be on disk. A missing tag is not a pull, and it does
        # not take a generation slot. Auto names a mode_table tag and does not
        # plan a swap.
        try:
            model = self._bind_tier(data, prompt, think_name)
            mode_name = getattr(self, "pi_mode", "") or ""
            route_name = getattr(self, "pi_route", "") or ""
            resident_name = ""
            peer = pick(target, mesh, model)
            outbound = [
                {
                    "role": message.get("role", "user"),
                    "content": message_text(message.get("content", "")),
                }
                for message in messages
                if isinstance(message, dict)
            ]
            kind = peer.get("kind") or "ollama"
            used = llamacpp_model(peer, model) if kind == "llamacpp" else model
            self._local_context = _recall_context(self, outbound, prompt)
            tuned = _tuned_knobs(used if kind != "llamacpp" else model)
            ctx = int(tuned.get("num_ctx") or 2048)
            outbound = fit_outbound(outbound, num_ctx=ctx, reply_tokens=max_tokens)
            hint = tail_hints(prompt, structure_hint(prompt) or "")
            search_note = None
            grounded = None
        except ClientGone:
            raise
        except Exception as error:
            self._error(str(error))
            return
        if kind != "llamacpp":
            if route_name == "pro" and not tag_ready(
                peer.get("models") or [], "pro", model
            ):
                self._error(pull_needed(model))
                return
            host = str(peer.get("host") or "127.0.0.1")
            try:
                peer_port = int(peer.get("port") or 0)
            except (TypeError, ValueError):
                peer_port = 0
            resident = resident_models(host, peer_port) if peer_port else None
            # A chat against a tag /api/ps does not list would cold-load it.
            # Warm that tag in the background. Use Flash only when it is already resident.
            if resident is not None and model not in resident:
                schedule_pro_warm(host, peer_port, model)
                flash_tag = str(mode_table().get("flash") or "")
                if flash_tag and flash_tag in resident and model != flash_tag:
                    model = flash_tag
                    used = model
                    tuned = _tuned_knobs(model)
                    route_name = "flash"
                    self.pi_route = "flash"
                elif route_name != "pro":
                    if not wait_for_resident(host, peer_port, model):
                        self._warming(want_stream, FLASH_WARMING, started)
                        return
                else:
                    self._error(MODEL_MISSING)
                    return
        temperature, max_tokens = _apply_model_sample(
            self, model, temperature, max_tokens
        )
        if not getattr(self, "_keep_caller_max_tokens", False):
            max_tokens = explanation_limit(prompt, max_tokens, think_name)
        self._answer_cap = int(max_tokens or 0)
        asked = [
            message_text(message.get("content"))
            for message in messages
            if isinstance(message, dict) and message.get("role", "user") == "user"
        ]
        prior_turn = len(asked) > 1
        said = [
            message_text(message.get("content"))
            for message in messages
            if isinstance(message, dict) and message.get("role") == "assistant"
        ]
        who = identity_line(prompt)
        decision = decide(
            prompt,
            forced=force_search,
            prior=prior_turn,
            before=asked[-2] if prior_turn else "",
            answer=said[-1] if said else "",
            route=None
            if who
            else lambda line, before, answer: route(
                peer, kind, model, line, before, answer
            ),
        )
        do_search = self._arm_search(decision, mesh)
        temperature = _cap_temperature(temperature, do_search)
        if who or decision.local:
            grounded = who or decision.local
            do_search = False
            self._path = "local"
        elif decision.chart and do_search:
            grounded = chart_reply(prompt, decision.chart)
            do_search = False
            self._path = "chart"
        elif decision.intent == CHAT and not do_search:
            # Small talk: a direct short reply. No search, facts, or history.
            self._smalltalk = True
            temperature = min(temperature, SMALLTALK_TEMPERATURE)
            max_tokens = min(int(max_tokens or SMALLTALK_PREDICT), SMALLTALK_PREDICT)
        use_model = grounded is None
        if do_search and not answers_alone(self._search_query or prompt, self._sources):
            self._begin_draft(peer, kind, model, self._search_query or prompt)
        slot = {"held": False, "waiting": False}
        if use_model:
            self._queue_t0 = time.perf_counter()
            outcome = runtime.gate.reserve(self._client_key())
            if outcome == "ready":
                self._mark_queue()
            if outcome == "full":
                self._error(
                    BUSY,
                    status=503,
                    headers={"Retry-After": str(runtime.gate.retry_after_s())},
                )
                return
            if outcome == "ready":
                slot["held"] = True
            else:
                slot["waiting"] = True
                from pair.model.sched import overlap, prepare_prefix

                overlap(lambda: prepare_prefix(outbound))
        try:
            if want_stream:
                self._stream(
                    peer,
                    kind,
                    model,
                    used,
                    outbound,
                    temperature,
                    max_tokens,
                    started,
                    prompt,
                    think_name,
                    do_search=do_search,
                    searched=False,
                    search_note=None,
                    mode_name=mode_name,
                    route_name=route_name,
                    resident_name=resident_name,
                    ready_answer=grounded,
                    slot=slot,
                    tuned=tuned,
                )
            else:
                if slot["waiting"] and not _claim_wait(
                    slot, cancel=getattr(self, "_cancel", None)
                ):
                    self._error(
                        BUSY,
                        status=503,
                        headers={"Retry-After": str(runtime.gate.retry_after_s())},
                    )
                    return
                if slot["held"]:
                    self._mark_queue()
                fact_text, summary_text = _memory_prompt(self._memory_scope())
                if do_search:
                    self._searched = True
                    outbound, search_note = self._timed_search(
                        outbound,
                        self._search_query or prompt,
                        model,
                        getattr(self, "_cancel", None),
                        job=None,
                    )
                    grounded, max_tokens = settle_search(
                        search_note, max_tokens, grounded, self._draft_text
                    )
                source_rows = list(outbound)
                outbound = self._shape(
                    outbound,
                    prompt,
                    tuned,
                    think_name,
                    search_note,
                    hint,
                    fact_text,
                    summary_text,
                )
                memory_rows = turns_for_memory(source_rows, outbound)
                stages = ["thinking"]
                if do_search:
                    stages.append("searching")
                stages.append("answering")
                self._complete(
                    peer,
                    kind,
                    model,
                    outbound,
                    temperature,
                    max_tokens,
                    started,
                    prompt,
                    think_name,
                    search_note,
                    stages,
                    mode_name,
                    route_name,
                    resident_name,
                    ready_answer=grounded,
                    memory_turns=memory_rows,
                    slot=slot,
                )
        except ClientGone:
            raise
        except Exception as error:
            release_decode_slot(slot)
            self._error(str(error))
        finally:
            self._observe_rates()
            release_decode_slot(slot)

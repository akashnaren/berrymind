"""The Search button.

The composer control starts on. A request that omits web_search searches.
web_search false is an explicit off for this turn. Whether a turn asks about
the world is `turn.route`'s call, not a keyword list.
"""

from __future__ import annotations


def web_search_request(data: dict) -> bool:
    """True lets the turn search. False is off for this turn.

    A missing field searches too. Anything that is not a JSON boolean
    is rejected.
    """
    if "web_search" not in data:
        return True
    value = data.pop("web_search")
    if isinstance(value, bool):
        return value
    raise ValueError("web_search must be true or false.")


def preferred_sources(data: dict) -> tuple[str, ...]:
    """Source names the request prefers. Anything but a list of strings is
    ignored, and so is a name no provider has."""
    value = data.pop("sources", None)
    if not isinstance(value, list):
        return ()
    return tuple(name.strip().lower() for name in value if isinstance(name, str))

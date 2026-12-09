"""deploy_pis.sh: target list, canary order, rollback, and lockstep check with ssh/rsync mocked."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.support.paths import ROOT

DEPLOY = ROOT / "ci" / "deploy_pis.sh"
TARGETS = ROOT / "ci" / "pi-targets.conf"
STAMP = ROOT / "DEPLOYED_SHA"
NEW_SHA = "0123456789abcdef0123456789abcdef01234567"
OLD12 = "111111111111"
FAKE_KEY = "-----BEGIN OPENSSH PRIVATE KEY-----\nnot-a-real-key\n-----END OPENSSH PRIVATE KEY-----\n"
NAMES = ("pi3", "pi2", "pi4")

_KEYSCAN = """#!/bin/sh
echo 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIFakeKeyForTestsOnly'
"""

# State per host under $STATE/<host>: stamp (remote DEPLOYED_SHA), snap (snapshot stamp),
# running (commit the service reports), bad (exists: reports ok=false while running the new sha).
_SSH = """#!/bin/sh
dest=""
for a in "$@"; do case "$a" in *@*) dest=$a;; esac; done
host=${dest#*@}
cmd=""
for a in "$@"; do cmd=$a; done
d="$STATE/$host"
mkdir -p "$d"
echo "SSH $host $cmd" >> "$TRACE"
case "$cmd" in
  *snapshot-ok*)
    cat > /dev/null
    if [ -f "$d/stamp" ]; then cp "$d/stamp" "$d/snap"; else printf '%s\\n' "$OLD_SHA" > "$d/snap"; fi
    echo snapshot-ok ;;
  'rm -f --'*) rm -f "$d/stamp" ;;
  'rsync -a --delete --exclude-from=-'*)
    cat > /dev/null
    echo "ROLLBACK $host" >> "$TRACE"
    cp "$d/snap" "$d/stamp" ;;
  *systemctl*)
    echo "RESTART $host" >> "$TRACE"
    cp "$d/stamp" "$d/running"
    if [ -f "$d/drift" ]; then touch "$d/armed"; fi ;;
  *curl*)
    run=$(cut -c1-12 "$d/running" 2>/dev/null || echo unknown)
    ok=true
    if [ -f "$d/bad" ] && [ "$run" != "$OLD12" ]; then ok=false; fi
    if [ -f "$d/armed" ]; then
      if [ -f "$d/seen" ]; then run=$OLD12; else touch "$d/seen"; fi
    fi
    printf '{"ok": %s, "commit": "%s", "in_flight": 0, "waiting": 0}' "$ok" "$run" ;;
esac
exit 0
"""

_RSYNC = """#!/bin/sh
last=""
src=""
for a in "$@"; do src=$last; last=$a; done
host=${last#*@}
host=${host%%:*}
echo "RSYNC $host $*" >> "$TRACE"
case "$src" in
  *DEPLOYED_SHA) mkdir -p "$STATE/$host"; cp "$src" "$STATE/$host/stamp" ;;
esac
exit 0
"""


def _write(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(0o755)


class DeployPis(unittest.TestCase):
    def setUp(self):
        self._before = STAMP.read_bytes() if STAMP.exists() else None
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.bindir = self.tmp / "bin"
        self.bindir.mkdir()
        self.state = self.tmp / "state"
        self.state.mkdir()
        self.trace = self.tmp / "trace.log"
        _write(self.bindir / "ssh", _SSH)
        _write(self.bindir / "ssh-keyscan", _KEYSCAN)
        _write(self.bindir / "rsync", _RSYNC)
        for name in NAMES:
            host = f"{name}.test"
            (self.state / host).mkdir()
            (self.state / host / "stamp").write_text(OLD12 + "\n")
            (self.state / host / "running").write_text(OLD12 + "\n")

    def tearDown(self):
        if self._before is None:
            STAMP.unlink(missing_ok=True)
        else:
            STAMP.write_bytes(self._before)

    def _env(self, skip: tuple[str, ...] = (), **extra: str) -> dict[str, str]:
        env = os.environ.copy()
        for key in list(env):
            if re.match(r"^PI\d_", key):
                del env[key]
        for name in NAMES:
            if name in skip:
                continue
            up = name.upper()
            env[f"{up}_SSH_HOST"] = f"{name}.test"
            env[f"{up}_SSH_USER"] = "pi"
            env[f"{up}_SSH_KEY"] = FAKE_KEY
        env.update(
            PATH=f"{self.bindir}:{env['PATH']}",
            STATE=str(self.state),
            TRACE=str(self.trace),
            OLD_SHA=OLD12,
            DEPLOY_SHA=NEW_SHA,
            DEPLOY_POLL_INTERVAL="0",
            DEPLOY_HEALTH_TIMEOUT="1",
            DEPLOY_IDLE_TIMEOUT="1",
        )
        env.update(extra)
        return env

    def _run(self, *args: str, **kw):
        return subprocess.run(
            ["bash", str(DEPLOY), *args],
            env=self._env(**kw),
            capture_output=True,
            text=True,
            check=False,
        )

    def _trace(self) -> list[str]:
        return self.trace.read_text().splitlines() if self.trace.exists() else []

    def _events(self, tag: str) -> list[str]:
        return [ln.split()[1] for ln in self._trace() if ln.startswith(tag + " ")]

    def _stamp_of(self, name: str) -> str:
        return (self.state / f"{name}.test" / "stamp").read_text().strip()

    def test_target_list_order_and_trees(self):
        rows = [
            ln.split()
            for ln in TARGETS.read_text().splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")
        ]
        self.assertEqual([r[0] for r in rows], ["pi3", "pi2", "pi4"])
        self.assertEqual(dict(rows)["pi4"], "pi-pair/pi-pair")
        text = TARGETS.read_text()
        self.assertIsNone(re.search(r"\b100\.\d+\.\d+\.\d+|\.ts\.net", text))

    def test_plan_is_offline_and_ordered(self):
        result = self._run("--plan", skip=NAMES)
        self.assertEqual(result.returncode, 0, result.stderr)
        out = result.stdout
        self.assertLess(out.index("pi3 (canary)"), out.index("pi2 (then)"))
        self.assertLess(out.index("pi2 (then)"), out.index("pi4 (then)"))
        self.assertIn("~/pi-pair/pi-pair/", out)
        self.assertEqual(self._trace(), [])

    def test_missing_secrets_named_before_any_connection(self):
        result = self._run(skip=("pi2", "pi4"))
        self.assertEqual(result.returncode, 1)
        for name in ("PI2_SSH_HOST", "PI2_SSH_USER", "PI2_SSH_KEY", "PI4_SSH_HOST"):
            self.assertIn(name, result.stderr)
        self.assertNotIn("PI3_SSH", result.stderr)
        self.assertEqual(self._trace(), [])

    def test_refuses_tree_not_named_pi_pair(self):
        result = self._run(PI4_PAIR_DIR="somewhere/else")
        self.assertEqual(result.returncode, 1)
        self.assertIn("must end in pi-pair", result.stderr)
        self.assertEqual(self._trace(), [])

    def test_success_deploys_canary_first_and_verifies_all(self):
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._events("RESTART"), ["pi3.test", "pi2.test", "pi4.test"])
        for name in NAMES:
            self.assertEqual(self._stamp_of(name), NEW_SHA)
        self.assertIn("all 3 Pis at 0123456789ab", result.stdout)
        self.assertEqual(self._events("ROLLBACK"), [])
        self.assertNotIn("not-a-real-key", result.stdout + result.stderr)
        snap = [ln for ln in self._trace() if "snapshot-ok" in ln]
        self.assertEqual(len(snap), 3)
        self.assertIn(".pi-pair-rollback/pi4", snap[2])
        self.assertIn("pi-pair/pi-pair", snap[2])

    def test_canary_failure_rolls_back_and_touches_nothing_else(self):
        (self.state / "pi3.test" / "bad").write_text("")
        result = self._run()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self._events("ROLLBACK"), ["pi3.test"])
        self.assertEqual(self._stamp_of("pi3"), OLD12)
        for name in ("pi2", "pi4"):
            self.assertEqual(self._stamp_of(name), OLD12)
        hosts = {ln.split()[1] for ln in self._trace() if ln.startswith("SSH ")}
        self.assertEqual(hosts, {"pi3.test"})

    def test_second_pi_failure_rolls_back_only_that_pi_and_skips_pi4(self):
        (self.state / "pi2.test" / "bad").write_text("")
        result = self._run()
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self._events("ROLLBACK"), ["pi2.test"])
        self.assertEqual(self._stamp_of("pi3"), NEW_SHA)
        self.assertEqual(self._stamp_of("pi2"), OLD12)
        self.assertEqual(self._stamp_of("pi4"), OLD12)
        hosts = {ln.split()[1] for ln in self._trace() if ln.startswith("SSH ")}
        self.assertNotIn("pi4.test", hosts)

    def test_final_check_fails_when_a_commit_drifts(self):
        (self.state / "pi3.test" / "drift").write_text("")
        result = self._run()
        self.assertEqual(result.returncode, 1)
        self.assertIn("final pi3", result.stderr)
        self.assertIn("lockstep check failed", result.stderr)

    def test_dry_run_changes_nothing(self):
        result = self._run("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._events("RESTART"), [])
        self.assertTrue(
            all("-n" in ln.split() for ln in self._trace() if ln.startswith("RSYNC "))
        )
        for name in NAMES:
            self.assertEqual(self._stamp_of(name), OLD12)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from agylib import hooks
from agylib.hooks import HookConfigError

HOOK_SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "agy-auto-hook"


class HookConfigTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "config" / "hooks.json"

    def _load(self) -> dict[str, object]:
        loaded: dict[str, object] = json.loads(self.path.read_text(encoding="utf-8"))
        return loaded

    def test_install_creates_the_file_and_is_idempotent(self) -> None:
        self.assertTrue(hooks.install(self.path))
        self.assertEqual(self._load(), {"agy-auto": hooks.hook_entry()})
        self.assertFalse(hooks.install(self.path))

    def test_install_keeps_other_hooks_and_refreshes_a_stale_entry(self) -> None:
        other: dict[str, object] = {"audit": {"Stop": [{"type": "command", "command": "true"}]}}
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({**other, "agy-auto": {"Stop": []}}), encoding="utf-8")
        self.assertTrue(hooks.install(self.path))
        self.assertEqual(self._load(), {**other, "agy-auto": hooks.hook_entry()})

    def test_unreadable_config_is_never_overwritten(self) -> None:
        self.path.parent.mkdir(parents=True)
        for content in ("{not json", "[]"):
            self.path.write_text(content, encoding="utf-8")
            with self.assertRaises(HookConfigError):
                hooks.install(self.path)
            with self.assertRaises(HookConfigError):
                hooks.uninstall(self.path)
            self.assertEqual(self.path.read_text(encoding="utf-8"), content)

    def test_uninstall_removes_only_our_entry(self) -> None:
        other: dict[str, object] = {"audit": {"Stop": []}}
        self.path.parent.mkdir(parents=True)
        self.path.write_text(
            json.dumps({**other, "agy-auto": hooks.hook_entry()}), encoding="utf-8"
        )
        self.assertTrue(hooks.uninstall(self.path))
        self.assertEqual(self._load(), other)
        self.assertFalse(hooks.uninstall(self.path))

    def test_uninstall_deletes_a_file_that_would_be_empty(self) -> None:
        hooks.install(self.path)
        self.assertTrue(hooks.uninstall(self.path))
        self.assertFalse(self.path.exists())
        self.assertFalse(hooks.uninstall(self.path))

    def test_problem_reports_what_blocks_switching(self) -> None:
        script = Path(self._tmp.name) / "agy-auto-hook"
        self.assertIn("未安装", hooks.problem(self.path, script) or "")
        hooks.install(self.path)
        self.assertIn("不存在", hooks.problem(self.path, script) or "")
        script.write_text("#!/bin/sh\n", encoding="utf-8")
        self.assertIsNone(hooks.problem(self.path, script))
        self.path.write_text("{oops", encoding="utf-8")
        self.assertIn("无法读取", hooks.problem(self.path, script) or "")


class HookScriptTest(unittest.TestCase):
    def _run(self, payload: str, events_file: Path | None) -> subprocess.CompletedProcess[str]:
        env = {k: v for k, v in os.environ.items() if k != hooks.EVENTS_ENV}
        if events_file is not None:
            env[hooks.EVENTS_ENV] = str(events_file)
        return subprocess.run(
            [str(HOOK_SCRIPT)], input=payload, env=env, capture_output=True, text=True, check=True
        )

    def test_supervised_session_gets_one_line_per_event(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            events = Path(tmp) / "events.jsonl"
            multi_line = json.dumps({"hookEventName": "Stop", "error": "a\nb"}, indent=2)
            first = self._run(multi_line, events)
            self._run('{"hookEventName": "Stop"}\n', events)
            self.assertEqual(json.loads(first.stdout), {})
            lines = events.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["hookEventName"], "Stop")

    def test_unsupervised_session_is_untouched(self) -> None:
        result = self._run('{"hookEventName": "Stop"}', None)
        self.assertEqual(json.loads(result.stdout), {})
        self.assertEqual(result.stderr, "")

    def test_a_vanished_events_dir_never_breaks_agy(self) -> None:
        result = subprocess.run(
            [str(HOOK_SCRIPT)],
            input="{}",
            env={**os.environ, hooks.EVENTS_ENV: "/nonexistent/dir/events.jsonl"},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.stdout.strip().splitlines()[-1], "{}")


if __name__ == "__main__":
    unittest.main()

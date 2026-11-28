"""hooks.json editing, the Windows launchers end to end, and proxy injection."""

from __future__ import annotations

import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from agylib import hooks, install
from agylib.osapi import IS_WINDOWS
from agylib.settings import ProxySettings, apply_proxy_env, load_settings, save_settings
from tests.helpers import temp_dir


class HooksFileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.path = temp_dir(self) / "config" / "hooks.json"

    def test_install_keeps_other_hooks_and_is_idempotent(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps({"mine": {"Stop": []}}), encoding="utf-8")
        self.assertTrue(hooks.install(self.path))
        self.assertFalse(hooks.install(self.path))
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"mine", hooks.HOOK_NAME})
        self.assertTrue(hooks.uninstall(self.path))
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8")), {"mine": {"Stop": []}})

    def test_uninstall_removes_a_file_it_alone_used(self) -> None:
        hooks.install(self.path)
        hooks.uninstall(self.path)
        self.assertFalse(self.path.exists())

    def test_unreadable_file_is_left_alone(self) -> None:
        self.path.parent.mkdir(parents=True)
        self.path.write_text("{oops", encoding="utf-8")
        with self.assertRaises(hooks.HookConfigError):
            hooks.install(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{oops")

    def test_problem_reports_missing_hook_and_missing_script(self) -> None:
        self.assertIn("未安装", hooks.problem(self.path) or "")
        hooks.install(self.path)
        missing = self.path.parent / "absent.cmd"
        self.assertIn("不存在", hooks.problem(self.path, missing) or "")

    @unittest.skipUnless(IS_WINDOWS, "Windows hook commands")
    def test_windows_commands_are_bare_paths_to_the_launchers(self) -> None:
        stop, guard = hooks.hook_commands()
        for command in (stop, guard):
            self.assertNotIn(" ", command)
            self.assertTrue(command.lower().endswith(".cmd"))


class LauncherTextTest(unittest.TestCase):
    def test_launchers_are_ascii_and_find_the_core_relative_to_themselves(self) -> None:
        py = install.python_token(Path(r"C:\Python314\python.exe"))
        texts = [install.launcher_text(py, "agyq"), install.hook_text(py), install.guard_text(py)]
        for text in texts:
            self.assertTrue(text.isascii())
            self.assertIn(r"%~dp0..\app\bin", text)
        self.assertEqual(install.python_token(Path(r"D:\测试\python.exe")), "python")


@unittest.skipUnless(IS_WINDOWS, "runs the generated .cmd files")
class LaunchersEndToEndTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import tempfile

        cls.root = Path(tempfile.mkdtemp(prefix="agy-inst-"))
        cls.bin = cls.root / "bin"
        install.install_launchers(cls.bin)

    @classmethod
    def tearDownClass(cls) -> None:
        import shutil

        shutil.rmtree(cls.root, ignore_errors=True)

    def _run(self, name: str, payload: str, **env: str) -> str:
        clean = {
            k: v
            for k, v in os.environ.items()
            if k not in (hooks.EVENTS_ENV, hooks.PASSTHROUGH_ENV)
        }
        result = subprocess.run(
            [str(self.bin / name)],
            input=payload.encode(),
            capture_output=True,
            env={**clean, **env},
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode().strip()

    def test_stop_hook_appends_one_line_per_event(self) -> None:
        events = temp_dir(self) / "events.jsonl"
        out = self._run("agy-auto-hook.cmd", '{"a": 1,\n"b": 2}', AGY_AUTO_EVENTS=str(events))
        self.assertEqual(out, "{}")
        self.assertEqual(json.loads(events.read_text(encoding="utf-8")), {"a": 1, "b": 2})

    def test_guard_answers_empty_for_supervised_sessions_without_python(self) -> None:
        self.assertEqual(self._run("agy-auto-guard.cmd", "{}", AGY_AUTO_EVENTS="x"), "{}")
        self.assertEqual(self._run("agy-auto-guard.cmd", "{}", AGY_AUTO_PASSTHROUGH="1"), "{}")

    def test_guard_outside_agy_answers_empty(self) -> None:
        self.assertEqual(self._run("agy-auto-guard.cmd", "{}"), "{}")


class ProxyTest(unittest.TestCase):
    def test_off_strips_inherited_proxies(self) -> None:
        env = apply_proxy_env({"HTTPS_PROXY": "http://p:1", "X": "1"}, ProxySettings("off"))
        self.assertEqual(env, {"X": "1"})

    def test_custom_sets_proxy_and_keeps_loopback_direct(self) -> None:
        env = apply_proxy_env({"NO_PROXY": "corp"}, ProxySettings("custom", "http://h:8"))
        self.assertEqual((env["HTTP_PROXY"], env["HTTPS_PROXY"]), ("http://h:8", "http://h:8"))
        self.assertEqual(env["NO_PROXY"].split(","), ["corp", "127.0.0.1", "localhost", "::1"])

    def test_auto_prefers_an_existing_proxy_and_skips_a_dead_port(self) -> None:
        env = apply_proxy_env({"HTTPS_PROXY": "http://mine:3"}, ProxySettings("auto"))
        self.assertEqual(env["HTTP_PROXY"], "http://mine:3")
        with mock.patch("agylib.settings.is_proxy_reachable", return_value=False):
            self.assertEqual(apply_proxy_env({}, ProxySettings("auto", "http://127.0.0.1:1")), {})

    def test_settings_round_trip_and_bad_values_fall_back(self) -> None:
        path = temp_dir(self) / "settings.json"
        saved = save_settings(ProxySettings("custom", " http://h:9 "), path)
        self.assertEqual(saved, ProxySettings("custom", "http://h:9"))
        path.write_text('{"proxy_mode": "weird"}', encoding="utf-8")
        self.assertEqual(load_settings(path).proxy_mode, "auto")


if __name__ == "__main__":
    unittest.main()

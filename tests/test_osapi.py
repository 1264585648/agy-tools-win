"""The OS adapters against the real OS: credential store, locks, processes, browser stub."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest
import uuid

from agylib.osapi import IS_WINDOWS, browser, procs
from agylib.osapi.credstore import default_keychain
from agylib.osapi.filelock import try_lock, unlock
from tests.helpers import temp_dir

_SLEEPER = [sys.executable, "-c", "import time; time.sleep(30)"]
# A parent that starts a sleeping grandchild and then sleeps itself.
_PARENT = [
    sys.executable,
    "-c",
    "import subprocess,sys,time;"
    "subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']);"
    "time.sleep(30)",
]


def _wait_until(check: object, seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if check():  # type: ignore[operator]
            return True
        time.sleep(0.05)
    return False


@unittest.skipUnless(IS_WINDOWS, "Windows Credential Manager")
class WinCredTest(unittest.TestCase):
    def test_round_trip_in_a_private_service(self) -> None:
        keychain = default_keychain()
        service = f"agy-tools-test-{uuid.uuid4().hex[:8]}"
        self.addCleanup(keychain.delete, service, "probe")
        self.assertIsNone(keychain.read(service, "probe"))
        secret = '{"id_token_email": "测试@x.com", "token": {"refresh_token": "r&%"}}'
        keychain.write(service, "probe", secret)
        self.assertEqual(keychain.read(service, "probe"), secret)
        keychain.delete(service, "probe")
        self.assertIsNone(keychain.read(service, "probe"))
        keychain.delete(service, "probe")  # already gone is fine


class FileLockTest(unittest.TestCase):
    def test_exclusive_and_shared_conflicts_like_flock(self) -> None:
        path = temp_dir(self) / "lock"
        with path.open("a+b") as first, path.open("a+b") as second:
            self.assertTrue(try_lock(first, exclusive=True))
            self.assertFalse(try_lock(second, exclusive=False))
            unlock(first)
            self.assertTrue(try_lock(first, exclusive=False))
            self.assertTrue(try_lock(second, exclusive=False))
            unlock(second)
            self.assertFalse(try_lock(second, exclusive=True))
            unlock(first)
            self.assertTrue(try_lock(second, exclusive=True))
            unlock(second)


class ProcsTest(unittest.TestCase):
    def _spawn(self, argv: list[str]) -> subprocess.Popen[bytes]:
        child = subprocess.Popen(argv, **procs.isolated_popen_kwargs())  # type: ignore[call-overload]
        self.addCleanup(procs.kill_tree, child.pid)
        self.addCleanup(child.wait, 5)
        return child

    def test_table_and_info_describe_this_process(self) -> None:
        table = procs.table()
        self.assertIn(os.getpid(), table)
        me = procs.info(os.getpid())
        assert me is not None
        self.assertEqual(me.ppid, os.getppid())
        self.assertTrue(procs.is_program(me.argv[0], "python"))
        self.assertTrue(me.started)
        self.assertIsNone(procs.info(0x7FFFFFF0))

    def test_alive_and_kill(self) -> None:
        child = self._spawn(_SLEEPER)
        self.assertTrue(procs.alive(child.pid))
        procs.kill(child.pid, force=True)
        child.wait(5)
        self.assertFalse(procs.alive(child.pid))

    def test_kill_tree_takes_grandchildren_too(self) -> None:
        parent = self._spawn(_PARENT)
        self.assertTrue(
            _wait_until(lambda: any(p.ppid == parent.pid for p in procs.table().values()))
        )
        grandchildren = [p.pid for p in procs.table().values() if p.ppid == parent.pid]
        procs.kill_tree(parent.pid)
        self.assertTrue(_wait_until(lambda: not any(procs.alive(g) for g in grandchildren)))

    def test_command_for_runs_python_scripts_through_this_interpreter(self) -> None:
        self.assertEqual(procs.command_for("x/agy.py", ["-p"]), [sys.executable, "x/agy.py", "-p"])
        self.assertEqual(procs.command_for("agy", ["-p"]), ["agy", "-p"])


@unittest.skipUnless(IS_WINDOWS, "rundll32 stand-in is Windows-only")
class BrowserStubTest(unittest.TestCase):
    def test_stub_records_the_sign_in_url_and_opens_nothing(self) -> None:
        tmp = temp_dir(self)
        stub_dir = browser.install_stub(tmp / "bin")
        assert stub_dir is not None
        marker = tmp / "marker"
        self.assertIsNone(browser.read_marker(marker))
        env = browser.stub_env(os.environ, stub_dir, marker)
        url = "https://accounts.google.com/o/oauth2/auth?a=1&b=%20x&c=^"
        subprocess.run(
            [str(stub_dir / "rundll32.exe"), "url.dll,FileProtocolHandler", url],
            env=env,
            check=True,
            timeout=10,
        )
        self.assertEqual(browser.read_marker(marker), url)
        self.assertTrue(env["PATH"].startswith(str(stub_dir)))

    def test_other_urls_are_ignored(self) -> None:
        tmp = temp_dir(self)
        stub_dir = browser.install_stub(tmp / "bin")
        assert stub_dir is not None
        marker = tmp / "marker"
        subprocess.run(
            [str(stub_dir / "rundll32.exe"), "url.dll,FileProtocolHandler", "https://x.com"],
            env=browser.stub_env(os.environ, stub_dir, marker),
            check=True,
            timeout=10,
        )
        self.assertIsNone(browser.read_marker(marker))


if __name__ == "__main__":
    unittest.main()

"""Pure logic over process tables: ps parsing, names, trees, sessions and the guard walk."""

from __future__ import annotations

import json
import unittest

from agylib import guard, proctree, status
from agylib.accounts import RotationPool
from agylib.osapi.procs import ProcInfo, is_program, parse_ps
from tests.helpers import temp_dir


def proc(
    pid: int, ppid: int, *argv: str, pgid: int | None = None, interactive: bool = True
) -> ProcInfo:
    return ProcInfo(pid, ppid, pgid, interactive, f"t{pid}", tuple(argv) or ("x",))


class NamesAndPsTest(unittest.TestCase):
    def test_is_program_ignores_directories_and_suffixes(self) -> None:
        for token in (
            "agy",
            "/usr/local/bin/agy",
            r"C:\Users\a\AppData\Local\agy\bin\agy.exe",
            "AGY.EXE",
            r"D:\tools\agy.cmd",
        ):
            with self.subTest(token=token):
                self.assertTrue(is_program(token, "agy"))
        for token in ("agyq", "agy-auto", "magy.exe", ""):
            with self.subTest(token=token):
                self.assertFalse(is_program(token, "agy"))

    def test_parse_ps_reads_rows_and_marks_zombies(self) -> None:
        listing = (
            "  10     1    10 Ss   ttys001  Tue Nov 17 16:21:48 2026 /bin/zsh -l\n"
            "  11    10    11 S+   ??       Tue Nov 17 16:21:49 2026 agy --bg-updater\n"
            "  12    10    10 Z    ttys001  Tue Nov 17 16:21:50 2026 (sh)\n"
            "garbage line\n"
        )
        rows = parse_ps(listing)
        self.assertEqual(set(rows), {10, 11, 12})
        self.assertEqual(rows[10].argv, ("/bin/zsh", "-l"))
        self.assertTrue(rows[10].interactive)
        self.assertFalse(rows[11].interactive)
        self.assertEqual(rows[11].started, "Tue Nov 17 16:21:49 2026")
        self.assertTrue(rows[12].zombie)


class TreeTest(unittest.TestCase):
    def test_descendants_come_deepest_first(self) -> None:
        table = {p.pid: p for p in (proc(1, 0), proc(2, 1), proc(3, 2), proc(4, 1), proc(9, 7))}
        order = proctree.tree_below(1, table)
        self.assertEqual(set(order), {2, 3, 4})
        self.assertLess(order.index(3), order.index(2))

    def test_detached_children_on_posix_differ_in_process_group(self) -> None:
        table = {
            p.pid: p
            for p in (
                proc(100, 1, "agy", pgid=100),
                proc(101, 100, "node", "mcp", pgid=100),  # MCP server: same group
                proc(102, 100, "sh", "script.sh", pgid=102),  # background script
            )
        }
        self.assertEqual(proctree.detached_from(100, table), {102})

    def test_detached_children_on_windows_skip_console_hosts(self) -> None:
        table = {
            p.pid: p
            for p in (
                proc(100, 1, "agy.exe"),
                proc(101, 100, r"C:\Windows\System32\conhost.exe"),
                proc(102, 100, "powershell.exe"),
            )
        }
        self.assertEqual(proctree.detached_from(100, table), {102})


class SessionsTest(unittest.TestCase):
    def test_supervised_and_plain_sessions(self) -> None:
        table = {
            p.pid: p
            for p in (
                proc(10, 1, r"C:\Python314\python.exe", r"C:\agy-tools\app\bin\agy-auto"),
                proc(11, 10, r"C:\agy\bin\agy.exe"),
                proc(20, 1, "cmd.exe"),
                proc(21, 20, "agy.exe", "--conversation=x"),
                proc(30, 1, "agy.exe", "--bg-updater"),
                proc(40, 1, "agy", interactive=False),
            )
        }
        sessions = status.find_sessions(table)
        self.assertEqual(sessions, [status.Session(11, 10), status.Session(21, None)])
        text = status.render(sessions, RotationPool(["a", "b"], frozenset()), None)
        self.assertIn("其中 1 个未受监管", text)
        self.assertIn("受 agy-auto (pid 10) 监管", text)


class GuardTest(unittest.TestCase):
    def setUp(self) -> None:
        # hook launcher (cmd) -> powershell -> agy -> shell
        self.table = {
            p.pid: p
            for p in (
                proc(5, 1, "explorer.exe"),
                proc(6, 5, r"C:\agy\bin\agy.exe", "--model", "m"),
                proc(7, 6, "powershell.exe", "-NoProfile"),
                proc(8, 7, "cmd.exe", "/c", "agy-auto-guard.cmd"),
            )
        }

    def test_finds_the_agy_that_ran_the_hook(self) -> None:
        found = guard.find_agy(8, self.table.get)
        assert found is not None
        self.assertEqual((found.pid, found.args, found.started), (6, ("--model", "m"), "t6"))

    def test_a_chain_without_agy_is_not_a_session(self) -> None:
        self.assertIsNone(guard.find_agy(5, self.table.get))
        self.assertIsNone(guard.find_agy(999, self.table.get))

    def test_warns_once_per_agy_process(self) -> None:
        directory = temp_dir(self)
        records: list[str] = []

        class Journal:
            def record(self, message: str) -> None:
                records.append(message)

        agy = guard.find_agy(8, self.table.get)
        payload = json.dumps({"conversationId": "c-1"})
        first = guard.respond(payload, agy, directory, Journal())  # type: ignore[arg-type]
        second = guard.respond(payload, agy, directory, Journal())  # type: ignore[arg-type]
        self.assertIn("agy --conversation=c-1", first)
        self.assertEqual(second, "{}")
        self.assertEqual(len(records), 1)
        self.assertEqual(guard.respond(payload, None, directory, Journal()), "{}")  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()

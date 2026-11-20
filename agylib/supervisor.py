"""Run agy under supervision; when its account runs out of quota, continue on another.

agy reads its login once at startup, so a running session cannot change account. The
supervisor is agy's parent: when the Stop hook reports "Individual quota reached" it
picks an account with quota left, stops agy, and starts a fresh agy that reopens the
same conversation (`--conversation=<id>`) and sends a first message.

A session may instead be anchored to one account (see `launch`), and pinned to it: then
an exhausted quota is reported, never worked around.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import FrameType

from agylib import proctree, terminal
from agylib.accounts import AccountError, AccountStore
from agylib.argv import resume_args
from agylib.catalog import ModelCatalog
from agylib.events import EventTail, StopEvent, Verdict, classify
from agylib.hooks import EVENTS_ENV
from agylib.journal import Journal
from agylib.launch import Anchor, LaunchError, put_back, wait_authenticated
from agylib.selection import Choice, Family, need_of
from agylib.session_status import SessionState, SessionStatus
from agylib.supervisor_messages import pinned_exhausted, short, switched
from agylib.supervisor_settings import Settings

Picker = Callable[[AccountStore, Sequence[str], str, Family | None], Choice | None]

_HANDLED_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


@dataclass
class _Launch:
    child: subprocess.Popen[bytes]
    tail: EventTail
    events_path: Path


def _print_to_terminal(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


class Supervisor:
    def __init__(
        self,
        *,
        agy_bin: Path,
        store: AccountStore,
        pool: Callable[[], Sequence[str]],
        pick: Picker,
        catalog: Callable[[], ModelCatalog],
        journal: Journal,
        events_dir: Path,
        settings: Settings | None = None,
        anchor: Anchor | None = None,
        pinned: bool = False,
        status: SessionStatus | None = None,
        say: Callable[[str], None] | None = None,
    ) -> None:
        """`pool` is asked afresh at every switch, so changes to it apply to running sessions.

        `catalog` is likewise read at every switch: a session only moves to an account whose
        model list contains the session's model.

        With an `anchor` the first agy starts on that account, confirmed by its log; `pinned`
        keeps the session on it. `status` receives the session's state for the desktop app.
        `say` takes each line meant for the terminal the supervisor shares with agy (stderr
        by default); the app passes one that prints nothing, as its banner says it instead.
        """
        self._say = say or _print_to_terminal
        self._agy_bin = agy_bin
        self._store = store
        self._pool = pool
        self._anchor = anchor
        self._pinned = pinned
        self._status = status
        self._pick = pick
        self._catalog = catalog
        self._journal = journal
        self._events_dir = events_dir
        self._settings = settings or Settings()
        self._account = ""
        self._launch: _Launch | None = None
        self._launches = 0
        self._helpers: set[int] = set()
        self._stopping = False
        self._relaunched_at: float | None = None
        self._fast_failures = 0
        self._cooldown_until = 0.0
        self._notes: list[str] = []
        self._suspects: set[str] = set()
        self._conversation_id = ""

    def run(self, args: Sequence[str]) -> int:
        """Supervise one agy session; returns agy's own exit status."""
        previous = [(sig, signal.getsignal(sig)) for sig in _HANDLED_SIGNALS]
        self._install_signal_handlers()
        try:
            return self._run(list(args))
        except OSError as exc:
            hint = (
                f" 手动续接: agy --conversation={self._conversation_id}"
                if self._conversation_id
                else ""
            )
            self._journal.record(f"无法启动 agy: {exc}")
            self._say(f"agy-auto: 无法启动 agy: {exc}.{hint}")
            self._report("failed", "没能启动 agy，请重试；一直失败的话，请确认它还装在原来的位置")
            return 1
        except (AccountError, LaunchError) as exc:
            self._journal.record(exc.for_journal())
            self._say(f"agy-auto: {exc.for_journal()}")
            self._report("failed", str(exc))
            return 1
        finally:
            # Whatever went wrong, no agy may outlive its supervisor: an orphan would keep
            # drawing on the terminal the shell is about to take back.
            if self._launch is not None:
                self._stop_child()
            self._discard_events()
            for signum, handler in previous:
                if handler is not None:
                    signal.signal(signum, handler)
            for note in self._notes:
                self._say(f"[agy-auto] {note}")

    def settled_account(self) -> str:
        """The slot's account once any switch or quota refresh under way has finished.

        Empty when the slot cannot be read.
        """
        self._wait_for_idle_slot()
        try:
            return self._store.current_email() or ""
        except AccountError:
            return ""

    def _run(self, args: list[str]) -> int:
        if self._anchor is None:
            self._account = self.settled_account()
            self._spawn(args)
        else:
            self._start_anchored(args, self._anchor)
        while True:
            incident = self._watch()
            if incident is None:
                return self._exit_code()
            self._handle_quota(incident, args)

    def _start_anchored(self, args: Sequence[str], anchor: Anchor) -> None:
        """Start agy on the anchor's account and give the slot back once agy has signed in."""
        self._report("starting", account=anchor.email)
        with self._store.locked(self._settings.lock_timeout_seconds):
            original = self._store.slot_raw()
            try:
                self._store.activate(anchor.email)
                anchor.discard_stale_log()
                self._spawn([*args, "--log-file", str(anchor.log_file)])
                wait_authenticated(
                    self._current().child,
                    anchor,
                    timeout=self._settings.auth_timeout_seconds,
                    stop=lambda: self._stopping,
                )
            finally:
                put_back(self._store, original, self._settings.credential_grace_seconds)
        self._account = anchor.email
        self._report("running")

    def _report(
        self, state: SessionState, message: str = "", *, account: str | None = None
    ) -> None:
        if self._status is not None:
            self._status.set(
                state,
                message,
                account=account,
                conversation_id=self._conversation_id or None,
            )

    # -- watching ---------------------------------------------------------------------

    def _watch(self) -> StopEvent | None:
        """Block until agy exits (None) or reports an exhausted quota (the event)."""
        launch = self._current()
        while not self._stopping:
            try:
                launch.child.wait(timeout=self._settings.poll_interval_seconds)
                return None
            except subprocess.TimeoutExpired:
                pass
            for event in launch.tail.poll():
                verdict = classify(event)
                if verdict is Verdict.QUOTA:
                    return event
                if verdict is Verdict.SUSPECT:
                    self._warn_suspect(event)
                elif verdict is Verdict.IGNORE and self._exhausted():
                    # The agent got through a turn: whatever ran out has recovered.
                    self._report("running")
        return None

    def _exhausted(self) -> bool:
        return self._status is not None and self._status.state == "exhausted"

    def _warn_suspect(self, event: StopEvent) -> None:
        if event.error not in self._suspects:
            self._suspects.add(event.error)
            self._journal.alert(
                "额度可能已用完，但没能确认原因，自动切换没有启动", event.error[:160]
            )

    # -- switching --------------------------------------------------------------------

    def _handle_quota(self, event: StopEvent, args: Sequence[str]) -> None:
        if event.conversation_id:
            self._conversation_id = event.conversation_id
        if time.monotonic() < self._cooldown_until:
            self._journal.record(f"{short(self._account)} 额度耗尽（冷却中，未处理）")
            self._report("exhausted", self._status.message if self._status else "")
            return
        if self._pinned:
            self._give_up(pinned_exhausted(event))
            return
        if not event.conversation_id:
            self._give_up(
                "没能找到当前对话的记录，无法自动接着继续", "the stop event has no conversation id"
            )
            return
        if not self._switch_budget_left():
            self._give_up("切换后额度立即再次耗尽，已停止自动切换")
            return
        try:
            self._switch(event, args)
        except AccountError as exc:
            self._give_up(f"切换失败: {exc}", exc.detail)

    def _switch_budget_left(self) -> bool:
        """Each consecutive failure right after a switch spends one of the other accounts."""
        recent = (
            self._relaunched_at is not None
            and time.monotonic() - self._relaunched_at < self._settings.fast_fail_seconds
        )
        self._fast_failures = self._fast_failures + 1 if recent else 0
        return self._fast_failures < max(1, len(self._pool()) - 1)

    def _switch(self, event: StopEvent, args: Sequence[str]) -> None:
        exhausted = self._account
        self._report("switching", "额度已用尽，正在寻找额度充足的账号…")
        catalog = self._catalog()
        need = need_of(event.model_name, catalog, [exhausted])
        candidates = need.capable(self._pool(), catalog, exclude=exhausted)
        with self._store.locked(self._settings.lock_timeout_seconds):
            original = self._store.slot_raw()
            moved = False
            try:
                choice = (
                    self._pick(self._store, candidates, exhausted, need.family)
                    if candidates
                    else None
                )
                if choice is None:
                    self._give_up(need.shortage(candidates))
                elif self._session_alive():
                    self._store.activate(choice.email)
                    # From here the slot deliberately belongs to the new account: even if the
                    # relaunch fails, the hand-run `agy --conversation=…` the user is pointed
                    # to needs an account that still has quota.
                    moved = True
                    self._stop_child()
                    if self._stopping:
                        return
                    self._announce(switched(exhausted, choice, event))
                    self._account = choice.email
                    self._report("running", account=choice.email)
                    resumed = resume_args(
                        args,
                        event.conversation_id,
                        self._settings.continue_prompt,
                        model=need.model_id,
                    )
                    self._spawn(resumed)
                    self._relaunched_at = time.monotonic()
                    time.sleep(self._settings.credential_grace_seconds)
            finally:
                if not moved and original is not None:
                    self._store.write_slot(original)

    def _announce(self, message: str) -> None:
        self._journal.record(message)
        self._say(f"[agy-auto] {message}")

    def _give_up(self, reason: str, detail: str = "") -> None:
        self._cooldown_until = time.monotonic() + self._settings.give_up_cooldown_seconds
        message = f"{short(self._account)}: {reason}"
        self._journal.alert(message, detail)
        self._notes.append(message)
        self._report("exhausted", reason)

    # -- process management -----------------------------------------------------------

    def _current(self) -> _Launch:
        if self._launch is None:
            raise RuntimeError("no agy process has been started")
        return self._launch

    def _session_alive(self) -> bool:
        """False once the user quit agy (or asked us to stop) while accounts were probed."""
        return not self._stopping and self._current().child.poll() is None

    def _spawn(self, args: Sequence[str]) -> None:
        self._discard_events()
        self._launches += 1
        self._events_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        events_path = self._events_dir / f"{os.getpid()}-{self._launches}.jsonl"
        events_path.touch(mode=0o600)
        env = {**os.environ, EVENTS_ENV: str(events_path)}
        child = subprocess.Popen([str(self._agy_bin), *args], env=env)
        self._launch = _Launch(child, EventTail(events_path), events_path)

    def _stop_child(self) -> None:
        """Ask agy to quit; it restores the terminal itself on SIGTERM."""
        child = self._current().child
        if child.poll() is not None:
            return
        self._note_helpers(child)
        child.terminate()
        self._wait_for_exit(child)

    def _exit_code(self) -> int:
        code = self._wait_for_exit(self._current().child)
        return 128 - code if code < 0 else code

    def _note_helpers(self, child: subprocess.Popen[bytes]) -> None:
        """Remember agy's descendants: once agy exits they are reparented and untraceable."""
        self._helpers.update(proctree.descendants(child.pid))

    def _wait_for_exit(self, child: subprocess.Popen[bytes]) -> int:
        """agy's exit status; an agy still running after the timeout is killed.

        Either way the helpers noted beforehand are reaped: agy leaves behind any MCP
        server that was still starting, and everything under an agy that had to be killed.
        """
        try:
            code = child.wait(timeout=self._settings.terminate_timeout_seconds)
        except subprocess.TimeoutExpired:
            child.kill()
            code = child.wait()
            terminal.sane()
        proctree.reap(self._helpers, self._settings.helper_grace_seconds)
        # Their pids may belong to unrelated processes by the next switch.
        self._helpers.clear()
        return code

    def _discard_events(self) -> None:
        if self._launch is not None:
            self._launch.events_path.unlink(missing_ok=True)

    def _wait_for_idle_slot(self) -> None:
        """Let a running quota refresh or switch finish before agy reads the slot."""

        def announce() -> None:
            self._say("[agy-auto] 正在等待其他账号操作完成…")

        try:
            with self._store.locked(self._settings.barrier_timeout_seconds, on_wait=announce):
                pass
        except AccountError:
            self._journal.record("等待账号锁超时，直接启动")

    # -- signals ----------------------------------------------------------------------

    def _install_signal_handlers(self) -> None:
        # Ctrl-C reaches agy through the terminal; the supervisor just must not die first.
        signal.signal(signal.SIGINT, lambda *_: None)
        signal.signal(signal.SIGTERM, self._forward_stop)
        signal.signal(signal.SIGHUP, self._forward_stop)

    def _forward_stop(self, signum: int, _frame: FrameType | None) -> None:
        self._stopping = True
        if self._launch is not None and self._launch.child.poll() is None:
            self._note_helpers(self._launch.child)
            self._launch.child.send_signal(signum)

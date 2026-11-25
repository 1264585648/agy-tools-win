"""Run agy under supervision; when its account runs out of quota, continue on another.

agy reads its login once at startup, so a running session cannot change account. The
supervisor is agy's parent: when the Stop hook reports "Individual quota reached" it
picks an account with quota left, stops agy, and starts a fresh agy that reopens the
same conversation (`--conversation=<id>`) and sends a first message.

A session may instead be anchored to one account (see `launch`), and pinned to it: then
an exhausted quota is reported, never worked around.

[INPUT]
- agylib.accounts::AccountError, AccountStore (POS: 钥匙串槽位与账号仓库)
- agylib.agy_process::AgyProcess (POS: agy 子进程)
- agylib.argv::resume_args (POS: 命令行参数判定)
- agylib.catalog::ModelCatalog (POS: 每账号模型清单)
- agylib.conversation_meta::app_data_dir_from_transcript, ConversationLogTail, normalize_title,
  SummaryReader (POS: 对话元数据)
- agylib.events::classify, StopEvent, Verdict (POS: Stop 事件解析)
- agylib.journal::Journal (POS: 切换日志与提醒)
- agylib.launch::Anchor, LaunchError, put_back, wait_authenticated (POS: 会话启动)
- agylib.selection::Choice, Family, need_of (POS: 换号选择)
- agylib.session_status::SessionState, SessionStatus (POS: 会话状态文件)
- agylib.supervisor_messages::pinned_exhausted, short, switched (POS: 监管提示文案)
- agylib.supervisor_settings::Settings (POS: 监管时间参数)
[OUTPUT]
- Supervisor: 监管一个 agy 会话直到它结束
[POS] 会话监管器。在监管下运行 agy，额度用完时换账号续接；确认起始账号，区分固定账号与自动轮换，
      止损并为交互场景让出槽位。
"""

from __future__ import annotations

import signal
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from types import FrameType

from agylib import proctree
from agylib.accounts import AccountError, AccountStore
from agylib.agy_process import AgyProcess
from agylib.argv import resume_args
from agylib.catalog import ModelCatalog
from agylib.conversation_meta import (
    ConversationLogTail,
    SummaryReader,
    app_data_dir_from_transcript,
    normalize_title,
)
from agylib.events import ConnectionProblem, StopEvent, Verdict, classify, connection_problem_of
from agylib.journal import Journal
from agylib.launch import Anchor, LaunchError, put_back, wait_authenticated
from agylib.selection import Choice, Family, need_of
from agylib.session_status import SessionActivity, SessionState, SessionStatus
from agylib.supervisor_messages import pinned_exhausted, short, switched
from agylib.supervisor_settings import Settings

Picker = Callable[[AccountStore, Sequence[str], str, Family | None], Choice | None]

_HANDLED_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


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
        app_data_dir: Path | None = None,
        initial_conversation_id: str = "",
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
        self._store = store
        self._pool = pool
        self._anchor = anchor
        self._pinned = pinned
        self._status = status
        self._pick = pick
        self._catalog = catalog
        self._journal = journal
        self._settings = settings or Settings()
        self._agy = AgyProcess(agy_bin, events_dir, self._settings)
        self._account = ""
        self._stopping = False
        self._relaunched_at: float | None = None
        self._fast_failures = 0
        self._cooldown_until = 0.0
        self._notes: list[str] = []
        self._suspects: set[str] = set()
        self._conversation_id = initial_conversation_id
        self._fallback_title = ""
        self._log_tail = ConversationLogTail(anchor.log_file) if anchor is not None else None
        self._summaries = SummaryReader(app_data_dir)
        self._connection_problem: ConnectionProblem | None = None
        self._connection_problem_at = 0.0
        self._turn_active = False
        self._turn_from_log = False
        self._waiting_background = False
        self._startup_detached_pids: set[int] = set()
        self._background_pids: set[int] = set()
        self._observed_db_activity: dict[str, SessionActivity] = {}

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
            if self._agy.started:
                self._agy.stop()
            self._agy.discard_events()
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
            self._agy.spawn(args)
            self._snapshot_startup_detached()
        else:
            self._start_anchored(args, self._anchor)
        while True:
            incident = self._watch()
            if incident is None:
                return self._agy.exit_code()
            self._handle_quota(incident, args)

    def _start_anchored(self, args: Sequence[str], anchor: Anchor) -> None:
        """Start agy on the anchor's account and give the slot back once agy has signed in."""
        self._report("starting", account=anchor.email)
        with self._store.locked(self._settings.lock_timeout_seconds):
            original = self._store.slot_raw()
            try:
                self._store.activate(anchor.email)
                anchor.discard_stale_log()
                self._agy.spawn([*args, "--log-file", str(anchor.log_file)])
                wait_authenticated(
                    self._agy.current().child,
                    anchor,
                    timeout=self._settings.auth_timeout_seconds,
                    stop=lambda: self._stopping,
                )
                self._snapshot_startup_detached()
            finally:
                put_back(self._store, original, self._settings.credential_grace_seconds)
        self._account = anchor.email
        self._sync_conversation(write=False)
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

    def _set_conversation(self, conversation_id: str) -> None:
        if conversation_id and conversation_id != self._conversation_id:
            self._conversation_id = conversation_id
            self._fallback_title = ""

    def _observe_event(self, event: StopEvent) -> None:
        self._set_conversation(event.conversation_id)
        if event.last_user_input and not self._fallback_title:
            self._fallback_title = normalize_title(event.last_user_input)
        data_dir = app_data_dir_from_transcript(event.transcript_path)
        if data_dir is not None:
            self._summaries.set_app_data_dir(data_dir)

    def _reset_turn_tracking(self, *, expect_turn: bool = False) -> None:
        self._turn_active = expect_turn
        self._turn_from_log = False
        self._waiting_background = False
        self._startup_detached_pids.clear()
        self._background_pids.clear()
        self._observed_db_activity.clear()

    def _snapshot_startup_detached(self) -> None:
        launch = self._agy.current()
        if launch.child.poll() is None:
            self._startup_detached_pids = proctree.detached_children(launch.child.pid)

    def _refresh_background_pids(self) -> None:
        if self._background_pids:
            self._background_pids = proctree.live_pids(self._background_pids)

    def _resolve_activity(
        self, conversation_id: str, db_activity: SessionActivity | None
    ) -> SessionActivity:
        if self._status is None or self._status.state != "running":
            return "idle"
        self._refresh_background_pids()
        prev = self._observed_db_activity.get(conversation_id)
        if db_activity is not None:
            self._observed_db_activity[conversation_id] = db_activity
        db_busy = db_activity == "busy"
        if self._turn_from_log or self._background_pids:
            self._turn_active = True
            return "busy"
        if db_busy:
            if prev == "idle":
                self._turn_active = True
            return "busy" if self._turn_active else "idle"
        if self._waiting_background or (db_activity is not None and prev == "busy"):
            self._turn_active = False
            self._waiting_background = False
        return "busy" if self._turn_active else "idle"

    def _poll_log(self) -> None:
        if self._log_tail is None:
            return
        logged = self._log_tail.poll()
        if self._log_tail.app_data_dir is not None:
            self._summaries.set_app_data_dir(self._log_tail.app_data_dir)
        if logged is not None:
            self._set_conversation(logged)
        if self._log_tail.take_turn_started():
            self._turn_active = True
            self._turn_from_log = True
            self._waiting_background = False
            self._background_pids.clear()
        changed, log_problem = self._log_tail.take_problem_update()
        if changed:
            self._connection_problem = log_problem
            self._connection_problem_at = time.time() if log_problem is not None else 0.0

    def _sync_conversation(self, *, write: bool, poll_log: bool = True) -> None:
        if self._status is None:
            return
        if poll_log:
            self._poll_log()
        meta = self._summaries.read(self._conversation_id)
        title = (meta.title if meta is not None else "") or self._fallback_title
        activity = self._resolve_activity(
            self._conversation_id, meta.activity if meta is not None else None
        )
        if write:
            self._status.update_conversation(
                conversation_id=self._conversation_id,
                title=title,
                activity=activity,
                connection_problem=self._connection_problem,
                connection_problem_at=self._connection_problem_at,
            )
        else:
            self._status.conversation_id = self._conversation_id
            self._status.title = title
            self._status.activity = activity

    # -- watching ---------------------------------------------------------------------

    def _watch(self) -> StopEvent | None:
        """Block until agy exits (None) or reports an exhausted quota (the event)."""
        launch = self._agy.current()
        while not self._stopping:
            try:
                launch.child.wait(timeout=self._settings.poll_interval_seconds)
                return None
            except subprocess.TimeoutExpired:
                pass
            # Poll log before Stop events so a normal Stop turn clears an earlier transient error.
            self._poll_log()
            for event in launch.tail.poll():
                self._observe_event(event)
                if event.fully_idle or event.termination_reason == "ERROR":
                    # Stop means the turn ended cleanly (or errored): prevent WAL lag holding busy.
                    self._turn_active = False
                    self._turn_from_log = False
                    self._waiting_background = False
                    self._background_pids.clear()
                    if conv_id := (event.conversation_id or self._conversation_id):
                        self._observed_db_activity[conv_id] = "busy"
                else:
                    # Background script/subagent is still active (`fullyIdle: false`): keep busy
                    # while detached child scripts spawned since launch or DB `not_fully_idle`
                    # remain alive.
                    self._turn_from_log = False
                    self._waiting_background = True
                    if launch.child.poll() is None:
                        self._background_pids = (
                            proctree.detached_children(launch.child.pid)
                            - self._startup_detached_pids
                        )
                verdict = classify(event)
                if verdict is Verdict.QUOTA:
                    self._sync_conversation(write=False, poll_log=False)
                    return event
                if verdict is Verdict.SUSPECT:
                    self._warn_suspect(event)
                elif verdict is Verdict.IGNORE:
                    if problem := connection_problem_of(event):
                        self._connection_problem = problem
                        self._connection_problem_at = time.time()
                    else:
                        if event.termination_reason != "ERROR":
                            self._connection_problem = None
                            self._connection_problem_at = 0.0
                        if self._exhausted():
                            # The agent got through a turn: whatever ran out has recovered.
                            self._report("running")
            self._sync_conversation(write=True, poll_log=False)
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
                    self._agy.stop()
                    if self._stopping:
                        return
                    self._announce(switched(exhausted, choice, event))
                    self._account = choice.email
                    self._log_tail = None
                    self._connection_problem = None
                    self._connection_problem_at = 0.0
                    self._reset_turn_tracking(expect_turn=True)
                    self._report("running", account=choice.email)
                    resumed = resume_args(
                        args,
                        event.conversation_id,
                        self._settings.continue_prompt,
                        model=need.model_id,
                    )
                    self._agy.spawn(resumed)
                    self._relaunched_at = time.monotonic()
                    self._snapshot_startup_detached()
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

    def _session_alive(self) -> bool:
        """False once the user quit agy (or asked us to stop) while accounts were probed."""
        return not self._stopping and self._agy.running()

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
        self._agy.forward(signum)

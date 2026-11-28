"""Running agy for whichever login is in the keychain slot, and judging how it ends.

[INPUT]
- agylib.osapi.browser / procs (POS: 浏览器登录拦截桩 / 进程适配)
- agylib.settings::apply_proxy_env (POS: 代理环境注入)
- agylib.cloud_relay::CloudMeta, relay_for (POS: Cloud Code 旁路采集)
- agylib.paths::AGY_BIN, PROBE_BIN_DIR, QUOTA_GEMINI_DIR, REAL_GEMINI_DIR (POS: 文件路径常量)
[OUTPUT]
- run_agy / query_usage / query_models: 运行 agy 并取回结果
- AgyResult: 一次运行的结果与结束方式
[POS] agy 探测运行。在槽位登录的账号下运行 agy 取额度或模型清单：隔离配置目录、拦截浏览器登录、
      可中途让出，并判定结束方式。
"""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Literal, NamedTuple

from agylib.cloud_relay import CloudMeta, relay_for
from agylib.osapi import browser, procs
from agylib.paths import AGY_BIN, PROBE_BIN_DIR, QUOTA_GEMINI_DIR, REAL_GEMINI_DIR
from agylib.settings import apply_proxy_env

PROBE_TIMEOUT_SECONDS = 40
MODELS_TIMEOUT_SECONDS = 30
OAUTH_MARKER_ENV = browser.MARKER_ENV
_POLL_SECONDS = 0.25

# "yielded": the caller asked to stop early, so the probe says nothing about the account.
Outcome = Literal["exited", "oauth_prompt", "timeout", "yielded"]
AbortCheck = Callable[[], bool]


class AgyResult(NamedTuple):
    code: int
    stdout: str
    stderr: str
    outcome: Outcome = "exited"
    meta: CloudMeta | None = None


def prepare_quota_dir() -> None:
    """Create the probe's private gemini dir and reuse the real installation id there."""
    target = QUOTA_GEMINI_DIR / "antigravity-cli"
    target.mkdir(parents=True, exist_ok=True)
    installation_id = target / "installation_id"
    if not installation_id.exists():
        with contextlib.suppress(OSError):
            shutil.copyfile(REAL_GEMINI_DIR / "antigravity-cli/installation_id", installation_id)


def install_open_stub() -> Path | None:
    """Directory holding the browser stand-in agy finds first on PATH (see osapi.browser)."""
    return browser.install_stub(PROBE_BIN_DIR)


def _wait(
    proc: subprocess.Popen[str], marker: Path, timeout_sec: float, abort: AbortCheck | None
) -> AgyResult:
    """Output of `proc`, cut short when agy asks for a browser login, time is up or `abort`."""
    deadline = time.monotonic() + timeout_sec
    while True:
        try:
            stdout, stderr = proc.communicate(timeout=_POLL_SECONDS)
        except subprocess.TimeoutExpired:
            if abort is not None and abort():
                return AgyResult(-1, "", "已让位给新的会话", "yielded")
            if browser.read_marker(marker) is not None:
                message = "登录刷新失败：网络异常或登录已失效"
                return AgyResult(-1, "", message, "oauth_prompt")
            if time.monotonic() >= deadline:
                return AgyResult(-1, "", "查询超时", "timeout")
        else:
            return AgyResult(proc.returncode, stdout, stderr)


def _kill_group(proc: subprocess.Popen[str]) -> None:
    if proc.poll() is None:
        procs.kill_tree(proc.pid)


def _nonempty_meta(meta: CloudMeta) -> CloudMeta | None:
    if meta.tier_id or meta.tier_name or meta.region_code or meta.default_model or meta.model_tags:
        return meta
    return None


def run_agy(
    args: Sequence[str],
    timeout_sec: float,
    abort: AbortCheck | None = None,
    *,
    capture_meta: bool = False,
) -> AgyResult:
    """Run agy with `args` in the private probe directory, as whichever account is in the slot."""
    prepare_quota_dir()
    stub_dir = install_open_stub()
    cmd = [str(AGY_BIN), "--gemini_dir", str(QUOTA_GEMINI_DIR), *args]
    relay_ctx = relay_for() if capture_meta else contextlib.nullcontext(None)
    with tempfile.TemporaryDirectory(prefix="agyq-") as scratch, relay_ctx as relay:
        marker = Path(scratch) / "oauth-prompt"
        # TERM=dumb keeps agy away from the controlling terminal's settings.
        env = browser.stub_env(apply_proxy_env({**os.environ, "TERM": "dumb"}), stub_dir, marker)
        if relay is not None:
            env["CLOUD_CODE_URL"] = relay.url
        try:
            # Own session: a terminal's Ctrl-C or hang-up must reach agyq, which cleans up,
            # rather than agy; the group kill below also takes any helper agy spawned.
            with subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                **procs.isolated_popen_kwargs(),
            ) as proc:
                try:
                    result = _wait(proc, marker, timeout_sec, abort)
                finally:
                    _kill_group(proc)
        except (OSError, UnicodeDecodeError) as exc:
            return AgyResult(-1, "", str(exc))
        meta = _nonempty_meta(relay.meta()) if relay is not None else None
        if meta is None:
            return result
        return AgyResult(result.code, result.stdout, result.stderr, result.outcome, meta)


def query_usage(
    timeout_sec: int = PROBE_TIMEOUT_SECONDS, abort: AbortCheck | None = None
) -> AgyResult:
    """Run `agy -p /usage` for whichever account is in the slot."""
    args = ["-p", "/usage", "--output-format", "json", "--print-timeout", f"{timeout_sec}s"]
    return run_agy(args, timeout_sec, abort, capture_meta=True)


def query_models(abort: AbortCheck | None = None) -> AgyResult:
    """Run `agy models`: the models whichever account is in the slot may select."""
    return run_agy(["models"], MODELS_TIMEOUT_SECONDS, abort, capture_meta=True)

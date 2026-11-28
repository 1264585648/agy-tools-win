"""Read-only loopback relay for capturing Cloud Code metadata during `agy` probes.

[INPUT]
- agylib.curl_forward::forward, read_body (POS: Cloud Code 请求转发)
[OUTPUT]
- CloudMeta / CloudMetaCollector: 订阅等级、地区码、默认模型与模型标签元数据
- relay_for: 启动只读旁路中继并收集响应元数据
- parse_load_code_assist / parse_user_info / parse_available_models / parse_agent_models:
  端点响应解析
[POS] Cloud Code 旁路采集。在 agy 探测期间用本机回环中继透传请求，零额外请求地提取账号会员类型、
      地区码与模型标签。
"""

from __future__ import annotations

import contextlib
import json
import os
import socketserver
import subprocess
import sys
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agylib import curl_forward

DEFAULT_UPSTREAM = "https://daily-cloudcode-pa.googleapis.com"


@dataclass(frozen=True)
class CloudMeta:
    """Metadata observed from Cloud Code responses during a probe."""

    tier_id: str = ""
    tier_name: str = ""
    region_code: str = ""
    default_model: str = ""
    model_tags: Mapping[str, str] = field(default_factory=dict)
    # The models agy offers for selection, in its order: what `agy models` would list.
    agent_models: tuple[tuple[str, str], ...] = ()


def _str_field(obj: object, key: str) -> str:
    if isinstance(obj, dict):
        val = obj.get(key)
        if isinstance(val, str):
            return val.strip()
    return ""


def parse_load_code_assist(payload: object) -> tuple[str, str]:
    """Return `(tier_id, tier_name)` preferring `paidTier` over `currentTier`."""
    if not isinstance(payload, dict):
        return ("", "")
    for key in ("paidTier", "currentTier"):
        tier = payload.get(key)
        if isinstance(tier, dict):
            tid = _str_field(tier, "id")
            tname = _str_field(tier, "name")
            if tid or tname:
                return (tid, tname)
    return ("", "")


def parse_user_info(payload: object) -> str:
    """Return `regionCode` from `/v1internal:fetchUserInfo`."""
    return _str_field(payload, "regionCode")


def parse_available_models(payload: object) -> tuple[str, dict[str, str]]:
    """Return `(default_model_id, {model_id: tag_title})` from `fetchAvailableModels`."""
    if not isinstance(payload, dict):
        return ("", {})
    default_model = _str_field(payload, "defaultAgentModelId")
    tags: dict[str, str] = {}
    models = payload.get("models")
    if isinstance(models, dict):
        for model_id, info in models.items():
            if isinstance(model_id, str):
                tag = _str_field(info, "tagTitle")
                if tag:
                    tags[model_id] = tag
    return (default_model, tags)


def parse_agent_models(payload: object) -> tuple[tuple[str, str], ...]:
    """`(model_id, display_name)` pairs of `fetchAvailableModels`' agent model list.

    agy builds `agy models` from `agentModelSorts` (ids, in order) and `models` (names).
    """
    if not isinstance(payload, dict):
        return ()
    sorts, models = payload.get("agentModelSorts"), payload.get("models")
    if not isinstance(sorts, list) or not isinstance(models, dict):
        return ()
    ids: list[str] = []
    for sort in sorts:
        groups = sort.get("groups") if isinstance(sort, dict) else None
        for group in groups if isinstance(groups, list) else []:
            members = group.get("modelIds") if isinstance(group, dict) else None
            for model_id in members if isinstance(members, list) else []:
                if isinstance(model_id, str) and model_id not in ids:
                    ids.append(model_id)
    pairs = ((model_id, _str_field(models.get(model_id), "displayName")) for model_id in ids)
    return tuple((model_id, name) for model_id, name in pairs if name)


class CloudMetaCollector:
    """Thread-safe accumulator for metadata observed across Cloud Code requests."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tier_id = ""
        self._tier_name = ""
        self._region_code = ""
        self._default_model = ""
        self._model_tags: dict[str, str] = {}
        self._agent_models: tuple[tuple[str, str], ...] = ()

    def observe(self, path: str, body: bytes) -> None:
        try:
            payload: object = json.loads(body)
        except ValueError:
            return
        with self._lock:
            if "loadCodeAssist" in path:
                tid, tname = parse_load_code_assist(payload)
                if tid or tname:
                    self._tier_id, self._tier_name = tid, tname
            elif "fetchUserInfo" in path:
                region = parse_user_info(payload)
                if region:
                    self._region_code = region
            elif "fetchAvailableModels" in path:
                default_model, tags = parse_available_models(payload)
                if default_model:
                    self._default_model = default_model
                if tags:
                    self._model_tags.update(tags)
                agent_models = parse_agent_models(payload)
                if agent_models:
                    self._agent_models = agent_models

    def snapshot(self) -> CloudMeta:
        with self._lock:
            return CloudMeta(
                tier_id=self._tier_id,
                tier_name=self._tier_name,
                region_code=self._region_code,
                default_model=self._default_model,
                model_tags=dict(self._model_tags),
                agent_models=self._agent_models,
            )


class _RelayServer(ThreadingHTTPServer):
    upstream: str
    collector: CloudMetaCollector

    def server_bind(self) -> None:
        # HTTPServer.server_bind invokes socket.getfqdn("127.0.0.1"), which can block
        # for seconds on slow reverse DNS; this loopback relay needs no hostname lookup.
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)

    def handle_error(self, request: object, client_address: object) -> None:
        # agy drops its connections when a probe ends; that is not worth a traceback.
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)  # type: ignore[arg-type]


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: _RelayServer

    def do_POST(self) -> None:
        self._handle("POST")

    def do_GET(self) -> None:
        self._handle("GET")

    def _handle(self, method: str) -> None:
        body = curl_forward.read_body(self)
        try:
            status, headers, resp_body = curl_forward.forward(
                method, self.server.upstream + self.path, list(self.headers.items()), body
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            msg = str(exc).encode()
            self.send_response(502)
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)
            return
        if 200 <= status < 300:
            self.server.collector.observe(self.path, resp_body)
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(resp_body)))
        self.end_headers()
        self.wfile.write(resp_body)

    def log_message(self, format: str, *args: object) -> None:
        return


@dataclass(frozen=True)
class RelaySession:
    """Running loopback relay and its collected metadata."""

    url: str
    collector: CloudMetaCollector

    def meta(self) -> CloudMeta:
        return self.collector.snapshot()


@contextmanager
def relay_for(upstream: str | None = None) -> Iterator[RelaySession | None]:
    """Start a read-only loopback relay; yields None if binding fails."""
    target = (upstream or os.environ.get("CLOUD_CODE_URL") or DEFAULT_UPSTREAM).rstrip("/")
    collector = CloudMetaCollector()
    try:
        server = _RelayServer(("127.0.0.1", 0), _Handler)
    except OSError:
        yield None
        return
    server.upstream = target
    server.collector = collector
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield RelaySession(url=f"http://127.0.0.1:{server.server_port}", collector=collector)
    finally:
        with contextlib.suppress(OSError):
            server.shutdown()
            server.server_close()
        thread.join(timeout=2)

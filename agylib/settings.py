"""Local runtime settings for Agy Manager (proxy configuration & environment injection).

[INPUT]
- agylib.paths::SETTINGS_FILE (POS: 文件路径常量)
[OUTPUT]
- ProxySettings: 代理模式（auto / custom / off）与地址
- load_settings / save_settings: 读写本地配置文件
- apply_proxy_env / effective_proxy_url: 为 agy 与旁路探测注入代理与 NO_PROXY
[POS] 运行配置。管理本机代理（默认自动探测 Clash 127.0.0.1:7890）并安全注入环境变量，
      确保 127.0.0.1 回环中继直连不经过代理。
"""

from __future__ import annotations

import contextlib
import json
import os
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from agylib.paths import SETTINGS_FILE

ProxyMode = Literal["auto", "custom", "off"]
DEFAULT_PROXY_URL = "http://127.0.0.1:7890"
_LOOPBACK_NO_PROXY = ("127.0.0.1", "localhost", "::1")


@dataclass(frozen=True)
class ProxySettings:
    proxy_mode: ProxyMode = "auto"
    proxy_url: str = DEFAULT_PROXY_URL

    def to_json(self) -> dict[str, object]:
        active = effective_proxy_url(self)
        return {
            "proxy_mode": self.proxy_mode,
            "proxy_url": self.proxy_url,
            "effective_proxy": active or "",
            "proxy_reachable": is_proxy_reachable(self.proxy_url) if self.proxy_url else False,
        }


def load_settings(path: Path = SETTINGS_FILE) -> ProxySettings:
    if not path.is_file():
        return ProxySettings()
    with contextlib.suppress(OSError, ValueError):
        raw: object = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            mode_val = raw.get("proxy_mode", "auto")
            mode: ProxyMode = mode_val if mode_val in ("auto", "custom", "off") else "auto"
            url_val = raw.get("proxy_url")
            url = (
                url_val.strip()
                if isinstance(url_val, str) and url_val.strip()
                else DEFAULT_PROXY_URL
            )
            return ProxySettings(proxy_mode=mode, proxy_url=url)
    return ProxySettings()


def save_settings(settings: ProxySettings, path: Path = SETTINGS_FILE) -> ProxySettings:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    payload = {
        "proxy_mode": settings.proxy_mode,
        "proxy_url": settings.proxy_url.strip() or DEFAULT_PROXY_URL,
    }
    temp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)
    return load_settings(path)


def is_proxy_reachable(proxy_url: str, timeout: float = 0.12) -> bool:
    """Fast TCP check so auto mode never routes agy into a dead proxy port."""
    parsed = urlparse(proxy_url if "://" in proxy_url else f"http://{proxy_url}")
    host = parsed.hostname
    port = parsed.port
    if not host or not port:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def effective_proxy_url(
    settings: ProxySettings | None = None, base_env: dict[str, str] | None = None
) -> str | None:
    cfg = settings or load_settings()
    env = base_env if base_env is not None else dict(os.environ)
    if cfg.proxy_mode == "off":
        return None
    if cfg.proxy_mode == "custom":
        return cfg.proxy_url.strip() or None
    # auto mode: honour existing env var first, then probe configured local proxy (127.0.0.1:7890)
    for key in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy", "ALL_PROXY"):
        existing = env.get(key, "").strip()
        if existing:
            return existing
    if cfg.proxy_url and is_proxy_reachable(cfg.proxy_url):
        return cfg.proxy_url
    return None


def _ensure_loopback_no_proxy(existing: str) -> str:
    items = [part.strip() for part in existing.split(",") if part.strip()]
    present = {item.lower() for item in items}
    for host in _LOOPBACK_NO_PROXY:
        if host.lower() not in present:
            items.append(host)
    return ",".join(items)


def apply_proxy_env(env: dict[str, str], settings: ProxySettings | None = None) -> dict[str, str]:
    """Return a copy of `env` with proxy & loopback `NO_PROXY` applied safely."""
    result = dict(env)
    cfg = settings or load_settings()
    if cfg.proxy_mode == "off":
        for key in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
        ):
            result.pop(key, None)
        return result

    proxy = effective_proxy_url(cfg, result)
    if proxy:
        result["HTTP_PROXY"] = proxy
        result["HTTPS_PROXY"] = proxy
        no_proxy = _ensure_loopback_no_proxy(result.get("NO_PROXY") or result.get("no_proxy") or "")
        result["NO_PROXY"] = no_proxy
        result["no_proxy"] = no_proxy
    return result

"""Reading an account's quota, tier and model list straight from Cloud Code, without agy.

This is how Antigravity Tools refreshes quota: exchange the saved refresh token for an access
token, then ask Cloud Code the very questions agy asks when it starts (`loadCodeAssist`,
`fetchUserInfo`, `retrieveUserQuotaSummary`, `fetchAvailableModels`). Nothing is written to
the keychain slot, so no lock is held and accounts are asked in parallel: a few seconds for
the whole roster instead of one agy start (tens of seconds) per account.

An answer this module cannot interpret is reported as None, and the caller falls back to
probing with agy, which stays the authority on what agy itself would see.

[INPUT]
- agylib.accounts::AccountError, decode_login (POS: 钥匙串槽位与账号仓库)
- agylib.cloud_relay::CloudMeta, parse_* (POS: Cloud Code 响应解析)
- agylib.google_api::Transport, refresh_access_token, 错误类型 (POS: Google 直连)
- agylib.quota::AccountQuota, parse_usage, REGION_REFUSAL, VERIFY_URL
  (POS: 额度模型与解析)
[OUTPUT]
- DirectAnswer: 一个账号的额度与 Cloud Code 元数据
- fetch_account: 直连查询一个账号（无法判定时返回 None）
- usage_report: 把 retrieveUserQuotaSummary 的响应转成 agy /usage 的报告格式
- DirectQuotaSource: 并发查询多个账号
[POS] 直连额度来源。参照 Antigravity Tools，用账号自己的刷新令牌直接调用 Cloud Code
      取额度与模型清单，不启动 agy、不占用槽位。
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass

from agylib.accounts import AccountError, decode_login
from agylib.cloud_relay import (
    CloudMeta,
    parse_agent_models,
    parse_available_models,
    parse_load_code_assist,
    parse_user_info,
)
from agylib.google_api import (
    GoogleNetworkError,
    HttpReply,
    OAuthRefusedError,
    Transport,
    refresh_access_token,
)
from agylib.quota import (
    BANNED_REFUSAL,
    REGION_REFUSAL,
    VALIDATION_REFUSAL,
    VERIFY_URL,
    AccountQuota,
    parse_usage,
)

_DAILY = "https://daily-cloudcode-pa.googleapis.com"
_SANDBOX = "https://daily-cloudcode-pa.sandbox.googleapis.com"
_PROD = "https://cloudcode-pa.googleapis.com"
# Hosts tried in order; agy itself talks to the daily host.
_HOSTS: Mapping[str, tuple[str, ...]] = {
    "loadCodeAssist": (_DAILY, _SANDBOX, _PROD),
    "fetchUserInfo": (_DAILY, _PROD),
    "retrieveUserQuotaSummary": (_DAILY, _SANDBOX),
    "fetchAvailableModels": (_DAILY, _SANDBOX),
}
# agy's own User-Agent. Cloud Code tailors answers to the client: under any other name
# `retrieveUserQuotaSummary` leaves out the Gemini group.
_USER_AGENT = (
    "antigravity/cli/1.5.18 (aidev_client; os_type=windows; arch=amd64; "
    "cl=1030252320; auth_method=consumer)"
)
# Statuses after which the next host may answer differently.
_TRY_NEXT_HOST = frozenset({404, 408, 429, 500, 502, 503, 504})
DEFAULT_WORKERS = 6


@dataclass(frozen=True)
class DirectAnswer:
    quota: AccountQuota
    meta: CloudMeta


class _UndecidedError(Exception):
    """Cloud Code could not be asked, or answered in a way this module does not know."""


def _user_agent() -> str:
    return os.environ.get("AGY_CLOUDCODE_USER_AGENT") or _USER_AGENT


def _call(transport: Transport, access_token: str, method: str, payload: object) -> HttpReply:
    """The first usable reply among the method's hosts (the last one when none is)."""
    body = json.dumps(payload).encode()
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "User-Agent": _user_agent(),
    }
    reply: HttpReply | None = None
    for host in _HOSTS[method]:
        try:
            reply = transport.post(f"{host}/v1internal:{method}", body, headers)
        except GoogleNetworkError:
            continue
        if reply.status not in _TRY_NEXT_HOST:
            return reply
    if reply is None:
        raise _UndecidedError(f"{method}: Cloud Code unreachable")
    return reply


def _refusal(text: str, meta: CloudMeta) -> AccountQuota | None:
    """Google's refusal of the account itself, read from an error or a tier answer."""
    lowered = text.lower()
    tier = {"tier_id": meta.tier_id, "tier_name": meta.tier_name, "region_code": meta.region_code}
    if REGION_REFUSAL.search(lowered) or "unsupported_location" in lowered:
        return AccountQuota("unsupported_region", **tier)
    if BANNED_REFUSAL.search(text):
        return AccountQuota("banned", **tier)
    if VALIDATION_REFUSAL.search(text) or "not eligible" in lowered or "ineligible" in lowered:
        found = VERIFY_URL.search(text)
        return AccountQuota("ineligible", message=found.group(0) if found else "", **tier)
    return None


def _failed(reply: HttpReply, meta: CloudMeta) -> AccountQuota:
    """What a refused Cloud Code call says about the account; undecided otherwise."""
    refused = _refusal(reply.text(), meta)
    if refused is not None:
        return refused
    if reply.status == 401:
        return AccountQuota("auth_failed")
    if reply.status == 403:
        tier = {
            "tier_id": meta.tier_id,
            "tier_name": meta.tier_name,
            "region_code": meta.region_code,
        }
        return AccountQuota("ineligible", **tier)
    raise _UndecidedError(f"Cloud Code answered HTTP {reply.status}")


def usage_report(payload: object) -> str:
    """`retrieveUserQuotaSummary`'s answer in the shape `agy /usage` prints it.

    Proto3 JSON leaves zero values out, so a bucket without `remainingFraction` is empty.
    """
    groups = payload.get("groups") if isinstance(payload, dict) else None
    converted = []
    for group in groups if isinstance(groups, list) else []:
        if not isinstance(group, dict):
            continue
        buckets = group.get("buckets")
        converted.append(
            {
                "name": group.get("displayName"),
                "description": group.get("description", ""),
                "buckets": [
                    {
                        "window": bucket.get("window"),
                        "remaining_fraction": bucket.get("remainingFraction", 0.0),
                        "reset_time": bucket.get("resetTime", ""),
                    }
                    for bucket in (buckets if isinstance(buckets, list) else [])
                    if isinstance(bucket, dict)
                ],
            }
        )
    return json.dumps({"command": {"data": {"groups": converted}}})


def _models_meta(
    transport: Transport, token: str, project: object, meta: CloudMeta
) -> tuple[CloudMeta, AccountQuota | None]:
    """`meta` plus the model list; also catches 403 / TOS_VIOLATION refusals."""
    reply = _call(transport, token, "fetchAvailableModels", {"project": project} if project else {})
    if not reply.ok:
        refused = _refusal(reply.text(), meta)
        if refused is not None:
            return meta, refused
        if reply.status == 403:
            tier = {
                "tier_id": meta.tier_id,
                "tier_name": meta.tier_name,
                "region_code": meta.region_code,
            }
            return meta, AccountQuota("ineligible", **tier)
        return meta, None
    payload = reply.json()
    if not isinstance(payload, dict):
        return meta, None
    default_model, tags = parse_available_models(payload)
    return (
        CloudMeta(
            meta.tier_id,
            meta.tier_name,
            meta.region_code,
            default_model,
            tags,
            parse_agent_models(payload),
        ),
        None,
    )


def _ask(transport: Transport, raw_login: str) -> DirectAnswer:
    try:
        login = decode_login(raw_login)
    except AccountError as exc:
        return DirectAnswer(AccountQuota("error", message=exc.for_journal()), CloudMeta())
    token_info = login.get("token")
    refresh_token = token_info.get("refresh_token") if isinstance(token_info, dict) else None
    try:
        access = refresh_access_token(
            transport, refresh_token if isinstance(refresh_token, str) else ""
        )
    except OAuthRefusedError:
        return DirectAnswer(AccountQuota("auth_failed"), CloudMeta())
    except GoogleNetworkError as exc:
        msg = str(exc)
        # Client-secret mismatch can still be resolved by agy; actual network/proxy drops must
        # not fall back to spawning heavy `agy` CLI processes for every account.
        if "token endpoint answered HTTP" in msg or "no OAuth client secret" in msg:
            raise _UndecidedError(msg) from exc
        return DirectAnswer(AccountQuota("error", message=msg), CloudMeta())
    token = access.token

    try:
        loaded = _call(transport, token, "loadCodeAssist", {"metadata": {"ideType": "ANTIGRAVITY"}})
    except _UndecidedError as exc:
        return DirectAnswer(AccountQuota("error", message=str(exc)), CloudMeta())
    if not loaded.ok:
        return DirectAnswer(_failed(loaded, CloudMeta()), CloudMeta())
    assist = loaded.json()
    tier_id, tier_name = parse_load_code_assist(assist)
    project = assist.get("cloudaicompanionProject") if isinstance(assist, dict) else None
    info = _call(transport, token, "fetchUserInfo", {"project": project} if project else {})
    region = parse_user_info(info.json()) if info.ok else ""
    meta = CloudMeta(tier_id, tier_name, region)
    if isinstance(assist, dict) and assist.get("ineligibleTiers"):
        refused = _refusal(json.dumps(assist["ineligibleTiers"]), meta)
        if refused is not None or not tier_id:
            return DirectAnswer(
                refused
                or AccountQuota(
                    "ineligible", tier_id=tier_id, tier_name=tier_name, region_code=region
                ),
                meta,
            )

    summary = _call(
        transport, token, "retrieveUserQuotaSummary", {"project": project} if project else {}
    )
    if not summary.ok:
        return DirectAnswer(_failed(summary, meta), meta)
    usage = parse_usage(usage_report(summary.json()))
    if usage is None:
        raise _UndecidedError("quota summary has no limits this module understands")
    meta, models_refused = _models_meta(transport, token, project, meta)
    if models_refused is not None:
        return DirectAnswer(models_refused, meta)
    quota = AccountQuota(
        "ok",
        usage.buckets(),
        usage.members,
        tier_id=tier_id,
        tier_name=tier_name,
        region_code=region,
    )
    return DirectAnswer(quota, meta)


def fetch_account(transport: Transport, raw_login: str) -> DirectAnswer | None:
    """The account's quota as agy's /usage would report it; None when undecided."""
    try:
        return _ask(transport, raw_login)
    except _UndecidedError:
        return None


Fetcher = Callable[[Transport, str], "DirectAnswer | None"]


class DirectQuotaSource:
    """Asks Cloud Code about several accounts at once."""

    def __init__(
        self,
        transport: Transport | None = None,
        fetch: Fetcher = fetch_account,
        workers: int = DEFAULT_WORKERS,
    ) -> None:
        self._transport = transport
        self._fetch = fetch
        self._workers = max(1, workers)

    def fetch_many(
        self,
        logins: Mapping[str, str],
        on_answer: Callable[[str, DirectAnswer | None], None] | None = None,
    ) -> dict[str, DirectAnswer]:
        """Answers by e-mail, in completion order; accounts left undecided are absent."""
        if not logins:
            return {}
        transport = self._transport or Transport.from_settings()
        answers: dict[str, DirectAnswer] = {}
        pool = ThreadPoolExecutor(max_workers=min(self._workers, len(logins)))
        try:
            futures = {
                pool.submit(self._fetch, transport, raw): email for email, raw in logins.items()
            }
            for future in as_completed(futures):
                email = futures[future]
                try:
                    answer = future.result()
                except Exception:
                    answer = None
                if answer is not None:
                    answers[email] = answer
                if on_answer is not None:
                    on_answer(email, answer)
        finally:
            # When the caller stops early (a refresh yielding the slot), queued asks are dropped.
            pool.shutdown(wait=False, cancel_futures=True)
        return answers

"""access_token 刷新并发与超时契约回归测试（离线桩）。"""

import asyncio
from types import SimpleNamespace

from WeComAdapter import Core as wc_core
from WeComAdapter.Core import WeComAdapter


class _CapturingLogger:
    def __init__(self):
        self.messages = []

    def _capture(self, *args, **kwargs):
        self.messages.append(" ".join(str(a) for a in args))

    debug = info = warning = error = _capture


class _StubResponse:
    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


class _OfflineAdapter(WeComAdapter):
    """离线桩：accounts 不经配置存储，直接返回注入的账户字典。"""

    @property
    def accounts(self):
        return self._offline_accounts


def _make_adapter():
    a = _OfflineAdapter.__new__(_OfflineAdapter)
    a.logger = _CapturingLogger()
    a._token_cache = {}
    a._token_locks = {}
    a._offline_accounts = {
        "main": SimpleNamespace(corpid="corp", secret="sec"),
        "other": SimpleNamespace(corpid="corp2", secret="sec2"),
    }
    return a


def test_concurrent_refresh_issues_single_request(monkeypatch):
    a = _make_adapter()
    calls = []

    async def fake_get(url, **kwargs):
        calls.append(url)
        await asyncio.sleep(0.02)
        return _StubResponse(
            {"errcode": 0, "access_token": "tok", "expires_in": 7200}
        )

    monkeypatch.setattr(wc_core.client, "get", fake_get)

    async def run():
        return await asyncio.gather(
            *[a._get_access_token("main") for _ in range(5)]
        )

    results = asyncio.run(run())

    assert len(calls) == 1
    assert all(ok and token == "tok" for ok, token in results)


def test_gettoken_has_explicit_timeout(monkeypatch):
    a = _make_adapter()
    seen = {}

    async def fake_get(url, **kwargs):
        seen["url"] = url
        seen["timeout"] = kwargs.get("timeout")
        return _StubResponse(
            {"errcode": 0, "access_token": "tok", "expires_in": 7200}
        )

    monkeypatch.setattr(wc_core.client, "get", fake_get)

    ok, token = asyncio.run(a._get_access_token("main"))

    assert ok and token == "tok"
    assert seen["url"].startswith("https://qyapi.weixin.qq.com/cgi-bin/gettoken")
    assert seen["timeout"] == wc_core.GETTOKEN_TIMEOUT_SECS


def test_cached_token_skips_request(monkeypatch):
    a = _make_adapter()
    calls = []

    async def fake_get(url, **kwargs):
        calls.append(url)
        return _StubResponse(
            {"errcode": 0, "access_token": "tok", "expires_in": 7200}
        )

    monkeypatch.setattr(wc_core.client, "get", fake_get)

    asyncio.run(a._get_access_token("main"))
    ok, token = asyncio.run(a._get_access_token("main"))

    assert ok and token == "tok"
    assert len(calls) == 1


def test_locks_are_per_account(monkeypatch):
    a = _make_adapter()
    calls = []

    async def fake_get(url, **kwargs):
        calls.append(url)
        await asyncio.sleep(0.02)
        return _StubResponse(
            {"errcode": 0, "access_token": "tok", "expires_in": 7200}
        )

    monkeypatch.setattr(wc_core.client, "get", fake_get)

    async def run():
        return await asyncio.gather(
            a._get_access_token("main"),
            a._get_access_token("main"),
            a._get_access_token("other"),
            a._get_access_token("other"),
        )

    results = asyncio.run(run())

    assert len(calls) == 2
    assert all(ok for ok, _ in results)
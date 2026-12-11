"""异常路径：token 刷新断网/坏响应、坏 XML、媒体解码失败与关闭清理的留痕与软降级（离线桩）。"""

import asyncio
import logging
from types import SimpleNamespace

import pytest

from WeComAdapter import Core as wc_core
from WeComAdapter.Converter import WeComConverter
from WeComAdapter.Core import WeComAdapter


class _OfflineAdapter(WeComAdapter):
    """离线桩：accounts 不经配置存储，直接返回注入的账户字典。"""

    @property
    def accounts(self):
        return self._offline_accounts


def _make_adapter(logger_name):
    a = _OfflineAdapter.__new__(_OfflineAdapter)
    a.logger = logging.getLogger(logger_name)
    a._token_cache = {}
    a._token_locks = {}
    a._offline_accounts = {
        "main": SimpleNamespace(corpid="corp", secret="sec", enabled=True, callback_path="/wecom/main"),
    }
    a._accounts_data = a._offline_accounts
    a._bot_id_registry = {}
    a._registered_routes = []
    a._running = True
    return a


@pytest.mark.asyncio
async def test_token_network_timeout_returns_failed_response(monkeypatch, caplog):
    """超时：gettoken 断网返回失败响应（33001），warning 带账户名且不泄漏 corpsecret。"""
    a = _make_adapter("wecom.test.token.timeout")

    async def timeout_get(url, **kwargs):
        raise TimeoutError("stub gettoken timeout")

    monkeypatch.setattr(wc_core.client, "get", timeout_get)
    with caplog.at_level(logging.DEBUG):
        resp = await a.call_api("message/send", touser="u1", msgtype="text", text={"content": "hi"})
    assert resp["status"] == "failed"
    assert resp["retcode"] == 33001
    assert any(
        r.levelno == logging.WARNING and "main" in r.message and "access_token 刷新网络失败" in r.message
        for r in caplog.records
    )
    assert all("corpsecret" not in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_token_bad_response_returns_failed_response(monkeypatch, caplog):
    """坏响应：gettoken 返回平台错误码/非对象时失败响应并 warning 留痕。"""
    a = _make_adapter("wecom.test.token.badresp")

    class _Resp:
        def __init__(self, payload):
            self._payload = payload

        async def json(self):
            return self._payload

    async def errcode_get(url, **kwargs):
        return _Resp({"errcode": 40014, "errmsg": "invalid token"})

    monkeypatch.setattr(wc_core.client, "get", errcode_get)
    with caplog.at_level(logging.DEBUG):
        ok, msg = await a._get_access_token("main")
    assert ok is False
    assert any(
        r.levelno == logging.WARNING and "access_token 刷新失败" in r.message
        for r in caplog.records
    )

    async def non_dict_get(url, **kwargs):
        return _Resp([1, 2, 3])

    monkeypatch.setattr(wc_core.client, "get", non_dict_get)
    a._token_cache.clear()
    with caplog.at_level(logging.DEBUG):
        ok, msg = await a._get_access_token("main")
    assert ok is False
    assert "invalid response" in msg


def test_bad_xml_converter_soft_degrade(caplog):
    """坏响应：非法回调 XML 解析为空字典并 debug 留痕，convert 不崩溃。"""
    conv = WeComConverter()
    with caplog.at_level(logging.DEBUG):
        assert conv._parse_xml("<xml><broken") == {}
        event = conv.convert("<xml><broken")
    assert isinstance(event, dict)
    assert event["wecom_raw"] == {}
    assert any("XML 解析失败" in r.message for r in caplog.records)
    assert all("<broken" not in r.getMessage() for r in caplog.records)


@pytest.mark.asyncio
async def test_fetch_media_bad_base64_returns_none(monkeypatch, caplog):
    """坏响应：裸 base64 媒体解码失败返回 None 并 debug 留痕，不打印媒体内容。"""
    a = _make_adapter("wecom.test.media")

    def broken_b64decode(s, **kwargs):
        raise ValueError("stub bad base64")

    monkeypatch.setattr(wc_core.base64, "b64decode", broken_b64decode)
    with caplog.at_level(logging.DEBUG):
        result = await a._fetch_media_bytes("A" * 256)
    assert result is None
    assert any("base64 媒体解码失败" in r.message for r in caplog.records)


@pytest.mark.asyncio
async def test_shutdown_cleanup_failures_log_debug(monkeypatch, caplog):
    """清理路径：路由注销/disconnect/事件方法注销失败 debug 留痕，shutdown 不抛出。"""
    a = _make_adapter("wecom.test.shutdown")
    a._token_cache["main"] = {"access_token": "tok", "expires_at": 9999999999}

    def broken_unregister(module_id, path):
        raise RuntimeError("stub route unregister broken")

    async def broken_meta(*args, **kwargs):
        raise RuntimeError("stub meta broken")

    def broken_methods(platform):
        raise RuntimeError("stub methods broken")

    monkeypatch.setattr(wc_core.router, "unregister_http_route", broken_unregister)
    a.emit_meta = broken_meta
    monkeypatch.setattr(wc_core, "unregister_platform_event_methods", broken_methods)
    with caplog.at_level(logging.DEBUG):
        await asyncio.wait_for(a.shutdown(), timeout=2)
    assert any("注销路由" in r.message for r in caplog.records)
    assert any("disconnect meta 失败" in r.message for r in caplog.records)
    assert any("平台事件方法注销失败" in r.message for r in caplog.records)
    assert a._token_cache == {}
    assert a._running is False
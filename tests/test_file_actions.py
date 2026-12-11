"""标准文件动作的真实能力与失败透传回归测试（离线桩）。"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from WeComAdapter import Core as wecom_core
from WeComAdapter.Core import WeComAdapter


class _StubResponse:
    def __init__(self, payload=None, body=None, headers=None):
        self._payload = payload
        self._body = body
        self.headers = headers or {}

    async def json(self):
        return self._payload

    async def read(self):
        return self._body


def _make_adapter():
    a = WeComAdapter.__new__(WeComAdapter)
    a._platform = None
    a._token_cache = {}
    a._accounts_data = {
        "main": SimpleNamespace(
            enabled=True, corpid="ww_test", corpsecret="s", agentid=1000001
        )
    }
    a.logger = SimpleNamespace(
        debug=lambda *args, **kwargs: None,
        info=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
        error=lambda *args, **kwargs: None,
    )
    return a


def _fake_token(monkeypatch, adapter):
    async def fake_token(account_name):
        return True, "token"

    monkeypatch.setattr(adapter, "_get_access_token", fake_token)


@pytest.mark.parametrize(
    "endpoint, params",
    [
        ("upload_file_fragmented", {"stage": "prepare", "name": "a.bin", "total_size": 1}),
        ("upload_file_fragmented_prepare", {"name": "a.bin", "total_size": 1}),
        ("upload_file_fragmented_transfer", {"file_id": "f1", "offset": 0, "data": b"x"}),
        ("upload_file_fragmented_finish", {"file_id": "f1", "sha256": "0"}),
        ("get_file_fragmented", {"stage": "prepare", "file_id": "f1"}),
        ("get_file_fragmented_prepare", {"file_id": "f1"}),
        ("get_file_fragmented_transfer", {"file_id": "f1", "offset": 0, "size": 1}),
    ],
)
def test_unsupported_fragmented_actions_return_10002(monkeypatch, endpoint, params):
    a = _make_adapter()

    async def forbidden_token(account_name):
        raise AssertionError("不支持的标准动作不得获取 access_token")

    def forbidden_network(*args, **kwargs):
        raise AssertionError("不支持的标准动作不得发起平台请求")

    monkeypatch.setattr(a, "_get_access_token", forbidden_token)
    monkeypatch.setattr(wecom_core.client, "post", forbidden_network)
    monkeypatch.setattr(wecom_core.client, "get", forbidden_network)

    resp = asyncio.run(a.call_api(endpoint, **params))

    assert resp["status"] == "failed"
    assert resp["retcode"] == 10002


def test_upload_file_generic_file_returns_media_id(monkeypatch):
    a = _make_adapter()
    _fake_token(monkeypatch, a)
    seen = {}

    async def fake_post(url, **kwargs):
        seen["url"] = url
        return _StubResponse({"errcode": 0, "type": "file", "media_id": "MID", "created_at": 1})

    monkeypatch.setattr(wecom_core.client, "post", fake_post)

    resp = asyncio.run(
        a.call_api("upload_file", type="data", name="doc.pdf", data=b"%PDF")
    )

    assert resp["status"] == "ok"
    assert resp["data"]["file_id"] == "MID"
    assert resp["data"]["type"] == "file"
    assert "media/upload" in seen["url"] and "type=file" in seen["url"]


def test_upload_file_explicit_media_type(monkeypatch):
    a = _make_adapter()
    _fake_token(monkeypatch, a)
    seen = {}

    async def fake_post(url, **kwargs):
        seen["url"] = url
        return _StubResponse({"errcode": 0, "type": "video", "media_id": "VM"})

    monkeypatch.setattr(wecom_core.client, "post", fake_post)

    resp = asyncio.run(
        a.call_api(
            "upload_file",
            type="data",
            name="clip.bin",
            data=b"x",
            media_type="video",
        )
    )

    assert resp["status"] == "ok"
    assert resp["data"]["file_id"] == "VM"
    assert "type=video" in seen["url"]


def test_upload_file_platform_error_passthrough(monkeypatch):
    a = _make_adapter()
    _fake_token(monkeypatch, a)

    async def fake_post(url, **kwargs):
        return _StubResponse({"errcode": 40004, "errmsg": "invalid media type"})

    monkeypatch.setattr(wecom_core.client, "post", fake_post)

    resp = asyncio.run(
        a.call_api("upload_file", type="data", name="a.png", data=b"x")
    )

    assert resp["status"] == "failed"
    assert resp["retcode"] == 34100
    assert resp["message"] == "invalid media type"
    assert resp["wecom_raw"]["errcode"] == 40004


def test_upload_file_missing_data_returns_10003(monkeypatch):
    a = _make_adapter()
    _fake_token(monkeypatch, a)

    resp = asyncio.run(a.call_api("upload_file", type="data", name="a.png"))

    assert resp["status"] == "failed"
    assert resp["retcode"] == 10003


def test_get_file_data_returns_bytes(monkeypatch):
    a = _make_adapter()
    _fake_token(monkeypatch, a)

    async def fake_get(url):
        assert "media/get" in url and "media_id=MID" in url
        return _StubResponse(
            body=b"FILE",
            headers={
                "Content-Type": "application/octet-stream",
                "Content-Disposition": 'attachment; filename="doc.pdf"',
            },
        )

    monkeypatch.setattr(wecom_core.client, "get", fake_get)

    resp = asyncio.run(a.call_api("get_file", file_id="MID", type="data"))

    assert resp["status"] == "ok"
    assert resp["data"]["data"] == b"FILE"
    assert resp["data"]["name"] == "doc.pdf"


def test_get_file_url_form_returns_10004(monkeypatch):
    a = _make_adapter()

    async def forbidden_token(account_name):
        raise AssertionError("不应获取 access_token")

    monkeypatch.setattr(a, "_get_access_token", forbidden_token)

    resp = asyncio.run(a.call_api("get_file", file_id="MID", type="url"))

    assert resp["status"] == "failed"
    assert resp["retcode"] == 10004


def test_get_file_platform_error_passthrough(monkeypatch):
    a = _make_adapter()
    _fake_token(monkeypatch, a)

    async def fake_get(url):
        return _StubResponse(
            {"errcode": 40007, "errmsg": "invalid media_id"},
            headers={"Content-Type": "application/json"},
        )

    monkeypatch.setattr(wecom_core.client, "get", fake_get)

    resp = asyncio.run(a.call_api("get_file", file_id="bad", type="data"))

    assert resp["status"] == "failed"
    assert resp["retcode"] == 34100
    assert resp["wecom_raw"]["errcode"] == 40007

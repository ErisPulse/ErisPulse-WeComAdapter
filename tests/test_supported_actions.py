"""动作声明契约：已实现的通讯录/文件/元动作全部入声明；call_api 本地应答元动作。"""

import logging
from types import SimpleNamespace

import pytest

from WeComAdapter.Core import WeComAdapter

EXPECTED_ACTIONS = [
    "get_department_list",
    "get_department_users",
    "get_file",
    "get_self_info",
    "get_status",
    "get_supported_actions",
    "get_user_by_mobile",
    "get_user_info",
    "get_version",
    "openid_to_userid",
    "upload_file",
    "userid_to_openid",
]


class _OfflineAdapter(WeComAdapter):
    @property
    def accounts(self):
        return self._offline_accounts


def _make_adapter():
    a = _OfflineAdapter.__new__(_OfflineAdapter)
    a.logger = logging.getLogger("wecom.test.actions")
    a._platform = "wecom"
    a._token_cache = {}
    a._token_locks = {}
    a._offline_accounts = {
        "main": SimpleNamespace(corpid="corp", secret="sec", agentid=1000002, enabled=True),
    }
    a._accounts_data = a._offline_accounts
    a._converters = {"main": object()}
    a._running = True
    a.Api = WeComAdapter.Api(a)
    return a


@pytest.mark.asyncio
async def test_declaration_covers_implemented_actions():
    a = _make_adapter()
    resp = await a.Api.get_supported_actions()
    assert resp["status"] == "ok"
    assert resp["data"] == EXPECTED_ACTIONS


@pytest.mark.asyncio
async def test_call_api_meta_local_without_token(monkeypatch):
    """元动作 call_api 本地应答：不得触发 gettoken / 平台请求。"""
    a = _make_adapter()

    async def forbidden_token(*args, **kwargs):
        raise AssertionError("元动作不得触发 access_token 获取")

    monkeypatch.setattr(a, "_get_access_token", forbidden_token)
    resp = await a.call_api("get_supported_actions", echo="e1")
    assert resp["status"] == "ok"
    assert resp["data"] == EXPECTED_ACTIONS
    assert resp["echo"] == "e1"

    status = await a.call_api("get_status")
    assert status["status"] == "ok"
    assert status["data"]["good"] is True

    version = await a.call_api("get_version")
    assert version["data"]["impl"] == "ErisPulse-WeComAdapter"
    assert version["data"]["onebot_version"] == "12"


@pytest.mark.asyncio
async def test_fragmented_still_10002_and_not_declared():
    a = _make_adapter()
    declared = (await a.call_api("get_supported_actions"))["data"]
    for action in ("upload_file_fragmented", "get_file_fragmented"):
        resp = await a.call_api(action)
        assert resp["retcode"] == 10002
        assert action not in declared
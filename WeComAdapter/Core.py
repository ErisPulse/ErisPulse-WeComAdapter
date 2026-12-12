import asyncio
import base64
import hashlib
import io
import json
import logging
import os
import re
import socket
import struct
import time
import urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple, Union

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from ErisPulse.Core import client, router
from ErisPulse.Core.Bases.adapter import BaseAdapter
from ErisPulse.Core.Event import register_event_mixin, unregister_platform_event_methods
from ErisPulse.Core.Bases import BotAccountConfig

from .Converter import WeComConverter

__version__ = "0.1.8"

# OneBot12 标准动作名：企业微信消息素材无分片接口（调用时返回 retcode=10002）
UNSUPPORTED_STANDARD_ACTIONS = frozenset(
    {
        "upload_file_fragmented",
        "upload_file_fragmented_prepare",
        "upload_file_fragmented_transfer",
        "upload_file_fragmented_finish",
        "get_file_fragmented",
        "get_file_fragmented_prepare",
        "get_file_fragmented_transfer",
    }
)

# 软依赖的框架最低版本（运行时检测，仅提示不强制）
MIN_FRAMEWORK_VERSION = (2, 7, 1)

# get_supported_actions 返回的动作名：适配器侧有本地实现的标准动作与通讯录扩展。
# 其余企业微信 API 路径经 call_api 透传（自动注入 access_token），不列入；
# send_message 经 Send DSL 发送。
SUPPORTED_ACTIONS = frozenset(
    {
        "get_self_info",
        "get_user_info",
        "get_department_list",
        "get_department_users",
        "get_user_by_mobile",
        "userid_to_openid",
        "openid_to_userid",
        "upload_file",
        "get_file",
        "get_status",
        "get_version",
        "get_supported_actions",
    }
)

# access_token 提前刷新窗口（秒）：剩余有效期小于该值时触发刷新
TOKEN_REFRESH_AHEAD_SECS = 300
# gettoken 请求显式超时（秒）
GETTOKEN_TIMEOUT_SECS = 10
# 素材上传请求显式超时（秒）
UPLOAD_TIMEOUT_SECS = 300
# 常规 API 请求显式超时（秒）
API_TIMEOUT_SECS = 60


def _forward_node_text(node: Dict) -> str:
    """提取合并转发节点 content 中全部 text 段文本（段间直接连接）"""
    data = node.get("data") or {}
    return "".join(
        str(seg.get("data", {}).get("text") or "")
        for seg in (data.get("content") or [])
        if isinstance(seg, dict) and seg.get("type") == "text"
    )


def _forward_nodes_plain(nodes, separator: str = "\n") -> str:
    """合并转发节点降级纯文本：每条「昵称: 正文」（WeCom 无合并转发/富文本折叠能力）"""
    lines = []
    for node in nodes if isinstance(nodes, list) else [nodes]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        nickname = str(data.get("nickname") or "").strip()
        text = _forward_node_text(node).strip()
        if nickname and text:
            lines.append(f"{nickname}: {text}")
        elif text:
            lines.append(text)
    return separator.join(lines)

# ───────────────────────── 配置 ─────────────────────────


@dataclass
class WeComAccountConfig(BotAccountConfig):
    """企业微信应用账户配置（一个账户 = 一个企业微信自建应用）"""

    corpid: str = field(
        default="",
        metadata={
            "description": "企业ID（Corpid）",
            "required": True,
            "secret": True,
            "ui": {"widget": "text", "group": "basic", "order": 1},
        },
    )
    secret: str = field(
        default="",
        metadata={
            "description": "应用 Secret",
            "required": True,
            "secret": True,
            "ui": {"widget": "password", "group": "basic", "order": 2},
        },
    )
    agentid: int = field(
        default=0,
        metadata={
            "description": "应用 AgentID",
            "required": False,
            "ui": {"widget": "number", "group": "basic", "order": 3},
        },
    )
    callback_enabled: bool = field(
        default=True,
        metadata={
            "description": "启用回调接收（关闭后仅能主动发送，无法接收消息）",
            "required": False,
            "ui": {"widget": "switch", "group": "callback", "order": 3},
        },
    )
    token: str = field(
        default="",
        metadata={
            "description": "回调验证 Token（企业微信后台设置的 Token）",
            "required": False,
            "secret": True,
            "ui": {
                "widget": "password",
                "group": "callback",
                "order": 4,
                "show_if": {"field": "callback_enabled", "op": "eq", "value": True},
            },
        },
    )
    encoding_aes_key: str = field(
        default="",
        metadata={
            "description": "回调加解密密钥 EncodingAESKey（43位）",
            "required": False,
            "secret": True,
            "ui": {
                "widget": "password",
                "group": "callback",
                "order": 5,
                "show_if": {"field": "callback_enabled", "op": "eq", "value": True},
            },
        },
    )
    callback_path: str = field(
        default="/wecom/{account}",
        metadata={
            "description": "回调接收路径，支持 {account} 占位符",
            "required": False,
            "ui": {
                "widget": "text",
                "group": "callback",
                "order": 6,
                "show_if": {"field": "callback_enabled", "op": "eq", "value": True},
            },
        },
    )


# ───────────────────────── 平台扩展方法 ─────────────────────────


class WeComEventMixin:
    """企业微信事件平台扩展方法（仅 platform == 'wecom' 时可用）"""

    def get_user_id(self) -> str:
        return self.get("user_id", "")

    def get_msg_type(self) -> str:
        return self.get("wecom_raw_type", "")

    def get_content(self) -> str:
        return self.get("alt_message", "")

    def get_agentid(self) -> str:
        return self.get("wecom_agentid", "")

    def get_corpid(self) -> str:
        return self.get("wecom_corpid", "")

    def get_msg_id(self) -> str:
        return self.get("wecom_msg_id", "")

    def get_raw_xml(self) -> str:
        return self.get("wecom_raw_xml", "")

    def get_raw(self) -> dict:
        return self.get("wecom_raw", {}) or {}

    def get_event_key(self) -> str:
        return self.get("wecom_event_key", "")

    def get_media_id(self) -> str:
        for seg in self.get("message", []):
            seg_type = seg.get("type", "")
            if seg_type in ("image", "audio", "video", "file"):
                return seg.get("data", {}).get("file", "") or seg.get("data", {}).get(
                    "file_id", ""
                )
        return ""


register_event_mixin("wecom", WeComEventMixin)
# 兼容 wxwork 别名
try:
    register_event_mixin("wxwork", WeComEventMixin)
except Exception as e:
    # wxwork 别名注册失败时仅 wecom 平台名可用（软降级）
    logging.getLogger(__name__).debug(f"wxwork 事件别名注册失败(忽略): {e}")


# ───────────────────────── 适配器主类 ─────────────────────────


class WeComAdapter(BaseAdapter):
    """企业微信（WeCom）适配器

    采用 Webhook 被动接收模式：企业微信通过 HTTP POST 把加密消息推送到
    配置的回调路径，适配器验证签名、解密 XML 后转换为 OneBot12 标准事件。
    """

    min_sdk_version = "2.7.1"

    AccountConfigClass = WeComAccountConfig

    API_BASE = "https://qyapi.weixin.qq.com/cgi-bin"

    # ─────────── Send 类 ───────────

    class Send(BaseAdapter.Send):
        def Text(self, text: str):
            return self.Raw_ob12([{"type": "text", "data": {"text": text}}])

        def Markdown(self, content: str):
            return self.Raw_ob12(
                [{"type": "wecom_markdown", "data": {"content": content}}]
            )

        def Image(self, file: Union[str, bytes], filename: str = "image.png"):
            if isinstance(file, bytes):
                return self.Raw_ob12(
                    [{"type": "image", "data": {"_raw_bytes": file, "file": filename}}]
                )
            return self.Raw_ob12([{"type": "image", "data": {"file": file}}])

        def Voice(self, file: Union[str, bytes], filename: str = "voice.amr"):
            if isinstance(file, bytes):
                return self.Raw_ob12(
                    [{"type": "audio", "data": {"_raw_bytes": file, "file": filename}}]
                )
            return self.Raw_ob12([{"type": "audio", "data": {"file": file}}])

        def Audio(self, file: Union[str, bytes], filename: str = "voice.amr"):
            return self.Voice(file, filename)

        def Video(self, file: Union[str, bytes], filename: str = "video.mp4"):
            if isinstance(file, bytes):
                return self.Raw_ob12(
                    [{"type": "video", "data": {"_raw_bytes": file, "file": filename}}]
                )
            return self.Raw_ob12([{"type": "video", "data": {"file": file}}])

        def File(self, file: Union[str, bytes], filename: str = "file.bin"):
            if isinstance(file, bytes):
                return self.Raw_ob12(
                    [{"type": "file", "data": {"_raw_bytes": file, "file": filename}}]
                )
            return self.Raw_ob12(
                [{"type": "file", "data": {"file": file, "filename": filename}}]
            )

        def News(self, articles: List[Dict]):
            """发送图文消息

            :param articles: [{"title","description","url","picurl"}, ...]（最多8条）
            """
            return self.Raw_ob12(
                [{"type": "wecom_news", "data": {"articles": articles}}]
            )

        def TextCard(
            self,
            title: str,
            description: str,
            url: str,
            btn_txt: str = "详情",
            pic_media_id: str = "",
        ):
            data = {
                "title": title,
                "description": description,
                "url": url,
                "btntxt": btn_txt,
            }
            if pic_media_id:
                data["media_id"] = pic_media_id
            return self.Raw_ob12([{"type": "wecom_textcard", "data": data}])

        def TextCardMiniProgram(self, **kwargs):
            """小程序通知卡片，kwargs 直接透传为 miniprogram_notice 体"""
            return self.Raw_ob12([{"type": "wecom_miniprogram_notice", "data": kwargs}])

        def TemplateCard(self, card_type: str = "text_notice", **kwargs):
            """模板卡片

            :param card_type: text_notice / image_text_notice / news_notice / button_interaction
                              / vote_interaction / multiple_interaction
            """
            payload = {"card_type": card_type}
            payload.update(kwargs)
            return self.Raw_ob12([{"type": "wecom_template_card", "data": payload}])

        def Raw_ob12(self, message: Union[Dict, List[Dict]], **kwargs):
            if isinstance(message, dict):
                message = [message]

            # node 段降级为纯文本原文输出（内容不丢失）
            message = [
                {"type": "text", "data": {"text": _forward_nodes_plain(seg)}}
                if isinstance(seg, dict) and seg.get("type") == "node"
                else seg
                for seg in message
            ]

            segments = self._apply_modifiers(message)

            async def _send():
                ctx = self.send_context
                account_id = kwargs.get("account_id") or ctx.get("account_id")
                target_type = kwargs.get("target_type") or ctx.get("target_type")
                target_id = kwargs.get("target_id") or ctx.get("target_id")
                return await self._adapter._send_wecom(
                    segments,
                    account_id,
                    target_type,
                    target_id,
                )

            return asyncio.create_task(_send())

    # ─────────── 初始化与配置 ───────────

    def __init__(self, sdk_ref=None):
        super().__init__(sdk_ref)
        self._running = False
        # 每账户 access_token 缓存：{account_name: {"access_token": str, "expires_at": float}}
        self._token_cache: Dict[str, Dict[str, Any]] = {}
        # 每账户 token 刷新锁：并发过期时仅放行一路 gettoken 请求
        self._token_locks: dict[str, asyncio.Lock] = {}
        # 每账户 Converter
        self._converters: Dict[str, WeComConverter] = {}

        self._check_framework_version()
        self._get_logger().info(f"WeComAdapter v{__version__} 已加载")

    @staticmethod
    def _parse_version(version_str: str) -> tuple:
        """解析版本号为可比较的三元组（忽略 dev/预发布后缀，如 2.8.0-dev.3 → (2, 8, 0)）"""
        parts = []
        for piece in str(version_str).split("."):
            digits = "".join(ch for ch in piece if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    def _check_framework_version(self):
        """软依赖检测：框架版本过低时打警告（不阻断加载）"""
        try:
            from importlib.metadata import version as _pkg_version

            raw = _pkg_version("ErisPulse")
        except Exception as e:
            # 框架版本不可读时跳过检测，不阻断加载
            self._get_logger().debug(f"框架版本检测跳过(版本不可读): {e}")
            return
        try:
            if self._parse_version(raw) < MIN_FRAMEWORK_VERSION:
                self._get_logger().warning(
                    f"当前 ErisPulse 版本 {raw} 过低：WeComAdapter v{__version__} 需要 >= "
                    f"{'.'.join(map(str, MIN_FRAMEWORK_VERSION))}，"
                    "部分功能可能不可用，建议升级框架"
                )
        except Exception as e:
            # 版本号解析失败跳过比较，不阻断加载
            self._get_logger().debug(f"框架版本检测跳过(解析失败): {raw!r}: {e}")

    # ==================== Api DSL（最小集） ====================

    class Api(BaseAdapter.Api):
        """企业微信标准 API 动作实现（标准动作 + 通讯录扩展）"""

        async def get_self_info(self) -> dict:
            account_name, account = self._adapter._resolve_account(self._account_id)
            return self._adapter.make_response(
                data={
                    "user_id": str(account.corpid),
                    "user_name": f"wecom:{account_name}",
                    "user_displayname": f"wecom:{account_name}",
                    "agentid": str(getattr(account, "agentid", "")),
                }
            )

        async def get_status(self) -> dict:
            ad = self._adapter
            bots = []
            for name, account in ad.accounts.items():
                bots.append({
                    "self": {"platform": ad.platform, "user_id": str(account.corpid), "account_id": name},
                    "online": ad._running and name in ad._converters,
                })
            return ad.make_response(data={"good": any(b["online"] for b in bots), "bots": bots})

        async def get_version(self) -> dict:
            from . import __version__

            return self._adapter.make_response(
                data={"impl": "ErisPulse-WeComAdapter", "version": __version__, "onebot_version": "12"}
            )

        async def get_user_info(self, user_id: str, *, account_id: str = None) -> dict:
            """获取成员详细信息（姓名/部门/职务/头像等，GET user/get）"""
            # account_id 缺省时回落到 Using 指定的账户，避免忽略 Using
            result = await self._adapter.call_api(
                "user/get", _account_id=account_id or self._account_id, userid=str(user_id)
            )
            # 标准化字段：userid/name → user_id/user_name/user_displayname（原始保留在 wecom_raw）
            if result.get("status") == "ok":
                raw = result.get("data")
                if isinstance(raw, dict) and "userid" in raw:
                    result["data"] = {
                        "user_id": str(raw.get("userid", "")),
                        "user_name": str(raw.get("name", "")),
                        "user_displayname": str(raw.get("alias") or raw.get("name", "")),
                    }
            return result

        async def get_department_list(self, department_id: int = 0, *, account_id: str = None) -> dict:
            """获取部门列表（department_id=0 取根部门，GET department/list）"""
            return await self._adapter.call_api(
                "department/list", _account_id=account_id or self._account_id, id=int(department_id)
            )

        async def get_department_users(self, department_id: int, *, fetch_child: int = 0, account_id: str = None) -> dict:
            """获取部门成员列表（GET user/simplelist）"""
            return await self._adapter.call_api(
                "user/simplelist",
                _account_id=account_id or self._account_id,
                department_id=int(department_id),
                fetch_child=int(fetch_child),
            )

        async def get_user_by_mobile(self, mobile: str, *, account_id: str = None) -> dict:
            """手机号查成员 userid（POST user/get_userid）"""
            return await self._adapter.call_api(
                "user/get_userid", _account_id=account_id or self._account_id, mobile=str(mobile)
            )

        async def userid_to_openid(self, user_id: str, *, account_id: str = None) -> dict:
            """成员 userid 转 openid（红包/对外支付等场景，POST user/convert_to_openid）"""
            return await self._adapter.call_api(
                "user/convert_to_openid", _account_id=account_id or self._account_id, userid=str(user_id)
            )

        async def openid_to_userid(self, openid: str, *, account_id: str = None) -> dict:
            """openid 转回成员 userid（POST user/convert_to_userid）"""
            return await self._adapter.call_api(
                "user/convert_to_userid", _account_id=account_id or self._account_id, openid=str(openid)
            )

        async def get_supported_actions(self) -> dict:
            """获取支持的动作列表（本地可保证集合）

            返回适配器侧有本地实现的标准动作（文件上传/下载、元动作）与
            通讯录扩展动作；其余企业微信 API 路径经 call_api 透传，不列入；
            分片动作返回 10002；send_message 经 Send DSL。

            :return: 标准响应，data 为排序的动作名字符串数组
            """
            return self._adapter.make_response(data=sorted(SUPPORTED_ACTIONS))

    def _get_config_key(self) -> str:
        return "WeComAdapter"

    def _load_accounts(self) -> dict:
        from ErisPulse.Core.config import config as config_mgr
        from ErisPulse.runtime.config_schema import dict_to_dataclass

        key = "WeComAdapter.accounts"
        data = config_mgr.getConfig(key)

        if not data:
            self._get_logger().info("未找到配置文件，创建默认企业微信账户配置")
            default_config = {
                "default": {
                    "corpid": "",
                    "secret": "",
                    "agentid": 0,
                    "token": "",
                    "encoding_aes_key": "",
                    "callback_path": "/wecom/default",
                    "enabled": True,
                }
            }
            try:
                config_mgr.setConfig(key, default_config)
            except Exception as e:
                self._get_logger().error(f"保存默认账户配置失败: {str(e)}")
            data = default_config

        accounts = {}
        for name, account_data in data.items():
            if not isinstance(account_data, dict):
                continue

            if not account_data.get("corpid") or not account_data.get("secret"):
                self._get_logger().error(f"账户 {name} 缺少 corpid 或 secret 配置，已跳过")
                continue

            instance = dict_to_dataclass(WeComAccountConfig, account_data)
            instance.name = name

            # 解析回调路径中的占位符
            if not instance.callback_path:
                instance.callback_path = f"/wecom/{name}"
            else:
                instance.callback_path = instance.callback_path.replace(
                    "{account}", name
                )

            accounts[name] = instance

        self._get_logger().info(f"企业微信适配器初始化完成，共加载 {len(accounts)} 个账户")
        return accounts

    # ─────────── access_token 管理 ───────────

    def _get_token_lock(self, account_name: str) -> asyncio.Lock:
        """获取账户级 token 刷新锁（懒创建）

        :param account_name: 账户名
        :return: 该账户专属的 asyncio.Lock
        """
        if account_name not in self._token_locks:
            self._token_locks[account_name] = asyncio.Lock()
        return self._token_locks[account_name]

    async def _get_access_token(self, account_name) -> Tuple[bool, str]:
        """获取/刷新指定账户的 access_token（缓存，提前刷新）

        刷新经账户级 asyncio.Lock 串行化：并发过期时仅发起一路 gettoken
        请求，其余等待方复用刷新结果。gettoken 请求携带显式超时
        ``GETTOKEN_TIMEOUT_SECS``。

        :param account_name: 账户名
        :return: (success, access_token_or_error_message)
        """
        cached = self._token_cache.get(account_name)
        now = time.time()
        if cached and cached.get("expires_at", 0) - now > TOKEN_REFRESH_AHEAD_SECS:
            return True, cached["access_token"]

        account = self.accounts.get(account_name)
        if not account:
            return False, f"账户 {account_name} 不存在"

        async with self._get_token_lock(account_name):
            # 锁内复检：等待期间其他协程可能已完成刷新
            cached = self._token_cache.get(account_name)
            now = time.time()
            if cached and cached.get("expires_at", 0) - now > TOKEN_REFRESH_AHEAD_SECS:
                return True, cached["access_token"]

            url = (
                f"{self.API_BASE}/gettoken"
                f"?corpid={account.corpid}&corpsecret={account.secret}"
            )
            try:
                resp = await client.get(url, timeout=GETTOKEN_TIMEOUT_SECS)
                raw = await resp.json()
            except Exception as e:
                # gettoken URL 携带 corpsecret，日志只记账户与异常，不记 URL/响应体
                self.logger.warning(f"账户 {account_name} access_token 刷新网络失败: {e}")
                return False, f"获取 access_token 网络失败: {str(e)}"

            if not isinstance(raw, dict) or raw.get("errcode", -1) != 0:
                msg = (
                    raw.get("errmsg", "unknown")
                    if isinstance(raw, dict)
                    else "invalid response"
                )
                self.logger.warning(f"账户 {account_name} access_token 刷新失败: {msg}")
                return False, f"获取 access_token 失败: {msg}"

            token = raw.get("access_token", "")
            expires_in = raw.get("expires_in", 7200)
            self._token_cache[account_name] = {
                "access_token": token,
                "expires_at": now + expires_in,
            }
            self.logger.debug(
                f"账户 {account_name} access_token 已刷新，有效期 {expires_in}s"
            )
            return True, token

    # ─────────── call_api ───────────

    async def call_api(
        self, endpoint: str, _account_id: Optional[str] = None, **params
    ):
        """调用企业微信 API（自动注入 access_token）

        元动作 `get_supported_actions` / `get_status` / `get_version` 本地应答。
        标准动作 `upload_file` 经 media/upload 上传临时素材，`get_file` 经
        media/get 下载字节；分片动作返回 retcode=10002（消息素材无分片接口）。
        企业微信 API 真实失败透传 retcode=34100（原始响应保留在 wecom_raw）。

        :param endpoint: 接口路径，如 "message/send" 或完整 URL
        :param _account_id: 账户名
        :param params: API 参数（不含 access_token）
        :return: 标准响应字典（status / retcode / data / message_id / message）
        :raises ValueError: 无可用账户时由账户解析抛出
        """
        # 标准字段 account_id 与旧名 _account_id 双兼容（ApiDSL.Using 传标准名）
        account_id = params.pop("account_id", None) or _account_id
        account_name, account = self._resolve_account(account_id)
        echo = params.pop("echo", None)

        # 元动作本地应答（不获取 access_token）；其余端点透传平台 API
        if endpoint in ("get_supported_actions", "get_status", "get_version"):
            resp = await getattr(self.Api, endpoint)()
            if echo:
                resp["echo"] = echo
            return resp

        if endpoint == "upload_file":
            return await self._handle_upload_file(account_name, params, echo)
        if endpoint == "get_file":
            return await self._handle_get_file(account_name, params, echo)

        if endpoint in UNSUPPORTED_STANDARD_ACTIONS:
            err = self.make_error(
                retcode=10002,
                message=f"企业微信适配器不支持的标准动作: {endpoint}",
            )
            if echo:
                err["echo"] = echo
            return err

        ok, token = await self._get_access_token(account_name)
        if not ok:
            err = self.make_error(retcode=33001, message=token, raw=None)
            if echo:
                err["echo"] = echo
            return err

        # 处理 multipart 上传（media/upload）
        upload_data = params.pop("_upload", None)  # (file_bytes, filename, type)

        if endpoint.startswith("http"):
            url = endpoint
        else:
            sep = "&" if "?" in endpoint else "?"
            url = f"{self.API_BASE}/{endpoint}{sep}access_token={token}"

        try:
            if upload_data:
                file_bytes, filename, media_type = upload_data
                import aiohttp

                form = aiohttp.FormData()
                form.add_field(
                    "media",
                    io.BytesIO(file_bytes),
                    filename=filename,
                    content_type="application/octet-stream",
                )
                resp = await client.post(url, data=form, timeout=UPLOAD_TIMEOUT_SECS)
            else:
                resp = await client.post(url, json=params, timeout=API_TIMEOUT_SECS)

            raw_response = await resp.json()
            self.logger.debug(f"WeCom API [{endpoint}] 响应: {raw_response}")
        except Exception as e:
            self.logger.error(f"调用企业微信 API 失败 [{endpoint}]: {str(e)}")
            err = self.make_error(
                retcode=33001, message=f"API调用失败: {str(e)}", raw=None
            )
            if echo:
                err["echo"] = echo
            return err

        if not isinstance(raw_response, dict):
            err = self.make_error(
                retcode=34100,
                message=f"API 返回了意外格式: {type(raw_response)}",
                raw=raw_response,
            )
            if echo:
                err["echo"] = echo
            return err

        errcode = raw_response.get("errcode", -1)
        is_ok = errcode == 0

        # access_token 失效时清除缓存以便下次重试
        if errcode in (40014, 42001):
            self._token_cache.pop(account_name, None)

        message_id = str(raw_response.get("msgid", ""))

        resp_obj = self.make_response(
            status="ok" if is_ok else "failed",
            retcode=0 if is_ok else 34100,
            data=raw_response,
            message_id=message_id,
            message="" if is_ok else raw_response.get("errmsg", "Unknown error"),
            raw=raw_response,
        )
        resp_obj["wecom_raw"] = raw_response
        if echo:
            resp_obj["echo"] = echo
        return resp_obj

    # ─────────── 发送逻辑 ───────────

    @staticmethod
    def _infer_media_type(name: str, explicit: Optional[str]) -> str:
        """判定临时素材类型：显式 media_type 优先，否则按扩展名推断，缺省 file

        :param name: 文件名
        :param explicit: 显式素材类型（image/voice/video/file）
        :return: image/voice/video/file
        """
        if explicit:
            value = str(explicit).lower()
            if value in ("image", "voice", "video", "file"):
                return value
        ext = os.path.splitext(str(name or ""))[1].lower()
        if ext in (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"):
            return "image"
        if ext in (".amr", ".mp3", ".wav", ".m4a", ".silk"):
            return "voice"
        if ext in (".mp4", ".mov", ".avi", ".mkv"):
            return "video"
        return "file"

    @staticmethod
    def _attachment_name(headers) -> str:
        """从 Content-Disposition 提取附件文件名（缺失返回空串）"""
        disposition = ""
        if headers is not None:
            disposition = headers.get("Content-Disposition", "") or ""
        match = re.search(r'filename="?([^";]+)"?', disposition)
        return match.group(1) if match else ""

    async def _handle_upload_file(
        self, account_name: str, params: Dict, echo: Optional[str]
    ) -> Dict:
        """标准 upload_file：经 media/upload 登记临时素材，返回 media_id 作为 file_id

        企业微信素材类型含 file，任意文件均可上传（file 消息上限 20MB）；
        media_id 有效期 3 天。

        :param account_name: 账户名
        :param params: 动作参数（type/name/url/path/data/media_type/headers）
        :param echo: 回显字段
        :return: 标准响应，成功时 data.file_id 为 media_id
        """
        source_type = str(params.get("type") or "")
        name = str(params.get("name") or "")
        file_bytes: Optional[bytes] = None
        if source_type == "data":
            data = params.get("data")
            if isinstance(data, (bytes, bytearray)):
                file_bytes = bytes(data)
        elif source_type == "path":
            path = params.get("path")
            if path:
                file_bytes = await self._fetch_media_bytes(str(path))
        elif source_type == "url":
            url = params.get("url")
            if url:
                try:
                    resp = await client.get(url, headers=params.get("headers") or {})
                    file_bytes = await resp.read()
                except Exception as e:
                    self.logger.error(f"下载上传文件失败: {url}: {e}")
                    return self._with_echo(
                        self.make_error(retcode=33001, message=f"下载文件失败: {e}"),
                        echo,
                    )
        else:
            return self._with_echo(
                self.make_error(
                    retcode=10003, message=f"upload_file 不支持的 type: {source_type!r}"
                ),
                echo,
            )

        if not file_bytes:
            return self._with_echo(
                self.make_error(retcode=10003, message="upload_file 无法读取文件内容"),
                echo,
            )

        if not name:
            name = self._media_ref_filename(
                str(params.get("path") or params.get("url") or ""), "upload.bin"
            )
        media_type = self._infer_media_type(name, params.get("media_type"))
        result = await self._upload_media(
            account_name, file_bytes, name, media_type, return_result=True
        )
        if result.get("status") == "ok":
            media_id = (result.get("data") or {}).get("media_id", "")
            if media_id:
                response = self.make_response(
                    status="ok",
                    retcode=0,
                    data={
                        "file_id": media_id,
                        "type": (result.get("data") or {}).get("type", media_type),
                        "created_at": (result.get("data") or {}).get("created_at"),
                    },
                    message_id="",
                    message="",
                    raw=result.get("wecom_raw"),
                )
                response["wecom_raw"] = result.get("wecom_raw")
                return self._with_echo(response, echo)
        return self._with_echo(result, echo)

    async def _handle_get_file(
        self, account_name: str, params: Dict, echo: Optional[str]
    ) -> Dict:
        """标准 get_file：经 media/get 下载临时素材字节

        media/get 返回文件二进制；错误时返回 JSON errcode。远程素材无法提供
        本地 path，type=url 同样不可得（返回 10004）。

        :param account_name: 账户名
        :param params: 动作参数（file_id/type）
        :param echo: 回显字段
        :return: 标准响应（data.data 为字节）
        """
        file_id = str(params.get("file_id") or "")
        get_type = str(params.get("type") or "url").lower()
        if not file_id:
            return self._with_echo(
                self.make_error(retcode=10003, message="get_file 缺少 file_id"), echo
            )
        if get_type not in ("url", "data", "path"):
            return self._with_echo(
                self.make_error(retcode=10004, message=f"不支持的获取方式: {get_type}"),
                echo,
            )
        if get_type != "data":
            return self._with_echo(
                self.make_error(
                    retcode=10004,
                    message="远程媒体素材仅支持 data 获取方式",
                ),
                echo,
            )

        ok, token = await self._get_access_token(account_name)
        if not ok:
            return self._with_echo(
                self.make_error(retcode=33001, message=token), echo
            )

        url = (
            f"{self.API_BASE}/media/get?access_token={token}"
            f"&media_id={urllib.parse.quote(file_id)}"
        )
        try:
            resp = await client.get(url)
            content_type = (resp.headers.get("Content-Type", "") or "").lower()
            if "json" in content_type or "text/plain" in content_type:
                raw = await resp.json()
                if raw.get("errcode"):
                    error_resp = self.make_error(
                        retcode=34100,
                        message=raw.get("errmsg", "Unknown error"),
                        raw=raw,
                    )
                    error_resp["wecom_raw"] = raw
                    return self._with_echo(error_resp, echo)
                return self._with_echo(
                    self.make_error(
                        retcode=34100, message="media/get 响应缺少媒体内容", raw=raw
                    ),
                    echo,
                )
            body = await resp.read()
            return self._with_echo(
                self.make_response(
                    status="ok",
                    retcode=0,
                    data={"data": body, "name": self._attachment_name(resp.headers)},
                    message_id="",
                    message="",
                    raw=None,
                ),
                echo,
            )
        except Exception as e:
            self.logger.error(f"下载临时素材失败: {e}")
            return self._with_echo(
                self.make_error(retcode=33001, message=f"下载临时素材失败: {e}"),
                echo,
            )

    def _with_echo(self, response: Dict, echo: Optional[str]) -> Dict:
        """为响应补充 echo 字段"""
        if echo:
            response["echo"] = echo
        return response

    async def _upload_media(
        self,
        account_name: str,
        file_bytes: bytes,
        filename: str,
        media_type: str,
        return_result: bool = False,
    ) -> Union[str, Dict, None]:
        """上传临时素材

        :param account_name: 账户名
        :param file_bytes: 文件内容
        :param filename: 上传文件名
        :param media_type: 素材类型（image/voice/video/file）
        :param return_result: True 时返回完整标准响应（含 wecom_raw）
        :return: media_id；return_result=True 时为标准响应；失败 None/失败响应
        """
        result = await self.call_api(
            f"media/upload?type={media_type}",
            _account_id=account_name,
            _upload=(file_bytes, filename, media_type),
        )
        if return_result:
            return result
        if result.get("status") == "ok":
            media_id = result.get("data", {}).get("media_id", "")
            if media_id:
                return media_id
        self.logger.error(f"上传素材失败: {result.get('message')}")
        return None

    async def _send_wecom(
        self, segments: List[Dict], account_id: str, target_type: str, target_id: str
    ):
        """根据 OneBot12 消息段构建企业微信消息并发送"""
        account_name, account = self._resolve_account(account_id)
        converter = self._converters.get(account_name)
        if converter is None:
            converter = WeComConverter("wecom")
            converter.set_bot_id(account.corpid)
            self._converters[account_name] = converter

        # 目标映射：private/user → touser；group → chatid (appchat/send)
        is_group = target_type in ("group", "channel")
        target_param = {}
        if is_group:
            target_param["chatid"] = target_id
            endpoint = "appchat/send"
        else:
            target_param["touser"] = target_id
            endpoint = "message/send"

        # 从消息段中提取发送内容
        payloads = await self._build_wecom_payloads(
            account_name, segments, target_param, account.agentid
        )
        if not payloads:
            return self.make_error(
                retcode=10003,
                message="无法从消息段构建企业微信消息",
                raw=None,
            )

        result = None
        for payload in payloads:
            result = await self.call_api(endpoint, _account_id=account_name, **payload)
            if result.get("status") == "failed":
                return result
        return result

    @staticmethod
    def _is_media_id(value: str) -> bool:
        """判断字符串是否形似企业微信 media_id（排除 URL/file:/data:/裸 base64/路径形态）"""
        if not value:
            return False
        if value.startswith(("http://", "https://", "file://", "file:", "data:")):
            return False
        if (
            len(value) >= 256
            and len(value) % 4 == 0
            and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", value)
        ):
            return False
        if "/" in value or "\\" in value:
            return False
        return True

    @staticmethod
    def _media_ref_filename(ref: str, fallback: str) -> str:
        """从媒体引用提取上传文件名；data:/裸 base64 无法提取，返回 fallback"""
        if ref.startswith("file://"):
            ref = ref[len("file://"):]
        elif ref.startswith("file:"):
            ref = ref[len("file:"):]
        if ref.startswith(("http://", "https://")):
            return os.path.basename(ref.split("?", 1)[0].split("#", 1)[0]) or fallback
        if ref.startswith("data:"):
            return fallback
        if (
            len(ref) >= 256
            and len(ref) % 4 == 0
            and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", ref)
        ):
            return fallback
        return os.path.basename(ref) or fallback

    async def _fetch_media_bytes(self, ref: str) -> Optional[bytes]:
        """将 URL / file:// / 本地路径 / data: URI / 裸 base64 解析为 bytes"""
        if ref.startswith(("http://", "https://")):
            try:
                resp = await client.get(ref)
                return await resp.read()
            except Exception as e:
                self.logger.error(f"下载媒体文件失败: {ref}: {e}")
                return None
        if ref.startswith("file://"):
            ref = ref[len("file://"):]
        elif ref.startswith("file:"):
            ref = ref[len("file:"):]
        if os.path.isfile(ref):
            try:
                with open(ref, "rb") as f:
                    return f.read()
            except Exception as e:
                self.logger.error(f"读取本地媒体文件失败: {ref}: {e}")
                return None
        if ref.startswith("data:"):
            header, _, payload = ref.partition(",")
            try:
                if "base64" in header:
                    return base64.b64decode(payload)
                return urllib.parse.unquote(payload).encode("utf-8")
            except Exception as e:
                self.logger.error(f"解码 data: URI 失败: {e}")
                return None
        if (
            len(ref) >= 256
            and len(ref) % 4 == 0
            and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", ref)
        ):
            try:
                return base64.b64decode(ref, validate=True)
            except Exception as e:
                # 裸 base64 媒体解码失败返回 None（软降级），不打印媒体内容
                self.logger.debug(f"base64 媒体解码失败(返回 None): {e}")
                return None
        return None

    async def _ensure_media_id(
        self,
        account_name: str,
        ref: str,
        media_type: str,
        filename: Optional[str] = None,
        default_name: str = "",
    ) -> Optional[str]:
        """将媒体引用解析为 media_id；形似 media_id 的字符串直接使用，其余解析为 bytes 后上传"""
        if not isinstance(ref, str) or not ref:
            return None
        if self._is_media_id(ref):
            return ref
        data = await self._fetch_media_bytes(ref)
        if data is None:
            return None
        name = filename or self._media_ref_filename(ref, default_name)
        return await self._upload_media(account_name, data, name, media_type)

    async def _build_wecom_payloads(
        self, account_name: str, segments: List[Dict], base: Dict, agentid: int
    ) -> Optional[List[Dict]]:
        """将 OneBot12 消息段列表按序拆分为企业微信发送体列表"""
        if not segments:
            return None

        payloads: List[Dict] = []
        text_parts: List[str] = []

        def _flush_text():
            text = "".join(text_parts)
            text_parts.clear()
            if text:
                payloads.append(
                    {
                        **base,
                        "msgtype": "text",
                        "agentid": agentid,
                        "text": {"content": text},
                        "safe": 0,
                    }
                )

        for seg in segments:
            seg_type = seg.get("type", "")
            data = seg.get("data", {})

            if seg_type == "text":
                text_parts.append(data.get("text", ""))
                continue

            if seg_type in ("mention", "mention_all", "reply"):
                self.logger.warning(f"企业微信不支持 {seg_type} 段，已忽略")
                continue

            _flush_text()

            if seg_type == "image":
                raw_bytes = data.get("_raw_bytes")
                if raw_bytes:
                    media_id = await self._upload_media(
                        account_name, raw_bytes, data.get("file", "image.png"), "image"
                    )
                else:
                    media_id = await self._ensure_media_id(
                        account_name,
                        data.get("file", "") or data.get("file_id", ""),
                        "image",
                        default_name="image.png",
                    )
                if not media_id:
                    return None
                payloads.append(
                    {**base, "msgtype": "image", "agentid": agentid, "image": {"media_id": media_id}}
                )
                continue

            if seg_type == "audio":
                raw_bytes = data.get("_raw_bytes")
                if raw_bytes:
                    media_id = await self._upload_media(
                        account_name, raw_bytes, data.get("file", "voice.amr"), "voice"
                    )
                else:
                    media_id = await self._ensure_media_id(
                        account_name,
                        data.get("file", "") or data.get("file_id", ""),
                        "voice",
                        default_name="voice.amr",
                    )
                if not media_id:
                    return None
                payloads.append(
                    {**base, "msgtype": "voice", "agentid": agentid, "voice": {"media_id": media_id}}
                )
                continue

            if seg_type == "video":
                raw_bytes = data.get("_raw_bytes")
                if raw_bytes:
                    media_id = await self._upload_media(
                        account_name, raw_bytes, data.get("file", "video.mp4"), "video"
                    )
                else:
                    media_id = await self._ensure_media_id(
                        account_name,
                        data.get("file", "") or data.get("file_id", ""),
                        "video",
                        default_name="video.mp4",
                    )
                if not media_id:
                    return None
                payloads.append(
                    {**base, "msgtype": "video", "agentid": agentid, "video": {"media_id": media_id}}
                )
                continue

            if seg_type == "file":
                raw_bytes = data.get("_raw_bytes")
                if raw_bytes:
                    media_id = await self._upload_media(
                        account_name, raw_bytes, data.get("file", "file.bin"), "file"
                    )
                else:
                    media_id = await self._ensure_media_id(
                        account_name,
                        data.get("file", "") or data.get("file_id", ""),
                        "file",
                        filename=data.get("filename"),
                        default_name="file.bin",
                    )
                if not media_id:
                    return None
                payloads.append(
                    {**base, "msgtype": "file", "agentid": agentid, "file": {"media_id": media_id}}
                )
                continue

            if seg_type == "wecom_markdown":
                payloads.append(
                    {
                        **base,
                        "msgtype": "markdown",
                        "agentid": agentid,
                        "markdown": {"content": data.get("content", "")},
                    }
                )
                continue

            if seg_type == "wecom_news":
                payloads.append(
                    {
                        **base,
                        "msgtype": "news",
                        "agentid": agentid,
                        "news": {"articles": data.get("articles", [])},
                    }
                )
                continue

            if seg_type == "wecom_textcard":
                payloads.append(
                    {
                        **base,
                        "msgtype": "textcard",
                        "agentid": agentid,
                        "textcard": {
                            "title": data.get("title", ""),
                            "description": data.get("description", ""),
                            "url": data.get("url", ""),
                            "btntxt": data.get("btntxt", "详情"),
                        },
                    }
                )
                continue

            if seg_type == "wecom_miniprogram_notice":
                payloads.append(
                    {
                        **base,
                        "msgtype": "miniprogram_notice",
                        "agentid": agentid,
                        "miniprogram_notice": data,
                    }
                )
                continue

            if seg_type == "wecom_template_card":
                payloads.append(
                    {
                        **base,
                        "msgtype": "template_card",
                        "agentid": agentid,
                        "template_card": data,
                    }
                )
                continue

            self.logger.warning(f"忽略不支持的消息段: {seg_type}")

        _flush_text()
        return payloads or None

    # ─────────── 加解密与签名 ───────────

    @staticmethod
    def _get_aes_key(encoding_aes_key: str) -> bytes:
        """从 EncodingAESKey 推导 AES 密钥（base64 解码 43位+("=")）"""
        return base64.b64decode(encoding_aes_key + "=")

    @classmethod
    def _verify_signature(
        cls, token: str, timestamp: str, nonce: str, encrypt: str, msg_signature: str
    ) -> bool:
        """验证企业微信消息签名"""
        items = sorted([token, timestamp, nonce, encrypt])
        sha1 = hashlib.sha1("".join(items).encode("utf-8")).hexdigest()
        return sha1 == msg_signature

    @classmethod
    def _decrypt(cls, encoding_aes_key: str, encrypted: str) -> Tuple[str, str]:
        """AES-256-CBC 解密

        :return: (明文消息XML, 企业Corpid)
        """
        key = cls._get_aes_key(encoding_aes_key)
        iv = key[:16]
        cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
        decryptor = cipher.decryptor()

        encrypted_bytes = base64.b64decode(encrypted)
        plain_padded = decryptor.update(encrypted_bytes) + decryptor.finalize()

        # 去除 PKCS7 填充
        pad_len = plain_padded[-1]
        if isinstance(pad_len, int) and 1 <= pad_len <= 32:
            plain = plain_padded[:-pad_len]
        else:
            plain = plain_padded

        # 16字节随机串 + 4字节网络序消息长度 + 明文XML + Corpid
        msg_len = socket.ntohl(struct.unpack("I", plain[16:20])[0])
        msg_xml = plain[20 : 20 + msg_len].decode("utf-8")
        corpid = plain[20 + msg_len :].decode("utf-8")
        return msg_xml, corpid

    @classmethod
    def _encrypt(cls, encoding_aes_key: str, corpid: str, reply_msg: str) -> str:
        """AES-256-CBC 加密回复消息，返回 base64"""
        key = cls._get_aes_key(encoding_aes_key)
        iv = key[:16]

        msg_bytes = reply_msg.encode("utf-8")
        corpid_bytes = corpid.encode("utf-8")
        random_bytes = b"\x00" * 16
        msg_len = struct.pack("I", socket.htonl(len(msg_bytes)))

        plain = random_bytes + msg_len + msg_bytes + corpid_bytes

        # PKCS7 填充到 32 字节倍数
        block_size = 32
        pad_len = block_size - (len(plain) % block_size)
        if pad_len == 0:
            pad_len = block_size
        plain += bytes([pad_len]) * pad_len

        cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
        encryptor = cipher.encryptor()
        encrypted = encryptor.update(plain) + encryptor.finalize()
        return base64.b64encode(encrypted).decode("utf-8")

    @classmethod
    def _generate_signature(
        cls, token: str, timestamp: str, nonce: str, encrypt: str
    ) -> str:
        items = sorted([token, timestamp, nonce, encrypt])
        return hashlib.sha1("".join(items).encode("utf-8")).hexdigest()

    @classmethod
    def _build_encrypted_reply(
        cls,
        token: str,
        encoding_aes_key: str,
        corpid: str,
        reply_msg: str,
        timestamp: str,
        nonce: str,
    ) -> str:
        """构建加密回复 XML（用于被动回复消息）"""
        encrypt = cls._encrypt(encoding_aes_key, corpid, reply_msg)
        signature = cls._generate_signature(token, timestamp, nonce, encrypt)
        return (
            f"<xml>"
            f"<Encrypt><![CDATA[{encrypt}]]></Encrypt>"
            f"<MsgSignature><![CDATA[{signature}]]></MsgSignature>"
            f"<TimeStamp>{timestamp}</TimeStamp>"
            f"<Nonce><![CDATA[{nonce}]]></Nonce>"
            f"</xml>"
        )

    # ─────────── Webhook 处理 ───────────

    def _get_query(self, request, key: str, default: str = "") -> str:
        """兼容地从 request 对象获取 query 参数；全部读取方式失败时返回 default"""
        for attr in ("query_params", "query"):
            q = getattr(request, attr, None)
            if q is not None:
                try:
                    val = q.get(key, default)
                    return val if val is not None else default
                except Exception:
                    # .get 不可用时回落下标访问
                    try:
                        return q[key]
                    except Exception as e:
                        self.logger.debug(f"query 参数 {key} 读取失败(返回默认值): {e}")
        return default

    def _get_method(self, request) -> str:
        method = getattr(request, "method", "")
        if not method:
            method = getattr(request, "method", "POST") or "POST"
        return str(method).upper()

    async def _process_webhook(self, request, account_name: str):
        """处理企业微信回调请求（URL 验证 + 消息推送）"""
        account = self.accounts.get(account_name)
        if not account:
            self.logger.error(f"回调账户 {account_name} 不存在")
            return {"error": "unknown account"}

        timestamp = self._get_query(request, "timestamp", "")
        nonce = self._get_query(request, "nonce", "")
        msg_signature = self._get_query(request, "msg_signature", "")
        method = self._get_method(request)

        # 无加密配置时无法处理
        if not account.encoding_aes_key or not account.token:
            self.logger.error(
                f"账户 {account_name} 未配置 encoding_aes_key 或 token，无法处理回调"
            )
            return {"error": "missing crypto config"}

        # URL 验证（GET 请求）
        if method == "GET":
            echostr = self._get_query(request, "echostr", "")
            if not echostr:
                return {"error": "missing echostr"}

            if not self._verify_signature(
                account.token, timestamp, nonce, echostr, msg_signature
            ):
                self.logger.warning(f"账户 {account_name} URL验证签名失败")
                return {"error": "signature verification failed"}

            try:
                plain_echostr, _ = self._decrypt(account.encoding_aes_key, echostr)
                # 返回解密后的 echostr 明文
                return _PlainTextResponse(plain_echostr)
            except Exception as e:
                self.logger.error(f"账户 {account_name} 解密 echostr 失败: {str(e)}")
                return {"error": "decrypt failed"}

        # 消息/事件推送（POST 请求）
        try:
            body = await request.text()
        except Exception:
            try:
                body = (await request.read()).decode("utf-8", errors="ignore")
            except Exception as e:
                self.logger.error(f"账户 {account_name} 读取请求体失败: {str(e)}")
                return {"error": "read body failed"}

        # 解析外层 XML，提取 Encrypt 字段
        try:
            root = ET.fromstring(body)
            encrypt_elem = root.find("Encrypt")
            encrypt = (
                (encrypt_elem.text or "").strip() if encrypt_elem is not None else ""
            )
        except ET.ParseError:
            self.logger.error(f"账户 {account_name} 回调 XML 解析失败")
            return "success"

        if not encrypt:
            self.logger.warning(f"账户 {account_name} 回调缺少 Encrypt 字段")
            return "success"

        # 验证签名
        if not self._verify_signature(
            account.token, timestamp, nonce, encrypt, msg_signature
        ):
            self.logger.warning(f"账户 {account_name} 消息签名验证失败")
            return "success"

        # 解密
        try:
            plain_xml, recv_corpid = self._decrypt(account.encoding_aes_key, encrypt)
        except Exception as e:
            self.logger.error(f"账户 {account_name} 消息解密失败: {str(e)}")
            return "success"

        # 转换并分发
        converter = self._converters.get(account_name)
        if converter is None:
            converter = WeComConverter("wecom")
            self._converters[account_name] = converter

        bot_id = account.corpid or recv_corpid
        converter.set_bot_id(bot_id)

        try:
            onebot_event = converter.convert(plain_xml)
            self.logger.debug(
                f"账户 {account_name} OneBot12事件: "
                f"{json.dumps(onebot_event, ensure_ascii=False) if onebot_event else 'None'}"
            )
            if onebot_event:
                from ErisPulse.Core import adapter as adapter_mgr

                await adapter_mgr.emit(onebot_event)
        except Exception as e:
            self.logger.error(f"账户 {account_name} 事件处理失败: {str(e)}")

        # 企业微信要求在 5 秒内返回，默认返回 success
        return "success"

    # ─────────── 生命周期 ───────────

    async def start(self):
        self._running = True

        if not self.enabled_accounts:
            self.logger.warning("没有已启用的企业微信账户，适配器将以空闲状态启动")
            return

        for account_name, account in self.enabled_accounts.items():
            # 初始化 Converter
            converter = WeComConverter("wecom")
            converter.set_bot_id(account.corpid)
            self._converters[account_name] = converter

            if not getattr(account, "callback_enabled", True):
                self.logger.info(
                    f"账户 {account_name} 回调接收已关闭（仅主动发送模式）"
                )
                await self.emit_meta("connect", account.corpid, user_name=account_name)
                continue

            path = account.callback_path or f"/wecom/{account_name}"

            # 创建闭包，捕获 account_name
            def make_webhook_handler(name):
                async def webhook_handler(request):
                    return await self._process_webhook(request, name)

                return webhook_handler

            try:
                router.register_http_route(
                    f"wecom_{account_name}",
                    path,
                    make_webhook_handler(account_name),
                    methods=["GET", "POST"],
                )
            except Exception as e:
                self.logger.error(
                    f"注册账户 {account_name} 回调路由 {path} 失败: {str(e)}"
                )
                continue

            self.logger.info(
                f"已注册账户 {account_name} (corpid: {account.corpid}, "
                f"agentid: {account.agentid}) 的回调路由: {path}"
            )

            # 发送 connect meta
            await self.emit_meta("connect", account.corpid, user_name=account_name)

        self.logger.info(
            f"企业微信适配器启动完成，共 {len(self.enabled_accounts)} 个账户"
        )

    async def shutdown(self):
        """关闭适配器：注销回调路由、下线各账户、清空 token 缓存（清理失败 debug 留痕不阻塞）"""
        self._running = False

        for account_name, account in self.enabled_accounts.items():
            path = account.callback_path or f"/wecom/{account_name}"
            try:
                router.unregister_http_route(f"wecom_{account_name}", path)
            except Exception as e:
                # 关闭期路由注销属 best-effort 清理
                self.logger.debug(f"账户 {account_name} 注销路由 {path} 失败(忽略): {e}")

            try:
                await self.emit_meta("disconnect", account.corpid)
            except Exception as e:
                # 关闭期 disconnect meta 事件发送失败不阻塞清理
                self.logger.debug(f"账户 {account_name} 关闭时发送 disconnect meta 失败(忽略): {e}")

        self._token_cache.clear()

        try:
            unregister_platform_event_methods("wecom")
        except Exception as e:
            # 平台事件方法注销属 best-effort 清理，失败不阻塞关闭
            self.logger.debug(f"平台事件方法注销失败(忽略): {e}")

        self.logger.info("企业微信适配器已关闭")


class _PlainTextResponse:
    """包装明文响应，供 router 原样返回（URL 验证场景需要返回纯文本 echostr）"""

    def __init__(self, text: str):
        self.text = text

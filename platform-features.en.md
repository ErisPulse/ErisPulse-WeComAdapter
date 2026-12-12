[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# WeCom Platform Features

WeComAdapter is an adapter built on the WeCom self-built app API. It receives messages via callback, sends proactively through the app message API, and provides contacts and message card capabilities.

---

## Document Info

- Module version: 0.1.7
- Maintainer: ErisPulse
- Last updated: 2026-12-11

## Basic Info

- Platform overview: WeCom self-built app bot, suitable for internal notifications, intelligent Q&A, office automation, and similar scenarios
- Adapter name: WeComAdapter
- Platform registration name: `wecom` (alias `wxwork`)
- Multi-account support: multiple enterprises can be configured simultaneously (each account maps to one corpid + app)
- Connection: HTTP callback receive (message receive URL configured in the WeCom admin console) + proactive API sending
- Authentication: corpid + secret exchanged for access_token (auto-refreshed)
- Callback encryption/decryption: Token + EncodingAESKey (official WeCom encryption protocol)
- Session type mapping: app message → `private` (member DM), app group chat → `group`
- Chainable modifier support: supports chainable modifier methods such as `.Reply()`
- OneBot12 compatibility: sending supports OneBot12 standard message segments

## Standardization Alignment (0.1.2)

This version completes the adapter standardization alignment; response structures and error codes follow the API response specification.

### Standard file actions (upload_file / get_file)

- `upload_file`: registers temporary media via `media/upload` and returns `media_id` as `file_id`; the media type is inferred from the `name` extension (image/voice/video, otherwise `file`), and can be specified explicitly with the platform extension parameter `media_type`. WeCom `file` message media is capped at 20MB, and `media_id` is valid for 3 days.
- `get_file`: `file_id` is a `media_id`; bytes are downloaded via `media/get`; only `type=data` is supported (remote media does not yield `url` / `path`, returns `10004`).

### Accounts and multi-account

- `call_api` supports dual-compatible account fields: `account_id` (standard name) / `_account_id` (legacy name); the framework ApiDSL (`Api.Using(...)`) adapts automatically
- **The `Using()` fallback has been fixed for the 6 contacts Api methods (`get_user_info` / `get_department_list` / `get_department_users` / `get_user_by_mobile` / `userid_to_openid` / `openid_to_userid`)**: when the account is omitted, they fall back to the account specified by `Api.Using(...)` instead of being ignored
- `Send` reads `send_context` (event account fallback): when `Send` is called from an event context, it defaults to the originating account

### Standard fields

- **Message events now carry a top-level `message_id`** (taken from the WeCom MsgId, with a uuid fallback when missing)
- **Queries such as `get_user_info` return standardized fields**: `user_id` / `user_name` / `user_displayname`; raw data is kept in `wecom_raw`
- **`get_self_info` now includes `user_displayname`** (`user_id` is the corpid; `user_name` / `user_displayname` are `wecom:{account name}`)
- The Converter reuses the framework `BaseConverter` (common fields id/time/platform/self/wecom_raw are built uniformly by `build_base_event`)

### Error code specification

| retcode | Meaning | Description |
|---------|------|------|
| 0 | Success | — |
| 34100 | Platform failure | WeCom returned failure (errcode != 0); the original response is kept in `wecom_raw` |
| 10003 | Parameter error | Missing or invalid parameters |
| 10004 | Unsupported retrieval form | The form requested by `get_file` is unavailable (remote media cannot provide `url` / `path`; only `data` is supported) |
| 10002 | Unsupported action | `upload_file_fragmented` / `get_file_fragmented` (including stage methods); WeCom message media has no fragmented API, the framework falls back to the `sdk.file` local backend |

## Configuration

```toml
# config.toml
[WeComAdapter.accounts.default]
corpid = "YOUR_CORP_ID"        # Corp ID (required, WeCom admin console - My Enterprise)
secret = "YOUR_APP_SECRET"     # App Secret (required, self-built app details page)
agentid = 1000002              # App AgentId (required, self-built app details page)
callback_enabled = true        # Enable callback receive (default true; when off, only proactive sending remains)
token = "YOUR_CALLBACK_TOKEN"  # Callback verification Token (WeCom admin console receive-message settings)
encoding_aes_key = "YOUR_AES_KEY_43CHARS"  # Callback encryption key (43 chars)
callback_path = "/wecom/{account}"         # Callback path, supports the {account} placeholder
enabled = true
```

**Configuration fields (per account):**

| Field | Type | Required | Description |
|------|------|------|------|
| `corpid` | string | Yes | Corp ID |
| `secret` | string | Yes | App Secret |
| `agentid` | int | Recommended | App AgentID |
| `callback_enabled` | bool | No | Callback receive switch (on by default) |
| `token` | string | No | Callback verification Token |
| `encoding_aes_key` | string | No | Callback encryption key (43 chars) |
| `callback_path` | string | No | Callback path, supports the `{account}` placeholder |
| `enabled` | bool | No | Whether enabled (default true) |

- `corpid` / `secret` / `agentid`: obtained from the self-built app page in the [WeCom admin console](https://work.weixin.qq.com) (the first two are required)
- `callback_enabled`: callback receive switch (on by default). **When off, the adapter skips callback route registration and keeps only proactive sending**; callback-related fields are hidden in the panel accordingly
- `token` / `encoding_aes_key`: callback message verification and encryption/decryption; must match the "Receive Messages" settings in the WeCom admin console
- `callback_path`: callback receive path (default `/wecom/{account name}`); the WeCom admin console requires the full URL: `http(s)://your address:port/wecom/<account name>`

**Prerequisites for receiving messages**: WeCom admin console → self-built app → "Receive Messages" → set up API receive; fill in the full callback URL above, with Token and EncodingAESKey matching the configuration. **Note**: WeCom requires the callback URL to be publicly reachable (a reverse proxy is recommended).

**API environment**:
- API base address: `https://qyapi.weixin.qq.com/cgi-bin`
- access_token is obtained, cached, and refreshed automatically; no manual management needed

## Supported Send Message Types

All send methods use chainable syntax, for example:

```python
from ErisPulse import sdk
wecom = sdk.adapter.get("wecom")

# Basic messages (target_type: "user"=member, "group"=app group chat)
await wecom.Send.To("user", "zhangsan").Text("Hello")
await wecom.Send.To("group", "group_chat_id").Markdown("**bold** notice")

# Media (local path / bytes / URL; temporary media is uploaded automatically before sending)
await wecom.Send.To("user", "zhangsan").Image("banner.png")
await wecom.Send.To("user", "zhangsan").Voice("voice.amr")
await wecom.Send.To("user", "zhangsan").Video("demo.mp4")
await wecom.Send.To("user", "zhangsan").File("report.pdf")

# News and cards
await wecom.Send.To("user", "zhangsan").News([
    {"title": "Title", "description": "Summary", "url": "https://...", "picurl": "https://.../img.png"},
])  # Up to 8 articles

await wecom.Send.To("user", "zhangsan").TextCard(
    title="Approval reminder",
    description="You have a pending approval",
    url="https://oa.example.com/approval/1",
    btntxt="Handle it",
)

await wecom.Send.To("user", "zhangsan").TemplateCard(
    card_type="text_notice",  # WeCom card type; remaining parameters are passed through per the official card JSON
    source={"icon_url": "...", "desc": "OA"},
    main_title={"title": "Meeting reminder"},
)

# Passive reply: event.reply() on a received message replies directly to the originating user

# Multi-account: send via a specific account
await wecom.Send.To("user", "UserID", account_id="app2").Text("Sent via app2")
```

### Basic send methods

| Method | Description | Parameters |
|------|------|------|
| `.Text(text)` | Send a plain text message | `text: str` |
| `.Markdown(content)` | Send a Markdown message (supported by app messages) | `content: str` |

### Media send methods

Media methods accept two input kinds: `bytes` (uploaded automatically to obtain a media_id) and `str` (an already-uploaded media_id, or a path/URL):

| Method | Description |
|------|------|
| `.Image(file, filename)` | Send an image |
| `.Voice(file, filename)` | Send voice (AMR format required, WeCom restriction) |
| `.Audio(file, filename)` | Alias of Voice |
| `.Video(file, filename)` | Send a video |
| `.File(file, filename)` | Send a file |

### Rich text card methods

| Method | Description |
|------|------|
| `.News(articles)` | Send a news message (up to 8 articles) |
| `.TextCard(title, description, url, btntxt)` | Send a text card |
| `.TextCardMiniProgram(**kwargs)` | Send a mini program notice card |
| `.TemplateCard(card_type, **kwargs)` | Send a template card |

### Raw message sending

- `.Raw_ob12(message: List[Dict])`: send a message in OneBot12 standard format

### Chainable modifier methods

| Method | Description |
|------|------|
| `.At(user_id)` | @ a specific user (implemented by the framework SendDSL base class) |
| `.AtAll()` | @ all members (implemented by the framework SendDSL base class) |
| `.Reply(message_id)` | Reply to a specific message (implemented by the framework SendDSL base class) |

### Send target mapping

| OB12 target_type | WeCom target field | API |
|---|---|---|
| `user` / `private` | `touser` | `message/send` |
| `group` | `chatid` | `appchat/send` |

## Standard API Actions

```python
info = await wecom.Api.get_self_info()          # App info (corpid/agentid)
status = await wecom.Api.get_status()           # Running status
ver = await wecom.Api.get_version()             # Adapter version

# Contacts (access_token injected automatically; Using() fallback effective since 0.1.2)
user = await wecom.Api.get_user_info("zhangsan")            # Member details (name/department/position/avatar)
depts = await wecom.Api.get_department_list(0)              # Department list (0=root department)
members = await wecom.Api.get_department_users(2)           # Department member list
uid = await wecom.Api.get_user_by_mobile("13800000000")     # Look up userid by mobile number
openid = await wecom.Api.userid_to_openid("zhangsan")       # userid → openid (red packets / external payments)
userid = await wecom.Api.openid_to_userid("oXXXX")          # openid → userid

# Multi-account: specify an enterprise account
result = await wecom.Api.Using("corp2").get_user_info("lisi")

# Direct call to any WeCom API (endpoint relative to cgi-bin, access_token attached automatically)
result = await wecom.Api.call("message/send", touser="zhangsan", msgtype="text", agentid=1000002, text={"content": "hi"})
```

### Action declaration (get_supported_actions)

`Api.get_supported_actions()` and `call_api("get_supported_actions")` are answered locally (the call_api of the meta actions `get_status` / `get_version` is also answered locally without obtaining an access_token); data is a sorted array of action names, listing the actions with local implementations on the adapter side:

| Action | Type | Semantics | Required conditions |
|------|------|------|----------|
| `get_self_info` | Standard | App info (corpid/agentid) | None |
| `get_user_info` | Standard | Member details (user/get, standardized user_id/user_name/user_displayname) | `user_id` |
| `get_department_list` | Contacts extension | Department list (department/list) | `department_id` optional (0=root department) |
| `get_department_users` | Contacts extension | Department member list (user/simplelist) | `department_id`; `fetch_child` optional |
| `get_user_by_mobile` | Contacts extension | Look up userid by mobile (user/get_userid) | `mobile` |
| `userid_to_openid` | Contacts extension | userid → openid (user/convert_to_openid) | `user_id` |
| `openid_to_userid` | Contacts extension | openid → userid (user/convert_to_userid) | `openid` |
| `upload_file` | Standard | media/upload temporary media, file_id=media_id | `type`/`name` + source parameters |
| `get_file` | Standard | media/get byte download (type=data only) | `file_id` (media_id) |
| `get_status` / `get_version` / `get_supported_actions` | Meta | Local status/version/action declaration | None |

Unsupported behavior and passthrough semantics:

- Fragmented actions (`upload_file_fragmented` / `get_file_fragmented`, including stage methods) return `10002` and are not listed in the declaration
- Other WeCom API paths are passed through via `call_api` (access_token injected automatically) and are not listed in the declaration; unimplemented standard action names fall into path passthrough and return the platform error code `34100` (not 10002)
- `send_message` is sent via the Send DSL (message/send, appchat/send) and is not in the call_api action declaration
- Contacts extension actions are only available when `platform == "wecom"`; when the account is omitted, they fall back to the account specified by `Api.Using(...)`

## Platform-Specific Event Types

Check `platform == "wecom"` before using these platform features. WeCom event conversion follows the OneBot12 standard while providing platform extensions via the `wecom_` prefix.

### Message event detail_type mapping

Messages received by the WeCom app are uniformly mapped to `private` (DM):

| WeCom message | OneBot12 type / detail_type |
|---|---|
| `text` | `message` / `private` |
| `image` | `message` / `private` |
| `voice` | `message` / `private` |
| `video` / `shortvideo` | `message` / `private` |
| `location` | `message` / `private` |
| `link` | `message` / `private` |

### Platform-specific event types (notice)

| detail_type | Description |
|---|---|
| `wecom_subscribe` | User follows / enters the app (subscribe / enter_agent) |
| `wecom_unsubscribe` | User unfollows |
| `wecom_location_report` | Geographic location report |
| `wecom_menu_click` | Menu click jump event (click) |
| `wecom_menu_view` | Menu link jump (view) |
| `wecom_scancode` | Scan-code push event |
| `wecom_menu_photo` | Photo / album event |

> Report events (subscribe / menu click, etc.) are converted into `request` / `notice` events.

### Standard message segment types

Converted message segments use the OneBot12 standard format:

| Segment type | Description | data fields |
|---|---|---|
| `text` | Plain text | `text` |
| `image` | Image | `file` (PicUrl or MediaId), `url` |
| `audio` | Voice | `file` (MediaId) |
| `video` | Video | `file` (MediaId), `thumbnail` |
| `location` | Location | `latitude`, `longitude`, `title` |
| `file` | File/link | `file`, `filename`, `url` |

### Platform extension message segments

Extension segments marked with the `wecom_` prefix (send direction):

| Segment type | Description | data fields |
|---|---|---|
| `wecom_markdown` | Markdown message | `content` |
| `wecom_news` | News message | `articles` (list) |
| `wecom_textcard` | Text card | `title`, `description`, `url`, `btntxt` |
| `wecom_miniprogram_notice` | Mini program notice | Native fields passed through |
| `wecom_template_card` | Template card | `card_type` + native fields |

### Event examples

#### Text message

```python
{
  "id": "1234567890123456",
  "time": 1348831860,
  "type": "message",
  "detail_type": "private",
  "platform": "wecom",
  "self": {"platform": "wecom", "user_id": "Corpid"},
  "message_id": "1234567890123456",
  "user_id": "UserID",
  "user_nickname": "UserID",
  "message": [{"type": "text", "data": {"text": "message content"}}],
  "alt_message": "message content",
  "wecom_raw": {"MsgType": "text", "Content": "message content", "...": "..."},
  "wecom_raw_type": "text",
  "wecom_agentid": "1000002",
  "wecom_corpid": "Corpid",
  "wecom_msg_id": "1234567890123456"
}
```

> **0.1.2 change**: message events now carry a top-level `message_id` (taken from the WeCom MsgId, with a uuid fallback when missing).

#### Menu click event

```python
{
  "type": "notice",
  "detail_type": "wecom_menu_click",
  "platform": "wecom",
  "user_id": "UserID",
  "wecom_event_key": "menu_key_1",
  "wecom_raw_type": "event"
}
```

## Event Mixin Extension Methods

The adapter registers the following platform-specific methods, available only when `platform == "wecom"`:

| Method | Return type | Description |
|------|----------|------|
| `get_user_id()` | `str` | Get the sender's UserID |
| `get_msg_type()` | `str` | Get the WeCom message type (text/image/...) |
| `get_content()` | `str` | Get the plain text content of the message |
| `get_agentid()` | `str` | Get the app AgentID |
| `get_corpid()` | `str` | Get the enterprise Corpid |
| `get_msg_id()` | `str` | Get the message MsgId |
| `get_raw_xml()` | `str` | Get the decrypted original XML |
| `get_raw()` | `dict` | Get the parsed raw data dict |
| `get_event_key()` | `str` | Get the EventKey of a menu event |
| `get_media_id()` | `str` | Get the MediaId of a media message |

### Usage example

```python
from ErisPulse.Core.Event import message, notice

@message.on_message()
async def handle_message(event):
    if event.get("platform") != "wecom":
        return

    msg_type = event.get_msg_type()
    user_id = event.get_user_id()
    content = event.get_content()

    if msg_type == "text":
        await event.reply(f"Received: {content}")

@notice.on_notice()
async def handle_notice(event):
    if event.get("platform") != "wecom":
        return

    if event.get("detail_type") == "wecom_menu_click":
        key = event.get_event_key()
        await event.reply(f"You clicked the menu: {key}")
```

## Extension Field Notes

- All platform-specific fields are marked with the `wecom_` prefix
- Raw data is kept in the `wecom_raw` field (parsed dict)
- The decrypted original XML is kept in the `wecom_raw_xml` field
- The original event type is kept in the `wecom_raw_type` field
- `wecom_corpid`: enterprise ID
- `wecom_agentid`: app AgentID
- `wecom_msg_id`: WeCom message ID

## Authentication and Encryption

### access_token management

- Each account caches its access_token independently
- Valid for 7200 seconds, refreshed automatically 5 minutes before expiry
- When the token becomes invalid (errcode 40014/42001), the cache is cleared automatically and the request retried

### Message encryption/decryption

- Algorithm: AES-256-CBC (PKCS7 padding)
- Key: `base64decode(EncodingAESKey + "=")` (32 bytes)
- IV: first 16 bytes of the key
- Signature: `sha1("".join(sorted([token, timestamp, nonce, encrypt])))`
- Dependency: `cryptography`

## Notes

1. **The callback URL must be publicly reachable**: use an intranet tunnel for local development; in production, an Nginx reverse proxy to the ErisPulse router port is recommended
2. **Proactive sending frequency**: subject to WeCom app message API limits (the daily quota per app depends on enterprise size); for broadcast scenarios use `TaskCard`/`TemplateCard` combined with tags
3. **access_token validity**: the adapter refreshes automatically; when deploying multiple instances with the same corpid+secret, mind the official token mutual-kick limit (a single instance sending and receiving is recommended)
4. **Media files**: Voice requires AMR format (WeCom restriction); large files go through the temporary media API (handled automatically by the adapter)
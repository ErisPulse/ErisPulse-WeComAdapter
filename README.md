[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-WeComAdapter" />

# ErisPulse-WeComAdapter

**ErisPulse adapter for WeCom — callback receive, app messages & contacts API**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## Features

- **Multi-account support**: each account maps to one WeCom self-built app, with an independent access_token cache
- **Passive webhook receive**: automatically registers the callback route and handles URL verification and message push
- **Message encryption/decryption**: WeCom AES-256-CBC encryption/decryption and signature verification based on the `cryptography` library
- **Rich message types**: text, Markdown, image, voice, video, file, news, text card, template card
- **OneBot12 standard**: events follow the OneBot12 specification; platform extension fields are prefixed with `wecom_`

## Installation

```bash
epsdk install WeComAdapter
```

## Configuration

Add to `config/config.toml`:

```toml
[WeComAdapter.accounts.default]
corpid = "your corp ID"
secret = "your app Secret"
agentid = 1000002
token = "callback verification Token"
encoding_aes_key = "callback encryption key (43 chars)"
callback_path = "/wecom/default"
enabled = true

# Multi-account example
[WeComAdapter.accounts.app2]
corpid = "your corp ID"
secret = "another app's Secret"
agentid = 1000003
token = "callback verification Token"
encoding_aes_key = "callback encryption key (43 chars)"
callback_path = "/wecom/app2"
enabled = true
```

### Configuration fields

| Field | Type | Required | Description |
|------|------|------|------|
| `corpid` | string | Yes | Corp ID (Corpid) |
| `secret` | string | Yes | App Secret |
| `agentid` | int | No | App AgentID (used when sending messages) |
| `token` | string | No | Callback verification Token (set in the WeCom admin console) |
| `encoding_aes_key` | string | No | Callback encryption key EncodingAESKey (43 chars) |
| `callback_path` | string | No | Callback receive path; supports the `{account}` placeholder (default `/wecom/{account}`) |
| `enabled` | bool | No | Whether enabled (default true) |
| `bot_id` | string | No | Taken from corpid automatically; no manual value needed |

### Callback URL configuration

In the WeCom admin console under "Self-built App → Receive Messages → Set up API receive", set the URL to:

```
http(s)://<your server address>:<port>/wecom/<account name>
```

and fill in the matching Token and EncodingAESKey. The adapter handles URL verification (GET) and message push (POST) automatically.

## Quick start

```python
from ErisPulse import sdk
from ErisPulse.Core.Event import command, message

@command("hello")
async def hello_handler(event):
    await event.reply("Hello from WeCom!")

async def main():
    await sdk.run(keep_running=True)

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
```

## Sending messages

All send methods are invoked through the chainable DSL:

```python
wecom = sdk.adapter.get("wecom")

# Text message (DM to a user)
await wecom.Send.To("user", "UserID1").Text("Hello World!")

# Markdown message
await wecom.Send.To("user", "UserID1").Markdown("**bold** message")

# Send to a group chat (app group chat)
await wecom.Send.To("group", "ChatID").Text("group message")

# Image (accepts a media_id or bytes upload)
await wecom.Send.To("user", "UserID1").Image("media_id")
await wecom.Send.To("user", "UserID1").Image(image_bytes, filename="pic.png")

# News message
await wecom.Send.To("user", "UserID1").News([
    {"title": "Title", "description": "Description", "url": "https://example.com", "picurl": "https://example.com/img.jpg"},
])

# Text card
await wecom.Send.To("user", "UserID1").TextCard(
    title="Card title", description="Card description",
    url="https://example.com", btn_txt="Click to view"
)

# File / voice / video
await wecom.Send.To("user", "UserID1").File(file_bytes, filename="doc.pdf")
await wecom.Send.To("user", "UserID1").Voice(voice_bytes)
await wecom.Send.To("user", "UserID1").Video(video_bytes)

# Template card
await wecom.Send.To("user", "UserID1").TemplateCard(
    card_type="text_notice",
    main_title={"title": "Welcome"},
    emphasis_content={"title": "100", "desc": "Processed"},
    sub_title_text="This is a template card",
)

# OneBot12 composite message
ob12_message = [
    {"type": "text", "data": {"text": "Hello!"}},
    {"type": "reply", "data": {"message_id": "12345"}},
]
await wecom.Send.To("user", "UserID1").Raw_ob12(ob12_message)

# Multi-account: send via a specific account
await wecom.Send.To("user", "UserID1", account_id="app2").Text("Sent via app2")
```

### Send target mapping

| OB12 target_type | WeCom target | API |
|---|---|---|
| `user` / `private` | `touser` (user message) | `message/send` |
| `group` | `chatid` (app group chat) | `appchat/send` |

## Dependencies

- `cryptography`: used for AES-256-CBC message encryption/decryption

## License

MIT License
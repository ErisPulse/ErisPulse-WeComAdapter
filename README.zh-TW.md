[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-WeComAdapter" />

# ErisPulse-WeComAdapter

**ErisPulse 企業微信適配器 — 回呼接收、應用訊息與通訊錄 API**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## 特性

- **多帳戶支援**：每個帳戶對應一個企業微信自建應用，獨立 access_token 快取
- **Webhook 被動接收**：自動註冊回呼路由，處理 URL 驗證與訊息推送
- **訊息加解密**：基於 `cryptography` 庫實現企業微信 AES-256-CBC 加解密與簽名驗證
- **豐富訊息類型**：文本、Markdown、圖片、語音、視訊、文件、圖文、文本卡片、範本卡片
- **OneBot12 標準**：事件遵循 OneBot12 規範，平台擴展欄位以 `wecom_` 前綴標識

## 安裝

```bash
epsdk install WeComAdapter
```

## 配置

在 `config/config.toml` 中添加：

```toml
[WeComAdapter.accounts.default]
corpid = "你的企業ID"
secret = "你的應用Secret"
agentid = 1000002
token = "回呼驗證Token"
encoding_aes_key = "回呼加解密金鑰（43位）"
callback_path = "/wecom/default"
enabled = true

# 多帳戶範例
[WeComAdapter.accounts.app2]
corpid = "你的企業ID"
secret = "另一個應用的Secret"
agentid = 1000003
token = "回呼驗證Token"
encoding_aes_key = "回呼加解密金鑰（43位）"
callback_path = "/wecom/app2"
enabled = true
```

### 配置欄位

| 欄位 | 類型 | 必填 | 說明 |
|------|------|------|------|
| `corpid` | string | 是 | 企業ID（Corpid） |
| `secret` | string | 是 | 應用 Secret |
| `agentid` | int | 否 | 應用 AgentID（發送訊息時使用） |
| `token` | string | 否 | 回呼驗證 Token（企業微信後臺設定） |
| `encoding_aes_key` | string | 否 | 回呼加解密金鑰 EncodingAESKey（43位） |
| `callback_path` | string | 否 | 回呼接收路徑，支援 `{account}` 佔位符（預設 `/wecom/{account}`） |
| `enabled` | bool | 否 | 是否啟用（預設 true） |
| `bot_id` | string | 否 | 自動取 corpid，無需手動填寫 |

### 回呼位址配置

在企業微信管理後臺「自建應用 → 接收訊息 → 設定API接收」中，將 URL 填為：

```
http(s)://<你的伺服器位址>:<端口>/wecom/<帳戶名>
```

並填入對應的 Token 和 EncodingAESKey。適配器會自動處理 URL 驗證（GET）和訊息推送（POST）。

## 快速開始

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

## 訊息發送

所有發送方法透過鏈式 DSL 呼叫：

```python
wecom = sdk.adapter.get("wecom")

# 文本訊息（私信用戶）
await wecom.Send.To("user", "UserID1").Text("Hello World!")

# Markdown 訊息
await wecom.Send.To("user", "UserID1").Markdown("**加粗** 訊息")

# 發送到群聊（應用群聊）
await wecom.Send.To("group", "ChatID").Text("群訊息")

# 圖片（支援 media_id 或 bytes 上傳）
await wecom.Send.To("user", "UserID1").Image("media_id")
await wecom.Send.To("user", "UserID1").Image(image_bytes, filename="pic.png")

# 圖文訊息
await wecom.Send.To("user", "UserID1").News([
    {"title": "標題", "description": "描述", "url": "https://example.com", "picurl": "https://example.com/img.jpg"},
])

# 文本卡片
await wecom.Send.To("user", "UserID1").TextCard(
    title="卡片標題", description="卡片描述",
    url="https://example.com", btn_txt="點擊查看"
)

# 文件 / 語音 / 視訊
await wecom.Send.To("user", "UserID1").File(file_bytes, filename="doc.pdf")
await wecom.Send.To("user", "UserID1").Voice(voice_bytes)
await wecom.Send.To("user", "UserID1").Video(video_bytes)

# 範本卡片
await wecom.Send.To("user", "UserID1").TemplateCard(
    card_type="text_notice",
    main_title={"title": "歡迎使用"},
    emphasis_content={"title": "100", "desc": "處理量"},
    sub_title_text="這是一條範本卡片",
)

# OneBot12 組合訊息
ob12_message = [
    {"type": "text", "data": {"text": "你好！"}},
    {"type": "reply", "data": {"message_id": "12345"}},
]
await wecom.Send.To("user", "UserID1").Raw_ob12(ob12_message)

# 多帳戶指定帳戶發送
await wecom.Send.To("user", "UserID1", account_id="app2").Text("透過 app2 發送")
```

### 發送目標映射

| OB12 target_type | 企業微信目標 | 介面 |
|---|---|---|
| `user` / `private` | `touser`（用戶訊息） | `message/send` |
| `group` | `chatid`（應用群聊） | `appchat/send` |

## 依賴

- `cryptography`：用於 AES-256-CBC 訊息加解密

## 許可證

MIT License

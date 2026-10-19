[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-WeComAdapter" />

# ErisPulse-WeComAdapter

**ErisPulse 企業微信（WeCom）アダプター — コールバック受信、アプリメッセージと連絡先 API**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## 特徴

- **マルチアカウント対応**：各アカウントは企業微信の自社構築アプリ 1 つに対応し、独立した access_token キャッシュを持つ
- **Webhook パッシブ受信**：コールバックルートを自動登録し、URL 検証とメッセージプッシュを処理する
- **メッセージの暗号化・復号**：`cryptography` ライブラリにより企業微信の AES-256-CBC 暗号化・復号と署名検証を実装
- **豊富なメッセージタイプ**：テキスト、Markdown、画像、音声、動画、ファイル、ニュース（記事）、テキストカード、テンプレートカード
- **OneBot12 標準**：イベントは OneBot12 仕様に準拠し、プラットフォーム拡張フィールドは `wecom_` プレフィックスで識別

## インストール

```bash
epsdk install WeComAdapter
```

## 設定

`config/config.toml` に追加する：

```toml
[WeComAdapter.accounts.default]
corpid = "あなたの企業ID"
secret = "あなたのアプリSecret"
agentid = 1000002
token = "コールバック検証Token"
encoding_aes_key = "コールバック暗号化キー（43文字）"
callback_path = "/wecom/default"
enabled = true

# マルチアカウント例
[WeComAdapter.accounts.app2]
corpid = "あなたの企業ID"
secret = "別のアプリのSecret"
agentid = 1000003
token = "コールバック検証Token"
encoding_aes_key = "コールバック暗号化キー（43文字）"
callback_path = "/wecom/app2"
enabled = true
```

### 設定フィールド

| フィールド | 型 | 必須 | 説明 |
|------|------|------|------|
| `corpid` | string | はい | 企業ID（Corpid） |
| `secret` | string | はい | アプリ Secret |
| `agentid` | int | いいえ | アプリ AgentID（メッセージ送信時に使用） |
| `token` | string | いいえ | コールバック検証 Token（企業微信管理画面で設定） |
| `encoding_aes_key` | string | いいえ | コールバック暗号化キー EncodingAESKey（43文字） |
| `callback_path` | string | いいえ | コールバック受信パス。`{account}` プレースホルダー対応（デフォルト `/wecom/{account}`） |
| `enabled` | bool | いいえ | 有効にするか（デフォルト true） |
| `bot_id` | string | いいえ | corpid から自動取得されるため手動入力不要 |

### コールバック URL の設定

企業微信管理画面の「自社構築アプリ → メッセージ受信 → API 受信の設定」で、URL を次のように設定する：

```
http(s)://<あなたのサーバーアドレス>:<ポート>/wecom/<アカウント名>
```

対応する Token と EncodingAESKey も入力する。アダプターが URL 検証（GET）とメッセージプッシュ（POST）を自動処理する。

## クイックスタート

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

## メッセージ送信

すべての送信メソッドはチェーン可能な DSL で呼び出す：

```python
wecom = sdk.adapter.get("wecom")

# テキストメッセージ（ユーザーへのDM）
await wecom.Send.To("user", "UserID1").Text("Hello World!")

# Markdown メッセージ
await wecom.Send.To("user", "UserID1").Markdown("**太字** メッセージ")

# グループチャット（アプリグループチャット）へ送信
await wecom.Send.To("group", "ChatID").Text("グループメッセージ")

# 画像（media_id または bytes アップロードに対応）
await wecom.Send.To("user", "UserID1").Image("media_id")
await wecom.Send.To("user", "UserID1").Image(image_bytes, filename="pic.png")

# ニュース（記事）メッセージ
await wecom.Send.To("user", "UserID1").News([
    {"title": "タイトル", "description": "説明", "url": "https://example.com", "picurl": "https://example.com/img.jpg"},
])

# テキストカード
await wecom.Send.To("user", "UserID1").TextCard(
    title="カードタイトル", description="カード説明",
    url="https://example.com", btn_txt="クリックして表示"
)

# ファイル / 音声 / 動画
await wecom.Send.To("user", "UserID1").File(file_bytes, filename="doc.pdf")
await wecom.Send.To("user", "UserID1").Voice(voice_bytes)
await wecom.Send.To("user", "UserID1").Video(video_bytes)

# テンプレートカード
await wecom.Send.To("user", "UserID1").TemplateCard(
    card_type="text_notice",
    main_title={"title": "ようこそ"},
    emphasis_content={"title": "100", "desc": "処理件数"},
    sub_title_text="これはテンプレートカードです",
)

# OneBot12 複合メッセージ
ob12_message = [
    {"type": "text", "data": {"text": "こんにちは！"}},
    {"type": "reply", "data": {"message_id": "12345"}},
]
await wecom.Send.To("user", "UserID1").Raw_ob12(ob12_message)

# マルチアカウント：アカウントを指定して送信
await wecom.Send.To("user", "UserID1", account_id="app2").Text("app2 経由で送信")
```

### 送信ターゲットマッピング

| OB12 target_type | 企業微信ターゲット | API |
|---|---|---|
| `user` / `private` | `touser`（ユーザーメッセージ） | `message/send` |
| `group` | `chatid`（アプリグループチャット） | `appchat/send` |

## 依存関係

- `cryptography`：AES-256-CBC メッセージ暗号化・復号に使用

## ライセンス

MIT License
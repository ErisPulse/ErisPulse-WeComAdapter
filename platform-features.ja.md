[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# 企業微信（WeCom）プラットフォーム機能ドキュメント

WeComAdapter は企業微信の自社構築アプリ API を基盤としたアダプターで、コールバックによるメッセージ受信、アプリメッセージ API による能動送信、連絡先とメッセージカード機能を提供する。

---

## ドキュメント情報

- 対応モジュールバージョン: 0.1.7
- メンテナー: ErisPulse
- 最終更新: 2026-12-11

## 基本情報

- プラットフォーム概要：企業微信の自社構築アプリボット。企業内通知、インテリジェント Q&A、オフィス自動化などのシナリオに適する
- アダプター名：WeComAdapter
- プラットフォーム登録名：`wecom`（別名 `wxwork`）
- マルチアカウント対応：複数の企業を同時に設定可能（各アカウントは 1 つの corpid + アプリに対応）
- 接続方式：HTTP コールバック受信（企業微信管理画面でメッセージ受信 URL を設定）+ 能動 API 送信
- 認証方式：corpid + secret で access_token を取得（自動更新）
- コールバック暗号化・復号：Token + EncodingAESKey（企業微信公式の暗号化・復号プロトコル）
- セッションタイプマッピング：アプリメッセージ → `private`（メンバーへのDM）、アプリグループチャット → `group`
- チェーン修飾対応：`.Reply()` などのチェーン修飾メソッドに対応
- OneBot12 互換：送信は OneBot12 標準メッセージセグメントに対応

## 標準化アラインメント（0.1.2）

本バージョンでアダプターの標準化アラインメントを完了し、レスポンス構造とエラーコードは API レスポンス仕様に準拠する。

### 標準ファイルアクション（upload_file / get_file）

- `upload_file`：`media/upload` で一時素材を登録し、`media_id` を `file_id` として返す。素材タイプは `name` の拡張子から推定され（画像/音声/動画、それ以外は `file`）、プラットフォーム拡張パラメーター `media_type` で明示指定も可能。企業微信の `file` メッセージ素材は上限 20MB、`media_id` の有効期間は 3 日間。
- `get_file`：`file_id` は `media_id` であり、`media/get` でバイト列をダウンロードする。`type=data` のみ対応（リモート素材は `url` / `path` を生成せず、`10004` を返す）。

### アカウントとマルチアカウント

- `call_api` はアカウントフィールドの二重互換に対応：`account_id`（標準名）/ `_account_id`（旧名）。フレームワーク ApiDSL（`Api.Using(...)`）が自動適応する
- **連絡先 Api の 6 メソッド（`get_user_info` / `get_department_list` / `get_department_users` / `get_user_by_mobile` / `userid_to_openid` / `openid_to_userid`）の `Using()` フォールバックを修正済み**：アカウント省略時は `Api.Using(...)` で指定したアカウントにフォールバックし、無視されなくなった
- `Send` は `send_context` を読み取る（イベントアカウントのフォールバック）：イベントコンテキストから `Send` を呼び出すと、デフォルトで送信元アカウントにフォールバックする

### 標準フィールド

- **メッセージイベントにトップレベル `message_id` を補完**（企業微信の MsgId を採用、欠落時は uuid でフォールバック）
- **`get_user_info` などのクエリは標準化フィールドを返す**：`user_id` / `user_name` / `user_displayname`。生データは `wecom_raw` に保持
- **`get_self_info` に `user_displayname` を補完**（`user_id` は corpid、`user_name` / `user_displayname` は `wecom:{アカウント名}`）
- Converter はフレームワークの `BaseConverter` を再利用（共通フィールド id/time/platform/self/wecom_raw は `build_base_event` が統一的に構築）

### エラーコード仕様

| retcode | 意味 | 説明 |
|---------|------|------|
| 0 | 成功 | — |
| 34100 | プラットフォーム失敗 | 企業微信が失敗を返した（errcode != 0）。元のレスポンスは `wecom_raw` に保持 |
| 10003 | パラメーターエラー | パラメーターの欠落または無効 |
| 10004 | 非対応の取得形式 | `get_file` が要求した形式は取得不可（リモート素材は `url` / `path` を提供できず、`data` のみ対応） |
| 10002 | 非対応のアクション | `upload_file_fragmented` / `get_file_fragmented`（段階メソッドを含む）。企業微信のメッセージ素材に分割 API はなく、フレームワークは `sdk.file` ローカルバックエンドにフォールバック |

## 設定説明

```toml
# config.toml
[WeComAdapter.accounts.default]
corpid = "YOUR_CORP_ID"        # 企業 ID（必須、企業微信管理画面-我的企业）
secret = "YOUR_APP_SECRET"     # アプリ Secret（必須、自社構築アプリ詳細ページ）
agentid = 1000002              # アプリ AgentId（必須、自社構築アプリ詳細ページ）
callback_enabled = true        # コールバック受信を有効化（デフォルト true。オフにすると能動送信のみ）
token = "YOUR_CALLBACK_TOKEN"  # コールバック検証 Token（企業微信管理画面のメッセージ受信設定）
encoding_aes_key = "YOUR_AES_KEY_43CHARS"  # コールバック暗号化キー（43 文字）
callback_path = "/wecom/{account}"         # コールバックパス、{account} プレースホルダー対応
enabled = true
```

**設定項目の説明（アカウントごと）：**

| フィールド | 型 | 必須 | 説明 |
|------|------|------|------|
| `corpid` | string | はい | 企業 ID |
| `secret` | string | はい | アプリ Secret |
| `agentid` | int | 推奨 | アプリ AgentID |
| `callback_enabled` | bool | いいえ | コールバック受信スイッチ（デフォルトオン） |
| `token` | string | いいえ | コールバック検証 Token |
| `encoding_aes_key` | string | いいえ | コールバック暗号化キー（43 文字） |
| `callback_path` | string | いいえ | コールバックパス、`{account}` プレースホルダー対応 |
| `enabled` | bool | いいえ | 有効にするか（デフォルト true） |

- `corpid` / `secret` / `agentid`：[企業微信管理画面](https://work.weixin.qq.com)の自社構築アプリページから取得（前の 2 つは必須）
- `callback_enabled`：コールバック受信スイッチ（デフォルトオン）。**オフにするとアダプターはコールバックルート登録をスキップし、能動送信機能のみ保持する**。パネルのコールバック関連フィールドもそれに伴い非表示になる
- `token` / `encoding_aes_key`：コールバックメッセージの検証と暗号化・復号。企業微信管理画面の「メッセージ受信」設定と一致させる
- `callback_path`：コールバック受信パス（デフォルト `/wecom/{アカウント名}`）。企業微信管理画面には完全な URL を設定する必要がある：`http(s)://あなたのアドレス:ポート/wecom/<アカウント名>`

**メッセージ受信の前提条件**：企業微信管理画面 → 自社構築アプリ → 「メッセージ受信」で API 受信を設定し、URL に上記の完全なコールバックアドレスを入力、Token と EncodingAESKey は設定と一致させる。**注意**：企業微信はコールバック URL が公衆ネットワークから到達可能であることを要求する（リバースプロキシの併用を推奨）。

**API 環境**：
- API ベースアドレス：`https://qyapi.weixin.qq.com/cgi-bin`
- access_token は自動取得・キャッシュ・更新され、手動管理は不要

## 対応する送信メッセージタイプ

すべての送信メソッドはチェーン構文で呼び出す。例：

```python
from ErisPulse import sdk
wecom = sdk.adapter.get("wecom")

# 基本メッセージ（target_type: "user"=メンバー "group"=アプリグループチャット）
await wecom.Send.To("user", "zhangsan").Text("こんにちは")
await wecom.Send.To("group", "group_chat_id").Markdown("**太字**通知")

# メディア（ローカルパス / bytes / URL。一時素材を自動アップロードして送信）
await wecom.Send.To("user", "zhangsan").Image("banner.png")
await wecom.Send.To("user", "zhangsan").Voice("voice.amr")
await wecom.Send.To("user", "zhangsan").Video("demo.mp4")
await wecom.Send.To("user", "zhangsan").File("report.pdf")

# ニュース（記事）とカード
await wecom.Send.To("user", "zhangsan").News([
    {"title": "タイトル", "description": "概要", "url": "https://...", "picurl": "https://.../img.png"},
])  # 最大 8 件

await wecom.Send.To("user", "zhangsan").TextCard(
    title="承認リマインダー",
    description="未処理の承認伝票があります",
    url="https://oa.example.com/approval/1",
    btntxt="処理する",
)

await wecom.Send.To("user", "zhangsan").TemplateCard(
    card_type="text_notice",  # 企業微信カードタイプ。残りのパラメーターは公式カード JSON に従い透過
    source={"icon_url": "...", "desc": "OA"},
    main_title={"title": "会議リマインダー"},
)

# パッシブ返信：受信メッセージの event.reply() で送信元ユーザーに直接返信

# マルチアカウント：アカウントを指定して送信
await wecom.Send.To("user", "UserID", account_id="app2").Text("app2 経由で送信")
```

### 基本送信メソッド

| メソッド | 説明 | パラメーター |
|------|------|------|
| `.Text(text)` | プレーンテキストメッセージを送信 | `text: str` |
| `.Markdown(content)` | Markdown メッセージを送信（アプリメッセージが対応） | `content: str` |

### メディア送信メソッド

メディアメソッドは `bytes`（自動アップロードで media_id を取得）と `str`（アップロード済みの media_id、またはパス/URL）の 2 種類の入力に対応：

| メソッド | 説明 |
|------|------|
| `.Image(file, filename)` | 画像を送信 |
| `.Voice(file, filename)` | 音声を送信（AMR 形式必須、企業微信の制限） |
| `.Audio(file, filename)` | Voice の別名 |
| `.Video(file, filename)` | 動画を送信 |
| `.File(file, filename)` | ファイルを送信 |

### リッチテキストカードメソッド

| メソッド | 説明 |
|------|------|
| `.News(articles)` | ニュース（記事）メッセージを送信（最大 8 件） |
| `.TextCard(title, description, url, btntxt)` | テキストカードを送信 |
| `.TextCardMiniProgram(**kwargs)` | ミニプログラム通知カードを送信 |
| `.TemplateCard(card_type, **kwargs)` | テンプレートカードを送信 |

### 生メッセージ送信

- `.Raw_ob12(message: List[Dict])`：OneBot12 標準形式のメッセージを送信

### チェーン修飾メソッド

| メソッド | 説明 |
|------|------|
| `.At(user_id)` | 指定ユーザーを @（フレームワーク SendDSL 基底クラスが実装） |
| `.AtAll()` | 全メンバーを @（フレームワーク SendDSL 基底クラスが実装） |
| `.Reply(message_id)` | 指定メッセージに返信（フレームワーク SendDSL 基底クラスが実装） |

### 送信ターゲットマッピング

| OB12 target_type | 企業微信ターゲットフィールド | API |
|---|---|---|
| `user` / `private` | `touser` | `message/send` |
| `group` | `chatid` | `appchat/send` |

## 標準 API アクション

```python
info = await wecom.Api.get_self_info()          # アプリ情報（corpid/agentid）
status = await wecom.Api.get_status()           # 実行状態
ver = await wecom.Api.get_version()             # アダプターバージョン

# 連絡先（access_token 自動注入。0.1.2 以降 Using() フォールバックが有効）
user = await wecom.Api.get_user_info("zhangsan")            # メンバー詳細（氏名/部門/役職/アバター）
depts = await wecom.Api.get_department_list(0)              # 部門リスト（0=ルート部門）
members = await wecom.Api.get_department_users(2)           # 部門メンバーリスト
uid = await wecom.Api.get_user_by_mobile("13800000000")     # 電話番号で userid を検索
openid = await wecom.Api.userid_to_openid("zhangsan")       # userid → openid（紅包/対外決済）
userid = await wecom.Api.openid_to_userid("oXXXX")          # openid → userid

# マルチアカウント：企業アカウントを指定
result = await wecom.Api.Using("corp2").get_user_info("lisi")

# 任意の企業微信 API を直接呼び出し（endpoint は cgi-bin 相対、access_token 自動付与）
result = await wecom.Api.call("message/send", touser="zhangsan", msgtype="text", agentid=1000002, text={"content": "hi"})
```

### アクション宣言（get_supported_actions）

`Api.get_supported_actions()` と `call_api("get_supported_actions")` はローカルで応答する（メタアクション `get_status` / `get_version` の call_api もローカル応答で、access_token を取得しない）。data はソート済みアクション名配列で、アダプター側にローカル実装のあるアクションを列挙する：

| アクション | タイプ | セマンティクス | 必須条件 |
|------|------|------|----------|
| `get_self_info` | 標準 | アプリ情報（corpid/agentid） | なし |
| `get_user_info` | 標準 | メンバー詳細（user/get、標準化 user_id/user_name/user_displayname） | `user_id` |
| `get_department_list` | 連絡先拡張 | 部門リスト（department/list） | `department_id` 任意（0=ルート部門） |
| `get_department_users` | 連絡先拡張 | 部門メンバーリスト（user/simplelist） | `department_id`。`fetch_child` 任意 |
| `get_user_by_mobile` | 連絡先拡張 | 電話番号で userid を検索（user/get_userid） | `mobile` |
| `userid_to_openid` | 連絡先拡張 | userid → openid（user/convert_to_openid） | `user_id` |
| `openid_to_userid` | 連絡先拡張 | openid → userid（user/convert_to_userid） | `openid` |
| `upload_file` | 標準 | media/upload 一時素材、file_id=media_id | `type`/`name` + ソースパラメーター |
| `get_file` | 標準 | media/get バイトダウンロード（type=data のみ） | `file_id`（media_id） |
| `get_status` / `get_version` / `get_supported_actions` | メタ | ローカル状態/バージョン/アクション宣言 | なし |

非対応動作と透過セマンティクス：

- 分割アクション（`upload_file_fragmented` / `get_file_fragmented`、段階メソッドを含む）は `10002` を返し、宣言に含めない
- その他の企業微信 API パスは `call_api` で透過（access_token 自動注入）し、宣言に含めない。未実装の標準アクション名はパス透過に落ち、プラットフォームエラーコード `34100` を返す（10002 ではない）
- `send_message` は Send DSL（message/send、appchat/send）で送信し、call_api アクション宣言には含めない
- 連絡先拡張アクションは `platform == "wecom"` の場合のみ利用可能。アカウント省略時は `Api.Using(...)` 指定アカウントにフォールバック

## 固有イベントタイプ

本平台の機能を使う前に `platform == "wecom"` の検出が必要。企業微信のイベント変換は OneBot12 標準に準拠しつつ、`wecom_` プレフィックスでプラットフォーム拡張を提供する。

### メッセージイベント detail_type マッピング

企業微信アプリが受信するメッセージは一律 `private`（DM）にマッピングされる：

| 企業微信メッセージ | OneBot12 type / detail_type |
|---|---|
| `text` | `message` / `private` |
| `image` | `message` / `private` |
| `voice` | `message` / `private` |
| `video` / `shortvideo` | `message` / `private` |
| `location` | `message` / `private` |
| `link` | `message` / `private` |

### 固有イベントタイプ（notice）

| detail_type | 説明 |
|---|---|
| `wecom_subscribe` | ユーザーのフォロー / アプリ進入（subscribe / enter_agent） |
| `wecom_unsubscribe` | ユーザーのフォロー解除 |
| `wecom_location_report` | 位置情報の報告 |
| `wecom_menu_click` | メニュークリックジャンプイベント（click） |
| `wecom_menu_view` | メニューリンクジャンプ（view） |
| `wecom_scancode` | スキャンコードプッシュイベント |
| `wecom_menu_photo` | 撮影/アルバムイベント |

> 報告イベント（フォロー/メニュークリックなど）は `request` / `notice` 系イベントに変換される。

### 標準メッセージセグメントタイプ

変換後のメッセージセグメントは OneBot12 標準形式を使用：

| セグメントタイプ | 説明 | data フィールド |
|---|---|---|
| `text` | プレーンテキスト | `text` |
| `image` | 画像 | `file`（PicUrl または MediaId）、`url` |
| `audio` | 音声 | `file`（MediaId） |
| `video` | 動画 | `file`（MediaId）、`thumbnail` |
| `location` | 位置 | `latitude`, `longitude`, `title` |
| `file` | ファイル/リンク | `file`, `filename`, `url` |

### プラットフォーム拡張メッセージセグメント

`wecom_` プレフィックスで識別される拡張セグメント（送信方向）：

| セグメントタイプ | 説明 | data フィールド |
|---|---|---|
| `wecom_markdown` | Markdown メッセージ | `content` |
| `wecom_news` | ニュース（記事）メッセージ | `articles`（list） |
| `wecom_textcard` | テキストカード | `title`, `description`, `url`, `btntxt` |
| `wecom_miniprogram_notice` | ミニプログラム通知 | ネイティブフィールド透過 |
| `wecom_template_card` | テンプレートカード | `card_type` + ネイティブフィールド |

### イベント例

#### テキストメッセージ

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
  "message": [{"type": "text", "data": {"text": "メッセージ内容"}}],
  "alt_message": "メッセージ内容",
  "wecom_raw": {"MsgType": "text", "Content": "メッセージ内容", "...": "..."},
  "wecom_raw_type": "text",
  "wecom_agentid": "1000002",
  "wecom_corpid": "Corpid",
  "wecom_msg_id": "1234567890123456"
}
```

> **0.1.2 の変更**：メッセージイベントにトップレベル `message_id` を補完（企業微信の MsgId を採用、欠落時は uuid でフォールバック）。

#### メニュークリックイベント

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

## Event Mixin 拡張メソッド

アダプターは以下のプラットフォーム固有メソッドを登録しており、`platform == "wecom"` の場合のみ利用可能：

| メソッド | 戻り値型 | 説明 |
|------|----------|------|
| `get_user_id()` | `str` | 送信者の UserID を取得 |
| `get_msg_type()` | `str` | 企業微信メッセージタイプを取得（text/image/...） |
| `get_content()` | `str` | メッセージのプレーンテキスト内容を取得 |
| `get_agentid()` | `str` | アプリ AgentID を取得 |
| `get_corpid()` | `str` | 企業 Corpid を取得 |
| `get_msg_id()` | `str` | メッセージ MsgId を取得 |
| `get_raw_xml()` | `str` | 復号後の元 XML を取得 |
| `get_raw()` | `dict` | パース済みの生データ辞書を取得 |
| `get_event_key()` | `str` | メニューイベントの EventKey を取得 |
| `get_media_id()` | `str` | メディアメッセージの MediaId を取得 |

### 使用例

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
        await event.reply(f"受信: {content}")

@notice.on_notice()
async def handle_notice(event):
    if event.get("platform") != "wecom":
        return

    if event.get("detail_type") == "wecom_menu_click":
        key = event.get_event_key()
        await event.reply(f"メニューをクリックしました: {key}")
```

## 拡張フィールドの説明

- すべての固有フィールドは `wecom_` プレフィックスで識別
- 生データは `wecom_raw` フィールドに保持（パース済みの辞書）
- 復号後の元 XML は `wecom_raw_xml` フィールドに保持
- 元のイベントタイプは `wecom_raw_type` フィールドに保持
- `wecom_corpid`：企業ID
- `wecom_agentid`：アプリ AgentID
- `wecom_msg_id`：企業微信メッセージ ID

## 認証と暗号化・復号

### access_token 管理

- 各アカウントが独立して access_token をキャッシュ
- 有効期間 7200 秒、期限の 5 分前に自動更新
- token 失効時（errcode 40014/42001）はキャッシュを自動クリアして再試行

### メッセージ暗号化・復号

- アルゴリズム：AES-256-CBC（PKCS7 パディング）
- キー：`base64decode(EncodingAESKey + "=")`（32バイト）
- IV：キーの先頭 16 バイト
- 署名：`sha1("".join(sorted([token, timestamp, nonce, encrypt])))`
- 依存ライブラリ：`cryptography`

## 注意事項

1. **コールバック URL は公衆ネットワークから到達可能であること**：ローカル開発はイントラネットトンネルを利用可能。本番では Nginx リバースプロキシから ErisPulse router ポートへの転送を推奨
2. **能動送信の頻度**：企業微信アプリメッセージ API の制限を受ける（アプリあたりの 1 日量は企業規模に依存）。一斉送信シナリオでは `TaskCard`/`TemplateCard` とタグの併用を推奨
3. **access_token の有効性**：アダプターが自動更新。同一 corpid+secret で複数インスタンスをデプロイする場合は公式の token 相互キック制限に注意（1 インスタンスでの送受信を推奨）
4. **メディアファイル**：Voice は AMR 形式必須（企業微信の制限）。大きなファイルは一時素材 API 経由（アダプターが自動処理）
[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# 企業微信（WeCom）平台特性文件

WeComAdapter 是基於企業微信自建應用 API 構建的適配器，透過回呼接收訊息、應用訊息介面主動發送，並提供通訊錄與訊息卡片能力。

---

## 文件資訊

- 對應模組版本: 0.1.7
- 維護者: ErisPulse
- 最後更新: 2026-12-11

## 基本資訊

- 平台簡介：企業微信自建應用機器人，適用於企業內部通知、智能問答、辦公自動化等場景
- 適配器名稱：WeComAdapter
- 平台註冊名：`wecom`（別名 `wxwork`）
- 多帳戶支援：支援同時配置多個企業（每個帳戶對應一個 corpid + 應用）
- 連線方式：HTTP 回呼接收（企業微信後臺配置接收訊息 URL）+ 主動 API 發送
- 認證方式：corpid + secret 換取 access_token（自動刷新）
- 回呼加解密：Token + EncodingAESKey（企業微信官方加解密協定）
- 會話類型映射：應用訊息 → `private`（成員私信），應用群聊 → `group`
- 鏈式修飾支援：支援 `.Reply()` 等鏈式修飾方法
- OneBot12 相容：發送支援 OneBot12 標準訊息段

## 標準化對齊（0.1.2）

本版本完成適配器標準化對齊，響應結構與錯誤碼遵循 API 響應規範。

### 標準文件動作（upload_file / get_file）

- `upload_file`：經 `media/upload` 登記臨時素材，返回 `media_id` 作為 `file_id`；素材類型按 `name` 擴展名推斷（圖片/語音/視訊，其餘為 `file`），可用平台擴展參數 `media_type` 顯式指定。企業微信 `file` 訊息素材上限 20MB，`media_id` 有效期 3 天。
- `get_file`：`file_id` 為 `media_id`，經 `media/get` 下載字節；僅支援 `type=data`（遠程素材不產出 `url` / `path`，返回 `10004`）。

### 帳戶與多帳戶

- `call_api` 支援雙相容帳戶欄位：`account_id`（標準名）/ `_account_id`（舊名），框架 ApiDSL（`Api.Using(...)`）自動適配
- **`get_user_info` 等 6 個通訊錄 Api 方法（`get_user_info` / `get_department_list` / `get_department_users` / `get_user_by_mobile` / `userid_to_openid` / `openid_to_userid`）已修復 `Using()` 兜底**：帳戶缺省時回落到 `Api.Using(...)` 指定的帳戶，不再被忽略
- `Send` 讀取 `send_context`（事件帳戶兜底）：從事件上下文呼叫 `Send` 時預設回落到來源帳戶

### 標準欄位

- **訊息事件補齊頂層 `message_id`**（取企業微信 MsgId，缺失時以 uuid 兜底）
- **`get_user_info` 等查詢返回標準化欄位**：`user_id` / `user_name` / `user_displayname`，原始資料保留在 `wecom_raw`
- **`get_self_info` 補齊 `user_displayname`**（`user_id` 為 corpid，`user_name` / `user_displayname` 為 `wecom:{帳戶名}`）
- Converter 複用框架 `BaseConverter`（公共欄位 id/time/platform/self/wecom_raw 由 `build_base_event` 統一構建）

### 錯誤碼規範

| retcode | 含義 | 說明 |
|---------|------|------|
| 0 | 成功 | — |
| 34100 | 平台失敗 | 企業微信返回失敗（errcode != 0）；原始響應保留在 `wecom_raw` |
| 10003 | 參數錯誤 | 缺少或無效參數 |
| 10004 | 不支援的獲取方式 | `get_file` 請求的形態不可得（遠程素材無法提供 `url` / `path`，僅支援 `data`） |
| 10002 | 不支援的動作 | `upload_file_fragmented` / `get_file_fragmented`（含階段方法）；企業微信訊息素材無分片介面，框架回退 `sdk.file` 本地後端 |

## 配置說明

```toml
# config.toml
[WeComAdapter.accounts.default]
corpid = "YOUR_CORP_ID"        # 企业 ID（必填，企业微信后台-我的企业）
secret = "YOUR_APP_SECRET"     # 应用 Secret（必填，自建应用详情页）
agentid = 1000002              # 应用 AgentId（必填，自建应用详情页）
callback_enabled = true        # 启用回调接收（默认 true；关闭后仅能主动发送）
token = "YOUR_CALLBACK_TOKEN"  # 回调验证 Token（企业微信后台接收消息配置）
encoding_aes_key = "YOUR_AES_KEY_43CHARS"  # 回调加解密密钥（43 位）
callback_path = "/wecom/{account}"         # 回调路径，支持 {account} 占位符
enabled = true
```

**配置項說明（每個帳戶）：**

| 欄位 | 類型 | 必填 | 說明 |
|------|------|------|------|
| `corpid` | string | 是 | 企業 ID |
| `secret` | string | 是 | 應用 Secret |
| `agentid` | int | 建議 | 應用 AgentID |
| `callback_enabled` | bool | 否 | 回呼接收開關（預設開啟） |
| `token` | string | 否 | 回呼驗證 Token |
| `encoding_aes_key` | string | 否 | 回呼加解密金鑰（43 位） |
| `callback_path` | string | 否 | 回呼路徑，支援 `{account}` 佔位符 |
| `enabled` | bool | 否 | 是否啟用（預設 true） |

- `corpid` / `secret` / `agentid`：從[企業微信管理後臺](https://work.weixin.qq.com)的自建應用頁獲取（前兩項必填）
- `callback_enabled`：回呼接收開關（預設開啟）。**關閉後適配器跳過回呼路由註冊，僅保留主動發送能力**；面板中回呼相關欄位隨之隱藏
- `token` / `encoding_aes_key`：回呼訊息驗證與加解密，與企業微信後臺「接收訊息」配置一致
- `callback_path`：回呼接收路徑（預設 `/wecom/{帳戶名}`），企業微信後臺需配置完整 URL：`http(s)://你的位址:端口/wecom/<帳戶名>`

**接收訊息前置條件**：企業微信後臺 → 自建應用 → 「接收訊息」設定 API 接收，URL 填上述完整回呼位址，Token 與 EncodingAESKey 與配置一致。**注意**：企業微信要求回呼 URL 可公網存取（建議搭配反向代理）。

**API 環境**：
- API 基礎位址：`https://qyapi.weixin.qq.com/cgi-bin`
- access_token 自動獲取與快取刷新，無需手動管理

## 支援的訊息發送類型

所有發送方法均透過鏈式語法實現，例如：

```python
from ErisPulse import sdk
wecom = sdk.adapter.get("wecom")

# 基础消息（target_type: "user"=成员 "group"=应用群聊）
await wecom.Send.To("user", "zhangsan").Text("你好")
await wecom.Send.To("group", "group_chat_id").Markdown("**加粗**通知")

# 媒体（本地路径 / bytes / URL；自动上传临时素材后发送）
await wecom.Send.To("user", "zhangsan").Image("banner.png")
await wecom.Send.To("user", "zhangsan").Voice("voice.amr")
await wecom.Send.To("user", "zhangsan").Video("demo.mp4")
await wecom.Send.To("user", "zhangsan").File("report.pdf")

# 图文与卡片
await wecom.Send.To("user", "zhangsan").News([
    {"title": "标题", "description": "摘要", "url": "https://...", "picurl": "https://.../img.png"},
])  # 最多 8 条

await wecom.Send.To("user", "zhangsan").TextCard(
    title="审批提醒",
    description="您有一条待审批单据",
    url="https://oa.example.com/approval/1",
    btntxt="去处理",
)

await wecom.Send.To("user", "zhangsan").TemplateCard(
    card_type="text_notice",  # 企业微信卡片类型，其余参数按官方卡片 JSON 透传
    source={"icon_url": "...", "desc": "OA"},
    main_title={"title": "会议提醒"},
)

# 被动回复：收到消息的 event.reply() 直接回复来源用户

# 多账户指定账户发送
await wecom.Send.To("user", "UserID", account_id="app2").Text("通过 app2 发送")
```

### 基本發送方法

| 方法 | 說明 | 參數 |
|------|------|------|
| `.Text(text)` | 發送純文本訊息 | `text: str` |
| `.Markdown(content)` | 發送 Markdown 訊息（應用訊息支援） | `content: str` |

### 媒體發送方法

媒體方法支援 `bytes`（自動上傳獲取 media_id）和 `str`（已上傳的 media_id 或路徑/URL）兩種輸入：

| 方法 | 說明 |
|------|------|
| `.Image(file, filename)` | 發送圖片 |
| `.Voice(file, filename)` | 發送語音（需 AMR 格式，企業微信限制） |
| `.Audio(file, filename)` | Voice 的別名 |
| `.Video(file, filename)` | 發送視訊 |
| `.File(file, filename)` | 發送文件 |

### 富文本卡片方法

| 方法 | 說明 |
|------|------|
| `.News(articles)` | 發送圖文訊息（最多 8 條） |
| `.TextCard(title, description, url, btntxt)` | 發送文本卡片 |
| `.TextCardMiniProgram(**kwargs)` | 發送小程序通知卡片 |
| `.TemplateCard(card_type, **kwargs)` | 發送範本卡片 |

### 原始訊息發送

- `.Raw_ob12(message: List[Dict])`：發送 OneBot12 標準格式訊息

### 鏈式修飾方法

| 方法 | 說明 |
|------|------|
| `.At(user_id)` | @指定用戶（由框架 SendDSL 基類實現） |
| `.AtAll()` | @全體成員（由框架 SendDSL 基類實現） |
| `.Reply(message_id)` | 回覆指定訊息（由框架 SendDSL 基類實現） |

### 發送目標映射

| OB12 target_type | 企業微信目標欄位 | API 介面 |
|---|---|---|
| `user` / `private` | `touser` | `message/send` |
| `group` | `chatid` | `appchat/send` |

## 標準 API 動作

```python
info = await wecom.Api.get_self_info()          # 应用信息（corpid/agentid）
status = await wecom.Api.get_status()           # 运行状态
ver = await wecom.Api.get_version()             # 适配器版本

# 通讯录（自动注入 access_token；0.1.2 起 Using() 兜底生效）
user = await wecom.Api.get_user_info("zhangsan")            # 成员详情（姓名/部门/职务/头像）
depts = await wecom.Api.get_department_list(0)              # 部门列表（0=根部门）
members = await wecom.Api.get_department_users(2)           # 部门成员列表
uid = await wecom.Api.get_user_by_mobile("13800000000")     # 手机号查 userid
openid = await wecom.Api.userid_to_openid("zhangsan")       # userid → openid（红包/对外支付）
userid = await wecom.Api.openid_to_userid("oXXXX")          # openid → userid

# 多账户：指定企业账户
result = await wecom.Api.Using("corp2").get_user_info("lisi")

# 任意企业微信 API 直调（endpoint 相对 cgi-bin，自动带 access_token）
result = await wecom.Api.call("message/send", touser="zhangsan", msgtype="text", agentid=1000002, text={"content": "hi"})
```

### 動作聲明（get_supported_actions）

`Api.get_supported_actions()` 與 `call_api("get_supported_actions")` 本地應答（元動作 `get_status` / `get_version` 的 call_api 亦本地應答，不獲取 access_token），data 為排序動作名數組，列適配器側有本地實現的動作：

| 動作 | 類型 | 語義 | 必填條件 |
|------|------|------|----------|
| `get_self_info` | 標準 | 應用資訊（corpid/agentid） | 無 |
| `get_user_info` | 標準 | 成員詳情（user/get，標準化 user_id/user_name/user_displayname） | `user_id` |
| `get_department_list` | 通訊錄擴展 | 部門列表（department/list） | `department_id` 可選（0=根部門） |
| `get_department_users` | 通訊錄擴展 | 部門成員列表（user/simplelist） | `department_id`；`fetch_child` 可選 |
| `get_user_by_mobile` | 通訊錄擴展 | 手機號查 userid（user/get_userid） | `mobile` |
| `userid_to_openid` | 通訊錄擴展 | userid → openid（user/convert_to_openid） | `user_id` |
| `openid_to_userid` | 通訊錄擴展 | openid → userid（user/convert_to_userid） | `openid` |
| `upload_file` | 標準 | media/upload 臨時素材，file_id=media_id | `type`/`name` + 來源參數 |
| `get_file` | 標準 | media/get 下載字節（僅 type=data） | `file_id`（media_id） |
| `get_status` / `get_version` / `get_supported_actions` | 元 | 本地狀態/版本/動作聲明 | 無 |

不支援行為與透傳語義：

- 分片動作（`upload_file_fragmented` / `get_file_fragmented` 含階段方法）返回 `10002`，不列入聲明
- 其餘企業微信 API 路徑經 `call_api` 透傳（自動注入 access_token），不列入聲明；未實現的標準動作名掉入路徑透傳，返回平台錯誤碼 `34100`（非 10002）
- `send_message` 經 Send DSL（message/send、appchat/send）發送，不在 call_api 動作聲明內
- 通訊錄擴展動作僅 `platform == "wecom"` 可用；帳戶缺省時回落 `Api.Using(...)` 指定帳戶

## 特有事件類型

需要 `platform == "wecom"` 檢測再使用本平台特性。企業微信事件轉換遵循 OneBot12 標準，同時透過 `wecom_` 前綴提供平台擴展。

### 訊息事件 detail_type 映射

企業微信應用接收的訊息統一映射為 `private`（私信）：

| 企業微信訊息 | OneBot12 type / detail_type |
|---|---|
| `text` | `message` / `private` |
| `image` | `message` / `private` |
| `voice` | `message` / `private` |
| `video` / `shortvideo` | `message` / `private` |
| `location` | `message` / `private` |
| `link` | `message` / `private` |

### 特有事件類型（notice）

| detail_type | 說明 |
|---|---|
| `wecom_subscribe` | 用戶關注 / 進入應用（subscribe / enter_agent） |
| `wecom_unsubscribe` | 用戶取消關注 |
| `wecom_location_report` | 上報地理位置 |
| `wecom_menu_click` | 點擊菜單跳轉事件（click） |
| `wecom_menu_view` | 點擊菜單連結跳轉（view） |
| `wecom_scancode` | 掃碼推事件 |
| `wecom_menu_photo` | 拍照/相冊事件 |

> 上報事件（訂閱/菜單點擊等）轉換為 `request` / `notice` 類事件。

### 標準訊息段類型

轉換後的訊息段使用 OneBot12 標準格式：

| 訊息段類型 | 說明 | data 欄位 |
|---|---|---|
| `text` | 純文本 | `text` |
| `image` | 圖片 | `file`（PicUrl 或 MediaId），`url` |
| `audio` | 語音 | `file`（MediaId） |
| `video` | 視訊 | `file`（MediaId），`thumbnail` |
| `location` | 位置 | `latitude`, `longitude`, `title` |
| `file` | 文件/連結 | `file`, `filename`, `url` |

### 平台擴展訊息段

以 `wecom_` 前綴標識的擴展訊息段（發送方向）：

| 訊息段類型 | 說明 | data 欄位 |
|---|---|---|
| `wecom_markdown` | Markdown 訊息 | `content` |
| `wecom_news` | 圖文訊息 | `articles`（list） |
| `wecom_textcard` | 文本卡片 | `title`, `description`, `url`, `btntxt` |
| `wecom_miniprogram_notice` | 小程序通知 | 原生欄位透傳 |
| `wecom_template_card` | 範本卡片 | `card_type` + 原生欄位 |

### 事件範例

#### 文本訊息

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
  "message": [{"type": "text", "data": {"text": "消息内容"}}],
  "alt_message": "消息内容",
  "wecom_raw": {"MsgType": "text", "Content": "消息内容", "...": "..."},
  "wecom_raw_type": "text",
  "wecom_agentid": "1000002",
  "wecom_corpid": "Corpid",
  "wecom_msg_id": "1234567890123456"
}
```

> **0.1.2 變化**：訊息事件補齊頂層 `message_id`（取企業微信 MsgId，缺失時 uuid 兜底）。

#### 菜單點擊事件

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

## Event Mixin 擴展方法

適配器註冊了以下平台專有方法，僅在 `platform == "wecom"` 時可用：

| 方法 | 返回類型 | 說明 |
|------|----------|------|
| `get_user_id()` | `str` | 獲取發送者 UserID |
| `get_msg_type()` | `str` | 獲取企業微信訊息類型（text/image/...） |
| `get_content()` | `str` | 獲取訊息純文本內容 |
| `get_agentid()` | `str` | 獲取應用 AgentID |
| `get_corpid()` | `str` | 獲取企業 Corpid |
| `get_msg_id()` | `str` | 獲取訊息 MsgId |
| `get_raw_xml()` | `str` | 獲取解密後的原始 XML |
| `get_raw()` | `dict` | 獲取解析後的原始資料字典 |
| `get_event_key()` | `str` | 獲取菜單事件的 EventKey |
| `get_media_id()` | `str` | 獲取媒體訊息的 MediaId |

### 使用範例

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
        await event.reply(f"收到: {content}")

@notice.on_notice()
async def handle_notice(event):
    if event.get("platform") != "wecom":
        return

    if event.get("detail_type") == "wecom_menu_click":
        key = event.get_event_key()
        await event.reply(f"你点击了菜单: {key}")
```

## 擴展欄位說明

- 所有特有欄位均以 `wecom_` 前綴標識
- 保留原始資料在 `wecom_raw` 欄位（解析後的字典）
- 保留解密後原始 XML 在 `wecom_raw_xml` 欄位
- 保留原始事件類型在 `wecom_raw_type` 欄位
- `wecom_corpid`：企業ID
- `wecom_agentid`：應用 AgentID
- `wecom_msg_id`：企業微信訊息 ID

## 認證與加解密

### access_token 管理

- 每個帳戶獨立快取 access_token
- 有效期 7200 秒，提前 5 分鐘自動刷新
- token 失效（errcode 40014/42001）時自動清除快取並重試

### 訊息加解密

- 算法：AES-256-CBC（PKCS7 填充）
- 金鑰：`base64decode(EncodingAESKey + "=")`（32字節）
- IV：金鑰前 16 字節
- 簽名：`sha1("".join(sorted([token, timestamp, nonce, encrypt])))`
- 依賴庫：`cryptography`

## 注意事項

1. **回呼 URL 必須公網可達**：本地開發可用內網穿透；生產建議 Nginx 反代到 ErisPulse router 端口
2. **主動發送頻率**：受企業微信應用訊息介面限制（每應用每日量與企業規模相關），群發場景請用 `TaskCard`/`TemplateCard` 結合標籤
3. **access_token 有效性**：適配器自動刷新；多實例部署同一 corpid+secret 時注意官方 token 互踢限制（建議由一個實例收發為宜）
4. **媒體文件**：Voice 需 AMR 格式（企業微信限制）；大文件走臨時素材介面（適配器自動處理）

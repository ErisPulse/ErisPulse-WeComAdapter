# 更新日志

所有版本更新遵循 [语义化版本控制](https://semver.org/lang/zh-CN/) 规范。

---

## [0.1.8] - 2026-12-11

- 声明 `min_sdk_version = "2.7.1"`：ErisPulse 低于该版本时加载期报错并跳过本适配器。

## [0.1.7] - 2026/12/11

- 动作声明与实现对齐：`get_supported_actions` 补齐已实现的通讯录扩展（部门列表/部门成员/手机号查 userid/openid 互转）与文件动作（upload_file/get_file），元动作 call_api 本地应答（不获取 access_token）；platform-features.md 同步声明口径与透传语义。

## [0.1.6] - 2026-12-11

- 清除静默吞异常：access_token 刷新网络/平台错误、wxwork 别名注册、框架版本检测、query 参数读取、裸 base64 媒体解码、回调 XML 解析与关闭期路由注销/disconnect 事件/事件方法注销等路径分级留痕（带账户上下文，不记 gettoken URL/响应体/报文），坏 XML 与解码失败软降级；素材上传与常规 API 请求超时集中为常量 `UPLOAD_TIMEOUT_SECS`/`API_TIMEOUT_SECS`（行为不变）。

## [0.1.5] - 2026/12/11

### 修复

- access_token 刷新加账户级 `asyncio.Lock`：并发过期时仅发起一路 `gettoken` 请求，其余等待方复用刷新结果；`gettoken` 请求携带显式超时（10 秒）。

## [0.1.4] - 2026/12/11

### 变更

- `upload_file` 经 `media/upload` 上传临时素材（任意文件，返回 `media_id` 作为 `file_id`）；`get_file` 经 `media/get` 下载字节。分片动作仍返回 `10002`。

## [0.1.3] - 2026/12/11

### 变更

- `call_api` 对 `upload_file` / `get_file` 及分片传输动作返回 `retcode=10002`（企业微信 API 无独立文件资源登记与分片接口，消息段媒体仍经内部 `media/upload` 上传）；平台 errcode 失败仍透传 `34100` 并保留 `wecom_raw`。

## [0.1.0] - 2026/10/19

- 新仓库初始发布，版本号从 0.1.0 重新起步
- `Raw_ob12` 支持合并转发 node 段纯文本降级（每条「昵称: 正文」原文输出，内容不丢失）

## [4.1.0] - 2026/07/08

### 修复

- 修复 `WeComAccountConfig` 未声明 `bot_id` 字段导致启动报错的问题
  - 移除 `_load_accounts` 中 `instance.bot_id = instance.corpid` 的写入（bot 标识始终使用 `account.corpid`）

### 变更

- 配置字段 metadata 迁移至新格式：`webui` 键更名 `ui`

[English](README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md) | [日本語](README.ja.md) | [Русский](README.ru.md)

<div align="center">

<img src="https://raw.githubusercontent.com/ErisPulse/ErisPulse/main/.github/assets/ErisPulseLogo.png" width="180" alt="ErisPulse-WeComAdapter" />

# ErisPulse-WeComAdapter

**Адаптер ErisPulse для WeCom — приём через callback, сообщения приложения и API контактов**

<p>
  <a href="https://github.com/ErisPulse/ErisPulse/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="License"></a>
  <img src="https://raw.githubusercontent.com/ErisPulse/.github/main/assets/badges/adapter.svg" alt="ErisPulse">
</p>

</div>

---

## Возможности

- **Поддержка нескольких аккаунтов**: каждый аккаунт соответствует одному собственному приложению WeCom (self-built app) и имеет независимый кэш access_token
- **Пассивный приём через webhook**: автоматическая регистрация маршрута callback, обработка проверки URL и доставки сообщений
- **Шифрование/расшифровка сообщений**: AES-256-CBC и проверка подписи по протоколу WeCom на базе библиотеки `cryptography`
- **Богатый набор типов сообщений**: текст, Markdown, изображения, голос, видео, файлы, новости (news), текстовые карточки, шаблонные карточки
- **Стандарт OneBot12**: события соответствуют спецификации OneBot12; поля платформенных расширений помечены префиксом `wecom_`

## Установка

```bash
epsdk install WeComAdapter
```

## Настройка

Добавьте в `config/config.toml`:

```toml
[WeComAdapter.accounts.default]
corpid = "ваш ID предприятия"
secret = "Secret вашего приложения"
agentid = 1000002
token = "Token проверки callback"
encoding_aes_key = "ключ шифрования callback (43 символа)"
callback_path = "/wecom/default"
enabled = true

# Пример нескольких аккаунтов
[WeComAdapter.accounts.app2]
corpid = "ваш ID предприятия"
secret = "Secret другого приложения"
agentid = 1000003
token = "Token проверки callback"
encoding_aes_key = "ключ шифрования callback (43 символа)"
callback_path = "/wecom/app2"
enabled = true
```

### Поля конфигурации

| Поле | Тип | Обязательно | Описание |
|------|------|------|------|
| `corpid` | string | Да | ID предприятия (Corpid) |
| `secret` | string | Да | Secret приложения |
| `agentid` | int | Нет | AgentID приложения (используется при отправке сообщений) |
| `token` | string | Нет | Token проверки callback (задаётся в консоли администратора WeCom) |
| `encoding_aes_key` | string | Нет | Ключ шифрования callback EncodingAESKey (43 символа) |
| `callback_path` | string | Нет | Путь приёма callback; поддерживает плейсхолдер `{account}` (по умолчанию `/wecom/{account}`) |
| `enabled` | bool | Нет | Включён ли аккаунт (по умолчанию true) |
| `bot_id` | string | Нет | Берётся из corpid автоматически; заполнять вручную не нужно |

### Настройка адреса callback

В консоли администратора WeCom: «Собственное приложение → Приём сообщений → Настройка приёма по API» укажите URL:

```
http(s)://<адрес вашего сервера>:<порт>/wecom/<имя аккаунта>
```

и укажите соответствующие Token и EncodingAESKey. Адаптер автоматически обрабатывает проверку URL (GET) и доставку сообщений (POST).

## Быстрый старт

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

## Отправка сообщений

Все методы отправки вызываются через цепочный DSL:

```python
wecom = sdk.adapter.get("wecom")

# Текстовое сообщение (личное сообщение пользователю)
await wecom.Send.To("user", "UserID1").Text("Hello World!")

# Сообщение Markdown
await wecom.Send.To("user", "UserID1").Markdown("**жирный** текст")

# Отправка в групповой чат (групповой чат приложения)
await wecom.Send.To("group", "ChatID").Text("групповое сообщение")

# Изображение (media_id или загрузка bytes)
await wecom.Send.To("user", "UserID1").Image("media_id")
await wecom.Send.To("user", "UserID1").Image(image_bytes, filename="pic.png")

# Новостное сообщение (news)
await wecom.Send.To("user", "UserID1").News([
    {"title": "Заголовок", "description": "Описание", "url": "https://example.com", "picurl": "https://example.com/img.jpg"},
])

# Текстовая карточка
await wecom.Send.To("user", "UserID1").TextCard(
    title="Заголовок карточки", description="Описание карточки",
    url="https://example.com", btn_txt="Нажмите для просмотра"
)

# Файл / голос / видео
await wecom.Send.To("user", "UserID1").File(file_bytes, filename="doc.pdf")
await wecom.Send.To("user", "UserID1").Voice(voice_bytes)
await wecom.Send.To("user", "UserID1").Video(video_bytes)

# Шаблонная карточка
await wecom.Send.To("user", "UserID1").TemplateCard(
    card_type="text_notice",
    main_title={"title": "Добро пожаловать"},
    emphasis_content={"title": "100", "desc": "Обработано"},
    sub_title_text="Это шаблонная карточка",
)

# Составное сообщение OneBot12
ob12_message = [
    {"type": "text", "data": {"text": "Привет!"}},
    {"type": "reply", "data": {"message_id": "12345"}},
]
await wecom.Send.To("user", "UserID1").Raw_ob12(ob12_message)

# Несколько аккаунтов: отправка через указанный аккаунт
await wecom.Send.To("user", "UserID1", account_id="app2").Text("Отправлено через app2")
```

### Сопоставление целей отправки

| OB12 target_type | Цель WeCom | API |
|---|---|---|
| `user` / `private` | `touser` (сообщение пользователю) | `message/send` |
| `group` | `chatid` (групповой чат приложения) | `appchat/send` |

## Зависимости

- `cryptography`: используется для шифрования/расшифровки сообщений AES-256-CBC

## Лицензия

MIT License
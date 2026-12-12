[English](platform-features.en.md) | [简体中文](platform-features.md) | [繁體中文](platform-features.zh-TW.md) | [日本語](platform-features.ja.md) | [Русский](platform-features.ru.md)

# Возможности платформы WeCom (企业微信)

WeComAdapter — адаптер на базе API собственных приложений WeCom (self-built app): принимает сообщения через callback, отправляет их через API сообщений приложения и предоставляет возможности контактов и карточек сообщений.

---

## Информация о документе

- Версия модуля: 0.1.7
- Мейнтейнер: ErisPulse
- Последнее обновление: 2026-12-11

## Основная информация

- О платформе: бот собственного приложения WeCom; подходит для внутренних уведомлений, интеллектуальных вопросов и ответов, автоматизации офиса и подобных сценариев
- Имя адаптера: WeComAdapter
- Регистрационное имя платформы: `wecom` (псевдоним `wxwork`)
- Поддержка нескольких аккаунтов: можно одновременно настроить несколько предприятий (каждый аккаунт соответствует одной паре corpid + приложение)
- Подключение: приём через HTTP callback (URL приёма сообщений задаётся в консоли WeCom) + активная отправка через API
- Аутентификация: corpid + secret обмениваются на access_token (автообновление)
- Шифрование/расшифровка callback: Token + EncodingAESKey (официальный протокол WeCom)
- Сопоставление типов сессий: сообщение приложения → `private` (личное сообщение участнику), групповой чат приложения → `group`
- Цепочные модификаторы: поддерживаются цепочные методы-модификаторы, такие как `.Reply()`
- Совместимость с OneBot12: отправка поддерживает стандартные сегменты сообщений OneBot12

## Приведение к стандарту (0.1.2)

В этой версии завершено приведение адаптера к стандарту; структуры ответов и коды ошибок следуют спецификации ответов API.

### Стандартные файловые действия (upload_file / get_file)

- `upload_file`: регистрирует временный медиафайл через `media/upload` и возвращает `media_id` в качестве `file_id`; тип медиа определяется по расширению `name` (изображение/голос/видео, иначе `file`), либо задаётся явно платформенным параметром `media_type`. Для сообщений `file` в WeCom лимит медиа — 20 МБ, `media_id` действителен 3 дня.
- `get_file`: `file_id` — это `media_id`; байты скачиваются через `media/get`; поддерживается только `type=data` (удалённое медиа не даёт `url` / `path`, возвращается `10004`).

### Аккаунты и мультиаккаунтность

- `call_api` поддерживает двойную совместимость полей аккаунта: `account_id` (стандартное имя) / `_account_id` (старое имя); фреймворк ApiDSL (`Api.Using(...)`) адаптируется автоматически
- **Исправлен фолбэк `Using()` для 6 методов Api контактов (`get_user_info` / `get_department_list` / `get_department_users` / `get_user_by_mobile` / `userid_to_openid` / `openid_to_userid`)**: при отсутствии аккаунта используется аккаунт, указанный в `Api.Using(...)`, он больше не игнорируется
- `Send` читает `send_context` (фолбэк аккаунта события): при вызове `Send` из контекста события по умолчанию используется исходный аккаунт

### Стандартные поля

- **В события сообщений добавлено поле верхнего уровня `message_id`** (берётся из MsgId WeCom, при отсутствии — uuid)
- **Запросы вроде `get_user_info` возвращают стандартизированные поля**: `user_id` / `user_name` / `user_displayname`; исходные данные сохраняются в `wecom_raw`
- **В `get_self_info` добавлено `user_displayname`** (`user_id` — corpid; `user_name` / `user_displayname` — `wecom:{имя аккаунта}`)
- Converter переиспользует фреймворковый `BaseConverter` (общие поля id/time/platform/self/wecom_raw единообразно строятся через `build_base_event`)

### Спецификация кодов ошибок

| retcode | Значение | Описание |
|---------|------|------|
| 0 | Успех | — |
| 34100 | Ошибка платформы | WeCom вернул ошибку (errcode != 0); исходный ответ сохраняется в `wecom_raw` |
| 10003 | Ошибка параметров | Отсутствующие или недействительные параметры |
| 10004 | Неподдерживаемая форма получения | Запрошенная форма `get_file` недоступна (удалённое медиа не может дать `url` / `path`, поддерживается только `data`) |
| 10002 | Неподдерживаемое действие | `upload_file_fragmented` / `get_file_fragmented` (включая поэтапные методы); у медиа сообщений WeCom нет API фрагментации, фреймворк откатывается на локальный бэкенд `sdk.file` |

## Настройка

```toml
# config.toml
[WeComAdapter.accounts.default]
corpid = "YOUR_CORP_ID"        # ID предприятия (обязательно, консоль WeCom - Моё предприятие)
secret = "YOUR_APP_SECRET"     # Secret приложения (обязательно, страница собственного приложения)
agentid = 1000002              # AgentId приложения (обязательно, страница собственного приложения)
callback_enabled = true        # Включить приём callback (по умолчанию true; при выключении остаётся только активная отправка)
token = "YOUR_CALLBACK_TOKEN"  # Token проверки callback (настройки приёма сообщений в консоли WeCom)
encoding_aes_key = "YOUR_AES_KEY_43CHARS"  # Ключ шифрования callback (43 символа)
callback_path = "/wecom/{account}"         # Путь callback, поддерживает плейсхолдер {account}
enabled = true
```

**Описание параметров (для каждого аккаунта):**

| Поле | Тип | Обязательно | Описание |
|------|------|------|------|
| `corpid` | string | Да | ID предприятия |
| `secret` | string | Да | Secret приложения |
| `agentid` | int | Рекомендуется | AgentID приложения |
| `callback_enabled` | bool | Нет | Переключатель приёма callback (по умолчанию включён) |
| `token` | string | Нет | Token проверки callback |
| `encoding_aes_key` | string | Нет | Ключ шифрования callback (43 символа) |
| `callback_path` | string | Нет | Путь callback, поддерживает плейсхолдер `{account}` |
| `enabled` | bool | Нет | Включён ли аккаунт (по умолчанию true) |

- `corpid` / `secret` / `agentid`: берутся со страницы собственного приложения в [консоли администратора WeCom](https://work.weixin.qq.com) (первые два обязательны)
- `callback_enabled`: переключатель приёма callback (по умолчанию включён). **При выключении адаптер пропускает регистрацию маршрута callback и сохраняет только активную отправку**; соответствующие поля callback скрываются в панели
- `token` / `encoding_aes_key`: проверка и шифрование/расшифровка сообщений callback; должны совпадать с настройками «Приём сообщений» в консоли WeCom
- `callback_path`: путь приёма callback (по умолчанию `/wecom/{имя аккаунта}`); в консоли WeCom нужно указать полный URL: `http(s)://ваш адрес:порт/wecom/<имя аккаунта>`

**Предварительные условия приёма сообщений**: консоль WeCom → собственное приложение → «Приём сообщений» → настроить приём по API; в URL указать полный адрес callback выше, Token и EncodingAESKey должны совпадать с конфигурацией. **Внимание**: WeCom требует, чтобы URL callback был доступен из публичной сети (рекомендуется обратный прокси).

**Среда API**:
- Базовый адрес API: `https://qyapi.weixin.qq.com/cgi-bin`
- access_token получается, кэшируется и обновляется автоматически; ручное управление не требуется

## Поддерживаемые типы отправляемых сообщений

Все методы отправки используют цепочный синтаксис, например:

```python
from ErisPulse import sdk
wecom = sdk.adapter.get("wecom")

# Базовые сообщения (target_type: "user"=участник, "group"=групповой чат приложения)
await wecom.Send.To("user", "zhangsan").Text("Привет")
await wecom.Send.To("group", "group_chat_id").Markdown("**жирное** уведомление")

# Медиа (локальный путь / bytes / URL; временное медиа загружается автоматически перед отправкой)
await wecom.Send.To("user", "zhangsan").Image("banner.png")
await wecom.Send.To("user", "zhangsan").Voice("voice.amr")
await wecom.Send.To("user", "zhangsan").Video("demo.mp4")
await wecom.Send.To("user", "zhangsan").File("report.pdf")

# Новости и карточки
await wecom.Send.To("user", "zhangsan").News([
    {"title": "Заголовок", "description": "Аннотация", "url": "https://...", "picurl": "https://.../img.png"},
])  # Не более 8 статей

await wecom.Send.To("user", "zhangsan").TextCard(
    title="Напоминание о согласовании",
    description="У вас есть заявка на согласование",
    url="https://oa.example.com/approval/1",
    btntxt="Обработать",
)

await wecom.Send.To("user", "zhangsan").TemplateCard(
    card_type="text_notice",  # Тип карточки WeCom; остальные параметры передаются как есть по официальному JSON карточки
    source={"icon_url": "...", "desc": "OA"},
    main_title={"title": "Напоминание о совещании"},
)

# Пассивный ответ: event.reply() на полученное сообщение отвечает напрямую исходному пользователю

# Несколько аккаунтов: отправка через указанный аккаунт
await wecom.Send.To("user", "UserID", account_id="app2").Text("Отправлено через app2")
```

### Базовые методы отправки

| Метод | Описание | Параметры |
|------|------|------|
| `.Text(text)` | Отправить простое текстовое сообщение | `text: str` |
| `.Markdown(content)` | Отправить сообщение Markdown (поддерживается сообщениями приложения) | `content: str` |

### Методы отправки медиа

Методы медиа принимают два вида входа: `bytes` (автоматическая загрузка с получением media_id) и `str` (уже загруженный media_id либо путь/URL):

| Метод | Описание |
|------|------|
| `.Image(file, filename)` | Отправить изображение |
| `.Voice(file, filename)` | Отправить голос (требуется формат AMR, ограничение WeCom) |
| `.Audio(file, filename)` | Псевдоним Voice |
| `.Video(file, filename)` | Отправить видео |
| `.File(file, filename)` | Отправить файл |

### Методы карточек с форматированием

| Метод | Описание |
|------|------|
| `.News(articles)` | Отправить новостное сообщение (не более 8 статей) |
| `.TextCard(title, description, url, btntxt)` | Отправить текстовую карточку |
| `.TextCardMiniProgram(**kwargs)` | Отправить карточку уведомления мини-программы |
| `.TemplateCard(card_type, **kwargs)` | Отправить шаблонную карточку |

### Отправка сырых сообщений

- `.Raw_ob12(message: List[Dict])`: отправить сообщение в стандартном формате OneBot12

### Цепочные методы-модификаторы

| Метод | Описание |
|------|------|
| `.At(user_id)` | @ указанного пользователя (реализовано базовым классом SendDSL фреймворка) |
| `.AtAll()` | @ всех участников (реализовано базовым классом SendDSL фреймворка) |
| `.Reply(message_id)` | Ответить на указанное сообщение (реализовано базовым классом SendDSL фреймворка) |

### Сопоставление целей отправки

| OB12 target_type | Поле цели WeCom | API |
|---|---|---|
| `user` / `private` | `touser` | `message/send` |
| `group` | `chatid` | `appchat/send` |

## Стандартные действия API

```python
info = await wecom.Api.get_self_info()          # Информация о приложении (corpid/agentid)
status = await wecom.Api.get_status()           # Рабочее состояние
ver = await wecom.Api.get_version()             # Версия адаптера

# Контакты (access_token внедряется автоматически; с 0.1.2 действует фолбэк Using())
user = await wecom.Api.get_user_info("zhangsan")            # Детали участника (имя/отдел/должность/аватар)
depts = await wecom.Api.get_department_list(0)              # Список отделов (0=корневой отдел)
members = await wecom.Api.get_department_users(2)           # Список участников отдела
uid = await wecom.Api.get_user_by_mobile("13800000000")     # Поиск userid по номеру телефона
openid = await wecom.Api.userid_to_openid("zhangsan")       # userid → openid (красные конверты / внешние платежи)
userid = await wecom.Api.openid_to_userid("oXXXX")          # openid → userid

# Несколько аккаунтов: указание аккаунта предприятия
result = await wecom.Api.Using("corp2").get_user_info("lisi")

# Прямой вызов любого API WeCom (endpoint относительно cgi-bin, access_token добавляется автоматически)
result = await wecom.Api.call("message/send", touser="zhangsan", msgtype="text", agentid=1000002, text={"content": "hi"})
```

### Декларация действий (get_supported_actions)

`Api.get_supported_actions()` и `call_api("get_supported_actions")` отвечают локально (call_api мета-действий `get_status` / `get_version` также отвечает локально, без получения access_token); data — отсортированный массив имён действий, перечисляющий действия с локальной реализацией на стороне адаптера:

| Действие | Тип | Семантика | Обязательные условия |
|------|------|------|----------|
| `get_self_info` | Стандарт | Информация о приложении (corpid/agentid) | Нет |
| `get_user_info` | Стандарт | Детали участника (user/get, стандартизированные user_id/user_name/user_displayname) | `user_id` |
| `get_department_list` | Расширение контактов | Список отделов (department/list) | `department_id` опционально (0=корневой отдел) |
| `get_department_users` | Расширение контактов | Список участников отдела (user/simplelist) | `department_id`; `fetch_child` опционально |
| `get_user_by_mobile` | Расширение контактов | Поиск userid по телефону (user/get_userid) | `mobile` |
| `userid_to_openid` | Расширение контактов | userid → openid (user/convert_to_openid) | `user_id` |
| `openid_to_userid` | Расширение контактов | openid → userid (user/convert_to_userid) | `openid` |
| `upload_file` | Стандарт | media/upload временное медиа, file_id=media_id | `type`/`name` + параметры источника |
| `get_file` | Стандарт | media/get скачивание байтов (только type=data) | `file_id` (media_id) |
| `get_status` / `get_version` / `get_supported_actions` | Мета | Локальные состояние/версия/декларация действий | Нет |

Неподдерживаемое поведение и семантика проброса:

- Фрагментированные действия (`upload_file_fragmented` / `get_file_fragmented`, включая поэтапные методы) возвращают `10002` и не включаются в декларацию
- Остальные пути API WeCom пробрасываются через `call_api` (access_token внедряется автоматически) и не включаются в декларацию; нереализованные имена стандартных действий попадают в проброс путей и возвращают код ошибки платформы `34100` (не 10002)
- `send_message` отправляется через Send DSL (message/send, appchat/send) и не входит в декларацию действий call_api
- Действия-расширения контактов доступны только при `platform == "wecom"`; при отсутствии аккаунта используется аккаунт из `Api.Using(...)`

## Специфичные типы событий платформы

Перед использованием этих возможностей проверяйте `platform == "wecom"`. Преобразование событий WeCom следует стандарту OneBot12 и одновременно предоставляет платформенные расширения с префиксом `wecom_`.

### Сопоставление detail_type событий сообщений

Сообщения, получаемые приложением WeCom, единообразно отображаются в `private` (личное сообщение):

| Сообщение WeCom | OneBot12 type / detail_type |
|---|---|
| `text` | `message` / `private` |
| `image` | `message` / `private` |
| `voice` | `message` / `private` |
| `video` / `shortvideo` | `message` / `private` |
| `location` | `message` / `private` |
| `link` | `message` / `private` |

### Специфичные типы событий (notice)

| detail_type | Описание |
|---|---|
| `wecom_subscribe` | Пользователь подписался / вошёл в приложение (subscribe / enter_agent) |
| `wecom_unsubscribe` | Пользователь отписался |
| `wecom_location_report` | Отчёт о геолокации |
| `wecom_menu_click` | Событие перехода по клику меню (click) |
| `wecom_menu_view` | Переход по ссылке меню (view) |
| `wecom_scancode` | Событие сканирования кода |
| `wecom_menu_photo` | Событие фото / альбома |

> События-отчёты (подписка / клик меню и т. п.) преобразуются в события классов `request` / `notice`.

### Стандартные типы сегментов сообщений

Преобразованные сегменты сообщений используют стандартный формат OneBot12:

| Тип сегмента | Описание | Поля data |
|---|---|---|
| `text` | Простой текст | `text` |
| `image` | Изображение | `file` (PicUrl или MediaId), `url` |
| `audio` | Голос | `file` (MediaId) |
| `video` | Видео | `file` (MediaId), `thumbnail` |
| `location` | Местоположение | `latitude`, `longitude`, `title` |
| `file` | Файл/ссылка | `file`, `filename`, `url` |

### Платформенные расширения сегментов сообщений

Расширенные сегменты с префиксом `wecom_` (направление отправки):

| Тип сегмента | Описание | Поля data |
|---|---|---|
| `wecom_markdown` | Сообщение Markdown | `content` |
| `wecom_news` | Новостное сообщение | `articles` (list) |
| `wecom_textcard` | Текстовая карточка | `title`, `description`, `url`, `btntxt` |
| `wecom_miniprogram_notice` | Уведомление мини-программы | Нативные поля передаются как есть |
| `wecom_template_card` | Шаблонная карточка | `card_type` + нативные поля |

### Примеры событий

#### Текстовое сообщение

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
  "message": [{"type": "text", "data": {"text": "содержимое сообщения"}}],
  "alt_message": "содержимое сообщения",
  "wecom_raw": {"MsgType": "text", "Content": "содержимое сообщения", "...": "..."},
  "wecom_raw_type": "text",
  "wecom_agentid": "1000002",
  "wecom_corpid": "Corpid",
  "wecom_msg_id": "1234567890123456"
}
```

> **Изменение 0.1.2**: в события сообщений добавлено поле верхнего уровня `message_id` (берётся из MsgId WeCom, при отсутствии — uuid).

#### Событие клика меню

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

## Методы расширения Event Mixin

Адаптер регистрирует следующие специфичные для платформы методы, доступные только при `platform == "wecom"`:

| Метод | Тип возврата | Описание |
|------|----------|------|
| `get_user_id()` | `str` | Получить UserID отправителя |
| `get_msg_type()` | `str` | Получить тип сообщения WeCom (text/image/...) |
| `get_content()` | `str` | Получить простое текстовое содержимое сообщения |
| `get_agentid()` | `str` | Получить AgentID приложения |
| `get_corpid()` | `str` | Получить Corpid предприятия |
| `get_msg_id()` | `str` | Получить MsgId сообщения |
| `get_raw_xml()` | `str` | Получить расшифрованный исходный XML |
| `get_raw()` | `dict` | Получить словарь разобранных исходных данных |
| `get_event_key()` | `str` | Получить EventKey события меню |
| `get_media_id()` | `str` | Получить MediaId медиасообщения |

### Пример использования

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
        await event.reply(f"Получено: {content}")

@notice.on_notice()
async def handle_notice(event):
    if event.get("platform") != "wecom":
        return

    if event.get("detail_type") == "wecom_menu_click":
        key = event.get_event_key()
        await event.reply(f"Вы нажали меню: {key}")
```

## Описание полей расширений

- Все специфичные поля помечены префиксом `wecom_`
- Исходные данные сохраняются в поле `wecom_raw` (разобранный словарь)
- Расшифрованный исходный XML сохраняется в поле `wecom_raw_xml`
- Исходный тип события сохраняется в поле `wecom_raw_type`
- `wecom_corpid`: ID предприятия
- `wecom_agentid`: AgentID приложения
- `wecom_msg_id`: ID сообщения WeCom

## Аутентификация и шифрование

### Управление access_token

- Каждый аккаунт кэширует access_token независимо
- Срок действия 7200 секунд, автообновление за 5 минут до истечения
- При недействительном токене (errcode 40014/42001) кэш автоматически очищается и запрос повторяется

### Шифрование/расшифровка сообщений

- Алгоритм: AES-256-CBC (дополнение PKCS7)
- Ключ: `base64decode(EncodingAESKey + "=")` (32 байта)
- IV: первые 16 байт ключа
- Подпись: `sha1("".join(sorted([token, timestamp, nonce, encrypt])))`
- Зависимость: `cryptography`

## Примечания

1. **URL callback должен быть доступен из публичной сети**: для локальной разработки подойдёт туннель во внутреннюю сеть; в продакшене рекомендуется обратный прокси Nginx на порт роутера ErisPulse
2. **Частота активной отправки**: ограничена API сообщений приложения WeCom (дневная квота на приложение зависит от размера предприятия); для массовых рассылок используйте `TaskCard`/`TemplateCard` вместе с тегами
3. **Действительность access_token**: адаптер обновляет автоматически; при развёртывании нескольких инстансов с одной парой corpid+secret учитывайте официальное ограничение на взаимное вытеснение токенов (рекомендуется один инстанс для приёма и отправки)
4. **Медиафайлы**: Voice требует формат AMR (ограничение WeCom); крупные файлы идут через API временного медиа (адаптер обрабатывает автоматически)
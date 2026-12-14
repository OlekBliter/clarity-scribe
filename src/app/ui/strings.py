"""All UI text. Do not define strings in widgets; use this module instead.

Group strings by screen or feature. Use names that describe their purpose,
for example SESSION_EXPORT_NOTE.
"""

# --- Shared UI ---
APP_NAME = "ClarityScribe"
NAV_PATIENTS = "Пацієнти"
NAV_ARCHIVE = "Архів"
NAV_SETTINGS = "Налаштування"
LOCAL_DATA_NOTE = "Дані зберігаються локально на цьому комп'ютері"
NO_NAME = "Без імені"
BACK = "Назад"
SAVE = "Зберегти"
CANCEL = "Скасувати"
ERROR_GENERIC = "Сталася помилка. Спробуйте ще раз"
PLACEHOLDER_HINT = "Екран у розробці"

# Status badges (badge values from the facade: review / approved / processing / error)
BADGE_REVIEW = "Чекає на перегляд"
BADGE_APPROVED = "Підтверджено"
BADGE_PROCESSING = "Обробка запису…"
BADGE_ERROR = "Помилка обробки"

# --- Patients, Profile, Add Session ---
PATIENTS_TITLE = "Пацієнти"
PATIENTS_SEARCH_PLACEHOLDER = "Пошук за ім'ям"
PATIENTS_ADD = "Додати пацієнта"
PATIENTS_EMPTY = "Пацієнтів не знайдено"
PROFILE_ADD_SESSION = "Додати сесію"
PROFILE_CARD = "Медкартка"
PROFILE_DYNAMICS = "Трекінг динаміки"
PROFILE_SESSIONS = "Сесії"
SESSION_ROW_TITLE = "Сесія {number} • {date}"
STAGES_TITLE = "Обробка запису"
STAGES_FOOTER = "Готову нотатку знайдете в профілі пацієнта"
STAGE_TITLES = {
    "transcription": "Транскрибація",
    "anonymization": "Анонімізація тексту",
    "biomarkers": "Біомаркери голосу",
    "medical_card": "Медкартка (лише 1-ша сесія)",
    "soap": "SOAP-нотатка",
}
STAGE_STATE_DONE = "Готово"
STAGE_STATE_RUNNING = "Триває"
STAGE_STATE_PENDING = "Очікує"
STAGE_STATE_NOT_NEEDED = "Не потрібно"
STAGE_STATE_ERROR = "Помилка"

DROPZONE_TITLE = "Перетягніть двоканальний файл"
DROPZONE_HINT = "Стерео WAV PCM (рекомендовано 16 або 24 біти) · канал 0 — лікар, канал 1 — пацієнт"
DROPZONE_BUTTON = "Додати файл"
DROPZONE_CLEAR = "Видалити"
DROPZONE_ADDED = "Файл додано"
DROPZONE_DIALOG_TITLE = "Оберіть аудіофайл"
DROPZONE_FILTER = "Аудіо"
DROPZONE_BAD_TYPE = "Підтримуються лише файли: {types}"

# For add_session
ADD_TITLE = "Додати запис сесії"
ADD_CRUMB = "Нова сесія"
ADD_LANGUAGE = "Мова запису"
ADD_LANG_UK = "Українська"
ADD_NUMBER_FMT = "Сесія №{number}"
ADD_DATE = "Дата сесії"
ADD_START = "Запустити обробку"
ADD_REPEAT = "Замінити запис"
ADD_REPLACE_WARNING = "Заміна видалить попереднє аудіо, транскрипт і чернетки цієї сесії разом зі збереженими правками лікаря. Щоб зберегти їх, скасуйте заміну й продовжте обробку поточного запису. Замінити запис?"
ADD_BUSY = "Уже обробляється запис. Натисніть «Перейти до обробки»."
ADD_ACTIVE = "Триває обробка · {session} · Перейти до обробки"
ADD_WAIT_CLOSE = "Дочекайтеся завершення обробки перед закриттям застосунку."
ADD_SESSION_MISSING = "Цієї сесії немає у профілі пацієнта."
ADD_CONTINUE = "Продовжити обробку"
ADD_LEAVE = "До профілю"
ADD_WAV_FORMAT = "Не вдалося прочитати WAV. Експортуйте стереозапис у WAV PCM 16 або 24 біти. Формат float не підтримується."
ADD_NOT_STEREO = "Потрібен двоканальний .wav: окремо лікар і пацієнт"
ADD_TO_PROFILE = "До профілю пацієнта"
ADD_DONE_TOAST = "Обробку завершено"
ADD_START_HINT = "Додайте аудіофайл, щоб запустити обробку"
ADD_FAILED_HINT = "Обробку перервано. Продовжте зі збереженого етапу або виберіть інший запис."
ADD_UNFINISHED_HINT = "Обробку цієї сесії не завершено. Її можна продовжити: запис уже збережено."

# --- Session screen ---
SESSION_LOADING = "Завантаження сесії…"
SESSION_EMPTY = "Нотатка сесії порожня"
SESSION_EMPTY_SECTION = "Немає даних"
SESSION_CRUMB = "Сесія {number}"
SESSION_BACK = "Повернутись назад"
SESSION_SAVE = "Зберегти правки"
SESSION_APPROVE = "Підтвердити"
SESSION_DELETE = "Видалити сесію"
SESSION_EXPORT = "Експорт нотатки"
SESSION_EMPTY_TEXT = "Заповніть виділене поле SOAP перед збереженням або підтвердженням."
SESSION_NO_EDITS = "Спочатку внесіть правки."
SOURCE_CONFIRM_REMOVE = "Прибрати таймкод {time} з цього поля?"
SESSION_SAVED = "Збережено"
SESSION_DELETED = "Сесію видалено"
SESSION_CONFIRM_APPROVE = "Підтвердити SOAP-нотатку сесії №{number}? Після цього вона буде доступна лише для читання."
SESSION_CONFIRM_DELETE = "Видалити сесію №{number}? Цю дію неможливо скасувати."
SESSION_CONFIRM_APPROVE_FIRST = ("Підтвердити SOAP-нотатку сесії №{number}? Після цього вона буде доступна лише для читання. "
                                 "Сесія вважатиметься підтвердженою, коли ви також підтвердите медкартку першого прийому.")
SESSION_AWAITS_CARD_BADGE = "Підтверджено · очікує медкартку"
SESSION_AWAITS_CARD_HINT = "Нотатку підтверджено. Щоб підтвердити сесію №1, підтвердьте також медкартку першого прийому."
SESSION_REOPEN_APPROVED = "Нотатку підтверджено. Відкрийте сесію повторно, щоб переглянути її."
SESSION_SOON = "Скоро"
SESSION_TRANSCRIPT_EMPTY = "Стенограма відсутня"
SESSION_TRANSCRIPT_ERROR = "Не вдалося завантажити стенограму"
SESSION_NO_AUDIO = "Аудіозапис відсутній"
SESSION_AUDIO_ERROR = "Не вдалося завантажити аудіозапис"
SESSION_WAVE_ERROR = "Не вдалося завантажити звукову хвилю"
SESSION_WAVE_EMPTY = "Дані звукової хвилі відсутні"
SESSION_SOURCE_MISSING = "Репліку-джерело не знайдено у стенограмі"
SESSION_LOAD_ERROR = "{part}: {error}"
SESSION_PARTS = {"transcript": "Стенограма", "audio": "Аудіозапис", "waveform": "Звукова хвиля"}
SOAP_SECTIONS = (("subjective", "Суб'єктивний"), ("objective", "Об'єктивний"),
                 ("assessment", "Оцінка"), ("plan", "План"))
SOAP_SOURCES = "Джерела"
SOAP_TITLE = "SOAP-нотатка"
SESSION_MEDIA_TITLE = "Аудіозапис та транскрипт"
SOAP_COPY = "Копіювати"
SOAP_COPIED = "Скопійовано"
SOAP_COPY_ALL = "Копіювати все"
SOAP_COPY_BLOCK = "Копіювати блок: {title}"
SOAP_PLAN_LINE = "– {text}"
SOAP_BIOMARKER_HINT = "*Підказка за біомаркерами, не є діагнозом"
PLAN_ORIGINS = {"doctor_stated": ("Озвучено лікарем", "success"),
                "recommended": ("Рекомендовано", "warning"),
                "doctor_added": ("Додано лікарем", "info")}
SOAP_PLAN_ADD = "+ Додати пункт"
SOAP_PLAN_NEW_PLACEHOLDER = "Введіть свій пункт плану"
SOAP_PLAN_REMOVE = "Видалити"
PLAN_UNKNOWN = "Походження не вказано"
METRIC_TITLES = {"pause_ratio": "Тривалість пауз",
                 "speech_rate_syllables_per_sec": "Темп мовлення",
                 "f0_variability_sd": "Варіативність F0",
                 "psychomotor_retardation_index": "Індекс психомоторної загальмованості"}
METRIC_ARROWS = {"up": "↗", "down": "↘"}
METRIC_CHIP = "{title} {arrow}"

SOURCE_TIME = "[{time}]"
TRANSCRIPT_SEARCH = "Пошук за текстом..."
TRANSCRIPT_SPEAKERS = {"DOCTOR": "Лікар", "PATIENT": "Пацієнт"}
TRANSCRIPT_ROW = "{time} {speaker}: «{text}»"
AUDIO_PLAY = "Відтворити"
AUDIO_PAUSE = "Пауза"
AUDIO_MUTE = "Вимкнути звук"
AUDIO_UNMUTE = "Увімкнути звук"
AUDIO_SPEED = "Швидкість відтворення"
AUDIO_VOLUME = "Гучність"
AUDIO_RATES = ((1.0, "1x"), (1.25, "1.25x"), (1.5, "1.5x"), (2.0, "2x"))
AUDIO_TIMESTAMP = "{minutes:02d}:{seconds:02d}"
AUDIO_TIME = "{current} / {total}"


# --- Medical card and dynamics ---
MEDCARD_REMOVE_SOURCE = "Прибрати джерело з цього поля"
MEDCARD_OPEN_BLOCK = "Відкрити"
MEDCARD_PANEL_CLOSE = "×"
MEDCARD_PANEL_CLOSE_LABEL = "Закрити панель"
MEDCARD_LOCAL_EDITS = "Правки ще не збережені. При виході з медкартки їх буде скинуто."
MEDCARD_QUOTE = "Цитата з розмови"
MEDCARD_TITLE = 'Медкартка першого прийому • {date}'
MEDCARD_BREADCRUMB = 'Медкартка'
MEDCARD_EXPORT = 'Експорт медкартки'
MEDCARD_SOON = 'Скоро'
MEDCARD_CONFIRM_APPROVE = "Підтвердити медкартку? За потреби ви зможете відредагувати її пізніше."
MEDCARD_AWAITS_SOAP_BADGE = "Підтверджено · очікує SOAP-нотатку"
MEDCARD_AWAITS_SOAP_HINT = "Медкартку підтверджено. Щоб підтвердити сесію №1, підтвердьте також її SOAP-нотатку."
MEDCARD_SAVED = "Збережено"
MEDCARD_NO_EDITS = "Спочатку внесіть правки."
MEDCARD_SAVE = 'Зберегти правки'
MEDCARD_APPROVE = 'Підтвердити'
MEDCARD_LOADING = 'Завантаження медкартки…'
MEDCARD_EMPTY = 'Медкартка ще не готова'
MEDCARD_ERROR = 'Не вдалося завантажити медкартку.'
MEDCARD_LOCAL = 'Лише локально'
MEDCARD_DOCTOR = 'Заповнює лікар'
MEDCARD_EDITED = 'Виправлено лікарем'
MEDCARD_YES = 'Так'
MEDCARD_NO = 'Ні'
MEDCARD_NONE = '—'
MEDCARD_ATTENTION = 'Потребує уваги'
MEDCARD_ATTENTION_SOURCE = 'Потребує уваги • джерело {time}'
MEDCARD_CONTRADICTORY = 'Суперечливо'
MEDCARD_CONVERSATION = 'Із розмови'
MEDCARD_SOURCE_TITLE = 'Джерело {time}'
MEDCARD_EXTRA = 'Інші дані'
MEDCARD_BIRTH_AGE = '{birth} ({age} {unit})'
MEDCARD_AGE_UNITS = ('рік', 'роки', 'років')
MEDCARD_COLUMNS = {'left': 'Анамнез та дані з розмови', 'right': 'Клінічна оцінка та домовленості'}
MEDCARD_BLOCKS = {'contacts': 'Контакти й екстрений контакт',
 'safety': 'Безпека',
 'request': 'Запит',
 'history': 'Попередній досвід і лікування',
 'substance': 'Вживання ПАР',
 'context': 'Контекст життя',
 'scales': 'Шкали',
 'hypotheses': 'Гіпотези й оцінка ризику',
 'resources': 'Ресурси й цілі',
 'agreements': 'Домовленості'}
MEDCARD_FIELDS = {'safety.suicidal_past': 'Суїцидальні думки / самоушкодження в минулому',
 'safety.suicidal_now': 'Суїцидальні думки / самоушкодження зараз',
 'safety.details': 'Подробиці щодо безпеки',
 'request.complaint': 'Скарга',
 'request.onset': 'Коли почалося',
 'request.why_now': 'Чому звернулися зараз',
 'history.similar_before': 'Подібні стани раніше',
 'history.prior_therapy': 'Попередня терапія',
 'history.helpful_or_not': 'Що допомагало або не допомагало',
 'history.on_medication': 'Приймання ліків',
 'history.medications_list': 'Препарати',
 'substance.alcohol': 'Алкоголь',
 'substance.cannabis': 'Канабіс',
 'substance.other': 'Інші речовини',
 'context.work_study': 'Робота та навчання',
 'context.relationships_family': 'Стосунки й сім’я',
 'context.life_changes_year': 'Зміни за останній рік',
 'context.social_support': 'Соціальна підтримка',
 'scales.phq9': 'PHQ-9',
 'scales.gad7': 'GAD-7',
 'scales.other': 'Інші шкали',
 'hypotheses.notes': 'Клінічні спостереження',
 'hypotheses.risk': 'Оцінка ризику',
 'resources.coping': 'Що допомагає справлятися',
 'resources.strengths': 'Сильні сторони',
 'goals.change': 'Бажані зміни',
 'goals.success_criteria': 'Критерії успіху',
 'agreements.format': 'Формат',
 'agreements.frequency': 'Частота',
 'agreements.cost': 'Вартість',
 'agreements.initial_goals': 'Цілі на початковий період'}
MEDCARD_CONTACT_REQUIRED = "Поле «{field}» не можна залишити порожнім."
MEDCARD_CONTACTS = {'preferred_name': 'Ім’я',
 'birth_date': 'Дата народження',
 'phone': 'Телефон',
 'email': 'Email',
 'preferred_channel': 'Зручний канал',
 'emergency_name': 'Екстрений контакт',
 'emergency_relation': 'Стосунок',
 'emergency_phone': 'Телефон екстреного контакту',
 'emergency_consent': 'Згода на звернення'}
MEDCARD_RISKS = {'low': 'Низький', 'moderate': 'Помірний', 'high': 'Високий'}
MEDCARD_STATUSES = {'draft': 'Чернетка', 'approved': 'Затверджено'}
DYNAMICS_TITLE = "Трекінг динаміки"
DYNAMICS_PATIENT_TITLE = "Трекінг динаміки • {name}"
DYNAMICS_BREADCRUMB = "Динаміка"
DYNAMICS_SESSIONS = "Аналіз за сесіями {sessions}"
DYNAMICS_EXPORT = "Експорт звіту"
DYNAMICS_EXPORT_SOON = "Скоро"
DYNAMICS_LOADING = "Завантаження динаміки…"
DYNAMICS_EMPTY = "Для відображення динаміки потрібні щонайменше 2 підтверджені візити."
DYNAMICS_ERROR = "Не вдалося завантажити динаміку."
DYNAMICS_SLOPE = "нахил: {value:+.4g} / візит"
DYNAMICS_SLOPE_WITH_UNIT = "нахил: {value:+.4g} {unit} / візит"
DYNAMICS_NO_SLOPE = "нахил: —"
DYNAMICS_POINT_TOOLTIP = "Сесія {session}: {value} {unit}"
DYNAMICS_NEEDS_SESSIONS = "Для перегляду динаміки потрібні щонайменше 2 підтверджені сесії."
DYNAMICS_DIRECTIONS = {"up": "↑ зростає", "down": "↓ зменшується", "stable": "→ стабільно"}
from src.services.facade.registry import DYNAMICS_METRIC_NAMES, INSUFFICIENT, LATENCY_METRIC

DYNAMICS_HINTS = {
    "speech_rate_syllables_per_sec": "Середня кількість складів за секунду мовлення пацієнта. Вища точка означає швидший темп.",
    "pause_ratio": "Частка часу всередині реплік пацієнта, яка припадає на паузи. Наприклад, 25% — це чверть часу цих реплік.",
    LATENCY_METRIC: "Середній час від завершення репліки лікаря до початку наступної репліки пацієнта. Вища точка означає довшу паузу перед відповіддю.",
    "f0_variability_sd": "Показує, наскільки змінювалася висота голосу пацієнта під час мовлення. Вища точка означає більші коливання висоти голосу.",
}
DYNAMICS_PERIOD = "Тенденція за всіма сесіями з вимірами"
DYNAMICS_MISSING = "Немає вимірів"
DYNAMICS_PERCENT_UNIT = "%"
DYNAMICS_POINT_BUBBLE = "Сесія {session}\n{value} {unit}"
DYNAMICS_SLOPE_UNITS = {
    LATENCY_METRIC: "с",
    "pause_ratio": "в.п.",
    "speech_rate_syllables_per_sec": "складів/с",
    "f0_variability_sd": "Гц",
}

# --- New patient, Settings, Archive ---
NEW_PATIENT_TITLE = "Новий пацієнт"
NEW_PATIENT_SUBTITLE = "Усі поля основних контактів обов'язкові. Екстрений контакт можна не заповнювати."
NEW_PATIENT_CARD_MAIN = "Основні контакти"
NEW_PATIENT_CARD_EMERGENCY = "Екстрений контакт"

NEW_PATIENT_NAME_LABEL = "Прізвище та ім'я"
NEW_PATIENT_NAME_PLACEHOLDER = "Наприклад: Мельник Олена"
NEW_PATIENT_BIRTH_LABEL = "Дата народження"
NEW_PATIENT_PHONE_LABEL = "Телефон"
NEW_PATIENT_PHONE_PLACEHOLDER = "+380 XX XXX XX XX"
NEW_PATIENT_EMAIL_LABEL = "Email"
NEW_PATIENT_EMAIL_PLACEHOLDER = "name@example.com"
NEW_PATIENT_CHANNEL_LABEL = "Зручний канал зв'язку"

NEW_PATIENT_EMERG_NAME_LABEL = "Ім'я контакту"
NEW_PATIENT_EMERG_NAME_PLACEHOLDER = "Ім'я близької людини"
NEW_PATIENT_EMERG_REL_LABEL = "Стосунок"
NEW_PATIENT_EMERG_PHONE_LABEL = "Телефон екстреного контакту"
NEW_PATIENT_EMERG_CONSENT = "Пацієнт надав згоду на звернення до екстреного контакту"

NEW_PATIENT_CHANNELS = ("Telegram", "Телефон", "Email")
NEW_PATIENT_RELATIONS = ("Партнер", "Родич", "Батько / мати", "Брат / сестра", "Друг / подруга")

BTN_NEXT = "Далі"

ARCHIVE_TITLE = "Архів пацієнтів"
ARCHIVE_SEARCH_PLACEHOLDER = "Пошук за ім'ям..."
ARCHIVE_STATUS_ALL = "Всі статуси"
ARCHIVE_SORT_DEFAULT = "Сортування"
BTN_RESTORE = "Відновити"
BTN_VIEW = "Переглянути"
TOAST_SOON = "Скоро"

PATIENT_SIDORENKO = "Сидоренко Михайло"
PATIENT_HRYHORENKO = "Григоренко Анна"
PATIENT_LYSENKO = "Лисенко Роман"
PATIENT_KRAVCHUK = "Кравчук Наталія"

ARCHIVE_SUBTITLE = "12 сесій • завершено 15.08.2026"
STATUS_COMPLETED = "Терапію завершено"
STATUS_SUSPENDED = "Призупинено"
STATUS_INTERRUPTED = "Перервано"
ARCHIVE_EMPTY = "Пацієнтів не знайдено"
SOURCE_REMOVE_HINT = "Права кнопка миші — видалити джерело"

SOURCE_REMOVE = "Видалити"
# Application settings
SETTINGS_TITLE = "Налаштування застосунку"

SETTINGS_CARD_AUDIO = "Аудіо та канали"
SETTINGS_CARD_GAME = "Інтерфейс"
SETTINGS_SHOW_GAME = "Показувати гру під час обробки"
SETTINGS_CHANNELS_LABEL = "Канали запису (за замовчуванням)"
SETTINGS_CHANNEL_FMT = "Канал {index} • {role}"
SETTINGS_ROLE_DOCTOR = "Лікар"
SETTINGS_ROLE_PATIENT = "Пацієнт"
SETTINGS_SWAP_CHANNELS = "⇄ Поміняти місцями"
SETTINGS_LANGUAGE_LABEL = "Мова сесій"
SETTINGS_LANGUAGE_UK = "Українська (uk)"
SETTINGS_INPUT_NOTE = "Пристрій введення не використовується — обробка виконується з готового двоканального файлу."

SETTINGS_CARD_PRIVACY = "Конфіденційність і хмарний ШІ"
SETTINGS_ANONYMIZATION_LABEL = "Статус анонімізації"
SETTINGS_ANONYMIZATION_BADGE = "Активно (локально: GLiNER + Regex)"
SETTINGS_LLM_PROVIDER_LABEL = "Провайдер LLM"
SETTINGS_LLM_PROVIDERS = {"gemini": "Gemini", "groq": "Groq", "cerebras": "Cerebras", "openai": "OpenAI (ChatGPT)"}
SETTINGS_API_KEY_LABEL = "API-ключ провайдера"
SETTINGS_API_KEY_PLACEHOLDER = "Введіть API-ключ..."
SETTINGS_TEST_CONNECTION = "Тестувати зв'язок"

SETTINGS_CARD_STORAGE = "Локальне сховище та шифрування"
SETTINGS_DB_PATH_LABEL = "Шлях до бази даних"
SETTINGS_AUDIO_PATH_LABEL = "Каталог аудіозаписів"
SETTINGS_OPEN_FOLDER = "Відкрити теку"
SETTINGS_FOLDER_MISSING = "Теку не знайдено"
SETTINGS_ENCRYPTION_NOTE = (
    "Конфіденційність даних забезпечується вбудованим шифруванням диска ОС "
    "(BitLocker / FileVault) та локальним зберіганням на цьому комп'ютері."
)

SETTINGS_CARD_BACKUP = "Резервна копія"
SETTINGS_BACKUP_NOTE = (
    "Архів не зашифрований і містить персональні дані пацієнтів — зберігайте його "
    "в захищеному місці. API-ключ в архів не потрапляє."
)
SETTINGS_EXPORT_TITLE = "Експорт даних"
SETTINGS_EXPORT_HINT = "База даних і всі аудіозаписи в одному ZIP-файлі"
SETTINGS_IMPORT_TITLE = "Імпорт даних"
SETTINGS_IMPORT_HINT = "Відновлення з резервної копії ClarityScribe"
SETTINGS_EXPORT = "Експортувати"
SETTINGS_IMPORT = "Вибрати файл…"
SETTINGS_BACKUP_BUSY = "Зачекайте…"
SETTINGS_EXPORT_DIALOG = "Зберегти резервну копію"
SETTINGS_IMPORT_DIALOG = "Відкрити резервну копію"
SETTINGS_BACKUP_FILTER = "Резервна копія ClarityScribe (*.zip)"
SETTINGS_EXPORT_FILENAME = "clarityscribe-backup-{date}.zip"
SETTINGS_EXPORT_DONE_FMT = "Експортовано: пацієнтів {patients}, сесій {sessions}"
SETTINGS_EXPORT_MISSING_FMT = " (без аудіо: {missing})"
SETTINGS_IMPORT_CONFIRM_TITLE = "Замінити всі дані?"
SETTINGS_IMPORT_CONFIRM_LEAD = "Дані з цього архіву повністю замінять поточних пацієнтів, сесії та аудіо."
SETTINGS_IMPORT_FILE_META_FMT = "{size} · створено {date}"
SETTINGS_IMPORT_FILE_COUNTS_FMT = "Пацієнтів: {patients} · сесій: {sessions}"
# (glyph, text): remove — what will be removed, check — what will be kept
SETTINGS_IMPORT_POINTS = (
    ("remove", "Поточні пацієнти, сесії й аудіо зникнуть із застосунку"),
    ("check", "Їхню копію буде збережено в теці .pre-import у каталозі даних"),
    ("check", "API-ключ і налаштування не зміняться"),
)
SETTINGS_IMPORT_CONFIRM_BUTTON = "Замінити дані"
SETTINGS_SIZE_UNITS = ("Б", "КБ", "МБ", "ГБ")
SETTINGS_IMPORT_DONE_FMT = "Імпортовано: пацієнтів {patients}, сесій {sessions}"

SETTINGS_RESET = "Скинути до стандартних"
SETTINGS_SAVE = "Зберегти налаштування"
SETTINGS_SAVED = "Налаштування збережено"
SETTINGS_API_KEY_SAVED_PLACEHOLDER = "Ключ збережено; залиште порожнім, щоб не змінювати"
SETTINGS_CONN_OK_FMT = "{message} ({ms} мс)"
SETTINGS_CONN_CHECKING = "Перевірка…"
SETTINGS_RESET_DONE = "Налаштування скинуто до стандартних"

PROFILE_ADD_SESSION_BUTTON = "+  Додати сесію"
PROFILE_DELETE = "Видалити"
PROFILE_DELETE_TITLE = "Видалити пацієнта"
PROFILE_DELETE_TEXT = (
    "Видалити пацієнта «{name}» разом з усіма сесіями та аудіозаписами? "
    "Цю дію неможливо скасувати.")
PROFILE_DELETE_CONFIRM = "Видалити"
PROFILE_DELETED_TOAST = "Пацієнта видалено"
PROFILE_SESSIONS_EMPTY = "Сесій ще немає. Щоб вони з'явились, додайте першу сесію."

# PDF export
PDF_SAVE_TITLE = "Зберегти PDF"
PDF_FILTER = "PDF (*.pdf)"
PDF_SOAP_NAME = "SOAP_{name}_сесія{number}.pdf"
PDF_WRITE_ERROR = "Не вдалося записати PDF. Перевірте доступ до папки та чи не відкрито файл в іншій програмі."
PDF_EXPORT_ERROR = "Не вдалося створити PDF. Спробуйте ще раз."
PDF_SOAP_TITLE = "SOAP-нотатка"
PDF_CARD_TITLE = "Медкартка першого прийому"
PDF_DYNAMICS_TITLE = "Звіт про динаміку"
PDF_PATIENT = "ПАЦІЄНТ"
PDF_SESSION = "СЕСІЯ"
PDF_DATE = "ДАТА"
PDF_STATUS = "Статус"
PDF_MISSING = "—"
PDF_PAGE = "Стор. {page} / {total}"
PDF_DOCTOR = "ЛІКАР: ____________________"
PDF_SIGNATURE = "ПІДПИС: ____________________"
PDF_SECTIONS = (("subjective", "S", "Суб’єктивний стан", "Subjective"),
                ("objective", "O", "Об’єктивні дані", "Objective"),
                ("assessment", "A", "Оцінка та динаміка", "Assessment"),
                ("plan", "P", "Терапевтичний план", "Plan"))
PDF_BIOMARKERS = "Біомаркери"
PDF_METRIC_HEADERS = ("Назва", "Значення", "Базове значення", "Напрямок")
PDF_DIRECTIONS = {"up": "Зростання ↑", "down": "Зниження ↓", "stable": "Без змін →"}
PDF_SOURCES = "ДЖЕРЕЛА"
PDF_CONTACTS = "Контактні дані"
PDF_VALUE = "Значення"
PDF_NO_GUI = "Для експорту потрібен запущений QApplication."
PDF_WRITE_FAILED = "Помилка запису PDF."

PDF_CARD_NAME = "Медкартка_{name}.pdf"
PDF_TREND_NAME = "Динаміка_{name}.pdf"
PDF_TREND_SUMMARY = "Підсумок динаміки"
PDF_SESSION_METRICS = "Показники за сесіями"

# --- Shared: form validation, dropdown selection, row action menu ---
VALIDATION_REQUIRED = "Обов'язкове поле"
VALIDATION_MIN_LEN = "Не менше {min} символів"
VALIDATION_MAX_LEN = "Не більше {max} символів"
VALIDATION_PHONE = "Формат: +380 XX XXX XX XX"
VALIDATION_EMAIL = "Перевірте формат email, наприклад name@example.com"
VALIDATION_CHOOSE = "Оберіть варіант зі списку"
REQUIRED_MARK = " *"
DATE_PLACEHOLDER = "Оберіть дату"
DATE_PREV_MONTH = "Попередній місяць"
DATE_NEXT_MONTH = "Наступний місяць"
DATE_MONTH = "Місяць"
DATE_YEAR = "Рік"
CHOICE_PLACEHOLDER = "Оберіть зі списку"
CHOICE_OTHER = "Інше"

ROW_MENU_TOOLTIP = "Дії"
ROW_MENU_DELETE = "Видалити"
PATIENT_ROW_DELETE_TITLE = "Видалити пацієнта"

FILEINFO_SEPARATOR = " · "
FILEINFO_SIZE_MB = "{value:.1f} МБ"
FILEINFO_SIZE_KB = "{value:.0f} КБ"

# --- New Patient, Profile, Medical Card (validation) ---
VALIDATION_DATE = "Оберіть дату в календарі"
VALIDATION_CONSENT = "Потрібна згода пацієнта"
VALIDATION_BIRTH_FORMAT = "Формат дати: дд.мм.рррр, не пізніше сьогодні"
NEW_PATIENT_CHANNEL_OTHER_PLACEHOLDER = "Вкажіть свій канал зв'язку"
NEW_PATIENT_RELATION_OTHER_PLACEHOLDER = "Вкажіть, ким приходиться"
NEW_PATIENT_NEXT_HINT = "Щоб продовжити, заповніть: {what}"
NEW_PATIENT_MISSING = {
    "name": "прізвище та ім'я",
    "birth": "дату народження",
    "phone": "телефон",
    "email": "email",
    "channel": "зручний канал зв'язку",
    "emerg_name": "ім'я екстреного контакту",
    "emerg_relation": "стосунок екстреного контакту",
    "emerg_phone": "телефон екстреного контакту",
    "emerg_consent": "згоду на звернення до екстреного контакту",
}
SESSION_ROW_DELETE_TITLE = "Видалити сесію"
SESSION_ROW_DELETE_TEXT = "Видалити сесію №{number} від {date}? Цю дію неможливо скасувати."
PROFILE_ADD_FIRST_SESSION_BUTTON = "Додати першу сесію"
MEDCARD_PANEL_CANCEL = "Скасувати зміни"

DYNAMICS_RANGE = "{first}–{last}"
DYNAMICS_WINDOW_NOTE = "На графіках показано останні {count} сесій"
DYNAMICS_EXPAND = "Показати всі сесії"
TREND_HISTORY_CLOSE = "Закрити"
MEDCARD_EDIT = "Редагувати"

# --- Password login ---
AUTH_CREATE_TITLE = "Створіть пароль"
AUTH_CREATE_SUBTITLE = ("Пароль захищає вхід до застосунку з даними пацієнтів. Його не можна "
                        "переглянути, але можна скинути за ключем відновлення.")
AUTH_PASSWORD_LABEL = "Пароль"
AUTH_CONFIRM_LABEL = "Повторіть пароль"
AUTH_NEW_PASSWORD_LABEL = "Новий пароль"
AUTH_PASSWORD_HINT = "Щонайменше 8 символів"
AUTH_SHOW_PASSWORD = "Показати пароль"
AUTH_CREATE_BUTTON = "Створити пароль"
AUTH_TOO_SHORT = "Щонайменше {count} символів"
AUTH_ONLY_SPACES = "Пароль не може складатися лише з пробілів"
AUTH_MISMATCH = "Паролі не збігаються"
AUTH_LOGIN_TITLE = "Вхід"
AUTH_LOGIN_SUBTITLE = "Введіть пароль, щоб відкрити дані пацієнтів."
AUTH_LOGIN_BUTTON = "Увійти"
AUTH_FORGOT = "Забули пароль?"
AUTH_LOCKED_FMT = "Забагато спроб. Спробуйте через {seconds} с"
AUTH_RESET_TITLE = "Відновлення доступу"
AUTH_RESET_SUBTITLE = ("Введіть ключ відновлення та новий пароль. Після цього ви отримаєте "
                       "новий ключ, а старий перестане діяти.")
AUTH_RECOVERY_LABEL = "Ключ відновлення"
AUTH_RECOVERY_PLACEHOLDER = "XXXX-XXXX-XXXX-XXXX-XXXX"
AUTH_FIELD_EMPTY = "Поле порожнє"
AUTH_RECOVERY_REQUIRED = "Введіть ключ відновлення"
AUTH_RESET_BUTTON = "Скинути пароль"
AUTH_BACK = "Назад до входу"
AUTH_KEY_TITLE = "Збережіть ключ відновлення"
AUTH_KEY_TEXT = ("Якщо ви забудете пароль, лише цей ключ дозволить скинути його. Ключ показується "
                 "один раз і не зберігається у відкритому вигляді. Запишіть або збережіть його "
                 "в надійному місці.")
AUTH_KEY_COPY = "Скопіювати"
AUTH_KEY_COPIED = "Скопійовано"
AUTH_KEY_SAVE = "Зберегти у файл"
AUTH_KEY_SAVED = "Збережено"
AUTH_KEY_SAVE_DIALOG = "Зберегти ключ відновлення"
AUTH_KEY_FILE_NAME = "ClarityScribe-recovery-key.txt"
AUTH_KEY_FILE_FILTER = "Текстовий файл (*.txt)"
AUTH_KEY_FILE_TEXT = ("Ключ відновлення ClarityScribe\n\n{key}\n\n"
                      "Зберігайте цей файл у надійному місці, окремо від комп'ютера з даними.\n")
AUTH_KEY_SAVE_FAILED = "Не вдалося зберегти файл"
AUTH_KEY_CONFIRM = "Я зберіг(-ла) ключ відновлення"
AUTH_KEY_CONTINUE = "Продовжити"

# --- "Cat" game on the Lviv map ---
GAME_FIELD_A11Y = "Ігрове поле: закривайте клітинки, щоб кіт не втік за межу міста"
GAME_MOVES_LABEL = "Ходи"
GAME_RECORD_LABEL = "Рекорд"
GAME_RECORD_EMPTY = "—"
GAME_NEW = "Нова гра"
GAME_PLAY_AGAIN = "Грати ще"
GAME_WON_TITLE = "Кота оточено!"
GAME_WON_TEXT = "Вам знадобилося {count} {moves}."
GAME_MOVE_FORMS = ("хід", "ходи", "ходів")  # Ukrainian forms for 1 move, 2–4 moves, and 5+ moves
GAME_LOST_TITLE = "Кіт вибіг за межі Львова"
GAME_LOST_TEXT = "Закривайте клітинки на його шляху раніше."
GAME_TOO_SMALL = "Вікно замале для гри. Обробка триває, прогрес праворуч."
GAME_COMPLETED = "Обробку завершено"
GAME_COMPLETED_TEXT = "SOAP-нотатка й медкартка готові до перегляду."
GAME_OPEN_NOTE = "Перейти до нотатки"
GAME_FILE_LOADING = "Завантаження файла запису…"
GAME_FILE_UNAVAILABLE = "Файл запису недоступний"
GAME_RECORD_SAVE_FAILED = "Не вдалося зберегти рекорд гри"

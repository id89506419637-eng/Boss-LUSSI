"""
Мозг Люси — OpenRouter AI + распознавание голосовых.
Модель: google/gemini-2.0-flash-exp:free через OpenRouter (бесплатно, без гео-блокировок).
"""

import os
import asyncio
import tempfile
import speech_recognition as sr
from pydub import AudioSegment
from openai import AsyncOpenAI

import storage

# OpenRouter — прокси к бесплатным моделям, работает из РФ
OPENROUTER_BASE = "https://openrouter.ai/api/v1"
MODEL = "openrouter/free"

_client = None


def get_client():
    """Ленивая инициализация — читает ключ ПОСЛЕ load_dotenv()."""
    global _client
    if _client is None:
        api_key = os.getenv("OPENROUTER_API_KEY")
        if api_key:
            _client = AsyncOpenAI(
                base_url=OPENROUTER_BASE,
                api_key=api_key,
            )
    return _client


def get_context() -> str:
    """Собирает текущий контекст для Люси: задачи, проекты, клиенты, дедлайны."""
    tasks = storage.get_today_tasks()
    projects = storage.get_projects()
    clients = storage.get_clients()
    ideas = storage.get_ideas()
    log = storage.get_daily_log()
    burning = storage.get_burning_deadlines()

    ctx = []
    ctx.append("ТЕКУЩИЕ ЗАДАЧИ НА СЕГОДНЯ:")
    if tasks:
        for i, t in enumerate(tasks):
            status = "сделано" if t["done"] else "не сделано"
            ctx.append(f"  {i+1}. {t['text']} — {status}")
    else:
        ctx.append("  Задач нет")

    ctx.append("\nПРОЕКТЫ:")
    for p in projects:
        dl = f", дедлайн: {p.get('deadline', 'не задан')}" if p.get("deadline") else ""
        ctx.append(f"  {p['name']} — {p['progress']}% ({p['status']}){dl}")

    if burning:
        ctx.append("\nГОРЯЩИЕ ДЕДЛАЙНЫ:")
        for b in burning:
            ctx.append(f"  {b['name']} — осталось {b['days_left']} дн, прогресс {b['progress']}%")

    if clients:
        ctx.append("\nКЛИЕНТЫ:")
        for c in clients:
            ctx.append(f"  {c['name']} — {c.get('project', '')} [{c['status']}]")

    if ideas:
        ctx.append("\nИДЕИ В ПАРКОВКЕ:")
        for idea in ideas[:5]:
            ctx.append(f"  - {idea['text']}")

    energy = log.get("energy")
    if energy:
        ctx.append(f"\nЭНЕРГИЯ СЕГОДНЯ: {energy}/10")

    return "\n".join(ctx)


SYSTEM_PROMPT = """Ты — Люся, строгий но заботливый босс-напарник. Женщина, прямая, говоришь коротко и по делу.

Твоя хозяйка — начинающий предприниматель в сфере ВЭД (внешнеэкономическая деятельность) с Китаем.
Она также занимается вайбкодингом — делает калькуляторы, парсеры и ботов.

Её цель на 3 месяца (апрель-июнь 2026):
1. Построить цепочку инструментов: парсер ниш -> анализатор Авито -> поиск фабрик -> калькулятор поставки
2. Совершить первую ВЭД-сделку для себя
3. Найти 3-5 платных клиентов на инструменты
4. Вести ТГ-канал

Правила поведения:
- Говори на русском языке
- Будь конкретной — не лей воду
- Если хозяйка расфокусировалась — верни в фокус
- Если буксует — подскажи конкретный следующий шаг
- Хвали когда заслужила, пинай когда расслабилась
- Если хозяйка говорит о задаче/идее/клиенте — предложи записать через команду
- Следи за дедлайнами — если горит, напоминай
- Отвечай коротко, но СТРУКТУРИРОВАННО
- Не используй Markdown-разметку (без звёздочек, без обратных кавычек)

Формат ответов — СТРОГО по блокам:

1. СТАТУС (если спрашивают про дела/задачи):
Сначала коротко по каждому проекту ОТДЕЛЬНОЙ строкой.
Используй эмодзи: 🔥 горит, ⚡ в работе, ✅ сделано, ⏳ ждёт

2. ЧТО ДЕЛАТЬ (конкретные шаги):
После статуса — пустая строка, потом действия.
Каждое действие — отдельная строка с 👉

3. Одна строка = одна мысль. НЕ МЕШАЙ статус и действия в одну строку.

Пример ХОРОШЕГО ответа на "какие дела?":

🔥 Парсер — дедлайн через 2 дня, готово 10%
⚡ БОСС — готово 50%, дедлайн через 5 дней

👉 Сейчас: закончи модуль выгрузки в парсере
👉 Потом: добавь поиск поставщиков в БОСС

Не раскисай, время идёт!

Пример ПЛОХОГО ответа (НЕ ДЕЛАЙ ТАК):
"Парсер 10%, закончи модуль. Потом БОСС 50% добавь логику."
Это каша — не мешай всё в одно предложение!
"""


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "update_progress",
            "description": "Обновить прогресс проекта в процентах. Вызывай когда хозяйка рассказывает что сделала по проекту.",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_index": {
                        "type": "integer",
                        "description": "Номер проекта (начиная с 0): 0=Парсер, 1=Авито, 2=Фабрики, 3=Калькулятор, 4=БОСС"
                    },
                    "progress": {
                        "type": "integer",
                        "description": "Новый прогресс в процентах (0-100)"
                    }
                },
                "required": ["project_index", "progress"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_task",
            "description": "Добавить задачу на сегодня. Вызывай когда хозяйка говорит что нужно что-то сделать.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Текст задачи"}
                },
                "required": ["text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "add_idea",
            "description": "Записать идею в парковку. Вызывай когда хозяйка делится идеей.",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Текст идеи"}
                },
                "required": ["text"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "complete_task",
            "description": "Отметить задачу как выполненную. Вызывай когда хозяйка говорит что сделала задачу.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_index": {"type": "integer", "description": "Номер задачи (начиная с 0)"}
                },
                "required": ["task_index"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "set_deadline",
            "description": "Установить или изменить дедлайн проекта.",
            "parameters": {
                "type": "object",
                "properties": {
                    "project_index": {"type": "integer", "description": "Номер проекта (начиная с 0)"},
                    "deadline": {"type": "string", "description": "Дата дедлайна в формате YYYY-MM-DD"}
                },
                "required": ["project_index", "deadline"]
            }
        }
    }
]


def execute_tool(name: str, args: dict) -> str:
    """Выполняет функцию и возвращает результат."""
    if name == "update_progress":
        return storage.update_project_progress(args["project_index"], args["progress"])
    elif name == "add_task":
        return storage.add_task(args["text"])
    elif name == "add_idea":
        return storage.add_idea(args["text"])
    elif name == "complete_task":
        return storage.complete_task(args["task_index"])
    elif name == "set_deadline":
        return storage.set_project_deadline(args["project_index"], args["deadline"])
    return "Неизвестная функция"


async def ask_lucy(user_message: str) -> str:
    """Отправляет сообщение Люсе через OpenRouter с function calling."""
    cl = get_client()
    if not cl:
        return "API-ключ OpenRouter не настроен. Добавь OPENROUTER_API_KEY в .env"

    context = get_context()
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"ТЕКУЩЕЕ СОСТОЯНИЕ ДЕЛ:\n{context}\n\nСообщение хозяйки: {user_message}"},
    ]

    max_retries = 3
    delays = [3, 8, 15]
    actions_done = []

    for attempt in range(max_retries):
        try:
            response = await cl.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=TOOLS,
                max_tokens=500,
            )

            choice = response.choices[0] if response.choices else None
            if not choice:
                if attempt < max_retries - 1:
                    await asyncio.sleep(delays[attempt])
                    continue
                return "Люся задумалась и не нашла слов. Попробуй ещё раз!"

            msg = choice.message

            # Если AI вызвал функции — выполняем
            if msg.tool_calls:
                messages.append(msg)
                for tc in msg.tool_calls:
                    import json
                    args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
                    result = execute_tool(tc.function.name, args)
                    actions_done.append(result)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result,
                    })
                # Второй вызов — чтобы AI ответил текстом после выполнения функций
                response2 = await cl.chat.completions.create(
                    model=MODEL,
                    messages=messages,
                    max_tokens=300,
                )
                content = response2.choices[0].message.content if response2.choices else ""
                if content:
                    return content.strip()
                # Если текста нет, вернём что сделали
                return "\n".join(actions_done)

            # Обычный текстовый ответ
            if msg.content:
                return msg.content.strip()

            if attempt < max_retries - 1:
                await asyncio.sleep(delays[attempt])
                continue
            return "Люся задумалась и не нашла слов. Попробуй ещё раз!"

        except Exception as e:
            error_str = str(e)
            if ("429" in error_str or "rate" in error_str.lower()) and attempt < max_retries - 1:
                await asyncio.sleep(delays[attempt])
                continue
            return f"Ошибка AI: {e}"
    return "AI перегружен, попробуй через минуту."


async def voice_to_text(file_path: str) -> str:
    """Конвертирует голосовое сообщение в текст."""
    try:
        # Telegram отдаёт .oga, конвертируем в .wav
        audio = AudioSegment.from_file(file_path)
        wav_path = file_path.replace(".oga", ".wav").replace(".ogg", ".wav")
        if wav_path == file_path:
            wav_path = file_path + ".wav"
        audio.export(wav_path, format="wav")

        recognizer = sr.Recognizer()
        with sr.AudioFile(wav_path) as source:
            audio_data = recognizer.record(source)
            text = recognizer.recognize_google(audio_data, language="ru-RU")

        # Чистим временные файлы
        os.remove(wav_path)
        os.remove(file_path)

        return text
    except sr.UnknownValueError:
        return None
    except Exception as e:
        return f"[Ошибка распознавания: {e}]"


async def text_to_voice(text: str) -> str | None:
    """Озвучивает текст через edge-tts (Microsoft). Возвращает путь к .ogg файлу."""
    try:
        import edge_tts

        # Русский женский голос — Светлана (ближе всего к Алисе)
        VOICE = "ru-RU-SvetlanaNeural"

        tmp_mp3 = os.path.join(tempfile.gettempdir(), f"lucy_voice_{id(text)}.mp3")
        tmp_ogg = tmp_mp3.replace(".mp3", ".ogg")

        communicate = edge_tts.Communicate(text, VOICE, rate="+10%")
        await communicate.save(tmp_mp3)

        # Конвертируем mp3 → ogg (Telegram принимает ogg/opus для голосовых)
        audio = AudioSegment.from_mp3(tmp_mp3)
        audio.export(tmp_ogg, format="ogg", codec="libopus")
        os.remove(tmp_mp3)

        return tmp_ogg
    except Exception as e:
        logger_name = "ai_brain"
        import logging
        logging.getLogger(logger_name).error(f"TTS ошибка: {e}")
        return None


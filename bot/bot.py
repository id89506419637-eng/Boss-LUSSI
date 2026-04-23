"""
ЛЮСЯ — бот для мессенджера MAX, твой личный босс-напарник.
Строгая, но заботливая. Не даёт расслабиться, но и не забывает похвалить.
v1.0: Полный функционал через MAX messenger.
"""

import os
import asyncio
import logging
import tempfile
from datetime import datetime, date, timedelta

from dotenv import load_dotenv
from maxapi import Bot, Dispatcher
from maxapi.types import BotStarted, MessageCreated, Command

import storage
from ai_brain import ask_lucy

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

MAX_BOT_TOKEN = os.getenv("MAX_BOT_TOKEN", "")
OWNER_ID = os.getenv("OWNER_ID")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

bot = Bot(MAX_BOT_TOKEN)
dp = Dispatcher()


# -- Helpers --

LUCY_PRAISE = [
    "Molodets, tak derzhat!",
    "Vot eto ya ponimayu - rabota!",
    "Krasavitsa! Davaj dalshe.",
    "Otlichno, odnoj zadachej menshe!",
    "Lyublyu takoj temp!",
]

LUCY_PUSH = [
    "Davaj, ne raskisaj!",
    "Khvatit dumat - delaj!",
    "Vremya ne zhdjot, podruga.",
    "Ty zhe mozhesh luchshe!",
]


def lucy_praise() -> str:
    from random import choice
    return choice(LUCY_PRAISE)


def lucy_push() -> str:
    from random import choice
    return choice(LUCY_PUSH)


# -- /start --

@dp.bot_started()
async def on_start(event: BotStarted):
    user_id = event.user_id
    logger.info(f"User started bot, ID: {user_id}")

    text = (
        f"Privet! Ya Lyusya - tvoj boss.\n"
        f"Budu sledit, chtoby ty ne rasslablyalas.\n\n"
        f"Tvoj MAX ID: {user_id}\n"
        f"(Sokhrani v .env: OWNER_ID={user_id})\n\n"
        "Moi komandy:\n\n"
        "Zadachi:\n"
        "/tasks - chto na segodnya\n"
        "/add tekst - dobavit zadachu\n"
        "/done nomer - otmetit sdelannoe\n"
        "/del nomer - udalit zadachu\n\n"
        "Idei:\n"
        "/idea tekst - zapisat ideyu\n"
        "/ideas - vse idei\n\n"
        "Klienty:\n"
        "/client Imya | Proekt | Kontakt\n"
        "/clients - spisok\n\n"
        "Proekty:\n"
        "/projects - status i dedlajny\n"
        "/progress nomer procent\n\n"
        "Raznoe:\n"
        "/energy 1-10 - uroven energii\n"
        "/status - polnyj dashbord\n"
        "/help - eta spravka"
    )
    await event.bot.send_message(chat_id=event.chat_id, text=text)


# -- /help --

@dp.message_created(Command('help'))
async def cmd_help(event: MessageCreated):
    text = (
        "Komandy Lyusi:\n\n"
        "/tasks - zadachi na segodnya\n"
        "/add tekst - dobavit zadachu\n"
        "/done N - otmetit sdelannoe\n"
        "/del N - udalit zadachu\n"
        "/idea tekst - zapisat ideyu\n"
        "/ideas - vse idei\n"
        "/client Imya|Proekt|Kontakt\n"
        "/clients - spisok klientov\n"
        "/projects - proekty\n"
        "/progress N procent\n"
        "/energy 1-10\n"
        "/status - dashbord\n"
        "/help - spravka"
    )
    await event.message.answer(text)


# -- Zadachi --

@dp.message_created(Command('tasks'))
async def cmd_tasks(event: MessageCreated):
    tasks = storage.get_today_tasks()
    burning = storage.get_burning_deadlines()

    if not tasks and not burning:
        await event.message.answer(
            "Na segodnya zadach net. Chto, otdykhaem? Dobav cherez /add"
        )
        return

    lines = ["ZADACHI NA SEGODNYA:\n"]

    if burning:
        lines.append("GORYASHCHIE DEDLAJNY:")
        for b in burning:
            if b["days_left"] < 0:
                lines.append(f"  !!! {b['name']} - PROSROCHEN na {abs(b['days_left'])} dn! ({b['progress']}%)")
            elif b["days_left"] == 0:
                lines.append(f"  !!! {b['name']} - SEGODNYA dedlajn! ({b['progress']}%)")
            else:
                lines.append(f"  ! {b['name']} - ostalos {b['days_left']} dn ({b['progress']}%)")
        lines.append("")

    if tasks:
        for i, t in enumerate(tasks):
            mark = "[x]" if t["done"] else "[ ]"
            carried = " (perenesen)" if t.get("carried_from") else ""
            lines.append(f"{i+1}. {mark} {t['text']}{carried}")
        done_count = sum(1 for t in tasks if t["done"])
        lines.append(f"\nVypolneno: {done_count}/{len(tasks)}")

        if done_count == 0 and len(tasks) > 0:
            lines.append(f"\n{lucy_push()}")

    await event.message.answer("\n".join(lines))


@dp.message_created(Command('add'))
async def cmd_add(event: MessageCreated):
    text = event.message.body.text.strip()
    # Remove /add from the beginning
    if text.lower().startswith("/add"):
        text = text[4:].strip()
    if not text:
        await event.message.answer("Napishi: /add tekst zadachi")
        return
    result = storage.add_task(text)
    await event.message.answer(f"{result}\nTeper - delaj, a ne otkladyvaj!")


@dp.message_created(Command('done'))
async def cmd_done(event: MessageCreated):
    text = event.message.body.text.strip()
    if text.lower().startswith("/done"):
        text = text[5:].strip()
    if not text:
        await event.message.answer("Napishi nomer: /done 1")
        return
    try:
        index = int(text) - 1
        result = storage.complete_task(index)
        tasks = storage.get_today_tasks()
        remaining = sum(1 for t in tasks if not t.get("done"))
        if remaining == 0:
            result += f"\n\nVsyo sdelano! {lucy_praise()}"
        else:
            result += f"\n\n{lucy_praise()} Ostalos: {remaining}"
        await event.message.answer(result)
    except (ValueError, IndexError):
        await event.message.answer("Ukzhi nomer zadachi: /done 1")


@dp.message_created(Command('del'))
async def cmd_del(event: MessageCreated):
    text = event.message.body.text.strip()
    if text.lower().startswith("/del"):
        text = text[4:].strip()
    if not text:
        await event.message.answer("Napishi nomer: /del 1")
        return
    try:
        index = int(text) - 1
        result = storage.delete_task(index)
        await event.message.answer(result)
    except (ValueError, IndexError):
        await event.message.answer("Ukzhi nomer: /del 1")


# -- Idei --

@dp.message_created(Command('idea'))
async def cmd_idea(event: MessageCreated):
    text = event.message.body.text.strip()
    if text.lower().startswith("/idea"):
        text = text[5:].strip()
    if not text:
        await event.message.answer("Napishi: /idea tekst idei")
        return
    result = storage.add_idea(text)
    await event.message.answer(f"{result}\nZapisala, no snachala - tekushchie zadachi!")


@dp.message_created(Command('ideas'))
async def cmd_ideas(event: MessageCreated):
    ideas = storage.get_ideas()
    if not ideas:
        await event.message.answer("Idej poka net. /idea chtoby dobavit")
        return
    lines = ["PARKOVKA IDEJ:\n"]
    for i, idea in enumerate(ideas):
        lines.append(f"{i+1}. {idea['text']}")
    await event.message.answer("\n".join(lines))


# -- Klienty --

@dp.message_created(Command('client'))
async def cmd_client(event: MessageCreated):
    text = event.message.body.text.strip()
    if text.lower().startswith("/client"):
        text = text[7:].strip()
    if not text:
        await event.message.answer(
            "Format: /client Imya | Proekt | Kontakt\n"
            "Primer: /client Ivan | Kalkulyator | @ivan"
        )
        return
    parts = [p.strip() for p in text.split("|")]
    name = parts[0]
    project = parts[1] if len(parts) > 1 else ""
    contact = parts[2] if len(parts) > 2 else ""
    result = storage.add_client(name, project, contact)
    await event.message.answer(result)


@dp.message_created(Command('clients'))
async def cmd_clients(event: MessageCreated):
    clients = storage.get_clients()
    if not clients:
        await event.message.answer("Klientov poka net. /client chtoby dobavit")
        return
    lines = ["KLIENTY:\n"]
    status_map = {
        "Обратился": "NEW", "Обсудили": "DISCUSSED",
        "В работе": "IN WORK", "Сдан": "DONE", "Оплачено": "PAID"
    }
    for i, c in enumerate(clients):
        status = status_map.get(c["status"], c["status"])
        line = f"{i+1}. {c['name']}"
        if c.get("project"):
            line += f" - {c['project']}"
        line += f" [{status}]"
        lines.append(line)
    await event.message.answer("\n".join(lines))


# -- Proekty --

@dp.message_created(Command('projects'))
async def cmd_projects(event: MessageCreated):
    projects = storage.get_projects()
    today = date.today()
    lines = ["PROEKTY:\n"]

    for i, p in enumerate(projects):
        bar_filled = int(p["progress"] / 10)
        bar = "#" * bar_filled + "." * (10 - bar_filled)
        status = "DONE" if p["status"] == "done" else "WORK" if p["status"] == "in_progress" else "WAIT"

        line = f"{i+1}. [{status}] {p['name']}\n   [{bar}] {p['progress']}%"

        dl = p.get("deadline")
        if dl and p["status"] != "done":
            dl_date = date.fromisoformat(dl)
            days_left = (dl_date - today).days
            if days_left < 0:
                line += f"\n   !!! Dedlajn: {dl} - PROSROCHEN na {abs(days_left)} dn!"
            elif days_left == 0:
                line += f"\n   !!! Dedlajn: {dl} - SEGODNYA!"
            elif days_left <= 3:
                line += f"\n   ! Dedlajn: {dl} - ostalos {days_left} dn"
            else:
                line += f"\n   Dedlajn: {dl} (eshchyo {days_left} dn)"

        lines.append(line)

    await event.message.answer("\n".join(lines))


@dp.message_created(Command('progress'))
async def cmd_progress(event: MessageCreated):
    text = event.message.body.text.strip()
    if text.lower().startswith("/progress"):
        text = text[9:].strip()
    parts = text.split()
    if len(parts) < 2:
        await event.message.answer("Format: /progress 1 50")
        return
    try:
        index = int(parts[0]) - 1
        progress = int(parts[1])
        result = storage.update_project_progress(index, progress)
        if progress >= 100:
            await event.message.answer(f"{result} - GOTOVO! {lucy_praise()}")
        else:
            await event.message.answer(result)
    except (ValueError, IndexError):
        await event.message.answer("Format: /progress 1 50")


# -- Energiya --

@dp.message_created(Command('energy'))
async def cmd_energy(event: MessageCreated):
    text = event.message.body.text.strip()
    if text.lower().startswith("/energy"):
        text = text[7:].strip()
    if not text:
        await event.message.answer("Oceni ot 1 do 10: /energy 7")
        return
    try:
        level = int(text)
        if not 1 <= level <= 10:
            raise ValueError
        result = storage.log_energy(level)
        if level <= 3:
            extra = "Ladno, segodnya polegche. No zavtra pashem!"
        elif level <= 6:
            extra = "Normalno. Davaj po planu."
        else:
            extra = "Otlichno! Segodnya mozhno gory svernut!"
        await event.message.answer(f"{result}\n{extra}")
    except ValueError:
        await event.message.answer("Chislo ot 1 do 10: /energy 7")


# -- Dashbord --

@dp.message_created(Command('status'))
async def cmd_status(event: MessageCreated):
    tasks = storage.get_today_tasks()
    projects = storage.get_projects()
    clients = storage.get_clients()
    log = storage.get_daily_log()
    burning = storage.get_burning_deadlines()
    today_str = datetime.now().strftime("%d.%m.%Y")

    lines = [f"DASHBORD - {today_str}\n"]

    energy = log.get("energy", "-")
    lines.append(f"Energiya: {energy}/10\n")

    if burning:
        lines.append("GORIT:")
        for b in burning:
            if b["days_left"] < 0:
                lines.append(f"  !!! {b['name']} - prosrochen!")
            elif b["days_left"] == 0:
                lines.append(f"  !!! {b['name']} - segodnya!")
            else:
                lines.append(f"  ! {b['name']} - {b['days_left']} dn")
        lines.append("")

    if tasks:
        done_count = sum(1 for t in tasks if t.get("done"))
        lines.append(f"Zadachi: {done_count}/{len(tasks)}")
    else:
        lines.append("Zadachi: ne zadany")

    lines.append("\nPROEKTY:")
    for p in projects:
        bar_filled = int(p["progress"] / 10)
        bar = "#" * bar_filled + "." * (10 - bar_filled)
        dl = ""
        if p.get("deadline") and p["status"] != "done":
            dl = f" (do {p['deadline']})"
        lines.append(f"  [{bar}] {p['progress']}% {p['name']}{dl}")

    active = [c for c in clients if c["status"] != "Оплачено"]
    lines.append(f"\nKlienty: {len(active)} aktivnykh")

    await event.message.answer("\n".join(lines))


# -- Svobodnyj tekst -> AI --

@dp.message_created()
async def handle_message(event: MessageCreated):
    if not event.message.body or not event.message.body.text:
        return

    text = event.message.body.text.strip()

    # Skip commands (already handled above)
    if text.startswith("/"):
        return

    original = text
    text_lower = text.lower()

    # Quick text commands
    if text_lower.startswith(("zadacha ", "zadacha:")):
        task_text = original.split(" ", 1)[1] if " " in original else ""
        if task_text:
            result = storage.add_task(task_text)
            await event.message.answer(result)
            return

    if text_lower.startswith(("ideya ", "ideya:")):
        idea_text = original.split(" ", 1)[1] if " " in original else ""
        if idea_text:
            result = storage.add_idea(idea_text)
            await event.message.answer(result)
            return

    if text_lower in ("status", "dashbord"):
        await cmd_status(event)
        return

    if text_lower in ("zadachi", "chto delat"):
        await cmd_tasks(event)
        return

    # All else -> Lucy AI
    response = await ask_lucy(original)
    await event.message.answer(response)


# -- Zapusk --

async def main():
    if not MAX_BOT_TOKEN:
        print("ERROR: MAX_BOT_TOKEN not set in .env!")
        print("Get token from @MasterBot in MAX messenger")
        return

    logger.info("Lucy v1.0 for MAX starting...")

    # Delete webhook before polling (in case it was set)
    try:
        await bot.delete_webhook()
    except Exception:
        pass

    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

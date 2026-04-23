"""
Планировщик Люси — утренние задачи, вечерний чекин, напоминания, пинки по дедлайнам.
"""

from datetime import datetime, date
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from telegram.ext import Application

import storage


scheduler = AsyncIOScheduler(timezone="Europe/Moscow")


async def send_morning(app: Application):
    owner_id = app.bot_data.get("owner_id")
    if not owner_id:
        return

    tasks = storage.get_today_tasks()
    projects = storage.get_projects()
    burning = storage.get_burning_deadlines()
    log = storage.get_daily_log()
    today = datetime.now().strftime("%d.%m.%Y, %A")

    lines = [f"☀️ *Доброе утро! Это Люся.*\n{today}\n"]

    # Горящие дедлайны — сразу в лицо
    if burning:
        lines.append("🔥 *ГОРЯЩИЕ ДЕДЛАЙНЫ:*")
        for b in burning:
            if b["days_left"] < 0:
                lines.append(f"  🚨 {b['name']} — ПРОСРОЧЕН на {abs(b['days_left'])} дн! ({b['progress']}%)")
            elif b["days_left"] == 0:
                lines.append(f"  🔥 {b['name']} — СЕГОДНЯ! ({b['progress']}%)")
            else:
                lines.append(f"  ⚠️ {b['name']} — {b['days_left']} дн ({b['progress']}%)")
        lines.append("")

    lines.append("Как энергия? Напиши /energy 1-10\n")

    if tasks:
        lines.append("📋 *Задачи на сегодня:*")
        for i, t in enumerate(tasks):
            lines.append(f"  {i+1}. {t['text']}")
    else:
        lines.append("📋 Задач нет — добавь через /add")

    # Активные проекты
    in_progress = [p for p in projects if p["status"] == "in_progress"]
    if in_progress:
        lines.append("\n🔨 *В работе:*")
        for p in in_progress:
            bar_filled = int(p["progress"] / 10)
            bar = "█" * bar_filled + "░" * (10 - bar_filled)
            lines.append(f"  [{bar}] {p['progress']}% {p['name']}")

    lines.append("\n💬 Давай, не теряй время! Погнали работать.")

    await app.bot.send_message(chat_id=owner_id, text="\n".join(lines), parse_mode="Markdown")


async def send_evening(app: Application):
    owner_id = app.bot_data.get("owner_id")
    if not owner_id:
        return

    tasks = storage.get_today_tasks()
    log = storage.get_daily_log()

    done_count = sum(1 for t in tasks if t["done"])
    total = len(tasks)

    lines = ["🌙 *Вечер. Люся подводит итоги.*\n"]

    if total > 0:
        pct = int(done_count / total * 100) if total > 0 else 0
        lines.append(f"Выполнено: {done_count}/{total} ({pct}%)")

        if pct == 100:
            lines.append("\n🎉 Всё сделано! Горжусь тобой.")
        elif pct >= 50:
            lines.append("\nНеплохо, но могло быть лучше.")
        else:
            lines.append("\nМаловато. Завтра надо поднажать.")

        not_done = [t for t in tasks if not t["done"]]
        if not_done:
            lines.append("\n*Не сделано:*")
            for t in not_done:
                lines.append(f"  ❌ {t['text']}")
    else:
        lines.append("Задач не было. Нехорошо — день без плана = день в никуда.")

    energy = log.get("energy")
    if energy:
        lines.append(f"\n⚡ Энергия сегодня: {energy}/10")

    lines.append("\nЧто было главным достижением?")
    lines.append("Что мешало?")
    lines.append("\nОтдыхай. Завтра снова в бой. 💪")

    await app.bot.send_message(chat_id=owner_id, text="\n".join(lines), parse_mode="Markdown")


async def check_reminders(app: Application):
    owner_id = app.bot_data.get("owner_id")
    if not owner_id:
        return

    reminders = storage.get_pending_reminders()
    for r in reminders:
        await app.bot.send_message(
            chat_id=owner_id,
            text=f"🔔 *Люся напоминает:* {r['text']}",
            parse_mode="Markdown"
        )
        storage.mark_reminder_sent(r["text"])


def setup_scheduler(app: Application, owner_id: str):
    app.bot_data["owner_id"] = owner_id
    settings = storage.get_settings()

    morning_h, morning_m = settings["morning_time"].split(":")
    evening_h, evening_m = settings["evening_time"].split(":")

    scheduler.add_job(
        send_morning,
        CronTrigger(hour=int(morning_h), minute=int(morning_m)),
        args=[app], id="morning", replace_existing=True,
    )

    scheduler.add_job(
        send_evening,
        CronTrigger(hour=int(evening_h), minute=int(evening_m)),
        args=[app], id="evening", replace_existing=True,
    )

    scheduler.add_job(
        check_reminders,
        "interval", minutes=5,
        args=[app], id="reminders", replace_existing=True,
    )

    scheduler.start()

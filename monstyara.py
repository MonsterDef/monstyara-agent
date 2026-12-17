import asyncio
import os
import json
import random
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, ContextTypes, TypeHandler, MessageHandler, filters
from groq import Groq

TOKEN = os.environ.get("BOT_TOKEN")
GROQ_KEY = os.environ.get("GROQ_API_KEY")
OWNER_ID = 5861681928

client = Groq(api_key=GROQ_KEY) if GROQ_KEY else None

saved = {}
STREAK_FILE = "streaks.json"

def load_streaks():
    try:
        if os.path.exists(STREAK_FILE):
            with open(STREAK_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
    except:
        pass
    return {}

def save_streaks(data):
    try:
        with open(STREAK_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
    except:
        pass

streaks = load_streaks()

def update_streak(chat_id, name):
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    key = str(chat_id)
    cur = streaks.get(key)
    if not cur:
        streaks[key] = {"last_date": today, "count": 1, "name": name, "frozen": False}
        save_streaks(streaks)
        return streaks[key]["count"], True
    if cur.get("frozen"):
        cur["name"] = name
        save_streaks(streaks)
        return cur["count"], False
    if cur["last_date"] == today:
        return cur["count"], False
    elif cur["last_date"] == yesterday:
        cur["count"] += 1
        cur["last_date"] = today
        cur["name"] = name
    else:
        cur["count"] = 1
        cur["last_date"] = today
        cur["name"] = name
    save_streaks(streaks)
    return streaks[key]["count"], False

async def send_business(context, chat_id, conn_id, text):
    try:
        await context.bot.send_message(chat_id=chat_id, text=text, business_connection_id=conn_id)
    except Exception:
        try:
            await context.bot.send_message(chat_id=chat_id, text=text)
        except Exception as e:
            print(f"Не смог отправить: {e}")

def streak_menu_text(name):
    return f"🔥 Серия создана!\n\nТеперь отслеживается общение с {name}.\nОтправляйте друг другу хотя бы по 1 сообщению в день, чтобы поддерживать огонёк!\n\n📌 Доступные команды:\n• .streak — статус серии\n• .streak_freeze — заморозить\n• .streak_unfreeze — разморозить\n• .streak_top — топ серий\n\nОтправлено с помощью: @MonstyaraAgent"

async def ask_groq(question: str):
    if not client:
        return "У меня нет ключа Groq, добавь GROQ_API_KEY в Render"
    try:
        r = client.chat.completions.create(
            model="openai/gpt-oss-120b",
            messages=[
                {"role": "system", "content": "Ты дерзкий друг Монстяра, отвечаешь коротко, по-человечески, с юмором. Отвечай ОБЯЗАТЕЛЬНО текстом, никогда не оставляй ответ пустым."},
                {"role": "user", "content": question}
            ],
            temperature=0.9,
            max_tokens=300
        )
        ans = r.choices[0].message.content
        if not ans or not ans.strip():
            r2 = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=[{"role": "user", "content": question}],
                temperature=0.9,
                max_tokens=300
            )
            ans = r2.choices[0].message.content
        if not ans or not ans.strip():
            return "Сегодня звёзды молчат, потому что ты и так красавчик. Жди бургера."
        return ans.strip()
    except Exception as e:
        return f"Ошибка Groq: {e}"

async def on_business_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.business_message
    if not msg or not msg.text:
        return
    text = msg.text.strip()
    chat_id = msg.chat_id
    conn_id = msg.business_connection_id
    user = msg.from_user
    name = user.first_name if user else "?"
    saved[msg.message_id] = {"text": text, "name": name, "username": user.username if user and user.username else None}

    # Стрик тихо обновляется на любом сообщении от друга, но меню НЕ вылезает
    if not text.startswith(".") and text.lower() != "серия":
        update_streak(chat_id, name)

    low = text.lower()

    if low.startswith(".пинг"):
        await send_business(context, chat_id, conn_id, "Агент на связи! 🔥")
        return
    if low.startswith(".gpt"):
        q = text[4:].strip()
        if not q:
            await send_business(context, chat_id, conn_id, "Напиши так: .gpt что такое квант?")
            return
        await send_business(context, chat_id, conn_id, "Думаю... 🤔")
        ans = await ask_groq(q)
        await send_business(context, chat_id, conn_id, ans)
        return
    if low.startswith(".инфо"):
        await send_business(context, chat_id, conn_id, f"Чат ID: {chat_id}\nТвой ID: {msg.from_user.id if msg.from_user else '?'}\nИмя: {msg.from_user.first_name if msg.from_user else '?'}")
        return
    if low.startswith(".coin"):
        res = random.choice(["🦅 ОРЁЛ!", "🪙 РЕШКА!"])
        await send_business(context, chat_id, conn_id, res)
        return
    if low.startswith(".fco"):
        await send_business(context, chat_id, conn_id, "Гааадаю... 🔮")
        themes = ["про деньги", "про любовь", "про еду", "про учёбу", "про друзей", "про удачу", "про бургер", "про интернет", "про сон", "про школу", "про игры"]
        theme = random.choice(themes)
        prompt = f"Придумай короткое смешное абсурдное предсказание на день {theme}. Одно предложение, максимум 2. Без банальщины, с юмором, дерзко, по-человечески. Не упоминай, что ты ИИ."
        ans = await ask_groq(prompt)
        await send_business(context, chat_id, conn_id, f"🔮 Предсказание на день:\n{ans}")
        return

    # --- СТРИК: только по команде Серия / .streak ---
    if low == "серия" or low.startswith(".streak"):
        # Если серии ещё нет - создаём и показываем меню
        if str(chat_id) not in streaks:
            update_streak(chat_id, name)
            await send_business(context, chat_id, conn_id, streak_menu_text(name))
            return

    if low.startswith(".streak_freeze"):
        data = streaks.get(str(chat_id))
        if not data:
            await send_business(context, chat_id, conn_id, "Серии ещё нет! Напиши Серия или .streak, чтобы создать.")
            return
        if data.get("frozen"):
            await send_business(context, chat_id, conn_id, "❄️ Серия уже заморожена!")
            return
        data["frozen"] = True
        save_streaks(streaks)
        await send_business(context, chat_id, conn_id, f"❄️ Серия заморожена на {data['count']} дн.! Теперь она не сгорит.\n\nОтправлено с помощью: @MonstyaraAgent")
        return
    if low.startswith(".streak_unfreeze"):
        data = streaks.get(str(chat_id))
        if not data:
            await send_business(context, chat_id, conn_id, "Серии ещё нет!")
            return
        if not data.get("frozen"):
            await send_business(context, chat_id, conn_id, "Серия и так не заморожена!")
            return
        data["frozen"] = False
        data["last_date"] = date.today().isoformat()
        save_streaks(streaks)
        await send_business(context, chat_id, conn_id, f"🔥 Серия разморожена! Снова {data['count']} дн., продолжаем!\n\nОтправлено с помощью: @MonstyaraAgent")
        return
    if low.startswith(".streak_top"):
        if not streaks:
            await send_business(context, chat_id, conn_id, "Пока нет ни одной серии!")
            return
        sorted_streaks = sorted(streaks.values(), key=lambda x: x.get("count", 0), reverse=True)[:5]
        lines = ["🏆 Топ серий:"]
        for i, s in enumerate(sorted_streaks, 1):
            frozen_mark = " ❄️" if s.get("frozen") else ""
            lines.append(f"{i}. {s.get('name', '?')} — {s.get('count', 0)} дн.{frozen_mark}")
        lines.append("\nОтправлено с помощью: @MonstyaraAgent")
        await send_business(context, chat_id, conn_id, "\n".join(lines))
        return
    if low.startswith(".streak"):
        data = streaks.get(str(chat_id))
        if not data:
            await send_business(context, chat_id, conn_id, "Серии ещё нет! Напиши Серия, чтобы создать.")
            return
        count = data["count"]
        frozen_text = "\n❄️ Серия ЗАМОРОЖЕНА — не сгорит!" if data.get("frozen") else "\nНе пропускай завтра, а то сгорит!"
        if count >= 30:
            emoji = "🔥🔥🔥 ЛЕГЕНДА!"
        elif count >= 7:
            emoji = "🔥🔥 Огонь!"
        elif count >= 3:
            emoji = "🔥 Неплохо!"
        else:
            emoji = "✨ Начало!"
        await send_business(context, chat_id, conn_id, f"🔥 Стрик с {name}: {count} дн. подряд!\n{emoji}{frozen_text}\n\nОтправлено с помощью: @MonstyaraAgent")
        return
    if low.startswith(".помощь") or low.startswith(".help"):
        await send_business(context, chat_id, conn_id, "Команды агента:\n.пинг - проверить что я живой\n.gpt вопрос - спросить GPT (Groq)\n.инфо - инфа о чате\n.coin - орёл или решка\n.fco - предсказание на день от ИИ\nСерия / .streak - создать / статус серии\n.streak_freeze - заморозить серию\n.streak_unfreeze - разморозить серию\n.streak_top - топ серий\n.помощь - это меню")
        return

# --- ЛИЧКА С БОТОМ: для тебя с основного аккаунта ---
async def on_private_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return
    # Только ты можешь писать боту в личку
    if msg.from_user.id != OWNER_ID:
        await msg.reply_text("Я бизнес-бот, работаю только через бизнес-аккаунт. Подключи меня в Настройки -> Бизнес -> Чат-боты")
        return
    text = msg.text.strip()
    low = text.lower()

    if low in ["/start", "привет", "старт"]:
        await msg.reply_text("Привет, хозяин! 🔥 Я на связи.\nПиши мне сюда команды, когда хочешь проверить что-то сам:\n.streak - все серии\n.streak_top - топ серий\n.coin - орёл/решка\n.fco - предсказание\n.пинг - проверка")
        return
    if low.startswith(".пинг"):
        await msg.reply_text("Агент на связи! 🔥")
        return
    if low.startswith(".coin"):
        await msg.reply_text(random.choice(["🦅 ОРЁЛ!", "🪙 РЕШКА!"]))
        return
    if low.startswith(".fco"):
        await msg.reply_text("Гааадаю... 🔮")
        themes = ["про деньги", "про любовь", "про еду", "про учёбу", "про друзей", "про удачу", "про бургер", "про интернет", "про сон", "про школу", "про игры"]
        theme = random.choice(themes)
        ans = await ask_groq(f"Придумай короткое смешное абсурдное предсказание на день {theme}. Одно предложение, максимум 2. Без банальщины, с юмором, дерзко, по-человечески. Не упоминай, что ты ИИ.")
        await msg.reply_text(f"🔮 Предсказание на день:\n{ans}")
        return
    if low.startswith(".streak_top"):
        if not streaks:
            await msg.reply_text("Пока нет ни одной серии!")
            return
        sorted_streaks = sorted(streaks.values(), key=lambda x: x.get("count", 0), reverse=True)[:5]
        lines = ["🏆 Топ серий:"]
        for i, s in enumerate(sorted_streaks, 1):
            frozen_mark = " ❄️" if s.get("frozen") else ""
            lines.append(f"{i}. {s.get('name', '?')} — {s.get('count', 0)} дн.{frozen_mark}")
        await msg.reply_text("\n".join(lines))
        return
    if low.startswith(".streak") or low == "серия":
        if not streaks:
            await msg.reply_text("Пока нет ни одной серии! Пусть кто-нибудь напишет тебе обычное сообщение, а потом напиши Серия в его чате.")
            return
        lines = ["🔥 Все твои серии:"]
        for s in sorted(streaks.values(), key=lambda x: x.get("count", 0), reverse=True):
            frozen_mark = " ❄️" if s.get("frozen") else ""
            lines.append(f"• {s.get('name', '?')} — {s.get('count', 0)} дн.{frozen_mark}")
        await msg.reply_text("\n".join(lines))
        return
    if low.startswith(".gpt"):
        q = text[4:].strip()
        if not q:
            await msg.reply_text("Напиши так: .gpt что такое квант?")
            return
        await msg.reply_text("Думаю... 🤔")
        ans = await ask_groq(q)
        await msg.reply_text(ans)
        return

async def on_edited(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.edited_business_message
    if not msg:
        return
    old_data = saved.get(msg.message_id, {"text": "не успел запомнить", "name": "?", "username": None})
    old = old_data["text"] if isinstance(old_data, dict) else old_data
    new = msg.text or "(без текста)"
    if isinstance(old_data, dict):
        old_data["text"] = new
        saved[msg.message_id] = old_data
    else:
        saved[msg.message_id] = new
    await context.bot.send_message(chat_id=msg.chat_id, text=f"✏️ ИЗМЕНИЛ сообщение!\nБыло: {old}\nСтало: {new}", business_connection_id=msg.business_connection_id)

async def on_deleted(update: Update, context: ContextTypes.DEFAULT_TYPE):
    d = update.deleted_business_messages
    if not d:
        return
    chat_id = d.chat.id if d.chat else None
    if not chat_id:
        return
    for mid in d.message_ids:
        data = saved.pop(mid, {"text": "не успел запомнить", "name": "?", "username": None})
        if isinstance(data, dict):
            old = data.get("text", "не успел запомнить")
            name = data.get("name", "?")
            username = data.get("username")
        else:
            old = data
            name = "?"
            username = None
        if username:
            user_line = f"{name} (@{username})"
            link = f"https://t.me/{username}"
        else:
            user_line = f"{name}"
            link = f"tg://user?id={chat_id}"
        try:
            await context.bot.send_message(chat_id=OWNER_ID, text=f"🗑 Удалено сообщение пользователя {user_line}\n\nТекст сообщения: {old}\n\nПерейти в чат ({link})")
        except Exception as e:
            print(f"Не смог отправить в личку: {e}")
            await context.bot.send_message(chat_id=chat_id, text=f"⚠️ УДАЛИЛ сообщение!\nБыло: {old}", business_connection_id=d.business_connection_id)

async def router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.business_message:
        await on_business_message(update, context)
    elif update.edited_business_message:
        await on_edited(update, context)
    elif update.deleted_business_messages:
        await on_deleted(update, context)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"MonstyaraAgent is alive!")
    def log_message(self, *args):
        pass

def start_web():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()

threading.Thread(target=start_web, daemon=True).start()

def main():
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    app = Application.builder().token(TOKEN).build()
    app.add_handler(TypeHandler(Update, router))
    # Личка с ботом - для твоих команд с основного аккаунта
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT, on_private_message))
    print("MonstyaraAgent запущен!")
    app.run_polling()

if __name__ == "__main__":
    main()

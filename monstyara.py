import asyncio
import os
import json
import random
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from telegram import Update
from telegram.ext import Application, ContextTypes, TypeHandler
from groq import Groq

TOKEN = os.environ.get("BOT_TOKEN")
GROQ_KEY = os.environ.get("GROQ_API_KEY")
OWNER_ID = 5861681928

client = Groq(api_key=GROQ_KEY) if GROQ_KEY else None

saved = {}
STREAK_FILE = "streaks.json"

# --- Стрики ---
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

streaks = load_streaks()  # {chat_id: {"last_date": "2026-12-17", "count": 5, "name": "..."}}

def update_streak(chat_id, name):
    today = date.today().isoformat()
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    key = str(chat_id)
    cur = streaks.get(key)

    if not cur:
        streaks[key] = {"last_date": today, "count": 1, "name": name}
    elif cur["last_date"] == today:
        pass  # уже сегодня писали, стрик не растёт дважды
    elif cur["last_date"] == yesterday:
        cur["count"] += 1
        cur["last_date"] = today
        cur["name"] = name
    else:
        # Пропустил день - стрик сгорел
        cur["count"] = 1
        cur["last_date"] = today
        cur["name"] = name
    save_streaks(streaks)
    return streaks[key]["count"]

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

    # Запоминаем текст + кто написал
    saved[msg.message_id] = {
        "text": text,
        "name": name,
        "username": user.username if user and user.username else None
    }

    # Обновляем стрик при любом сообщении (кроме команд, чтобы не накручивать)
    if not text.startswith("."):
        update_streak(chat_id, name)

    low = text.lower()

    if low.startswith(".пинг"):
        await context.bot.send_message(chat_id=chat_id, text="Агент на связи! 🔥", business_connection_id=conn_id)
        return

    if low.startswith(".gpt"):
        q = text[4:].strip()
        if not q:
            await context.bot.send_message(chat_id=chat_id, text="Напиши так: .gpt что такое квант?", business_connection_id=conn_id)
            return
        await context.bot.send_message(chat_id=chat_id, text="Думаю... 🤔", business_connection_id=conn_id)
        ans = await ask_groq(q)
        await context.bot.send_message(chat_id=chat_id, text=ans, business_connection_id=conn_id)
        return

    if low.startswith(".инфо"):
        await context.bot.send_message(chat_id=chat_id, text=f"Чат ID: {chat_id}\nТвой ID: {msg.from_user.id if msg.from_user else '?'}\nИмя: {msg.from_user.first_name if msg.from_user else '?'}", business_connection_id=conn_id)
        return

    if low.startswith(".coin"):
        res = random.choice(["🦅 ОРЁЛ!", "🪙 РЕШКА!"])
        await context.bot.send_message(chat_id=chat_id, text=res, business_connection_id=conn_id)
        return

    if low.startswith(".fco"):
        await context.bot.send_message(chat_id=chat_id, text="Гааадаю... 🔮", business_connection_id=conn_id)
        themes = ["про деньги", "про любовь", "про еду", "про учёбу", "про друзей", "про удачу", "про бургер", "про интернет", "про сон", "про школу", "про игры"]
        theme = random.choice(themes)
        prompt = f"Придумай короткое смешное абсурдное предсказание на день {theme}. Одно предложение, максимум 2. Без банальщины, с юмором, дерзко, по-человечески. Не упоминай, что ты ИИ."
        ans = await ask_groq(prompt)
        await context.bot.send_message(chat_id=chat_id, text=f"🔮 Предсказание на день:\n{ans}", business_connection_id=conn_id)
        return

    if low.startswith(".streak"):
        data = streaks.get(str(chat_id))
        if not data:
            await context.bot.send_message(chat_id=chat_id, text="🔥 Стрик пока 0! Напиши что-нибудь не-команду, и начнётся серия!", business_connection_id=conn_id)
            return
        count = data["count"]
        if count >= 30:
            emoji = "🔥🔥🔥 ЛЕГЕНДА!"
        elif count >= 7:
            emoji = "🔥🔥 Огонь!"
        elif count >= 3:
            emoji = "🔥 Неплохо!"
        else:
            emoji = "✨ Начало!"
        await context.bot.send_message(chat_id=chat_id, text=f"🔥 Стрик с {name}: {count} дн. подряд!\n{emoji}\nНе пропускай завтра, а то сгорит!", business_connection_id=conn_id)
        return

    if low.startswith(".помощь") or low.startswith(".help"):
        await context.bot.send_message(chat_id=chat_id, text="Команды агента:\n.пинг - проверить что я живой\n.gpt вопрос - спросить GPT (Groq)\n.инфо - инфа о чате\n.coin - орёл или решка\n.fco - предсказание на день от ИИ\n.streak - серия общения подряд\n.помощь - это меню", business_connection_id=conn_id)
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
    await context.bot.send_message(
        chat_id=msg.chat_id,
        text=f"✏️ ИЗМЕНИЛ сообщение!\nБыло: {old}\nСтало: {new}",
        business_connection_id=msg.business_connection_id
    )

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
            await context.bot.send_message(
                chat_id=OWNER_ID,
                text=f"🗑 Удалено сообщение пользователя {user_line}\n\nТекст сообщения: {old}\n\nПерейти в чат ({link})"
            )
        except Exception as e:
            print(f"Не смог отправить в личку: {e}")
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"⚠️ УДАЛИЛ сообщение!\nБыло: {old}",
                business_connection_id=d.business_connection_id
            )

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
    print("MonstyaraAgent запущен!")
    app.run_polling()

if __name__ == "__main__":
    main()

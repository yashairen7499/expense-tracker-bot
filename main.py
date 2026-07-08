from fastapi import FastAPI, Request
from dotenv import load_dotenv
import anthropic
import os
import httpx
import json
import sqlite3
from datetime import datetime

load_dotenv()

app = FastAPI()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}"

claude = anthropic.Anthropic()


def init_db():
    conn = sqlite3.connect("expenses.db")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS expenses (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id     INTEGER NOT NULL,
            description TEXT NOT NULL,
            amount      REAL NOT NULL,
            category    TEXT NOT NULL,
            created_at  TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()


def save_expense(chat_id: int, description: str, amount: float, category: str):
    conn = sqlite3.connect("expenses.db")
    conn.execute(
        "INSERT INTO expenses (chat_id, description, amount, category, created_at) VALUES (?, ?, ?, ?, ?)",
        (chat_id, description, amount, category, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


def get_summary(chat_id: int) -> dict:
    conn = sqlite3.connect("expenses.db")
    rows = conn.execute(
        "SELECT category, SUM(amount) FROM expenses WHERE chat_id = ? GROUP BY category",
        (chat_id,)
    ).fetchall()
    conn.close()
    return {row[0]: row[1] for row in rows}


def reset_expenses(chat_id: int):
    conn = sqlite3.connect("expenses.db")
    conn.execute("DELETE FROM expenses WHERE chat_id = ?", (chat_id,))
    conn.commit()
    conn.close()


async def send_message(chat_id: int, text: str):
    async with httpx.AsyncClient() as client:
        await client.post(f"{TELEGRAM_API}/sendMessage", json={
            "chat_id": chat_id,
            "text": text
        })


def categorize_expense(message_text: str) -> dict:
    prompt = f"""
The user sent this message: "{message_text}"

If this looks like an expense (e.g. "Uber 250", "Zomato 180", "electricity 1200"), extract and return JSON:
{{
  "is_expense": true,
  "description": "...",
  "amount": 0,
  "category": "..."
}}

Use these categories: Food, Transport, Utilities, Entertainment, Shopping, Health, Other

If it is NOT an expense, return:
{{
  "is_expense": false
}}

Return ONLY raw JSON, no markdown, no explanation.
"""

    response = claude.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=256,
        messages=[{"role": "user", "content": prompt}]
    )

    raw = response.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]

    return json.loads(raw.strip())


@app.on_event("startup")
def startup():
    init_db()


@app.get("/")
def health_check():
    return {"status": "running"}


@app.post("/webhook")
async def webhook(request: Request):
    body = await request.json()

    message_text = body.get("message", {}).get("text", "")
    chat_id = body.get("message", {}).get("chat", {}).get("id")

    if not message_text or not chat_id:
        return {"status": "ok"}

    if message_text.strip() == "/reset":
        reset_expenses(chat_id)
        await send_message(chat_id, "All your expenses have been cleared.")
        return {"status": "ok"}

    if message_text.strip() == "/summary":
        totals = get_summary(chat_id)
        if not totals:
            reply = "No expenses logged yet. Send something like 'Uber 250' to start."
        else:
            lines = [f"  {cat:<15} ₹{amt:.0f}" for cat, amt in totals.items()]
            total = sum(totals.values())
            reply = "Your expense summary:\n\n" + "\n".join(lines) + f"\n\n  Total: ₹{total:.0f}"
        await send_message(chat_id, reply)
        return {"status": "ok"}

    result = categorize_expense(message_text)

    if result.get("is_expense"):
        save_expense(chat_id, result["description"], result["amount"], result["category"])
        reply = (
            f"Logged!\n"
            f"  {result['description']} — ₹{result['amount']:.0f}\n"
            f"  Category: {result['category']}"
        )
    else:
        reply = "That doesn't look like an expense. Try something like 'Uber 250' or 'Zomato 180'."

    await send_message(chat_id, reply)

    return {"status": "ok"}

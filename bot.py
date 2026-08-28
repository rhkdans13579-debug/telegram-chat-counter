import os
import sqlite3
from datetime import datetime, timedelta
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

TOKEN = os.getenv("BOT_TOKEN")
DB_FILE = "chat_stats.db"

# -----------------------------
# 데이터베이스
# -----------------------------
def init_db():
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            username TEXT,
            first_name TEXT,
            message_date TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def add_message(chat_id, user_id, username, first_name):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute("""
        INSERT INTO messages
        (chat_id, user_id, username, first_name, message_date)
        VALUES (?, ?, ?, ?, ?)
    """, (
        chat_id,
        user_id,
        username or "",
        first_name or "",
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()


def get_count(chat_id, user_id=None, since=None):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    if user_id is not None and since is not None:
        cur.execute("""
            SELECT COUNT(*) FROM messages
            WHERE chat_id = ?
            AND user_id = ?
            AND message_date >= ?
        """, (chat_id, user_id, since))

    elif user_id is not None:
        cur.execute("""
            SELECT COUNT(*) FROM messages
            WHERE chat_id = ?
            AND user_id = ?
        """, (chat_id, user_id))

    elif since is not None:
        cur.execute("""
            SELECT COUNT(*) FROM messages
            WHERE chat_id = ?
            AND message_date >= ?
        """, (chat_id, since))

    else:
        cur.execute("""
            SELECT COUNT(*) FROM messages
            WHERE chat_id = ?
        """, (chat_id,))

    result = cur.fetchone()[0]
    conn.close()
    return result


def get_ranking(chat_id, since=None, limit=10):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    if since:
        cur.execute("""
            SELECT user_id, username, first_name, COUNT(*) AS cnt
            FROM messages
            WHERE chat_id = ?
            AND message_date >= ?
            GROUP BY user_id
            ORDER BY cnt DESC
            LIMIT ?
        """, (chat_id, since, limit))
    else:
        cur.execute("""
            SELECT user_id, username, first_name, COUNT(*) AS cnt
            FROM messages
            WHERE chat_id = ?
            GROUP BY user_id
            ORDER BY cnt DESC
            LIMIT ?
        """, (chat_id, limit))

    rows = cur.fetchall()
    conn.close()
    return rows


def reset_stats(chat_id):
    conn = sqlite3.connect(DB_FILE)
    cur = conn.cursor()

    cur.execute(
        "DELETE FROM messages WHERE chat_id = ?",
        (chat_id,)
    )

    conn.commit()
    conn.close()


# -----------------------------
# 채팅 집계
# -----------------------------
async def count_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    if not message:
        return

    if not message.text:
        return

    # 명령어 제외
    if message.text.startswith("/"):
        return

    # 앞뒤 공백 제거 후 글자 수 확인
    text = message.text.strip()

    # 4글자 미만이면 집계하지 않음
    if len(text) < 4:
        return

    user = message.from_user

    if not user:
        return

    add_message(
        message.chat_id,
        user.id,
        user.username,
        user.first_name
    )


# -----------------------------
# /채팅수
# -----------------------------
async def chat_count(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat_id = update.effective_chat.id

    count = get_count(chat_id, user.id)

    await update.message.reply_text(
        f"📊 {user.first_name}님의 채팅수\n\n"
        f"💬 총 {count:,}회"
    )


# -----------------------------
# /순위
# -----------------------------
async def ranking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    rows = get_ranking(chat_id)

    if not rows:
        await update.message.reply_text("📊 아직 집계된 채팅이 없습니다.")
        return

    text = "🏆 전체 채팅 순위\n\n"

    medals = ["🥇", "🥈", "🥉"]

    for i, row in enumerate(rows, start=1):
        user_id, username, first_name, count = row

        name = first_name or username or str(user_id)

        if i <= 3:
            rank = medals[i - 1]
        else:
            rank = f"{i}위"

        text += f"{rank} {name} — {count:,}회\n"

    await update.message.reply_text(text)


# -----------------------------
# /오늘
# -----------------------------
async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    start = datetime.now().replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    ).isoformat()

    rows = get_ranking(chat_id, start)

    text = "📅 오늘의 채팅 순위\n\n"

    if not rows:
        text += "아직 집계된 채팅이 없습니다."
    else:
        for i, row in enumerate(rows, start=1):
            user_id, username, first_name, count = row
            name = first_name or username or str(user_id)
            text += f"{i}위 {name} — {count:,}회\n"

    await update.message.reply_text(text)


# -----------------------------
# /주간
# -----------------------------
async def weekly(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id

    start = (
        datetime.now() - timedelta(days=7)
    ).isoformat()

    rows = get_ranking(chat_id, start)

    text = "📅 최근 7일 채팅 순위\n\n"

    if not rows:
        text += "아직 집계된 채팅이 없습니다."
    else:
        for i, row in enumerate(rows, start=1):
            user_id, username, first_name, count = row
            name = first_name or username or str(user_id)
            text += f"{i}위 {name} — {count:,}회\n"

    await update.message.reply_text(text)


# -----------------------------
# /내순위
# -----------------------------
async def my_rank(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user = update.effective_user

    my_count = get_count(chat_id, user.id)

    rows = get_ranking(chat_id, limit=100000)

    rank = None

    for i, row in enumerate(rows, start=1):
        if row[0] == user.id:
            rank = i
            break

    if rank is None:
        await update.message.reply_text(
            "📊 아직 집계된 채팅이 없습니다."
        )
        return

    await update.message.reply_text(
        f"👤 {user.first_name}님의 통계\n\n"
        f"🏆 순위: {rank}위\n"
        f"💬 채팅수: {my_count:,}회"
    )


# -----------------------------
# /리셋
# 관리자만 가능
# -----------------------------
async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_id = update.effective_user.id

    member = await context.bot.get_chat_member(
        chat_id,
        user_id
    )

    if member.status not in ("administrator", "creator"):
        await update.message.reply_text(
            "⛔ 관리자만 사용할 수 있습니다."
        )
        return

    reset_stats(chat_id)

    await update.message.reply_text(
        "♻️ 채팅 통계를 초기화했습니다."
    )


# -----------------------------
# 시작
# -----------------------------
def main():
    if not TOKEN:
        raise RuntimeError(
            "BOT_TOKEN 환경변수가 설정되지 않았습니다."
        )

    init_db()

    app = (
        Application.builder()
        .token(TOKEN)
        .build()
    )

    app.add_handler(
        CommandHandler("채팅수", chat_count)
    )

    app.add_handler(
        CommandHandler("순위", ranking)
    )

    app.add_handler(
        CommandHandler("오늘", today)
    )

    app.add_handler(
        CommandHandler("주간", weekly)
    )

    app.add_handler(
        CommandHandler("내순위", my_rank)
    )

    app.add_handler(
        CommandHandler("리셋", reset)
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            count_message
        )
    )

    print("채팅수 봇 실행 중...")

    app.run_polling()


if __name__ == "__main__":
    main()

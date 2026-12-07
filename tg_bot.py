"""
簡易記帳 Telegram Bot
─────────────────────
功能：
  +數字 人名   → 收入（記錄誰給的錢）
  -數字 片名   → 支出（記錄買什麼片）
  /view        → 查看當前餘額
  /帳本        → 查看最近 10 筆紀錄

資料庫：本地 JSON 檔案 (db.json)
"""

import asyncio
import json
import logging
import os
import shlex
from datetime import datetime, timezone, timedelta

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ─── 載入環境變數 ───────────────────────────────────────────
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
_raw_uids = os.getenv("ALLOWED_UIDS", "")

if not BOT_TOKEN:
    raise RuntimeError("請在 .env 填入 BOT_TOKEN")
if not _raw_uids:
    raise RuntimeError("請在 .env 填入 ALLOWED_UIDS（逗號分隔）")

ALLOWED_UIDS: set[int] = {int(uid.strip()) for uid in _raw_uids.split(",") if uid.strip()}

# 選用：把私訊中提到「策略」的訊息轉交給外部程式處理（不設定就停用）。
# STRATEGY_HOOK_CMD 例："python3 -m your_package.hook"；程式會在後面附加 chat_id、時間戳、訊息文字三個參數。
STRATEGY_HOOK_CMD = shlex.split(os.getenv("STRATEGY_HOOK_CMD", ""))
STRATEGY_HOOK_CWD = os.getenv("STRATEGY_HOOK_CWD") or None

# ─── 簡易 JSON 資料庫 ──────────────────────────────────────
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db.json")
TZ_TPE = timezone(timedelta(hours=8))  # 台北時區


def _load_db() -> dict:
    """載入資料庫，若不存在則初始化。"""
    if not os.path.exists(DB_PATH):
        return {"balance": 0, "records": []}
    with open(DB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _save_db(db: dict) -> None:
    """寫回資料庫。"""
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def _add_record(amount: int, note: str, record_type: str) -> dict:
    """新增一筆紀錄並回傳更新後的資料庫。"""
    db = _load_db()
    db["balance"] += amount
    db["records"].append(
        {
            "type": record_type,
            "amount": amount,
            "note": note,
            "time": datetime.now(TZ_TPE).strftime("%Y-%m-%d %H:%M:%S"),
        }
    )
    _save_db(db)
    return db


# ─── 權限檢查 ──────────────────────────────────────────────
def _is_allowed(update: Update) -> bool:
    return update.effective_user is not None and update.effective_user.id in ALLOWED_UIDS


# ─── 自動刪除回覆（60 秒後）─────────────────────────────────
logger = logging.getLogger(__name__)
AUTO_DELETE_SECONDS = 60


async def _delete_later(message, seconds: int = AUTO_DELETE_SECONDS) -> None:
    """等待指定秒數後刪除訊息。"""
    await asyncio.sleep(seconds)
    try:
        await message.delete()
    except Exception as e:
        logger.debug(f"自動刪除訊息失敗: {e}")


async def _reply(update: Update, text: str) -> None:
    """回覆訊息並排程 60 秒後自動刪除。"""
    msg = await update.message.reply_text(text)
    asyncio.create_task(_delete_later(msg))


# ─── 指令處理：/view ───────────────────────────────────────
async def cmd_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        await _reply(update, "⛔ 不要亂動")
        return
    db = _load_db()
    balance = db["balance"]
    await _reply(update, f"💰 當前餘額：{balance:,} 元")


# ─── 指令處理：/帳本 ──────────────────────────────────────
async def cmd_ledger(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update):
        await _reply(update, "⛔ 不要亂動")
        return
    db = _load_db()
    records = db["records"]

    if not records:
        await _reply(update, "📒 目前沒有任何紀錄。")
        return

    last_10 = records[-10:]
    lines = ["📒 最近 10 筆紀錄：", ""]
    for i, r in enumerate(reversed(last_10), 1):
        sign = "➕" if r["type"] == "income" else "➖"
        lines.append(
            f"{i}. {sign} {abs(r['amount']):,} 元 — {r['note']}  ({r['time']})"
        )

    lines.append("")
    lines.append(f"💰 當前餘額：{db['balance']:,} 元")
    await _reply(update, "\n".join(lines))


# ─── 選用的策略訊息轉交（STRATEGY_HOOK_CMD）────────────────
async def _tail_strategy(update: Update, text: str) -> None:
    """私訊裡提到「策略」的訊息交給 STRATEGY_HOOK_CMD 指定的外部程式處理，把它的輸出傳回去。
    未設定 STRATEGY_HOOK_CMD 時不做任何事。出任何錯都只記一行，不影響記帳。這裡的回覆不自動刪除。"""
    if not STRATEGY_HOOK_CMD:
        return
    try:
        proc = await asyncio.create_subprocess_exec(
            *STRATEGY_HOOK_CMD,
            str(update.effective_chat.id), str(int(update.message.date.timestamp())), text,
            cwd=STRATEGY_HOOK_CWD,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        for line in out.decode("utf-8", "replace").splitlines():
            if line.strip():
                await update.message.reply_text(line.strip())
    except Exception as e:
        logger.warning(f"策略回覆處理失敗: {type(e).__name__}")


# ─── 訊息處理：+XXX / -XXX / 帳本 ─────────────────────────
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    if not text:
        return

    # 判斷是否為本 Bot 關心的訊息
    is_accounting = text[0] in ("+", "-")
    is_ledger = text in ("帳本", "账本")

    if not is_accounting and not is_ledger:
        # 選用：私訊裡提到「策略」→ 交給 STRATEGY_HOOK_CMD 處理（未設定則忽略）
        if "策略" in text and update.effective_chat is not None and update.effective_chat.type == "private":
            await _tail_strategy(update, text)
        return  # 其他不相關的訊息，完全忽略

    # 權限檢查
    if not _is_allowed(update):
        await _reply(update, "⛔ 不要亂動")
        return

    # 「帳本」指令
    if is_ledger:
        await cmd_ledger(update, context)
        return

    # 以下為 +/- 記帳邏輯

    parts = text.split(None, 1)  # 拆成 ["+123", "人名"] 或 ["-456", "片名"]
    amount_str = parts[0]
    note = parts[1] if len(parts) > 1 else "（無備註）"

    try:
        amount = int(amount_str)
    except ValueError:
        await _reply(update, "⚠️ 金額必須是整數，例如：+500 小明")
        return

    if amount == 0:
        await _reply(update, "⚠️ 金額不能為 0。")
        return

    if amount > 0:
        record_type = "income"
        db = _add_record(amount, note, record_type)
        await _reply(update, 
            f"✅ 收入 +{amount:,} 元（{note}）\n💰 當前餘額：{db['balance']:,} 元"
        )
    else:
        record_type = "expense"
        db = _add_record(amount, note, record_type)
        await _reply(update, 
            f"✅ 支出 {amount:,} 元（{note}）\n💰 當前餘額：{db['balance']:,} 元"
        )


# ─── 啟動 Bot ─────────────────────────────────────────────
def main() -> None:
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    # 指令
    app.add_handler(CommandHandler("view", cmd_view))

    # 一般訊息（+/- 記帳、「帳本」查詢）
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    print("🤖 記帳 Bot 已啟動！")
    app.run_polling()


if __name__ == "__main__":
    main()

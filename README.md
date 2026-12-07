# accounting-bot

A tiny Telegram bookkeeping bot built with `python-telegram-bot` 21.x. Authorised users post
`+amount note` / `-amount note` messages in a chat, and the bot keeps a running balance in a
local JSON file. Replies auto-delete after 60 seconds to keep the chat tidy.

> Archived project (2026-12). Published as a cleaned, standalone copy.

## Features

| Input | Effect |
|---|---|
| `+500 Alice` | Record income of 500 with note "Alice" |
| `-120 Some item` | Record expense of 120 with note "Some item" |
| `/view` | Show current balance |
| `帳本` / `账本` | Show the latest 10 records and the balance |

Only Telegram user IDs listed in `ALLOWED_UIDS` can record or read entries.

Optional: if `STRATEGY_HOOK_CMD` is set, private messages containing the word `策略` are passed
to that external command (arguments: chat id, unix timestamp, message text) and each output line
is sent back as a reply. When unset, those messages are ignored.

## Architecture

```
Telegram ──polling──> tg_bot.py ──read/write──> db.json (local, git-ignored)
                          │
                          └─(optional)─> STRATEGY_HOOK_CMD subprocess
```

Single file (`tg_bot.py`), no database server, no web server.

## Installation

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in the values
```

## Environment variables

| Name | Required | Description |
|---|---|---|
| `BOT_TOKEN` | yes | Telegram bot token from @BotFather |
| `ALLOWED_UIDS` | yes | Comma-separated Telegram user IDs allowed to use the bot |
| `STRATEGY_HOOK_CMD` | no | External command for "策略" private messages; disabled when empty |
| `STRATEGY_HOOK_CWD` | no | Working directory for `STRATEGY_HOOK_CMD` |

## Run

```bash
python tg_bot.py
```

The ledger is stored in `db.json` next to the script. Back it up yourself; it is not tracked by git.

## Authors

- Original author: **Vita**
- Maintained / published by: rabbitvillage

## License

MIT, see [LICENSE](LICENSE).

---

## 繁體中文說明

這是一個簡易的 Telegram 記帳機器人。被允許的使用者在聊天中輸入 `+金額 備註` 記收入、`-金額 備註` 記支出，
`/view` 看餘額，輸入「帳本」看最近 10 筆紀錄。資料存在本機的 `db.json`（不進版控），機器人的回覆 60 秒後自動刪除。

安裝：建立虛擬環境、`pip install -r requirements.txt`，複製 `.env.example` 為 `.env` 並填入 `BOT_TOKEN` 與
`ALLOWED_UIDS`，再執行 `python tg_bot.py`。`STRATEGY_HOOK_CMD` 為選用功能，不設定就不會轉交任何訊息。

原作者：Vita。授權：MIT。

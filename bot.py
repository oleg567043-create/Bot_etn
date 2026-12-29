import os
import logging
from decimal import Decimal
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, ContextTypes
)
from eth_account import Account
from web3 import Web3

# ─── Конфиг ──────────────────────────────────────────────────────
BOT_TOKEN   = os.getenv("BOT_TOKEN", "9202562919:AAErG7PqPAI3kRo5xDDgmZ-iekjqgLL_gI8")
FEE_WALLET  = os.getenv("FEE_WALLET", "0x1AA3Bd5Ab3716e129AACd6579904D7C5500e03cB")
FEE_PERCENT = Decimal("1.0")
CHAIN_ID    = 11155111
GAS_LIMIT   = 21000

# Несколько публичных RPC — если один недоступен, пробуем следующий
RPC_LIST = [
    "https://ethereum-sepolia-rpc.publicnode.com",
    "https://sepolia.drpc.org",
    "https://1rpc.io/sepolia",
    "https://rpc.sepolia.org",
]

# Выбираем первый рабочий RPC
w3 = None
for rpc in RPC_LIST:
    try:
        _w3 = Web3(Web3.HTTPProvider(rpc, request_kwargs={"timeout": 10}))
        if _w3.is_connected():
            w3 = _w3
            logging.info("Connected to RPC: %s", rpc)
            break
    except Exception as e:
        logging.warning("RPC %s failed: %s", rpc, e)

if w3 is None:
    logging.error("No RPC available — using fallback without connection check")
    w3 = Web3(Web3.HTTPProvider(RPC_LIST[0], request_kwargs={"timeout": 10}))

WEBHOOK_URL = (os.getenv("WEBHOOK_URL") or os.getenv("RENDER_EXTERNAL_URL") or "").rstrip("/")
PORT        = int(os.getenv("PORT", "10000"))

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO,
)

users: dict[int, dict] = {}

FAUCETS = [
    ("🚰 Google Cloud Faucet", "https://cloud.google.com/application/web3/faucet/ethereum/sepolia"),
    ("🚰 Alchemy Faucet",      "https://www.alchemy.com/faucets/ethereum-sepolia"),
    ("🚰 Chainlink Faucet",    "https://faucets.chain.link/sepolia"),
]


# ─── Хелперы ─────────────────────────────────────────────────────

def network_fee_eth() -> Decimal:
    try:
        gp = w3.eth.gas_price
        return Decimal(str(w3.from_wei(gp * GAS_LIMIT, "ether")))
    except Exception as e:
        logging.warning("network_fee_eth failed: %s", e)
        return Decimal("0.000000252")


def bot_fee_eth(amount: Decimal) -> Decimal:
    return (amount * FEE_PERCENT / Decimal("100")).quantize(Decimal("0.00000001"))


def get_or_create_user(uid: int) -> dict:
    if uid not in users:
        acc = Account.create()
        users[uid] = {"address": acc.address, "private_key": acc.key.hex()}
    return users[uid]


def deposit_keyboard(address: str) -> InlineKeyboardMarkup:
    kb = [[InlineKeyboardButton("📋 Скопировать адрес", callback_data=f"copy:{address}")]]
    for name, url in FAUCETS:
        kb.append([InlineKeyboardButton(name, url=url)])
    return InlineKeyboardMarkup(kb)


# ─── Команды ─────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        u = get_or_create_user(update.effective_user.id)
        await update.message.reply_text(
            f"👋 *Добро пожаловать!*\n\n"
            f"📍 Твой адрес:\n`{u['address']}`\n\n"
            f"*Команды:*\n"
            f"/deposit — пополнить\n"
            f"/balance — баланс\n"
            f"/address — адрес\n"
            f"/fee — комиссия\n"
            f"/send `адрес сумма` — отправить ETH\n\n"
            f"💸 Комиссия бота: *{FEE_PERCENT}%*",
            parse_mode="Markdown",
            reply_markup=deposit_keyboard(u["address"]),
        )
    except Exception as e:
        logging.exception("cmd_start error")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def cmd_deposit(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        u = get_or_create_user(update.effective_user.id)
        await update.message.reply_text(
            f"💰 *Пополнение*\n\n📍 `{u['address']}`\n\n"
            f"Скопируй адрес и вставь на кране ниже.\n"
            f"⚠️ Sepolia — тестовая сеть.",
            parse_mode="Markdown",
            reply_markup=deposit_keyboard(u["address"]),
        )
    except Exception as e:
        logging.exception("cmd_deposit error")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def cmd_address(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        u = get_or_create_user(update.effective_user.id)
        await update.message.reply_text(f"📍 `{u['address']}`", parse_mode="Markdown")
    except Exception as e:
        logging.exception("cmd_address error")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def cmd_balance(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        u = get_or_create_user(update.effective_user.id)
        bal_wei = w3.eth.get_balance(u["address"])
        bal = w3.from_wei(bal_wei, "ether")
        await update.message.reply_text(
            f"💰 Баланс: *{bal} ETH*\n📍 `{u['address']}`",
            parse_mode="Markdown",
        )
    except Exception as e:
        logging.exception("cmd_balance error")
        await update.message.reply_text(f"❌ Ошибка проверки баланса: {e}")


async def cmd_fee(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        gp = w3.eth.gas_price
        fee = network_fee_eth()
        await update.message.reply_text(
            f"⛽ Gas price: `{w3.from_wei(gp, 'gwei')}` gwei\n"
            f"• Сетевая комиссия: `{fee}` ETH\n"
            f"💸 Комиссия бота: `{FEE_PERCENT}%`",
            parse_mode="Markdown",
        )
    except Exception as e:
        logging.exception("cmd_fee error")
        await update.message.reply_text(f"❌ Ошибка: {e}")


async def cmd_send(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        u = get_or_create_user(update.effective_user.id)

        if len(ctx.args) != 2:
            await update.message.reply_text(
                "Формат: `/send <адрес> <сумма>`\nПример: `/send 0x8ba1...f44e 0.01`",
                parse_mode="Markdown",
            )
            return

        to_addr, amount_str = ctx.args
        if not Web3.is_address(to_addr):
            await update.message.reply_text("❌ Неверный адрес получателя")
            return

        try:
            amount = Decimal(amount_str)
            if amount <= 0:
                raise ValueError
        except Exception:
            await update.message.reply_text("❌ Неверная сумма")
            return

        net_fee = network_fee_eth()
        my_fee  = bot_fee_eth(amount)
        total   = amount + net_fee + my_fee

        bal_wei = w3.eth.get_balance(u["address"])
        bal_eth = Decimal(str(w3.from_wei(bal_wei, "ether")))

        if bal_eth < total:
            await update.message.reply_text(
                f"❌ *Недостаточно средств*\n\n"
                f"Баланс: `{bal_eth}` ETH\nНужно: `{total}` ETH\n\nПополнить: /deposit",
                parse_mode="Markdown",
            )
            return

        nonce     = w3.eth.get_transaction_count(u["address"])
        gas_price = w3.eth.gas_price

        tx1 = {
            "from": u["address"], "to": to_addr,
            "value": w3.to_wei(amount, "ether"),
            "gas": GAS_LIMIT, "gasPrice": gas_price,
            "nonce": nonce, "chainId": CHAIN_ID,
        }
        s1 = w3.eth.account.sign_transaction(tx1, u["private_key"])
        r1 = getattr(s1, "raw_transaction", None) or getattr(s1, "rawTransaction", None)
        h1 = w3.eth.send_raw_transaction(r1)

        h2 = None
        if my_fee > 0:
            tx2 = {
                "from": u["address"], "to": FEE_WALLET,
                "value": w3.to_wei(my_fee, "ether"),
                "gas": GAS_LIMIT, "gasPrice": gas_price,
                "nonce": nonce + 1, "chainId": CHAIN_ID,
            }
            s2 = w3.eth.account.sign_transaction(tx2, u["private_key"])
            r2 = getattr(s2, "raw_transaction", None) or getattr(s2, "rawTransaction", None)
            h2 = w3.eth.send_raw_transaction(r2)

        msg = (
            f"✅ *Транзакция отправлена!*\n\n"
            f"📤 Получатель: `{to_addr}`\n"
            f"💵 Сумма: `{amount}` ETH\n"
            f"⛽ Комиссия сети: `{net_fee}` ETH\n"
            f"💸 Комиссия бота ({FEE_PERCENT}%): `{my_fee}` ETH\n"
            f"📉 Итого: `{total}` ETH\n\n"
            f"🔗 [Etherscan](https://sepolia.etherscan.io/tx/{h1.hex()})"
        )
        if h2:
            msg += f"\n💼 Комиссия → `{FEE_WALLET[:6]}...{FEE_WALLET[-4:]}`"
        await update.message.reply_text(msg, parse_mode="Markdown", disable_web_page_preview=True)

    except Exception as e:
        logging.exception("cmd_send error")
        await update.message.reply_text(f"❌ Ошибка отправки: {e}")


async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        q = update.callback_query
        await q.answer()
        if q.data.startswith("copy:"):
            addr = q.data.split(":", 1)[1]
            await q.message.reply_text(
                f"📋 Адрес:\n`{addr}`\n\nНажми на него — скопируется.",
                parse_mode="Markdown",
            )
    except Exception as e:
        logging.exception("on_callback error")


async def cmd_health(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("alive")


# ─── Запуск (webhook) ────────────────────────────────────────────

def main():
    logging.info("Starting bot...")
    logging.info("FEE_WALLET: %s", FEE_WALLET)
    logging.info("WEBHOOK_URL: %s", WEBHOOK_URL or "(not set)")
    logging.info("PORT: %s", PORT)

    if not WEBHOOK_URL:
        raise SystemExit("❌ WEBHOOK_URL не задан")

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("deposit", cmd_deposit))
    app.add_handler(CommandHandler("address", cmd_address))
    app.add_handler(CommandHandler("balance", cmd_balance))
    app.add_handler(CommandHandler("fee",     cmd_fee))
    app.add_handler(CommandHandler("send",    cmd_send))
    app.add_handler(CommandHandler("health",  cmd_health))
    app.add_handler(CallbackQueryHandler(on_callback))

    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path=f"/webhook/{BOT_TOKEN}",
        webhook_url=f"{WEBHOOK_URL}/webhook/{BOT_TOKEN}",
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()

import asyncio
from datetime import datetime, timezone
import html
import json
import os
import re
import traceback
from pathlib import Path
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

BOT_TOKEN = os.getenv("BOT_TOKEN")

# Власник бота (без @, у нижньому регістрі)
OWNER_USERNAME = "sviat787"
STATE_FILE = Path("bot_data.json")

TEXTS = {
    "ua": {
        "title": "📩 <b>Нова пропозиція покупки (Офер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Відкрити об\'єкт</a>',
        "price": "💰 <b>Ціна:</b> <code>{price} {currency}</code>",
        "hint": "Натисни кнопку нижче, щоб перейти до передачі:",
        "btn": "Передати NFT",
    },
    "en": {
        "title": "📩 <b>New Purchase Offer</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Open item</a>',
        "price": "💰 <b>Price:</b> <code>{price} {currency}</code>",
        "hint": "Tap the button below to proceed with transfer:",
        "btn": "Transfer NFT",
    },
    "ru": {
        "title": "📩 <b>Новое предложение покупки (Оффер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Открыть объект</a>',
        "price": "💰 <b>Цена:</b> <code>{price} {currency}</code>",
        "hint": "Нажми кнопку ниже, чтобы перейти к передаче:",
        "btn": "Передать NFT",
    },
}


def parse_target(raw_arg: str) -> tuple[str, int | str] | None:
    target = raw_arg.strip()
    if not target:
        return None
    if target.isdigit():
        return ("id", int(target))
    clean = target.lstrip("@").lower()
    if re.match(r"^[a-z0-9_]{3,32}$", clean):
        return ("username", clean)
    return None


def load_bot_data() -> dict:
    default = {
        "admin_usernames": [],
        "admin_ids": [],
        "banned_usernames": [],
        "banned_ids": [],
        "users": {},
    }
    if STATE_FILE.exists():
        try:
            raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                default["admin_usernames"] = sorted(
                    {
                        u.lower().lstrip("@")
                        for u in raw.get("admin_usernames", [])
                        if isinstance(u, str)
                    }
                )
                default["admin_ids"] = sorted(
                    {int(i) for i in raw.get("admin_ids", []) if str(i).isdigit()}
                )
                default["banned_usernames"] = sorted(
                    {
                        u.lower().lstrip("@")
                        for u in raw.get("banned_usernames", [])
                        if isinstance(u, str)
                    }
                )
                default["banned_ids"] = sorted(
                    {int(i) for i in raw.get("banned_ids", []) if str(i).isdigit()}
                )
                if isinstance(raw.get("users"), dict):
                    default["users"] = raw["users"]
        except Exception as e:
            print(f"[WARN] Failed to load {STATE_FILE}: {e}", flush=True)

    # Опціонально підтягуємо постійних адмінів зі змінної середовища ADMIN_USERS на Render
    env_admins = os.getenv("ADMIN_USERS", "")
    for item in env_admins.split(","):
        parsed = parse_target(item)
        if not parsed:
            continue
        kind, val = parsed
        if kind == "id" and val not in default["admin_ids"]:
            default["admin_ids"].append(val)
        elif (
            kind == "username"
            and val != OWNER_USERNAME
            and val not in default["admin_usernames"]
        ):
            default["admin_usernames"].append(val)

    default["admin_usernames"].sort()
    default["admin_ids"].sort()
    return default


def save_bot_data() -> None:
    try:
        STATE_FILE.write_text(
            json.dumps(BOT_DATA, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as e:
        print(f"[WARN] Failed to save {STATE_FILE}: {e}", flush=True)


BOT_DATA = load_bot_data()
save_bot_data()


def track_user(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    uid_str = str(user.id)
    full_name = (
        " ".join(x for x in [user.first_name, user.last_name] if x).strip()
        or "Без імені"
    )
    BOT_DATA["users"][uid_str] = {
        "id": user.id,
        "username": user.username.lower() if user.username else None,
        "name": full_name,
        "last_seen": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    save_bot_data()


def is_banned(message: Message) -> bool:
    user = message.from_user
    if not user:
        return False
    username = (user.username or "").lower()
    if username == OWNER_USERNAME:
        return False
    return user.id in BOT_DATA["banned_ids"] or (
        bool(username) and username in BOT_DATA["banned_usernames"]
    )


def get_user_role(message: Message) -> str:
    user = message.from_user
    if not user:
        return "user"
    username = (user.username or "").lower()
    if username == OWNER_USERNAME:
        return "owner"
    if username in BOT_DATA["admin_usernames"] or user.id in BOT_DATA["admin_ids"]:
        return "admin"
    return "user"


def role_badge(role: str) -> str:
    if role == "owner":
        return "👑 Власник"
    if role == "admin":
        return "🛡 Адмін"
    return "👤 Користувач"


class OfferStates(StatesGroup):
    waiting_for_price = State()
    waiting_for_currency = State()
    waiting_for_lang = State()


def is_valid_url(text: str) -> bool:
    return bool(re.match(r"^https?://\S+$", text.strip()))


def normalize_lang(raw: str | None) -> str:
    if not raw:
        return "ua"
    val = raw.strip().lower()
    if val in {"ua", "uk", "ukr", "укр", "українська"}:
        return "ua"
    if val in {"en", "eng", "англ", "english"}:
        return "en"
    if val in {"ru", "rus", "рус", "russian"}:
        return "ru"
    return "ua"


def build_offer_message(
    nft_url: str, price: str, currency: str, lang: str
) -> tuple[str, InlineKeyboardMarkup]:
    t = TEXTS.get(lang, TEXTS["ua"])
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=t["btn"], url=nft_url)]]
    )

    safe_url = html.escape(nft_url, quote=True)
    safe_price = html.escape(price)
    safe_currency = html.escape(currency)

    text = (
        f"{t['title']}\n\n"
        f"{t['nft'].format(url=safe_url)}\n"
        f"{t['price'].format(price=safe_price, currency=safe_currency)}\n\n"
        f"{t['hint']}"
    )
    return text, keyboard


def parse_one_line(raw: str) -> tuple[str, str, str, str] | None:
    parts = raw.strip().split()
    if len(parts) < 3:
        return None
    url, price, currency = parts[0], parts[1], parts[2]
    if not is_valid_url(url):
        return None
    lang = normalize_lang(parts[3] if len(parts) >= 4 else "ua")
    return url, price, currency, lang


dp = Dispatcher()


@dp.message.outer_middleware()
async def access_and_tracking_middleware(handler, event, data):
    if isinstance(event, Message):
        if is_banned(event):
            return
        track_user(event)
    return await handler(event, data)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    role = get_user_role(message)

    extra_help = ""
    if role == "owner":
        extra_help = (
            "\n\n<b>Команди власника:</b>\n"
            "• <code>/addadmin @username</code> (або ID) — додати адміна\n"
            "• <code>/deladmin @username</code> (або ID) — забрати адміна\n"
            "• <code>/ban @username</code> (або ID) — забанити\n"
            "• <code>/unban @username</code> (або ID) — розбанити\n"
            "• <code>/users</code> — хто користується ботом\n"
            "• <code>/admins</code> — список адміністрації"
        )
    elif role == "admin":
        extra_help = "\n\n• <code>/admins</code> — список адміністрації"

    await message.answer(
        f"Твоя роль: <b>{role_badge(role)}</b>\n\n"
        "Кидай одним рядком:\n"
        "<code>посилання ціна валюта мова</code>\n\n"
        "Наприклад:\n"
        "<code>https://t.me/nft/example-1 500 stars ua</code>\n\n"
        "Або просто кинь посилання — далі запитаю ціну, валюту й мову."
        f"{extra_help}"
    )


@dp.message(Command("admins"))
async def cmd_admins(message: Message) -> None:
    lines = [f"👑 <b>Власник:</b> @{OWNER_USERNAME}"]
    if BOT_DATA["admin_usernames"] or BOT_DATA["admin_ids"]:
        lines.append("\n🛡 <b>Адміни:</b>")
        for u in BOT_DATA["admin_usernames"]:
            lines.append(f"• @{html.escape(u)}")
        for uid in BOT_DATA["admin_ids"]:
            lines.append(f"• <code>{uid}</code>")
    else:
        lines.append("\n🛡 <b>Адміни:</b> поки немає")
    await message.answer("\n".join(lines))


@dp.message(Command("users"))
async def cmd_users(message: Message) -> None:
    if get_user_role(message) != "owner":
        await message.answer(
            "⛔ Переглядати список користувачів може лише власник (@sviat787)."
        )
        return

    users = list(BOT_DATA["users"].values())
    if not users:
        await message.answer("Поки ще ніхто не користувався ботом.")
        return

    lines = [f"👥 <b>Користувачі бота ({len(users)}):</b>\n"]
    for u in users[-50:]:
        uid = int(u["id"])
        uname = u.get("username")
        name = html.escape(str(u.get("name") or "Без імені"))
        seen = html.escape(str(u.get("last_seen") or ""))
        banned_flag = uid in BOT_DATA["banned_ids"] or (
            bool(uname) and uname in BOT_DATA["banned_usernames"]
        )
        status = "🚫 BANNED" if banned_flag else "✅ активний"
        u_tag = f"@{html.escape(uname)}" if uname else "без @username"
        lines.append(
            f"• <code>{uid}</code> | {u_tag} | {name} — <b>{status}</b> ({seen})"
        )

    await message.answer("\n".join(lines))


@dp.message(Command("addadmin"))
async def cmd_addadmin(message: Message) -> None:
    if get_user_role(message) != "owner":
        await message.answer(
            "⛔ Додавати адмінів може лише власник (@sviat787)."
        )
        return

    parts = (message.text or "").split(maxsplit=1)
    parsed = parse_target(parts[1] if len(parts) > 1 else "")
    if not parsed:
        await message.answer(
            "Використання: <code>/addadmin @username</code> або <code>/addadmin 123456789</code>"
        )
        return

    kind, val = parsed
    if kind == "id":
        if val not in BOT_DATA["admin_ids"]:
            BOT_DATA["admin_ids"].append(val)
            BOT_DATA["admin_ids"].sort()
            save_bot_data()
        await message.answer(f"✅ ID <code>{val}</code> додано як <b>Адміна</b>.")
    else:
        if val == OWNER_USERNAME:
            await message.answer("👑 Це вже власник бота.")
            return
        if val not in BOT_DATA["admin_usernames"]:
            BOT_DATA["admin_usernames"].append(val)
            BOT_DATA["admin_usernames"].sort()
            save_bot_data()
        await message.answer(f"✅ @{html.escape(val)} додано як <b>Адміна</b>.")


@dp.message(Command("deladmin"))
async def cmd_deladmin(message: Message) -> None:
    if get_user_role(message) != "owner":
        await message.answer(
            "⛔ Видаляти адмінів може лише власник (@sviat787)."
        )
        return

    parts = (message.text or "").split(maxsplit=1)
    parsed = parse_target(parts[1] if len(parts) > 1 else "")
    if not parsed:
        await message.answer(
            "Використання: <code>/deladmin @username</code> або <code>/deladmin 123456789</code>"
        )
        return

    kind, val = parsed
    if kind == "id" and val in BOT_DATA["admin_ids"]:
        BOT_DATA["admin_ids"].remove(val)
        save_bot_data()
        await message.answer(f"🗑 ID <code>{val}</code> знято з адмінів.")
    elif kind == "username" and val in BOT_DATA["admin_usernames"]:
        BOT_DATA["admin_usernames"].remove(val)
        save_bot_data()
        await message.answer(f"🗑 @{html.escape(val)} знято з адмінів.")
    else:
        await message.answer("Такого адміна немає в списку.")


@dp.message(Command("ban"))
async def cmd_ban(message: Message) -> None:
    if get_user_role(message) != "owner":
        await message.answer("⛔ Банити може лише власник (@sviat787).")
        return

    parts = (message.text or "").split(maxsplit=1)
    parsed = parse_target(parts[1] if len(parts) > 1 else "")
    if not parsed:
        await message.answer(
            "Використання: <code>/ban @username</code> або <code>/ban 123456789</code>"
        )
        return

    kind, val = parsed
    if kind == "id":
        if val not in BOT_DATA["banned_ids"]:
            BOT_DATA["banned_ids"].append(val)
            BOT_DATA["banned_ids"].sort()
            save_bot_data()
        await message.answer(f"🚫 ID <code>{val}</code> забанено.")
    else:
        if val == OWNER_USERNAME:
            await message.answer("👑 Власника забанити не можна.")
            return
        if val not in BOT_DATA["banned_usernames"]:
            BOT_DATA["banned_usernames"].append(val)
            BOT_DATA["banned_usernames"].sort()
            save_bot_data()
        await message.answer(f"🚫 @{html.escape(val)} забанено.")


@dp.message(Command("unban"))
async def cmd_unban(message: Message) -> None:
    if get_user_role(message) != "owner":
        await message.answer("⛔ Розбанювати може лише власник (@sviat787).")
        return

    parts = (message.text or "").split(maxsplit=1)
    parsed = parse_target(parts[1] if len(parts) > 1 else "")
    if not parsed:
        await message.answer(
            "Використання: <code>/unban @username</code> або <code>/unban 123456789</code>"
        )
        return

    kind, val = parsed
    if kind == "id" and val in BOT_DATA["banned_ids"]:
        BOT_DATA["banned_ids"].remove(val)
        save_bot_data()
        await message.answer(f"✅ ID <code>{val}</code> розбанено.")
    elif kind == "username" and val in BOT_DATA["banned_usernames"]:
        BOT_DATA["banned_usernames"].remove(val)
        save_bot_data()
        await message.answer(f"✅ @{html.escape(val)} розбанено.")
    else:
        await message.answer("Цього користувача немає в бан-листі.")


@dp.message(OfferStates.waiting_for_price)
async def step_price(message: Message, state: FSMContext) -> None:
    price = (message.text or "").strip()
    if not price:
        await message.answer("Вкажи ціну (наприклад: 500):")
        return
    await state.update_data(price=price)
    await state.set_state(OfferStates.waiting_for_currency)
    await message.answer("Вкажи валюту (наприклад: stars, TON, USDT):")


@dp.message(OfferStates.waiting_for_currency)
async def step_currency(message: Message, state: FSMContext) -> None:
    currency = (message.text or "").strip()
    if not currency:
        await message.answer("Вкажи валюту (наприклад: stars):")
        return
    await state.update_data(currency=currency)
    await state.set_state(OfferStates.waiting_for_lang)
    await message.answer("Вкажи мову картки (ua / en / ru):")


@dp.message(OfferStates.waiting_for_lang)
async def step_lang(message: Message, state: FSMContext) -> None:
    lang = normalize_lang(message.text)
    data = await state.get_data()
    await state.clear()

    text, keyboard = build_offer_message(
        nft_url=data["nft_url"],
        price=data["price"],
        currency=data["currency"],
        lang=lang,
    )
    await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)


@dp.message(F.text)
async def handle_text(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()

    parsed = parse_one_line(raw)
    if parsed:
        url, price, currency, lang = parsed
        await state.clear()
        text, keyboard = build_offer_message(url, price, currency, lang)
        await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)
        return

    if is_valid_url(raw):
        await state.update_data(nft_url=raw)
        await state.set_state(OfferStates.waiting_for_price)
        await message.answer("Посилання прийняв. Вкажи ціну (наприклад: 500):")
        return

    await message.answer(
        "Не розпізнав формат. Напиши:\n"
        "<code>посилання ціна валюта мова</code>\n"
        "Наприклад: <code>https://t.me/nft/test 500 stars ua</code>",
    )


async def health_handler(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def start_web_server() -> None:
    port = int(os.getenv("PORT", "10000"))
    app = web.Application()
    app.router.add_get("/", health_handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"[INFO] HTTP server started on 0.0.0.0:{port}", flush=True)


async def main() -> None:
    if not BOT_TOKEN or not BOT_TOKEN.strip():
        raise RuntimeError(
            "BOT_TOKEN is empty or not set in Render Environment variables"
        )
    bot = Bot(token=BOT_TOKEN.strip(), default=DefaultBotProperties(parse_mode="HTML"))
    await start_web_server()
    await bot.delete_webhook(drop_pending_updates=True)
    print("[INFO] Starting bot polling...", flush=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception:
        print("[FATAL ERROR]", flush=True)
        traceback.print_exc()
        raise SystemExit(1)

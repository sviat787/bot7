import asyncio
from datetime import datetime, timezone
import html
import json
import os
import re
import traceback
import uuid
from pathlib import Path
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

BOT_TOKEN = os.getenv("BOT_TOKEN")

# Власник бота (без @, у нижньому регістрі)
OWNER_USERNAME = "sviat787"
STATE_FILE = Path("bot_data.json")

TEXTS = {
    "ua": {
        "title": "📩 <b>Нова пропозиція покупки (Офер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Відкрити подарунок</a>',
        "price": "💰 <b>Ціна:</b> <code>{price} {currency}</code>",
        "seller": "🏷 <b>Продавець:</b> {seller}",
        "buyer": "🛒 <b>Покупець:</b> {buyer}",
        "fee_note": "ℹ️ Офіційна комісія передачі подарунка в Telegram — <b>25 ⭐️</b>.",
        "hint": "Натисни кнопку нижче, щоб відкрити вікно передачі NFT, а після передачі підтвердь отримання коштів у боті:",
        "btn_transfer": "Передати NFT ↗️",
        "btn_received": "✅ Я передав NFT (отримати {price} {currency})",
        "payout_done": (
            "🎁 <b>{seller} передав(ла) подарунок для {buyer}!</b>\n\n"
            "🖼 <b>NFT:</b> <a href=\"{url}\">Переглянути подарунок</a>\n"
            "💸 <b>Нараховано в бота:</b> <code>{price} {currency}</code>\n"
            "✅ Статус угоди: <b>Виконано</b>"
        ),
        "already_done": "ℹ️ За цим офером виплата вже нарахована.",
    },
    "eu": {
        "title": "📩 <b>New Purchase Offer</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Open gift</a>',
        "price": "💰 <b>Price:</b> <code>{price} {currency}</code>",
        "seller": "🏷 <b>Seller:</b> {seller}",
        "buyer": "🛒 <b>Buyer:</b> {buyer}",
        "fee_note": "ℹ️ Official Telegram gift transfer fee is <b>25 ⭐️</b>.",
        "hint": "Tap the button below to open the NFT transfer window, then confirm to receive your payout in the bot:",
        "btn_transfer": "Transfer NFT ↗️",
        "btn_received": "✅ NFT Transferred (claim {price} {currency})",
        "payout_done": (
            "🎁 <b>{seller} transferred the gift to {buyer}!</b>\n\n"
            "🖼 <b>NFT:</b> <a href=\"{url}\">View gift</a>\n"
            "💸 <b>Credited in bot:</b> <code>{price} {currency}</code>\n"
            "✅ Deal status: <b>Completed</b>"
        ),
        "already_done": "ℹ️ Payout for this offer has already been credited.",
    },
    "ru": {
        "title": "📩 <b>Новое предложение покупки (Оффер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Открыть подарок</a>',
        "price": "💰 <b>Цена:</b> <code>{price} {currency}</code>",
        "seller": "🏷 <b>Продавец:</b> {seller}",
        "buyer": "🛒 <b>Покупатель:</b> {buyer}",
        "fee_note": "ℹ️ Официальная комиссия передачи подарка в Telegram — <b>25 ⭐️</b>.",
        "hint": "Нажми кнопку ниже, чтобы открыть окно передачи NFT, а после передачи подтверди получение в боте:",
        "btn_transfer": "Передать NFT ↗️",
        "btn_received": "✅ Я передал NFT (получить {price} {currency})",
        "payout_done": (
            "🎁 <b>{seller} передал(а) подарок для {buyer}!</b>\n\n"
            "🖼 <b>NFT:</b> <a href=\"{url}\">Посмотреть подарок</a>\n"
            "💸 <b>Зачислено в бота:</b> <code>{price} {currency}</code>\n"
            "✅ Статус сделки: <b>Выполнено</b>"
        ),
        "already_done": "ℹ️ По этому офферу выплата уже зачислена.",
    },
}

LANG_ALIASES = {
    "ua": "ua",
    "uk": "ua",
    "ukr": "ua",
    "юа": "ua",
    "укр": "ua",
    "українська": "ua",
    "eu": "eu",
    "en": "eu",
    "eng": "eu",
    "еу": "eu",
    "ен": "eu",
    "англ": "eu",
    "english": "eu",
    "ru": "ru",
    "rus": "ru",
    "ру": "ru",
    "рус": "ru",
    "russian": "ru",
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


def normalize_username(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip()
    if val in {"-", "none", "нет", "нема"}:
        return None
    if val.startswith("https://t.me/") or val.startswith("http://t.me/"):
        val = val.rstrip("/").split("/")[-1]
    clean = val.lstrip("@")
    if re.match(r"^[a-zA-Z0-9_]{3,32}$", clean):
        return f"@{clean}"
    return val


def load_bot_data() -> dict:
    default = {
        "admin_usernames": [],
        "admin_ids": [],
        "banned_usernames": [],
        "banned_ids": [],
        "users": {},
        "offers": {},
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
                if isinstance(raw.get("offers"), dict):
                    default["offers"] = raw["offers"]
        except Exception as e:
            print(f"[WARN] Failed to load {STATE_FILE}: {e}", flush=True)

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


def is_banned_user(user_id: int | None, username: str | None) -> bool:
    if not user_id and not username:
        return False
    uname = (username or "").lower()
    if uname == OWNER_USERNAME:
        return False
    return (bool(user_id) and user_id in BOT_DATA["banned_ids"]) or (
        bool(uname) and uname in BOT_DATA["banned_usernames"]
    )


def get_user_role(user_id: int | None, username: str | None) -> str:
    uname = (username or "").lower()
    if uname == OWNER_USERNAME:
        return "owner"
    if uname in BOT_DATA["admin_usernames"] or (
        bool(user_id) and user_id in BOT_DATA["admin_ids"]
    ):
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
    waiting_for_seller = State()
    waiting_for_buyer = State()
    waiting_for_lang = State()


def is_valid_url(text: str) -> bool:
    return bool(re.match(r"^https?://\S+$", text.strip()))


def normalize_lang(raw: str | None) -> str:
    if not raw:
        return "ua"
    return LANG_ALIASES.get(raw.strip().lower(), "ua")


def build_transfer_target_url(nft_url: str, buyer: str | None) -> str:
    """
    Повертає посилання для кнопки 'Передати NFT ↗️':
    - Якщо це посилання на конкретний подарунок t.me/nft/..., відкриває його картку в Telegram
      (де офіційно натискається 'Передати' за 25 зірок).
    - Інакше веде на профіль покупця, якщо він вказаний.
    """
    clean_nft = nft_url.strip()
    if "t.me/nft/" in clean_nft:
        return clean_nft
    if buyer and buyer.startswith("@"):
        return f"https://t.me/{buyer.lstrip('@')}"
    return clean_nft


def create_offer(
    nft_url: str,
    price: str,
    currency: str,
    lang: str,
    seller: str | None,
    buyer: str | None,
    creator_id: int | None,
) -> dict:
    offer_id = uuid.uuid4().hex[:8]
    offer = {
        "id": offer_id,
        "nft_url": nft_url.strip(),
        "price": price.strip(),
        "currency": currency.strip(),
        "lang": lang,
        "seller": seller,
        "buyer": buyer,
        "creator_id": creator_id,
        "status": "active",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    BOT_DATA["offers"][offer_id] = offer
    save_bot_data()
    return offer


def build_offer_message(offer: dict) -> tuple[str, InlineKeyboardMarkup]:
    lang = offer.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])

    nft_url = offer["nft_url"]
    price = offer["price"]
    currency = offer["currency"]
    seller = offer.get("seller")
    buyer = offer.get("buyer")
    offer_id = offer["id"]

    transfer_url = build_transfer_target_url(nft_url, buyer)
    confirm_btn_text = t["btn_received"].format(price=price, currency=currency)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t["btn_transfer"], url=transfer_url)],
            [
                InlineKeyboardButton(
                    text=confirm_btn_text, callback_data=f"done:{offer_id}"
                )
            ],
        ]
    )

    lines = [
        t["title"],
        "",
        t["nft"].format(url=html.escape(nft_url, quote=True)),
        t["price"].format(
            price=html.escape(price), currency=html.escape(currency)
        ),
    ]
    if seller:
        lines.append(t["seller"].format(seller=html.escape(seller)))
    if buyer:
        lines.append(t["buyer"].format(buyer=html.escape(buyer)))

    lines.extend(["", t["fee_note"], t["hint"]])
    return "\n".join(lines), keyboard


def parse_one_line(raw: str, default_seller: str | None) -> dict | None:
    """
    Підтримує формати в один рядок (мова завжди визначається за закінченням рядка: ua / ru / eu):
    1) посилання ціна валюта [мова]
    2) посилання ціна валюта @продавець [мова]
    3) посилання ціна валюта @продавець @покупець [мова]
    """
    parts = raw.strip().split()
    if len(parts) < 3:
        return None

    url = parts[0]
    if not is_valid_url(url):
        return None

    price = parts[1]
    currency = parts[2]
    rest = parts[3:]

    lang = "ua"
    if rest and rest[-1].lower() in LANG_ALIASES:
        lang = normalize_lang(rest[-1])
        rest = rest[:-1]

    seller = default_seller
    buyer = None

    if len(rest) >= 1:
        parsed_seller = normalize_username(rest[0])
        if parsed_seller:
            seller = parsed_seller
    if len(rest) >= 2:
        buyer = normalize_username(rest[1])

    return {
        "nft_url": url,
        "price": price,
        "currency": currency,
        "seller": seller,
        "buyer": buyer,
        "lang": lang,
    }


dp = Dispatcher()


@dp.message.outer_middleware()
async def message_access_middleware(handler, event, data):
    if isinstance(event, Message):
        user = event.from_user
        if is_banned_user(user.id if user else None, user.username if user else None):
            return
        track_user(event)
    return await handler(event, data)


@dp.callback_query.outer_middleware()
async def callback_access_middleware(handler, event, data):
    if isinstance(event, CallbackQuery):
        user = event.from_user
        if is_banned_user(user.id if user else None, user.username if user else None):
            await event.answer("Доступ обмежено.", show_alert=True)
            return
    return await handler(event, data)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    user = message.from_user
    role = get_user_role(user.id if user else None, user.username if user else None)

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
        "<b>Кидай одним рядком (мова в кінці: ua / ru / eu):</b>\n"
        "<code>посилання ціна валюта @продавець @покупець мова</code>\n\n"
        "Приклади:\n"
        "• <code>https://t.me/nft/InstantRamen-215050 500 stars @derby @buyer ua</code>\n"
        "• <code>https://t.me/nft/InstantRamen-215050 15 TON @derby @buyer ru</code>\n"
        "• <code>https://t.me/nft/InstantRamen-215050 20 USDT @derby @buyer eu</code>\n\n"
        "Або просто кинь посилання — бот по черзі запитає ціну, валюту, юз продавця, юз покупця та мову."
        f"{extra_help}"
    )


@dp.callback_query(F.data.startswith("done:"))
async def cb_offer_done(callback: CallbackQuery) -> None:
    offer_id = callback.data.split(":", 1)[1]
    offer = BOT_DATA.get("offers", {}).get(offer_id)
    if not offer:
        await callback.answer("Офер не знайдено.", show_alert=True)
        return

    lang = offer.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])

    if offer.get("status") == "completed":
        await callback.answer(t["already_done"], show_alert=True)
        return

    offer["status"] = "completed"
    save_bot_data()

    actor = callback.from_user
    actor_tag = (
        f"@{actor.username}"
        if (actor and actor.username)
        else (actor.first_name if actor else "Продавець")
    )
    seller_display = offer.get("seller") or actor_tag
    buyer_display = offer.get("buyer") or actor_tag

    done_text = t["payout_done"].format(
        seller=html.escape(seller_display),
        buyer=html.escape(buyer_display),
        url=html.escape(offer["nft_url"], quote=True),
        price=html.escape(offer["price"]),
        currency=html.escape(offer["currency"]),
    )

    if callback.message:
        await callback.message.answer(done_text, disable_web_page_preview=False)

    creator_id = offer.get("creator_id")
    if creator_id and (not actor or creator_id != actor.id):
        try:
            await callback.bot.send_message(creator_id, done_text)
        except Exception:
            pass

    await callback.answer(
        f"✅ {offer['price']} {offer['currency']} нараховано в бота!",
        show_alert=True,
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
    user = message.from_user
    if get_user_role(user.id if user else None, user.username if user else None) != "owner":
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
    user = message.from_user
    if get_user_role(user.id if user else None, user.username if user else None) != "owner":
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
    user = message.from_user
    if get_user_role(user.id if user else None, user.username if user else None) != "owner":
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
    user = message.from_user
    if get_user_role(user.id if user else None, user.username if user else None) != "owner":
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
    user = message.from_user
    if get_user_role(user.id if user else None, user.username if user else None) != "owner":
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
    await message.answer("Вкажи валюту (наприклад: stars, TON, GRAM):")


@dp.message(OfferStates.waiting_for_currency)
async def step_currency(message: Message, state: FSMContext) -> None:
    currency = (message.text or "").strip()
    if not currency:
        await message.answer("Вкажи валюту (наприклад: stars):")
        return
    await state.update_data(currency=currency)
    await state.set_state(OfferStates.waiting_for_seller)
    await message.answer("Вкажи юз продавця (@username або <code>-</code> щоб пропустити):")


@dp.message(OfferStates.waiting_for_seller)
async def step_seller(message: Message, state: FSMContext) -> None:
    seller = normalize_username(message.text)
    await state.update_data(seller=seller)
    await state.set_state(OfferStates.waiting_for_buyer)
    await message.answer("Вкажи юз покупця (@username або <code>-</code> щоб пропустити):")


@dp.message(OfferStates.waiting_for_buyer)
async def step_buyer(message: Message, state: FSMContext) -> None:
    buyer = normalize_username(message.text)
    await state.update_data(buyer=buyer)
    await state.set_state(OfferStates.waiting_for_lang)
    await message.answer("Вкажи мову картки (<code>ua</code> / <code>ru</code> / <code>eu</code>):")


@dp.message(OfferStates.waiting_for_lang)
async def step_lang(message: Message, state: FSMContext) -> None:
    lang = normalize_lang(message.text)
    data = await state.get_data()
    await state.clear()

    u = message.from_user
    default_seller = f"@{u.username}" if (u and u.username) else None
    offer = create_offer(
        nft_url=data["nft_url"],
        price=data["price"],
        currency=data["currency"],
        lang=lang,
        seller=data.get("seller") or default_seller,
        buyer=data.get("buyer"),
        creator_id=u.id if u else None,
    )
    text, keyboard = build_offer_message(offer)
    await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)


@dp.message(F.text)
async def handle_text(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    u = message.from_user
    default_seller = f"@{u.username}" if (u and u.username) else None

    parsed = parse_one_line(raw, default_seller=default_seller)
    if parsed:
        await state.clear()
        offer = create_offer(
            nft_url=parsed["nft_url"],
            price=parsed["price"],
            currency=parsed["currency"],
            lang=parsed["lang"],
            seller=parsed["seller"],
            buyer=parsed["buyer"],
            creator_id=u.id if u else None,
        )
        text, keyboard = build_offer_message(offer)
        await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)
        return

    if is_valid_url(raw):
        await state.update_data(nft_url=raw)
        await state.set_state(OfferStates.waiting_for_price)
        await message.answer("Посилання прийняв. Вкажи ціну (наприклад: 500):")
        return

    await message.answer(
        "Не розпізнав формат. Напиши в один рядок:\n"
        "<code>посилання ціна валюта @продавець @покупець мова</code>\n\n"
        "Наприклад:\n"
        "<code>https://t.me/nft/InstantRamen-215050 500 stars @derby @buyer ru</code>\n"
        "Закінчення мови: <code>ua</code> (укр), <code>ru</code> (рос), <code>eu</code> (англ)."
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

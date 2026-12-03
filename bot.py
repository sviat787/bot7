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
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Відкрити об\'єкт</a>',
        "price": "💰 <b>Ціна:</b> <code>{price} {currency}</code>",
        "seller": "🏷 <b>Продавець:</b> {seller}",
        "status": "📌 <b>Статус:</b> {status}",
        "hint": "Натисни кнопку нижче, щоб перейти до передачі:",
        "btn": "Передати NFT",
        "btn_confirm": "✅ Підтвердити передачу",
        "btn_cancel": "❌ Скасувати",
        "btn_open": "🔗 Відкрити NFT",
        "transfer_started": (
            "🔄 <b>Передачу NFT ініційовано</b>\n\n"
            "🆔 Офер: <code>{offer_id}</code>\n"
            "🖼 Об'єкт: <a href=\"{url}\">Відкрити NFT</a>\n"
            "💰 Ціна: <code>{price} {currency}</code>\n"
            "👤 Ініціатор: {actor}\n\n"
            "Перевірте умови та підтвердьте передачу."
        ),
        "transfer_done": (
            "✅ <b>Передачу NFT підтверджено!</b>\n\n"
            "🆔 Офер: <code>{offer_id}</code>\n"
            "🖼 Об'єкт: <a href=\"{url}\">Відкрити NFT</a>\n"
            "💰 Ціна: <code>{price} {currency}</code>\n"
            "👤 Підтвердив: {actor}"
        ),
        "transfer_cancelled": (
            "❌ <b>Передачу оферу <code>{offer_id}</code> скасовано.</b>"
        ),
        "already_done": "ℹ️ Цей офер уже завершено або оброблено.",
    },
    "en": {
        "title": "📩 <b>New Purchase Offer</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Open item</a>',
        "price": "💰 <b>Price:</b> <code>{price} {currency}</code>",
        "seller": "🏷 <b>Seller:</b> {seller}",
        "status": "📌 <b>Status:</b> {status}",
        "hint": "Tap the button below to proceed with transfer:",
        "btn": "Transfer NFT",
        "btn_confirm": "✅ Confirm Transfer",
        "btn_cancel": "❌ Cancel",
        "btn_open": "🔗 Open NFT",
        "transfer_started": (
            "🔄 <b>NFT Transfer Initiated</b>\n\n"
            "🆔 Offer: <code>{offer_id}</code>\n"
            "🖼 Item: <a href=\"{url}\">Open NFT</a>\n"
            "💰 Price: <code>{price} {currency}</code>\n"
            "👤 Actor: {actor}\n\n"
            "Verify details and confirm the transfer."
        ),
        "transfer_done": (
            "✅ <b>NFT Transfer Confirmed!</b>\n\n"
            "🆔 Offer: <code>{offer_id}</code>\n"
            "🖼 Item: <a href=\"{url}\">Open NFT</a>\n"
            "💰 Price: <code>{price} {currency}</code>\n"
            "👤 Confirmed by: {actor}"
        ),
        "transfer_cancelled": (
            "❌ <b>Transfer for offer <code>{offer_id}</code> cancelled.</b>"
        ),
        "already_done": "ℹ️ This offer is already completed or processed.",
    },
    "ru": {
        "title": "📩 <b>Новое предложение покупки (Оффер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Открыть объект</a>',
        "price": "💰 <b>Цена:</b> <code>{price} {currency}</code>",
        "seller": "🏷 <b>Продавец:</b> {seller}",
        "status": "📌 <b>Статус:</b> {status}",
        "hint": "Нажми кнопку ниже, чтобы перейти к передаче:",
        "btn": "Передать NFT",
        "btn_confirm": "✅ Подтвердить передачу",
        "btn_cancel": "❌ Отменить",
        "btn_open": "🔗 Открыть NFT",
        "transfer_started": (
            "🔄 <b>Передача NFT инициирована</b>\n\n"
            "🆔 Оффер: <code>{offer_id}</code>\n"
            "🖼 Объект: <a href=\"{url}\">Открыть NFT</a>\n"
            "💰 Цена: <code>{price} {currency}</code>\n"
            "👤 Инициатор: {actor}\n\n"
            "Проверьте детали и подтвердите передачу."
        ),
        "transfer_done": (
            "✅ <b>Передача NFT подтверждена!</b>\n\n"
            "🆔 Оффер: <code>{offer_id}</code>\n"
            "🖼 Объект: <a href=\"{url}\">Открыть NFT</a>\n"
            "💰 Цена: <code>{price} {currency}</code>\n"
            "👤 Подтвердил: {actor}"
        ),
        "transfer_cancelled": (
            "❌ <b>Передача оффера <code>{offer_id}</code> отменена.</b>"
        ),
        "already_done": "ℹ️ Этот оффер уже завершён или обработан.",
    },
}

STATUS_LABELS = {
    "active": "🟢 Активний",
    "in_transfer": "🟡 У процесі передачі",
    "completed": "✅ Передано",
    "cancelled": "⛔ Скасовано",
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


def format_user_mention(user_id: int | None, username: str | None, name: str | None) -> str:
    if username:
        return f"@{html.escape(username.lstrip('@'))}"
    if user_id:
        return f'<a href="tg://user?id={user_id}">{html.escape(name or str(user_id))}</a>'
    return html.escape(name or "Користувач")


def track_user(message: Message) -> None:
    user = message.from_user
    if not user:
        return
    uid_str = str(user.id)
    full_name = (
        " ".join(x for x in [user.first_name, user.last_name] if x).strip()
        or "Без імені"
    )
    existing = BOT_DATA["users"].get(uid_str, {})
    BOT_DATA["users"][uid_str] = {
        "id": user.id,
        "username": user.username.lower() if user.username else None,
        "name": full_name,
        "use_mode": existing.get("use_mode", "seller"),  # "seller" або "buyer"
        "last_seen": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    save_bot_data()


def get_use_mode(user_id: int | None) -> str:
    if not user_id:
        return "seller"
    u = BOT_DATA["users"].get(str(user_id), {})
    mode = u.get("use_mode", "seller")
    return mode if mode in {"seller", "buyer"} else "seller"


def set_use_mode(user_id: int, mode: str) -> None:
    uid_str = str(user_id)
    if uid_str not in BOT_DATA["users"]:
        BOT_DATA["users"][uid_str] = {
            "id": user_id,
            "username": None,
            "name": "Без імені",
            "use_mode": mode,
            "last_seen": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        }
    else:
        BOT_DATA["users"][uid_str]["use_mode"] = mode
    save_bot_data()


def mode_badge(mode: str) -> str:
    return "🛍 Юз продавця" if mode == "seller" else "🛒 Юз покупця"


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


def create_offer(
    nft_url: str,
    price: str,
    currency: str,
    lang: str,
    seller_id: int | None,
    seller_username: str | None,
    seller_name: str | None,
) -> dict:
    offer_id = uuid.uuid4().hex[:8]
    offer = {
        "id": offer_id,
        "nft_url": nft_url.strip(),
        "price": price.strip(),
        "currency": currency.strip(),
        "lang": lang,
        "seller_id": seller_id,
        "seller_username": seller_username.lower() if seller_username else None,
        "seller_name": seller_name or "Продавець",
        "buyer_id": None,
        "buyer_username": None,
        "buyer_name": None,
        "status": "active",
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    BOT_DATA["offers"][offer_id] = offer
    save_bot_data()
    return offer


def build_offer_message(offer: dict) -> tuple[str, InlineKeyboardMarkup]:
    lang = offer.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])
    offer_id = offer["id"]
    nft_url = offer["nft_url"]
    price = offer["price"]
    currency = offer["currency"]
    status_text = STATUS_LABELS.get(offer.get("status", "active"), offer.get("status", ""))
    seller_str = format_user_mention(
        offer.get("seller_id"),
        offer.get("seller_username"),
        offer.get("seller_name"),
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t["btn"], callback_data=f"transfer:{offer_id}")],
            [InlineKeyboardButton(text=t["btn_open"], url=nft_url)],
        ]
    )

    safe_url = html.escape(nft_url, quote=True)
    safe_price = html.escape(price)
    safe_currency = html.escape(currency)

    text = (
        f"{t['title']} <code>#{html.escape(offer_id)}</code>\n\n"
        f"{t['nft'].format(url=safe_url)}\n"
        f"{t['price'].format(price=safe_price, currency=safe_currency)}\n"
        f"{t['seller'].format(seller=seller_str)}\n"
        f"{t['status'].format(status=html.escape(status_text))}\n\n"
        f"{t['hint']}"
    )
    return text, keyboard


def build_transfer_keyboard(offer_id: str, lang: str) -> InlineKeyboardMarkup:
    t = TEXTS.get(lang, TEXTS["ua"])
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t["btn_confirm"], callback_data=f"confirm_transfer:{offer_id}"
                ),
                InlineKeyboardButton(
                    text=t["btn_cancel"], callback_data=f"cancel_transfer:{offer_id}"
                ),
            ]
        ]
    )


def role_switch_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🛍 Юз продавця", callback_data="mode:seller"),
                InlineKeyboardButton(text="🛒 Юз покупця", callback_data="mode:buyer"),
            ]
        ]
    )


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
    mode = get_use_mode(user.id if user else None)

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
        f"Твоя роль: <b>{role_badge(role)}</b>\n"
        f"Поточний режим: <b>{mode_badge(mode)}</b> (змінити: /role, /seller, /buyer)\n\n"
        "<b>Як продавець:</b> кидай одним рядком:\n"
        "<code>посилання ціна валюта мова</code>\n"
        "Наприклад: <code>https://t.me/nft/example-1 500 stars ua</code>\n"
        "Або просто кинь посилання — далі запитаю ціну, валюту й мову.\n\n"
        "<b>Як покупець:</b> переглядай офери (/offers) та натискай <b>«Передати NFT»</b>."
        f"{extra_help}",
        reply_markup=role_switch_keyboard(),
    )


@dp.message(Command("role"))
async def cmd_role(message: Message) -> None:
    mode = get_use_mode(message.from_user.id if message.from_user else None)
    await message.answer(
        f"Поточний режим: <b>{mode_badge(mode)}</b>\nОбери потрібний юз:",
        reply_markup=role_switch_keyboard(),
    )


@dp.message(Command("seller"))
async def cmd_seller(message: Message) -> None:
    if not message.from_user:
        return
    set_use_mode(message.from_user.id, "seller")
    await message.answer(
        "🛍 Перемкнуто на <b>юз продавця</b>.\n"
        "Надішли посилання на NFT або рядок <code>посилання ціна валюта мова</code>, щоб створити офер."
    )


@dp.message(Command("buyer"))
async def cmd_buyer(message: Message) -> None:
    if not message.from_user:
        return
    set_use_mode(message.from_user.id, "buyer")
    await message.answer(
        "🛒 Перемкнуто на <b>юз покупця</b>.\n"
        "Використовуй <code>/offers</code> для перегляду оферів і натискай <b>«Передати NFT»</b> на потрібній картці."
    )


@dp.message(Command("offers"))
async def cmd_offers(message: Message) -> None:
    offers = list(BOT_DATA.get("offers", {}).values())
    if not offers:
        await message.answer("Поки що немає створених оферів.")
        return

    mode = get_use_mode(message.from_user.id if message.from_user else None)
    uid = message.from_user.id if message.from_user else None

    if mode == "seller" and uid is not None:
        my_offers = [o for o in offers if o.get("seller_id") == uid]
        target_offers = my_offers[-15:] if my_offers else offers[-15:]
        header = (
            f"🛍 <b>Твої офери продавця ({len(my_offers)}):</b>\n"
            if my_offers
            else f"📋 <b>Останні офери ({len(target_offers)}):</b>\n"
        )
    else:
        target_offers = offers[-15:]
        header = f"🛒 <b>Доступні офери для покупця ({len(target_offers)}):</b>\n"

    lines = [header]
    for o in reversed(target_offers):
        st = STATUS_LABELS.get(o.get("status", "active"), o.get("status", ""))
        lines.append(
            f"• <code>{html.escape(o['id'])}</code> | "
            f"<code>{html.escape(o['price'])} {html.escape(o['currency'])}</code> | "
            f"{html.escape(st)} | "
            f"<a href=\"{html.escape(o['nft_url'], quote=True)}\">NFT</a>"
        )
    await message.answer("\n".join(lines), disable_web_page_preview=True)


@dp.callback_query(F.data.startswith("mode:"))
async def cb_set_mode(callback: CallbackQuery) -> None:
    if not callback.from_user:
        return
    new_mode = callback.data.split(":", 1)[1]
    if new_mode not in {"seller", "buyer"}:
        await callback.answer("Невідомий режим", show_alert=True)
        return
    set_use_mode(callback.from_user.id, new_mode)
    await callback.answer(f"Обрано: {mode_badge(new_mode)}")
    if callback.message:
        await callback.message.answer(
            f"Активний режим: <b>{mode_badge(new_mode)}</b>"
        )


@dp.callback_query(F.data.startswith("transfer:"))
async def cb_transfer_nft(callback: CallbackQuery) -> None:
    offer_id = callback.data.split(":", 1)[1]
    offer = BOT_DATA.get("offers", {}).get(offer_id)
    if not offer:
        await callback.answer("Офер не знайдено.", show_alert=True)
        return

    if offer.get("status") == "completed":
        lang = offer.get("lang", "ua")
        await callback.answer(TEXTS[lang]["already_done"], show_alert=True)
        return

    actor = callback.from_user
    actor_id = actor.id if actor else None
    actor_uname = actor.username if actor else None
    actor_name = (
        " ".join(x for x in [actor.first_name, actor.last_name] if x).strip()
        if actor
        else "Користувач"
    )
    actor_mode = get_use_mode(actor_id)

    offer["status"] = "in_transfer"
    if actor_mode == "buyer":
        offer["buyer_id"] = actor_id
        offer["buyer_username"] = actor_uname.lower() if actor_uname else None
        offer["buyer_name"] = actor_name
    elif offer.get("seller_id") is None:
        offer["seller_id"] = actor_id
        offer["seller_username"] = actor_uname.lower() if actor_uname else None
        offer["seller_name"] = actor_name

    save_bot_data()

    lang = offer.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])
    actor_str = format_user_mention(actor_id, actor_uname, actor_name)

    msg_text = t["transfer_started"].format(
        offer_id=html.escape(offer_id),
        url=html.escape(offer["nft_url"], quote=True),
        price=html.escape(offer["price"]),
        currency=html.escape(offer["currency"]),
        actor=f"{actor_str} ({html.escape(mode_badge(actor_mode))})",
    )

    if callback.message:
        await callback.message.answer(
            msg_text,
            reply_markup=build_transfer_keyboard(offer_id, lang),
            disable_web_page_preview=False,
        )

    seller_id = offer.get("seller_id")
    if seller_id and seller_id != actor_id:
        try:
            await callback.bot.send_message(
                seller_id,
                f"🔔 Покупець {actor_str} натиснув <b>«Передати NFT»</b> за офером <code>{html.escape(offer_id)}</code>.",
            )
        except Exception:
            pass

    await callback.answer("Передачу NFT запущено!")


@dp.callback_query(F.data.startswith("confirm_transfer:"))
async def cb_confirm_transfer(callback: CallbackQuery) -> None:
    offer_id = callback.data.split(":", 1)[1]
    offer = BOT_DATA.get("offers", {}).get(offer_id)
    if not offer:
        await callback.answer("Офер не знайдено.", show_alert=True)
        return

    if offer.get("status") == "completed":
        lang = offer.get("lang", "ua")
        await callback.answer(TEXTS[lang]["already_done"], show_alert=True)
        return

    offer["status"] = "completed"
    save_bot_data()

    actor = callback.from_user
    actor_str = format_user_mention(
        actor.id if actor else None,
        actor.username if actor else None,
        " ".join(x for x in [actor.first_name, actor.last_name] if x).strip()
        if actor
        else "Користувач",
    )

    lang = offer.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])
    done_text = t["transfer_done"].format(
        offer_id=html.escape(offer_id),
        url=html.escape(offer["nft_url"], quote=True),
        price=html.escape(offer["price"]),
        currency=html.escape(offer["currency"]),
        actor=actor_str,
    )

    if callback.message:
        await callback.message.edit_text(done_text, disable_web_page_preview=False)

    for target_id in {offer.get("seller_id"), offer.get("buyer_id")}:
        if target_id and (not actor or target_id != actor.id):
            try:
                await callback.bot.send_message(target_id, done_text)
            except Exception:
                pass

    await callback.answer("Передачу підтверджено!")


@dp.callback_query(F.data.startswith("cancel_transfer:"))
async def cb_cancel_transfer(callback: CallbackQuery) -> None:
    offer_id = callback.data.split(":", 1)[1]
    offer = BOT_DATA.get("offers", {}).get(offer_id)
    if not offer:
        await callback.answer("Офер не знайдено.", show_alert=True)
        return

    offer["status"] = "cancelled"
    save_bot_data()

    lang = offer.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])
    cancel_text = t["transfer_cancelled"].format(offer_id=html.escape(offer_id))

    if callback.message:
        await callback.message.edit_text(cancel_text)
    await callback.answer("Скасовано")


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
        umode = mode_badge(u.get("use_mode", "seller"))
        banned_flag = uid in BOT_DATA["banned_ids"] or (
            bool(uname) and uname in BOT_DATA["banned_usernames"]
        )
        status = "🚫 BANNED" if banned_flag else "✅ активний"
        u_tag = f"@{html.escape(uname)}" if uname else "без @username"
        lines.append(
            f"• <code>{uid}</code> | {u_tag} | {name} | {umode} — <b>{status}</b> ({seen})"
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

    u = message.from_user
    offer = create_offer(
        nft_url=data["nft_url"],
        price=data["price"],
        currency=data["currency"],
        lang=lang,
        seller_id=u.id if u else None,
        seller_username=u.username if u else None,
        seller_name=" ".join(x for x in [u.first_name, u.last_name] if x).strip()
        if u
        else "Продавець",
    )
    text, keyboard = build_offer_message(offer)
    await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)


@dp.message(F.text)
async def handle_text(message: Message, state: FSMContext) -> None:
    raw = (message.text or "").strip()
    u = message.from_user
    mode = get_use_mode(u.id if u else None)

    parsed = parse_one_line(raw)
    if parsed:
        url, price, currency, lang = parsed
        await state.clear()
        offer = create_offer(
            nft_url=url,
            price=price,
            currency=currency,
            lang=lang,
            seller_id=u.id if u else None,
            seller_username=u.username if u else None,
            seller_name=" ".join(x for x in [u.first_name, u.last_name] if x).strip()
            if u
            else "Продавець",
        )
        text, keyboard = build_offer_message(offer)
        await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)
        return

    if is_valid_url(raw):
        await state.update_data(nft_url=raw)
        await state.set_state(OfferStates.waiting_for_price)
        await message.answer("Посилання прийняв. Вкажи ціну (наприклад: 500):")
        return

    if mode == "buyer":
        await message.answer(
            "Ти зараз у <b>юзі покупця</b>. Використай <code>/offers</code> для списку оферів або натисни <b>«Передати NFT»</b> на картці оферу.\n"
            "Щоб створити офер як продавець, напиши <code>посилання ціна валюта мова</code> або перемкни режим через <code>/seller</code>."
        )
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

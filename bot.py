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

# Власник бота та отримувач за замовчуванням (без @, у нижньому регістрі)
OWNER_USERNAME = "sviat787"
DEFAULT_TRANSFER_TARGET = "@sviat787"
STATE_FILE = Path("bot_data.json")

TEXTS = {
    "ua": {
        "title": "📩 <b>Нова пропозиція покупки (Офер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Відкрити об\'єкт</a>',
        "price": "💰 <b>Ціна:</b> <code>{price} {currency}</code>",
        "owner": "👑 <b>Акаунт, який передає:</b> {owner}",
        "target": "🎯 <b>Кому передається:</b> {target}",
        "link": "🔗 <b>Посилання на передачу:</b> <code>{transfer_url}</code>",
        "hint": "Натисни кнопку нижче, щоб перейти до передачі:",
        "btn": "Передати NFT ↗️",
        "btn_confirm": "✅ Я передав NFT",
        "transfer_opened": (
            "🔄 <b>Передача NFT для {target}</b>\n\n"
            "🖼 <b>NFT:</b> <a href=\"{nft_url}\">Відкрити об'єкт</a>\n"
            "👑 <b>Хто передає:</b> {owner}\n"
            "🎯 <b>Кому передається:</b> {target}\n"
            "💰 <b>Ціна:</b> <code>{price} {currency}</code>\n\n"
            "Тисни <b>«Передати NFT ↗️»</b>, щоб перейти до передачі в Telegram, а потім натисни <b>«Я передав NFT»</b>:"
        ),
        "withdraw_3d": (
            "🎁 <b>NFT передано для {target}!</b>\n"
            "👑 <b>Передав:</b> {owner}\n"
            "⭐️ <b>{price} {currency} ви отримаєте в нашому боті.</b>\n"
            "⏳ <b>Вивід буде через 3 дні.</b>"
        ),
        "already_done": "ℹ️ За цим офером передачу вже підтверджено.",
    },
    "eu": {
        "title": "📩 <b>New Purchase Offer</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Open item</a>',
        "price": "💰 <b>Price:</b> <code>{price} {currency}</code>",
        "owner": "👑 <b>Sender account:</b> {owner}",
        "target": "🎯 <b>Transfer to:</b> {target}",
        "link": "🔗 <b>Transfer link:</b> <code>{transfer_url}</code>",
        "hint": "Tap the button below to proceed with transfer:",
        "btn": "Transfer NFT ↗️",
        "btn_confirm": "✅ I transferred NFT",
        "transfer_opened": (
            "🔄 <b>NFT Transfer to {target}</b>\n\n"
            "🖼 <b>NFT:</b> <a href=\"{nft_url}\">Open item</a>\n"
            "👑 <b>Sender:</b> {owner}\n"
            "🎯 <b>Recipient:</b> {target}\n"
            "💰 <b>Price:</b> <code>{price} {currency}</code>\n\n"
            "Tap <b>«Transfer NFT ↗️»</b> to open transfer in Telegram, then tap <b>«I transferred NFT»</b>:"
        ),
        "withdraw_3d": (
            "🎁 <b>NFT transferred to {target}!</b>\n"
            "👑 <b>Transferred by:</b> {owner}\n"
            "⭐️ <b>You will receive {price} {currency} in our bot.</b>\n"
            "⏳ <b>Withdrawal will be available in 3 days.</b>"
        ),
        "already_done": "ℹ️ Transfer for this offer is already confirmed.",
    },
    "ru": {
        "title": "📩 <b>Новое предложение покупки (Оффер)</b>",
        "nft": '🖼 <b>NFT:</b> <a href="{url}">Открыть объект</a>',
        "price": "💰 <b>Цена:</b> <code>{price} {currency}</code>",
        "owner": "👑 <b>Аккаунт, который передаёт:</b> {owner}",
        "target": "🎯 <b>Кому передаётся:</b> {target}",
        "link": "🔗 <b>Ссылка на передачу:</b> <code>{transfer_url}</code>",
        "hint": "Нажми кнопку ниже, чтобы перейти к передаче:",
        "btn": "Передать NFT ↗️",
        "btn_confirm": "✅ Я передал NFT",
        "transfer_opened": (
            "🔄 <b>Передача NFT для {target}</b>\n\n"
            "🖼 <b>NFT:</b> <a href=\"{nft_url}\">Открыть объект</a>\n"
            "👑 <b>Кто передаёт:</b> {owner}\n"
            "🎯 <b>Кому передаётся:</b> {target}\n"
            "💰 <b>Цена:</b> <code>{price} {currency}</code>\n\n"
            "Жми <b>«Передать NFT ↗️»</b>, чтобы открыть передачу в Telegram, а затем нажми <b>«Я передал NFT»</b>:"
        ),
        "withdraw_3d": (
            "🎁 <b>NFT передан для {target}!</b>\n"
            "👑 <b>Передал:</b> {owner}\n"
            "⭐️ <b>{price} {currency} вы получите в нашем боте.</b>\n"
            "⏳ <b>Вывод будет через 3 дня.</b>"
        ),
        "already_done": "ℹ️ По этому офферу передача уже подтверждена.",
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

YES_ALIASES = {"1", "yes", "y", "да", "так", "on", "true", "+", "ага", "ок"}
NO_ALIASES = {"0", "no", "n", "нет", "ні", "off", "false", "-", "не"}
TRANSFER_FLAGS = {"tr", "transfer", "передача", "передать"}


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


def normalize_handle(raw: str | None) -> str | None:
    if not raw:
        return None
    val = raw.strip()
    if val.lower() in {"-", "none", "нет", "нема"}:
        return None
    if val.startswith("https://t.me/") or val.startswith("http://t.me/"):
        val = val.rstrip("/").split("/")[-1]
    clean = val.lstrip("@")
    if re.match(r"^[a-zA-Z0-9_]{3,32}$", clean):
        return f"@{clean}"
    return val


def parse_bool_choice(raw: str | None) -> bool | None:
    if not raw:
        return None
    val = raw.strip().lower()
    if val in YES_ALIASES:
        return True
    if val in NO_ALIASES:
        return False
    return None


def load_bot_data() -> dict:
    default = {
        "admin_usernames": [],
        "admin_ids": [],
        "banned_usernames": [],
        "banned_ids": [],
        "users": {},
        "transfers": {},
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
                if isinstance(raw.get("transfers"), dict):
                    default["transfers"] = raw["transfers"]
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


def is_staff(message: Message) -> bool:
    return get_user_role(message) in {"owner", "admin"}


def role_badge(role: str) -> str:
    if role == "owner":
        return "👑 Власник"
    if role == "admin":
        return "🛡 Адмін"
    return "👤 Користувач"


class OfferStates(StatesGroup):
    waiting_for_price = State()
    waiting_for_currency = State()
    waiting_for_owner = State()
    waiting_for_staff_transfer_mode = State()
    waiting_for_staff_target = State()
    waiting_for_lang = State()


class BroadcastStates(StatesGroup):
    waiting_for_text = State()


def is_valid_url(text: str) -> bool:
    return bool(re.match(r"^https?://\S+$", text.strip()))


def normalize_lang(raw: str | None) -> str:
    if not raw:
        return "ua"
    return LANG_ALIASES.get(raw.strip().lower(), "ua")


def make_tg_button_url(nft_url: str, target: str | None, transfer_enabled: bool) -> str:
    clean_nft = nft_url.strip()
    if transfer_enabled:
        if "t.me/nft/" in clean_nft:
            return clean_nft
        clean_target = (target or DEFAULT_TRANSFER_TARGET).lstrip("@").strip()
        if clean_target:
            return f"https://t.me/{clean_target}"
    return clean_nft


def make_bot_start_link(bot_username: str | None, tr_id: str, fallback_url: str) -> str:
    if bot_username:
        return f"https://t.me/{bot_username.lstrip('@')}?start=tr_{tr_id}"
    return fallback_url


def create_transfer_record(
    nft_url: str,
    price: str,
    currency: str,
    lang: str,
    nft_owner: str | None,
    transfer_enabled: bool,
    transfer_target: str | None,
    bot_username: str | None,
) -> dict:
    tr_id = uuid.uuid4().hex[:8]
    effective_target = transfer_target or DEFAULT_TRANSFER_TARGET
    tg_btn_url = make_tg_button_url(nft_url, effective_target, transfer_enabled)
    bot_link = make_bot_start_link(bot_username, tr_id, tg_btn_url)

    record = {
        "id": tr_id,
        "nft_url": nft_url.strip(),
        "tg_btn_url": tg_btn_url,
        "bot_link": bot_link,
        "price": price.strip(),
        "currency": currency.strip(),
        "lang": lang,
        "nft_owner": nft_owner,
        "transfer_enabled": bool(transfer_enabled),
        "transfer_target": effective_target if transfer_enabled else None,
        "status": "active",
    }
    BOT_DATA["transfers"][tr_id] = record
    save_bot_data()
    return record


def build_offer_message(record: dict) -> tuple[str, InlineKeyboardMarkup]:
    lang = record.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])

    nft_url = record["nft_url"]
    tg_btn_url = record.get("tg_btn_url") or nft_url
    bot_link = record.get("bot_link") or tg_btn_url
    price = record["price"]
    currency = record["currency"]
    nft_owner = record.get("nft_owner") or "—"
    transfer_enabled = bool(record.get("transfer_enabled"))
    transfer_target = record.get("transfer_target")

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t["btn"], url=tg_btn_url)],
        ]
    )

    lines = [
        t["title"],
        "",
        t["nft"].format(url=html.escape(nft_url, quote=True)),
        t["price"].format(price=html.escape(price), currency=html.escape(currency)),
        t["owner"].format(owner=html.escape(nft_owner)),
    ]
    if transfer_enabled and transfer_target:
        lines.append(t["target"].format(target=html.escape(transfer_target)))
    lines.extend(
        [
            t["link"].format(transfer_url=html.escape(bot_link)),
            "",
            t["hint"],
        ]
    )
    return "\n".join(lines), keyboard


def build_opened_transfer_card(record: dict) -> tuple[str, InlineKeyboardMarkup]:
    lang = record.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])
    tr_id = record["id"]
    nft_url = record["nft_url"]
    tg_btn_url = record.get("tg_btn_url") or nft_url
    owner = record.get("nft_owner") or "—"
    transfer_enabled = bool(record.get("transfer_enabled"))
    target = record.get("transfer_target") or DEFAULT_TRANSFER_TARGET

    text = t["transfer_opened"].format(
        target=html.escape(target),
        nft_url=html.escape(nft_url, quote=True),
        owner=html.escape(owner),
        price=html.escape(record["price"]),
        currency=html.escape(record["currency"]),
    )

    rows = [[InlineKeyboardButton(text=t["btn"], url=tg_btn_url)]]
    if transfer_enabled:
        rows.append(
            [InlineKeyboardButton(text=t["btn_confirm"], callback_data=f"tr_ok:{tr_id}")]
        )

    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def parse_one_line(
    raw: str, default_owner: str | None, staff: bool
) -> tuple[dict | None, bool]:
    parts = raw.strip().split()
    if len(parts) < 3:
        return None, False
    url, price, currency = parts[0], parts[1], parts[2]
    if not is_valid_url(url):
        return None, False

    rest = parts[3:]
    lang = "ua"
    if rest and rest[-1].lower() in LANG_ALIASES:
        lang = normalize_lang(rest[-1])
        rest = rest[:-1]

    explicit_flag: bool | None = None
    filtered_rest: list[str] = []
    for item in rest:
        low = item.lower()
        if low in TRANSFER_FLAGS:
            explicit_flag = True
        elif low in {"no-tr", "notr", "без-передачи", "без_передачі"}:
            explicit_flag = False
        else:
            filtered_rest.append(item)

    nft_owner = default_owner
    handles = [h for h in (normalize_handle(x) for x in filtered_rest) if h]
    if len(handles) >= 1:
        nft_owner = handles[0]

    custom_target = handles[1] if len(handles) >= 2 else None
    restricted_used = False

    if staff:
        transfer_enabled = (
            explicit_flag if explicit_flag is not None else bool(custom_target)
        )
        transfer_target = (
            (custom_target or DEFAULT_TRANSFER_TARGET) if transfer_enabled else None
        )
    else:
        if explicit_flag is True or custom_target is not None:
            restricted_used = True
        transfer_enabled = False
        transfer_target = None

    return (
        {
            "nft_url": url,
            "price": price,
            "currency": currency,
            "nft_owner": nft_owner,
            "transfer_enabled": transfer_enabled,
            "transfer_target": transfer_target,
            "lang": lang,
        },
        restricted_used,
    )


async def send_broadcast(bot: Bot, raw_text: str) -> tuple[int, int]:
    sent = 0
    failed = 0
    for uid_str, u_data in list(BOT_DATA["users"].items()):
        try:
            uid = int(uid_str)
        except ValueError:
            continue
        uname = (u_data.get("username") or "").lower()
        if uid in BOT_DATA["banned_ids"] or (
            uname and uname in BOT_DATA["banned_usernames"]
        ):
            continue
        try:
            await bot.send_message(uid, raw_text)
            sent += 1
            await asyncio.sleep(0.03)
        except Exception:
            failed += 1
    return sent, failed


dp = Dispatcher()


@dp.message.outer_middleware()
async def access_and_tracking_middleware(handler, event, data):
    if isinstance(event, Message):
        if is_banned(event):
            return
        track_user(event)
    return await handler(event, data)


@dp.callback_query.outer_middleware()
async def callback_access_middleware(handler, event, data):
    if isinstance(event, CallbackQuery):
        user = event.from_user
        uname = (user.username or "").lower() if user else ""
        uid = user.id if user else 0
        if uname != OWNER_USERNAME and (
            uid in BOT_DATA["banned_ids"]
            or (bool(uname) and uname in BOT_DATA["banned_usernames"])
        ):
            await event.answer("Доступ обмежено.", show_alert=True)
            return
    return await handler(event, data)


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    raw_text = (message.text or "").strip()
    parts = raw_text.split(maxsplit=1)

    if len(parts) == 2 and parts[1].startswith("tr_"):
        tr_id = parts[1].removeprefix("tr_")
        record = BOT_DATA.get("transfers", {}).get(tr_id)
        if not record:
            await message.answer("Посилання передачі недійсне або застаріле.")
            return
        text, keyboard = build_opened_transfer_card(record)
        await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)
        return

    role = get_user_role(message)
    staff = is_staff(message)

    staff_help = ""
    if staff:
        staff_help = (
            "\n\n<b>Функція передачі (лише адміни / власник):</b>\n"
            f"• У рядку можна додати <code>tr</code> та/або отримувача (за замовчуванням <code>{DEFAULT_TRANSFER_TARGET}</code>)\n"
            f"• Приклад: <code>https://t.me/nft/example-1 500 stars @sender {DEFAULT_TRANSFER_TARGET} tr ru</code>\n"
            "\n<b>Команди адміна / власника:</b>\n"
            "• <code>/broadcast текст</code> — оголошення всім користувачам\n"
            "• <code>/stats</code> — статистика бота\n"
            "• <code>/userinfo @username або ID</code> — інфо про користувача\n"
            "• <code>/admins</code> — список адміністрації"
        )
    if role == "owner":
        staff_help += (
            "\n<b>Команди власника:</b>\n"
            "• <code>/addadmin @username</code> (або ID)\n"
            "• <code>/deladmin @username</code> (або ID)\n"
            "• <code>/ban @username</code> (або ID)\n"
            "• <code>/unban @username</code> (або ID)\n"
            "• <code>/users</code> — список користувачів"
        )

    await message.answer(
        f"Твоя роль: <b>{role_badge(role)}</b>\n\n"
        "Кидай одним рядком:\n"
        "<code>посилання ціна валюта @власник мова</code>\n\n"
        "Приклади:\n"
        "• <code>https://t.me/nft/example-1 500 stars @owner ru</code>\n"
        "• <code>https://t.me/nft/example-1 20 TON @owner eu</code>\n"
        "• <code>https://t.me/nft/example-1 100 stars @owner ua</code>\n\n"
        "Мова в кінці: <code>ua</code>, <code>ru</code>, <code>eu</code>."
        f"{staff_help}"
    )


@dp.callback_query(F.data.startswith("tr_ok:"))
async def cb_transfer_confirmed(callback: CallbackQuery) -> None:
    tr_id = callback.data.split(":", 1)[1]
    record = BOT_DATA.get("transfers", {}).get(tr_id)
    if not record:
        await callback.answer("Запис не знайдено.", show_alert=True)
        return

    if not record.get("transfer_enabled"):
        await callback.answer("Ця функція передачі не увімкнена для картки.", show_alert=True)
        return

    lang = record.get("lang", "ua")
    t = TEXTS.get(lang, TEXTS["ua"])

    if record.get("status") == "completed":
        await callback.answer(t["already_done"], show_alert=True)
        return

    record["status"] = "completed"
    save_bot_data()

    actor = callback.from_user
    actor_tag = (
        f"@{actor.username}"
        if (actor and actor.username)
        else (actor.first_name if actor else "Користувач")
    )
    owner_display = record.get("nft_owner") or actor_tag
    target_display = record.get("transfer_target") or DEFAULT_TRANSFER_TARGET

    done_text = t["withdraw_3d"].format(
        target=html.escape(target_display),
        owner=html.escape(owner_display),
        price=html.escape(record["price"]),
        currency=html.escape(record["currency"]),
    )
    if callback.message:
        await callback.message.answer(done_text)
    await callback.answer(done_text, show_alert=True)


@dp.message(Command("broadcast", "announce"))
async def cmd_broadcast(message: Message, state: FSMContext, bot: Bot) -> None:
    if not is_staff(message):
        await message.answer("⛔ Робити оголошення можуть лише адміни та власник.")
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) == 2 and parts[1].strip():
        sent, failed = await send_broadcast(bot, parts[1].strip())
        await message.answer(
            f"📢 Оголошення надіслано.\n✅ Доставлено: <b>{sent}</b>\n⚠️ Помилок: <b>{failed}</b>"
        )
        return

    await state.set_state(BroadcastStates.waiting_for_text)
    await message.answer("📢 Напиши текст оголошення для всіх користувачів:")


@dp.message(BroadcastStates.waiting_for_text)
async def step_broadcast_text(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    raw = (message.text or "").strip()
    if not raw:
        await message.answer("Текст оголошення порожній.")
        return
    sent, failed = await send_broadcast(bot, raw)
    await message.answer(
        f"📢 Оголошення надіслано.\n✅ Доставлено: <b>{sent}</b>\n⚠️ Помилок: <b>{failed}</b>"
    )


@dp.message(Command("stats"))
async def cmd_stats(message: Message) -> None:
    if not is_staff(message):
        await message.answer("⛔ Статистика доступна лише адмінам та власнику.")
        return

    admins_cnt = len(BOT_DATA["admin_usernames"]) + len(BOT_DATA["admin_ids"])
    banned_cnt = len(BOT_DATA["banned_usernames"]) + len(BOT_DATA["banned_ids"])
    tr_cnt = len(BOT_DATA.get("transfers", {}))

    await message.answer(
        "📊 <b>Статистика бота:</b>\n\n"
        f"👥 Користувачів у базі: <b>{len(BOT_DATA['users'])}</b>\n"
        f"🛡 Адмінів (крім власника): <b>{admins_cnt}</b>\n"
        f"🚫 Забанених: <b>{banned_cnt}</b>\n"
        f"🔗 Згенерованих карток: <b>{tr_cnt}</b>"
    )


@dp.message(Command("userinfo"))
async def cmd_userinfo(message: Message) -> None:
    if not is_staff(message):
        await message.answer("⛔ Переглядати профіль користувачів можуть лише адміни та власник.")
        return

    parts = (message.text or "").split(maxsplit=1)
    parsed = parse_target(parts[1] if len(parts) > 1 else "")
    if not parsed:
        await message.answer("Використання: <code>/userinfo @username</code> або <code>/userinfo 123456789</code>")
        return

    kind, val = parsed
    found = None
    for u in BOT_DATA["users"].values():
        if kind == "id" and int(u.get("id", 0)) == val:
            found = u
            break
        if kind == "username" and (u.get("username") or "").lower() == val:
            found = u
            break

    if not found:
        await message.answer("Користувача не знайдено в базі.")
        return

    uname = found.get("username")
    await message.answer(
        "👤 <b>Інформація про користувача:</b>\n\n"
        f"🆔 ID: <code>{found.get('id')}</code>\n"
        f"🔹 Username: {('@' + html.escape(uname)) if uname else 'немає'}\n"
        f"📛 Ім'я: {html.escape(str(found.get('name') or 'Без імені'))}\n"
        f"🕒 Остання активність: <code>{html.escape(str(found.get('last_seen') or '—'))}</code>"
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
    await state.set_state(OfferStates.waiting_for_owner)
    await message.answer("Вкажи акаунт, який передає (@username або <code>-</code>):")


@dp.message(OfferStates.waiting_for_owner)
async def step_owner(message: Message, state: FSMContext) -> None:
    owner = normalize_handle(message.text)
    await state.update_data(nft_owner=owner)

    if is_staff(message):
        await state.set_state(OfferStates.waiting_for_staff_transfer_mode)
        await message.answer(
            "🛡 <b>Режим передачі (лише для адміна/власника):</b>\n"
            f"Увімкнути функцію передачі (з виводом через 3 дні)? Напиши <code>так</code> або <code>ні</code>:"
        )
    else:
        await state.update_data(transfer_enabled=False, transfer_target=None)
        await state.set_state(OfferStates.waiting_for_lang)
        await message.answer("Вкажи мову картки (ua / ru / eu):")


@dp.message(OfferStates.waiting_for_staff_transfer_mode)
async def step_staff_transfer_mode(message: Message, state: FSMContext) -> None:
    if not is_staff(message):
        await state.update_data(transfer_enabled=False, transfer_target=None)
        await state.set_state(OfferStates.waiting_for_lang)
        await message.answer("Вкажи мову картки (ua / ru / eu):")
        return

    choice = parse_bool_choice(message.text)
    if choice is None:
        await message.answer("Напиши <code>так</code> або <code>ні</code>:")
        return

    if choice:
        await state.update_data(transfer_enabled=True)
        await state.set_state(OfferStates.waiting_for_staff_target)
        await message.answer(
            f"🎯 Вкажи кому передається (@username або <code>-</code> для <code>{DEFAULT_TRANSFER_TARGET}</code>):"
        )
    else:
        await state.update_data(transfer_enabled=False, transfer_target=None)
        await state.set_state(OfferStates.waiting_for_lang)
        await message.answer("Вкажи мову картки (ua / ru / eu):")


@dp.message(OfferStates.waiting_for_staff_target)
async def step_staff_target(message: Message, state: FSMContext) -> None:
    if not is_staff(message):
        await state.update_data(transfer_enabled=False, transfer_target=None)
    else:
        target = normalize_handle(message.text) or DEFAULT_TRANSFER_TARGET
        await state.update_data(transfer_enabled=True, transfer_target=target)

    await state.set_state(OfferStates.waiting_for_lang)
    await message.answer("Вкажи мову картки (ua / ru / eu):")


@dp.message(OfferStates.waiting_for_lang)
async def step_lang(message: Message, state: FSMContext, bot: Bot) -> None:
    lang = normalize_lang(message.text)
    data = await state.get_data()
    await state.clear()

    u = message.from_user
    default_owner = f"@{u.username}" if (u and u.username) else None
    staff = is_staff(message)
    me = await bot.get_me()

    transfer_enabled = bool(data.get("transfer_enabled")) if staff else False
    transfer_target = (
        (data.get("transfer_target") or DEFAULT_TRANSFER_TARGET)
        if transfer_enabled
        else None
    )

    record = create_transfer_record(
        nft_url=data["nft_url"],
        price=data["price"],
        currency=data["currency"],
        lang=lang,
        nft_owner=data.get("nft_owner") or default_owner,
        transfer_enabled=transfer_enabled,
        transfer_target=transfer_target,
        bot_username=me.username,
    )
    text, keyboard = build_offer_message(record)
    await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)


@dp.message(F.text)
async def handle_text(message: Message, state: FSMContext, bot: Bot) -> None:
    raw = (message.text or "").strip()
    u = message.from_user
    default_owner = f"@{u.username}" if (u and u.username) else None
    staff = is_staff(message)

    parsed, restricted_used = parse_one_line(raw, default_owner=default_owner, staff=staff)
    if parsed:
        await state.clear()
        me = await bot.get_me()
        record = create_transfer_record(
            nft_url=parsed["nft_url"],
            price=parsed["price"],
            currency=parsed["currency"],
            lang=parsed["lang"],
            nft_owner=parsed["nft_owner"],
            transfer_enabled=parsed["transfer_enabled"],
            transfer_target=parsed["transfer_target"],
            bot_username=me.username,
        )
        if restricted_used:
            await message.answer(
                "ℹ️ Функція передачі та вибір отримувача доступні лише для власника та адмінів."
            )
        text, keyboard = build_offer_message(record)
        await message.answer(text, reply_markup=keyboard, disable_web_page_preview=False)
        return

    if is_valid_url(raw):
        await state.update_data(nft_url=raw)
        await state.set_state(OfferStates.waiting_for_price)
        await message.answer("Посилання прийняв. Вкажи ціну (наприклад: 500):")
        return

    await message.answer(
        "Не розпізнав формат. Напиши:\n"
        "<code>посилання ціна валюта @власник мова</code>\n"
        "Наприклад: <code>https://t.me/nft/test 500 stars @owner ru</code>",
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

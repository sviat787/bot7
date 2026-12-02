import asyncio
import html
import os
import re
from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

BOT_TOKEN = os.getenv("BOT_TOKEN")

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


def build_offer_message(nft_url: str, price: str, currency: str, lang: str) -> tuple[str, InlineKeyboardMarkup]:
    t = TEXTS.get(lang, TEXTS["ua"])
    transfer_url = nft_url

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t["btn"], url=transfer_url)]
        ]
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


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "Кидай одним рядком:\n"
        "<code>посилання ціна валюта мова</code>\n\n"
        "Наприклад:\n"
        "<code>https://t.me/nft/example-1 500 stars ua</code>\n\n"
        "Або просто кинь посилання — далі запитаю ціну, валюту й мову.",
    )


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


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set in environment variables")
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    await start_web_server()
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

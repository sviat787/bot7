import asyncio
import os
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.types import Message

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
dp = Dispatcher()


@dp.message()
async def echo_test(message: Message) -> None:
    print(f"[MSG] from {message.from_user.id}: {message.text}", flush=True)
    await message.answer(f"Працює! Ти написав: {message.text}")


async def health(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is empty")

    port = int(os.getenv("PORT", "10000"))
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", port).start()

    bot = Bot(token=BOT_TOKEN)
    me = await bot.get_me()
    print(f"[BOT] Authorized as @{me.username} (id={me.id})", flush=True)

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

import asyncio, os, threading
from dotenv import load_dotenv
load_dotenv()
import uvicorn
from server import app, init_db
import bot

def run_api():
    port = int(os.getenv("PORT", 3000))
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")

if __name__ == "__main__":
    init_db()
    api_thread = threading.Thread(target=run_api, daemon=True)
    api_thread.start()
    bot.client.run(os.getenv("DISCORD_TOKEN"))

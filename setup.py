"""Asks for the three values once, saves them to .env, then starts the bot."""
import runpy
from pathlib import Path

env = Path(".env")
if not env.exists():
    values = {k: input(f"{label}: ").strip() for k, label in
              (("BOT_TOKEN", "Bot Token"), ("OWNER_ID", "Owner ID"),
               ("GEMINI_API_KEY", "Gemini API Key (optional)"),
               ("GROQ_API_KEY", "Groq API Key (optional)"),
               ("OPENAI_API_KEY", "OpenAI API Key (optional)"))}
    env.write_text("".join(f"{k}={v}\n" for k, v in values.items()))
runpy.run_path("main.py", run_name="__main__")

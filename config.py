import base64, hashlib, os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

def _clean(name):
    """Spaces or quotes pasted into a hosting dashboard are not part of the value."""
    return (os.getenv(name) or "").strip().strip("\"'").strip()

BOT_TOKEN = _clean("BOT_TOKEN")
_owner = _clean("OWNER_ID")
OWNER_ID = int(_owner) if _owner.isdigit() else 0
# MASTER_KEY is optional: without it the key is derived from the bot token
_master = _clean("MASTER_KEY")
try:
    MASTER_KEY = (base64.b64decode(_master, validate=True) if _master
                  else hashlib.sha256(b"appbuilder-master:" + BOT_TOKEN.encode()).digest())
except ValueError:
    MASTER_KEY = b""  # main.py reports it

def problems():
    """What is wrong with the required settings (never includes the values)."""
    found = []
    if not BOT_TOKEN:
        found.append("BOT_TOKEN নেই")
    if not OWNER_ID:
        found.append("OWNER_ID শুধু সংখ্যা হতে হবে" if _owner else "OWNER_ID নেই")
    if len(MASTER_KEY) != 32:
        found.append("MASTER_KEY ভুল (32 byte base64 দিন, অথবা variable টি মুছে দিন)")
    return found

def _env(name, default=""):
    return (os.getenv(name) or default).strip()

def _key(var):
    return _env(var)

# Each provider has its own key, set from the bot or the environment.
PROVIDERS = [
    ("Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
     _key("GEMINI_API_KEY"), _env("GEMINI_MODEL", "gemini-3.8-flash"), "max_tokens"),
    ("Groq", "https://api.groq.com/openai/v1/chat/completions",
     _key("GROQ_API_KEY"), _env("GROQ_MODEL", "openai/gpt-oss-120b"), "max_completion_tokens"),
    ("OpenAI", "https://api.openai.com/v1/chat/completions",
     _key("OPENAI_API_KEY"), _env("OPENAI_MODEL", "gpt-6-luna"), "max_completion_tokens"),
    ("OpenRouter", "https://openrouter.ai/api/v1/chat/completions",
     _key("OPENROUTER_API_KEY"), _env("OPENROUTER_MODEL", "openrouter/free"), "max_tokens"),
]
PROVIDERS += [    # no fixed model: it is picked from the company's own list
    (name, f"{base}/chat/completions", _key(f"{name.upper()}_API_KEY"), _env(f"{name.upper()}_MODEL"), "max_tokens")
    for name, base in (("Anthropic", "https://api.anthropic.com/v1"), ("xAI", "https://api.x.ai/v1"),
                       ("DeepSeek", "https://api.deepseek.com"), ("Cerebras", "https://api.cerebras.ai/v1"),
                       ("Mistral", "https://api.mistral.ai/v1"))
]
# Tried with the same key when the first model is busy or gone: each model has its own limit.
MORE_MODELS = {"Gemini": ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"],
               "Groq": ["openai/gpt-oss-20b"],
               "OpenAI": ["gpt-4.1-mini"]}
DATA_DIR = Path(os.getenv("DATA_DIR") or "data")
BACKUP_DIR = Path(os.getenv("BACKUP_DIR") or "backups")

def detect(key):
    """Which provider a pasted API key belongs to, judged by its prefix."""
    for prefix, name in (("gsk_", "Groq"), ("sk-or-", "OpenRouter"), ("sk-ant-", "Anthropic"), ("sk-", "OpenAI"),
                         ("AIza", "Gemini"), ("AQ.", "Gemini"), ("xai-", "xAI"), ("csk-", "Cerebras")):
        if key.startswith(prefix):
            return name
    return None

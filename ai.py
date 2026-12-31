import asyncio, contextvars, json, logging, re, time
import aiohttp
import config
import vault
from db import q

current_user = contextvars.ContextVar("current_user", default=0)

class Busy(RuntimeError):
    def __init__(self, message, wait):
        super().__init__(message)
        self.wait = wait

async def _retry(*args, tries=4):
    args, waits = list(args), 0
    while True:
        try:
            return await _call(*args)
        except TooBig as e:
            fit = e.fit or args[-1] // 2
            if fit < 800:           # the prompt alone is too big: the caller must shorten it
                raise
            args[-1] = fit          # max_tokens is the last argument
        except Busy as e:
            waits += 1
            if waits >= tries:
                raise
            await asyncio.sleep(e.wait)

truncated = contextvars.ContextVar("truncated", default=True)

class TooBig(RuntimeError):
    fit = 0             # the largest max_tokens that would have been accepted, if known

def failed(code, reply):
    """An error that keeps the company's own explanation, for the key test screen."""
    error = RuntimeError(code)
    found = re.search(r'"message"\s*:\s*"((?:[^"\\]|\\.)*)"', reply)
    error.detail = re.sub(r"(sk-|gsk_|AIza|AQ\.|xai-|csk-)[\w*.-]+", "***", found[1] if found else "")[:200]
    return error

def fitting(message, max_tokens):
    """Groq counts prompt + max_tokens against its per-minute limit and says by how much it is over."""
    found = re.search(r"Limit (\d+), Requested (\d+)", message)
    if not found or int(found[2]) <= int(found[1]):
        return 0
    return max(1, max_tokens - (int(found[2]) - int(found[1])) - 200)

GEMINI = "https://generativelanguage.googleapis.com/v1beta"

def _part(item):
    if item.get("type") == "text":
        return {"text": item["text"]}
    head, data = item["image_url"]["url"].split(",", 1)
    return {"inlineData": {"mimeType": head[5:].split(";")[0], "data": data}}

async def _gemini(key, model, system, prompt, max_tokens):
    """Google's own endpoint: the new "AQ." keys are reliable here."""
    parts = [_part(i) for i in prompt] if isinstance(prompt, list) else [{"text": prompt}]
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"maxOutputTokens": max_tokens}}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=180)) as s:
        async with s.post(f"{GEMINI}/models/{model}:generateContent", json=body,
                          headers={"x-goog-api-key": key}) as r:
            if r.status != 200:
                reply = await r.text()
                if r.status == 400 and re.search(r"api.?key", reply, re.I):
                    raise failed("HTTP 401", reply)
                if r.status in (429, 503):
                    raise Busy(f"HTTP {r.status} (ফ্রি সীমা পূর্ণ)", 30)
                raise failed(f"HTTP {r.status}", reply)
            data = await r.json()
    choice = (data.get("candidates") or [{}])[0]
    truncated.set(choice.get("finishReason") == "MAX_TOKENS")
    text = "".join(p.get("text", "") for p in choice.get("content", {}).get("parts", []) if not p.get("thought"))
    if not text:
        raise RuntimeError("খালি উত্তর (token limit বাড়ান)")
    return text, data.get("usageMetadata", {}).get("totalTokenCount") or len(text) // 3

async def list_models(name, url, key):
    """The chat models this key can use, best guess first."""
    if name == "Gemini":
        address, headers = f"{GEMINI}/models?pageSize=200", {"x-goog-api-key": key}
    else:
        address = url.replace("/chat/completions", "/models")
        headers = ({"x-api-key": key, "anthropic-version": "2023-06-01"} if name == "Anthropic"
                   else {"Authorization": f"Bearer {key}"})
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as s:
        async with s.get(address, headers=headers) as r:
            if r.status != 200:
                raise failed(f"HTTP {r.status}", await r.text())
            data = await r.json()
    items = data.get("models") or data.get("data") or []
    ids = [(i.get("name") or i.get("id", "")).removeprefix("models/") for i in items]
    ids = [i for i in ids if not re.search(
        r"embed|whisper|tts|audio|image|vision-only|guard|moderat|realtime|transcri|veo|imagen|lyria|dall|sora|live", i)]
    if name == "Gemini":
        ids = sorted((i for i in ids if "flash" in i), key=lambda i: ("lite" not in i, i), reverse=True)
    elif name == "OpenAI":
        ids = sorted((i for i in ids if i.startswith("gpt-")), reverse=True)
    return ids

async def try_key(name, key):
    """(status, working model, detail); status is ok, busy, credit or bad."""
    _, url, _, default, field = next(p for p in config.PROVIDERS if p[0] == name)
    models = [m for m in [default] + config.MORE_MODELS.get(name, []) if m]
    detail, listed, busy = "", False, False
    while True:
        for model in models:
            try:
                await _call(url, key, model, field, "Reply briefly.", "Say OK", 1000)
                return "ok", model, ""
            except Busy:
                busy = True
            except Exception as e:
                detail = f"{e or type(e).__name__} {getattr(e, 'detail', '')}".strip()
                if str(e) == "HTTP 402":
                    return "credit", "", detail
                if str(e) == "HTTP 401":
                    return "bad", "", detail
        if busy:
            return "busy", "", detail
        if listed:
            return "bad", "", detail
        listed = True
        try:
            models = [m for m in await list_models(name, url, key) if m not in models][:5]
        except Exception as e:
            return "bad", "", f"{e or type(e).__name__} {getattr(e, 'detail', '')}".strip()

async def _call(url, key, model, limit_field, system, prompt, max_tokens):
    max_tokens = min(max_tokens, 32000)
    if url.startswith(GEMINI) and key.startswith("AQ."):
        return await _gemini(key, model, system, prompt, max_tokens)
    body = {"model": model, limit_field: max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if "gpt-oss" in model and "groq.com" in url:
        body["reasoning_effort"] = "low"       # leaves more of the small free limit for the file
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=180)) as s:
        async with s.post(url, json=body, headers={"Authorization": f"Bearer {key}"}) as r:
            if r.status != 200:
                reply = await r.text()
                if r.status == 429 and "insufficient_quota" in reply:
                    raise failed("HTTP 402", reply)     # no credit: waiting will not help
                if r.status == 400 and re.search(r"api.?key", reply, re.I):
                    raise failed("HTTP 401", reply)     # Gemini answers 400 for a wrong key
            if r.status in (429, 503):
                try:
                    wait = float(r.headers.get("retry-after", 20))
                except ValueError:
                    wait = 20
                raise Busy(f"HTTP {r.status} (ফ্রি সীমা পূর্ণ)", min(wait, 65))
            if r.status == 413:
                error = TooBig("HTTP 413")
                error.fit = fitting(reply, max_tokens)
                if error.fit or max_tokens > 1500:
                    raise error
            if r.status == 400 and max_tokens > 1500:
                raise TooBig("HTTP 400")
            if r.status != 200:
                raise failed(f"HTTP {r.status}", reply)
            data = await r.json()
    truncated.set(data["choices"][0].get("finish_reason") == "length")
    text = data["choices"][0]["message"].get("content")
    if not text:
        raise RuntimeError("খালি উত্তর (token limit বাড়ান)")
    return text, data.get("usage", {}).get("total_tokens") or (len(prompt) + len(text)) // 3

cooling = {}            # provider -> time until which it goes to the back of the queue
on_invalid_key = None   # set by main.py to warn the owner
warned = set()

def pref(key):
    row = q("SELECT value FROM prefs WHERE key=?", key)
    return row[0][0] if row else ""

def order():
    names = [p[0] for p in config.PROVIDERS]
    saved = [n for n in pref("ai_order").split(",") if n in names]
    return saved + [n for n in names if n not in saved]

def record(name, error=""):
    q("INSERT OR IGNORE INTO ai_stats VALUES(?,0,0,'')", name)
    column = "fail" if error else "ok"
    q(f"UPDATE ai_stats SET {column}={column}+1, last_error=? WHERE name=?", error[:100], name)

def queue():
    by_name = {p[0]: p for p in config.PROVIDERS}
    names = [n for n in order() if pref(f"off:{n}") != "1"]
    return [by_name[n] for n in sorted(names, key=lambda n: cooling.get(n, 0) > time.monotonic())]

ORDERS_MAX = 50_000

def orders():
    """The owner's standing instructions, as a list of pieces."""
    return json.loads(pref("orders") or "[]")

async def ask(system, prompt, max_tokens):
    """One AI request, with the owner's instructions added (not to translations)."""
    mine = "\n".join(orders())
    if not mine or system.startswith("Translate"):
        return await _ask(system, prompt, max_tokens)
    head = "\n\nThe bot owner's standing instructions. Follow them unless they conflict with the required output format:\n"
    try:
        return await _ask(system + head + mine, prompt, max_tokens)
    except TooBig:      # a small model cannot take that much: send the beginning only
        logging.warning("owner instructions shortened for this request")
        return await _ask(system + head + mine[:6000], prompt, max_tokens)

async def _ask(system, prompt, max_tokens):
    """Gemini -> Groq -> OpenAI -> OpenRouter. Providers without a key are skipped.
    A busy one is left at once for the next; only when all of them are busy do we wait."""
    for last in (False, False, True):
        try:
            return await _round(system, prompt, max_tokens, 1)
        except Busy as e:
            if last:
                raise
            await asyncio.sleep(e.wait or 20)    # the shortest wait, then every AI again

async def check():
    """One small request to each saved key, so the owner sees which ones work."""
    lines = []
    for name, url, key, model, field in config.PROVIDERS:
        try:
            key = vault.get(name) or key
        except Exception:
            lines.append(f"❌ {name}: সেভ করা key পড়া যাচ্ছে না, আবার বসান")
            continue
        if not key:
            lines.append(f"➖ {name}: key বসানো নেই")
            continue
        first = pref(f"model:{name}") or model
        for model in [first] + [m for m in config.MORE_MODELS.get(name, []) if m != first]:
            try:
                await _retry(url, key, model, field, "Reply briefly.", "Say OK", 1000, tries=1)
                result = f"✅ {name}: কাজ করছে ({model})"
                break
            except Busy:
                result = f"⏳ {name}: এখন সীমা পূর্ণ"
            except Exception as e:
                code = str(e) or type(e).__name__
                reason = {"HTTP 401": "key ভুল", "HTTP 402": "credit নেই, billing যোগ করুন",
                          "HTTP 403": "অনুমতি নেই", "HTTP 404": "model পাওয়া যায়নি"}.get(code, code)
                result = f"❌ {name}: {reason}" + (f"\n   {e.detail}" if getattr(e, "detail", "") else "")
                if code in ("HTTP 401", "HTTP 402", "HTTP 403"):
                    break
        lines.append(result + (" (AI ক্রমে বন্ধ আছে)" if pref(f"off:{name}") == "1" else ""))
    return "\n".join(lines)

async def _round(system, prompt, max_tokens, tries):
    errors, busy, waits = [], False, []
    row = q("SELECT value FROM prefs WHERE key=?", f"lang:{current_user.get()}")
    if row and row[0][0]:
        system += f" Write explanations in {row[0][0]}."
    for name, url, key, model, field in queue():
        if isinstance(prompt, list) and name == "Groq":
            continue        # the Groq models used here read text only
        try:
            key = vault.get(f"u{current_user.get()}:{name}") or vault.get(name) or key
        except Exception:
            logging.warning("%s: saved key unreadable", name)
        if not key:
            continue
        first = pref(f"model:{name}") or model
        models = [first] + [m for m in config.MORE_MODELS.get(name, []) if m != first]
        if not first:       # no fixed model for this company
            try:
                models = (await list_models(name, url, key))[:3] or [""]
            except Exception as e:
                errors.append(f"{name}: {e or type(e).__name__}")
                continue
        failures = []
        for model in models:
            try:
                result = await _retry(url, key, model, field, system, prompt, max_tokens, tries=tries)
                record(name)
                cooling.pop(name, None)
                return result
            except Exception as e:
                logging.warning("%s %s failed: %s", name, model, e)
                failures.append(e)
                if str(e) in ("HTTP 401", "HTTP 402", "HTTP 403"):
                    break           # a bad key fails for every model
        # if any of its models was only busy, waiting will help
        e = next((f for f in failures if isinstance(f, Busy)), failures[0])
        record(name, str(e) or type(e).__name__)
        cooling[name] = time.monotonic() + (e.wait if isinstance(e, Busy) else 300)
        if str(e) in ("HTTP 401", "HTTP 403") and name not in warned and on_invalid_key:
            warned.add(name)
            await on_invalid_key(name)
        if isinstance(e, Busy):
            busy = True
            waits.append(e.wait)
        errors.append(f"{name}: {e or type(e).__name__}")
    if errors and busy:
        raise Busy("; ".join(errors), min(waits))
    raise RuntimeError("; ".join(errors) or "কোনো API key নেই। Owner Panel > API Keys থেকে বসান।")

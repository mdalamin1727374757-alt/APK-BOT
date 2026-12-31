"""Token allowance set by the owner, plus tokens bought with Stars.

Off until the owner runs /freetokens N; until then the older daily/monthly limits apply."""
from datetime import date, timedelta
import core
from db import q

def _get(key, default=""):
    row = q("SELECT value FROM prefs WHERE key=?", key)
    return row[0][0] if row else default

def _set(key, value):
    q("INSERT OR REPLACE INTO prefs VALUES(?,?)", key, str(value))

def enabled():
    return _get("free_tokens") != ""

def today():
    return core.now().date()

def state(uid):
    """(free_left, pack_left, unlimited_until)"""
    free = max(0, int(_get("free_tokens", "0") or 0) + int(_get(f"grant:{uid}", "0")) - int(_get(f"used:{uid}", "0")))
    until, pack, pack_until = _get(f"prem:{uid}", "|0|").split("|")
    now = str(today())
    return free, int(pack) if pack_until >= now else 0, until if until >= now else ""

def available(uid):
    """None means unlimited."""
    free, pack, unlimited = state(uid)
    return None if unlimited else free + pack

def consume(uid, n):
    free, pack, unlimited = state(uid)
    if unlimited or n <= 0:
        return
    from_pack = min(n, pack)          # bought tokens expire, so they go first
    if from_pack:
        until, left, pack_until = _get(f"prem:{uid}").split("|")
        _set(f"prem:{uid}", f"{until}|{int(left) - from_pack}|{pack_until}")
    if n > from_pack:
        _set(f"used:{uid}", int(_get(f"used:{uid}", "0")) + n - from_pack)

def add_premium(uid, days, tokens):
    """tokens 0 = unlimited for the period."""
    until, pack, pack_until = _get(f"prem:{uid}", "|0|").split("|")
    now = today()
    def later(current):
        return str(max(date.fromisoformat(current) if current >= str(now) else now, now) + timedelta(days=days))
    if tokens == 0:
        until = later(until)
    else:
        pack = str((int(pack) if pack_until >= str(now) else 0) + tokens)
        pack_until = later(pack_until)
    _set(f"prem:{uid}", f"{until}|{pack}|{pack_until}")
    return until if tokens == 0 else pack_until

def describe(uid):
    if not enabled():
        return "Token সীমা: দৈনিক সীমা অনুযায়ী"
    free, pack, unlimited = state(uid)
    if unlimited:
        return f"Token: অসীম ({unlimited} পর্যন্ত)"
    return f"Free token বাকি: {free}\nকেনা token বাকি: {pack}"

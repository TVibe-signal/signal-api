"""TVibe V144 - safety gate (outermost ASGI wrapper).

Rule: /omni, /signal, /play, /omni_pro never present a verdict better than
CAUTION while mint or freeze authority is still active, or while authority
cannot be verified. A permanent delegate or a non-transferable mint caps
the verdict to AVOID, matching pro_engine.

The cap also rewrites the human text (cautions / plain_english / summary)
so the card never shows CAUTION with OK wording, and drops any stale
"authority revoked" positive. The original verdict is kept in
safety_gate_detail for audit; the ledger inside still records the
pre-gate verdict, so treat capped rows as display-only until the cap
moves into the verdict engine.
"""
import asyncio
import json
import time
from urllib.parse import parse_qs

VERSION = "V144"
PATHS = {
    "/omni", "/omni/", "/signal", "/signal/", "/play", "/play/",
    "/signal/omni", "/signal/omni/", "/omni_pro", "/omni_pro/",
}
HEALTH_PATH = "/safety-gate-health"
SELFTEST_PATH = "/safety-gate-selftest"
MAJORS = {
    "So11111111111111111111111111111111111111112",   # wSOL
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
}
_RANK = {
    "ok": 0, "pass": 0,
    "caution-low": 1, "caution_low": 1, "cautionlow": 1,
    "caution": 2, "review": 2, "unverified": 2, "unknown": 2,
    "caution-high": 3, "caution_high": 3,
    "avoid": 4, "sell": 4,
    "avoid-hype": 5, "avoid-severe": 5,
}
_TARGET_NAME = {2: "caution", 4: "avoid"}
_cache = {}

def _lookup(mint):
    import pro_engine
    return pro_engine.task_authority(mint)

def reason_for(mint):
    """-> (code, target_rank, human_text) or None when nothing caps."""
    hit = _cache.get(mint)
    if hit and time.time() - hit[0] < hit[2]:
        return hit[1]
    try:
        a = _lookup(mint)
    except Exception:
        a = {}
    if not isinstance(a, dict) or not a.get("available") or not a.get("exists"):
        result = ("authority_unverified", 2,
                  "Mint/freeze authority could not be verified, so this cannot be called OK.")
        _store(mint, result, ttl=30)  # short negative cache: retry soon, no RPC hammering
        return result
    codes, humans, target = [], [], 0
    if a.get("mint_authority") is not None:
        codes.append("mint_authority_active")
        humans.append("Mint authority is still active, supply can be inflated.")
        target = max(target, 2)
    if a.get("freeze_authority") is not None:
        codes.append("freeze_authority_active")
        humans.append("Freeze authority is still active, wallets can be frozen.")
        target = max(target, 2)
    exts = {str(e).lower().replace("_", "").replace("-", "")
            for e in (a.get("extensions") or [])}
    if "permanentdelegate" in exts:
        codes.append("permanent_delegate")
        humans.append("A permanent delegate can take tokens from any wallet.")
        target = max(target, 4)
    if "nontransferable" in exts:
        codes.append("non_transferable")
        humans.append("This token is non-transferable, you may not be able to sell.")
        target = max(target, 4)
    result = ("+".join(codes), target, " ".join(humans)) if codes else None
    _store(mint, result, ttl=300)
    return result

def _store(mint, result, ttl):
    if len(_cache) > 2000:
        _cache.clear()
    _cache[mint] = (time.time(), result, ttl)

def _rank(value):
    return _RANK.get(str(value).strip().lower())

def _needs_cap(parts, target):
    for p in parts:
        if not isinstance(p, dict):
            continue
        r = _rank(p.get("verdict"))
        if r is not None and r < target:
            return True
        if str(p.get("action")).strip().lower() in ("pass", "buy", "consider"):
            return True
        if p.get("pass") is True:
            return True
        if str(p.get("label")).strip().lower() in ("pass", "ok"):
            return True
    return False

def _downgrade(d, code, target):
    if not isinstance(d, dict):
        return
    name = _TARGET_NAME.get(target, "caution")
    r = _rank(d.get("verdict"))
    if r is not None and r < target:
        d.setdefault("verdict_before_safety_gate", d.get("verdict"))
        d["verdict"] = name
    if str(d.get("action")).strip().lower() in ("pass", "buy", "consider", "hold-buy"):
        d["action"] = "skip" if target >= 4 else "review"
    if str(d.get("label")).strip().lower() in ("pass", "ok", "hold-buy", "caution-low"):
        d["label"] = "AVOID" if target >= 4 else "REVIEW"
    if d.get("pass") is True:
        d["pass"] = False
    grade = str(d.get("grade") or "").upper()
    if grade in ("A", "B"):
        d["grade"] = "D" if target >= 4 else "C"
    d["verdict_capped_by"] = code

def _prepend_str_list(d, key, text):
    v = d.get(key)
    if isinstance(v, list) and (not v or isinstance(v[0], str)) and text not in v:
        v.insert(0, text)

def _append_sentence(d, key, sentence, prepend=False):
    v = d.get(key)
    if isinstance(v, str) and v and sentence not in v:
        d[key] = (sentence + " " + v) if prepend else (v.rstrip() + " " + sentence)

def _fix_text(d, code, target, human):
    if not isinstance(d, dict):
        return
    name = _TARGET_NAME.get(target, "caution").upper()
    sentence = "Capped to %s by safety
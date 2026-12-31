"""TVibe V145 - safety gate (outermost ASGI wrapper).

Rule: verdict routes never present a verdict better than CAUTION while mint
or freeze authority is still active, or while authority cannot be verified.
A permanent delegate or a non-transferable mint caps the verdict to AVOID,
matching pro_engine.

V145 consistency pass:
- Stale OK wording ("Looks OK", "Clean pass", "safe to buy", verdict/label/
  action tokens from before the cap) is removed or rewritten in every
  human text field, not just appended to.
- decision / filter / nested token dicts are synced with the capped verdict.
- Coverage extends to /check, /pro_json, /batch, /compare and MCP text
  payloads, recursively, so no agent surface leaks an uncapped verdict.
- httpx/httpcore/urllib3 loggers are silenced to WARNING so RPC URLs with
  api-key query params never reach the log again.

The original verdict is kept in safety_gate_detail for audit; the ledger
inside still records the pre-gate verdict, so treat capped rows as
display-only until the cap moves into the verdict engine.
"""
import asyncio
import json
import logging
import re
import time
from urllib.parse import parse_qs

VERSION = "V145"
PATHS = {
    "/omni", "/omni/", "/signal", "/signal/", "/play", "/play/",
    "/signal/omni", "/signal/omni/", "/omni_pro", "/omni_pro/",
    "/check", "/check/", "/pro_json", "/pro_json/",
    "/batch", "/batch/", "/compare", "/compare/",
    "/mcp", "/mcp/",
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
    "hold-buy": 2, "hold_buy": 2,
    "caution-high": 3, "caution_high": 3,
    "avoid": 4, "sell": 4,
    "avoid-hype": 5, "avoid-severe": 5,
}
_TARGET_NAME = {2: "caution", 4: "avoid"}
_TEXT_KEYS = (
    "summary", "summary_text", "share_text", "copy_text", "copy_summary",
    "tweet_text", "post_text", "why", "reason", "explanation", "headline",
    "action_line", "verdict_line", "message", "conclusion", "recommendation",
)
_cache = {}


def _silence_http_logs():
    # RPC URLs carry ?api-key=...; httpx logs full URLs at INFO.
    for name in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(name).setLevel(logging.WARNING)


_silence_http_logs()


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
        _store(mint, result, ttl=30)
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


def _norm(value):
    return str(value).strip().lower().replace("_", "-")


def _needs_cap(parts, target):
    for p in parts:
        if not isinstance(p, dict):
            continue
        r = _rank(p.get("verdict"))
        if r is not None and r < target:
            return True
        if _norm(p.get("action")) in ("pass", "buy", "consider", "hold-buy"):
            return True
        if target >= 4 and _norm(p.get("action")) in ("review", "hold"):
            return True
        for key in ("pass", "eligible", "allowed", "can-buy", "can_buy",
                    "buyable", "is-buyable", "is_buyable"):
            if p.get(key) is True:
                return True
        label = _norm(p.get("label"))
        if label in ("pass", "ok", "hold-buy", "caution-low"):
            return True
        if target >= 4 and label in ("caution", "caution-high", "review"):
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
    action = _norm(d.get("action"))
    if target >= 4 and action in ("pass", "buy", "consider", "hold-buy",
                                  "hold", "review"):
        d["action"] = "skip"
    elif target < 4 and action in ("pass", "buy", "consider", "hold-buy"):
        d["action"] = "review"
    label = _norm(d.get("label"))
    if target >= 4 and label in ("pass", "ok", "hold-buy", "caution-low",
                                 "caution", "caution-high", "review"):
        d["label"] = "AVOID"
    elif target < 4 and label in ("pass", "ok", "hold-buy", "caution-low"):
        d["label"] = "REVIEW"
    for key in ("pass", "eligible", "allowed", "can-buy", "can_buy",
                "buyable", "is-buyable", "is_buyable"):
        if d.get(key) is True:
            d[key] = False
    grade = str(d.get("grade") or "").upper()
    if target >= 4 and grade in ("A", "B", "C"):
        d["grade"] = "D"
    elif target < 4 and grade in ("A", "B"):
        d["grade"] = "C"
    d["verdict_capped_by"] = code


def _clean_text(text, code, target):
    """Remove or rewrite pre-cap OK wording so text matches the verdict."""
    if not isinstance(text, str) or not text:
        return text
    name = _TARGET_NAME.get(target, "caution").upper()
    label_name = "AVOID" if target >= 4 else "REVIEW"
    action_name = "skip" if target >= 4 else "review"
    out = text
    stale_sentences = [
        r"\bLooks?\s+(?:OK|okay|safe|good|clean)\b[^.!?\n]*[.!?]?",
        r"\bClean pass\b[^.!?\n]*[.!?]?",
        r"\bNo major (?:flags|risks|issues|red flags)\b[^.!?\n]*[.!?]?",
        r"\b(?:Safe|OK|Good) to buy\b[^.!?\n]*[.!?]?",
        r"\bPasses (?:the )?(?:filter|check)\b[^.!?\n]*[.!?]?",
        r"\bFilter\s*[:=-]\s*PASS\b[^.!?\n]*[.!?]?",
    ]
    if "mint_authority_active" in code or code == "authority_unverified":
        stale_sentences.append(
            r"\bMint authority (?:is )?revoked\b[^.!?\n]*[.!?]?")
    if "freeze_authority_active" in code or code == "authority_unverified":
        stale_sentences.append(
            r"\bFreeze authority (?:is )?revoked\b[^.!?\n]*[.!?]?")
        stale_sentences.append(r"\bFreeze revoked\b[^.!?\n]*[.!?]?")
    if code == "authority_unverified":
        stale_sentences.append(
            r"\bAuthorities (?:are )?revoked\b[^.!?\n]*[.!?]?")
    if "permanent_delegate" in code:
        stale_sentences.append(
            r"\bNo permanent delegate\b[^.!?\n]*[.!?]?")
    for pat in stale_sentences:
        out = re.sub(pat, "", out, flags=re.IGNORECASE)
    out = re.sub(
        r"(\bVerdict\s*[:=-]\s*)(?:OK|PASS|CAUTION[-_ ]LOW|HOLD[-_ ]BUY)\b",
        r"\g<1>" + name, out, flags=re.IGNORECASE)
    out = re.sub(
        r"(\bverdict\s+)(?:ok|pass|caution[-_ ]low|hold[-_ ]buy)\b",
        r"\g<1>" + name.lower(), out, flags=re.IGNORECASE)
    out = re.sub(
        r"(\bLabel\s*[:=-]\s*)(?:PASS|OK|HOLD[-_ ]BUY|CAUTION[-_ ]LOW)\b",
        r"\g<1>" + label_name, out, flags=re.IGNORECASE)
    out = re.sub(
        r"(\bAction\s*[:=-]\s*)(?:pass|buy|consider|hold[-_ ]buy)\b",
        r"\g<1>" + action_name, out, flags=re.IGNORECASE)
    out = re.sub(r"\bHOLD[-_ ]BUY\b", label_name, out, flags=re.IGNORECASE)
    out = re.sub(r"\bPASS\b", label_name, out)
    out = re.sub(r"\bCAUTION[-_ ]LOW\b", name, out, flags=re.IGNORECASE)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"\s+([.!?,;:])", r"\1", out)
    out = re.sub(r"\(\s*\)", "", out)
    return out.strip(" \t\n-")


def _is_stale_positive(text, code):
    low = str(text).lower()
    markers = ("looks ok", "looks safe", "clean pass", "no major",
               "safe to buy", "ok to buy", "passes the filter",
               "passes filter", "filter pass", "filter: pass")
    if any(m in low for m in markers):
        return True
    if ("mint_authority_active" in code or code == "authority_unverified") \
            and "mint authority revoked" in low:
        return True
    if ("freeze_authority_active" in code or code == "authority_unverified") \
            and ("freeze authority revoked" in low or "freeze revoked" in low):
        return True
    if "permanent_delegate" in code and "no permanent delegate" in low:
        return True
    return False


def _prepend_str_list(d, key, text):
    v = d.get(key)
    if isinstance(v, list) and (not v or isinstance(v[0], str)) and text not in v:
        v.insert(0, text)


def _clean_str_list(d, key, code, target, drop_stale=False):
    v = d.get(key)
    if not isinstance(v, list):
        return
    cleaned = []
    for item in v:
        if isinstance(item, str):
            if drop_stale and _is_stale_positive(item, code):
                continue
            item = _clean_text(item, code, target)
            if not item:
                continue
        cleaned.append(item)
    d[key] = cleaned


def _append_sentence(d, key, sentence, code, target, prepend=False):
    v = d.get(key)
    if not isinstance(v, str) or not v:
        return
    cleaned = _clean_text(v, code, target)
    if not cleaned:
        d[key] = sentence
    elif sentence in cleaned:
        d[key] = cleaned
    else:
        d[key] = (sentence + " " + cleaned) if prepend \
            else (cleaned.rstrip() + " " + sentence)


def _clean_field(d, key, code, target):
    v = d.get(key)
    if isinstance(v, str) and v:
        d[key] = _clean_text(v, code, target)


def _fix_text(d, code, target, human):
    if not isinstance(d, dict):
        return
    name = _TARGET_NAME.get(target, "caution").upper()
    sentence = "Capped to %s by safety gate: %s" % (name, human)
    _clean_str_list(d, "cautions", code, target)
    _clean_str_list(d, "warnings", code, target)
    _prepend_str_list(d, "cautions", human)
    _prepend_str_list(d, "warnings", human)
    if code == "authority_unverified":
        _clean_str_list(d, "unknowns", code, target)
        _prepend_str_list(d, "unknowns",
                          "Mint/freeze authority could not be verified.")
    flags = d.get("flags")
    if isinstance(flags, list) and (not flags or isinstance(flags[0], str)):
        flag = "safety_gate:" + code
        if flag not in flags:
            flags.append(flag)
    _clean_str_list(d, "positives", code, target, drop_stale=True)
    pe = d.get("plain_english")
    if isinstance(pe, dict):
        _clean_str_list(pe, "top_reasons", code, target)
        _clean_str_list(pe, "positives", code, target, drop_stale=True)
        _prepend_str_list(pe, "top_reasons", human)
        if code == "authority_unverified":
            _clean_str_list(pe, "unknowns", code, target)
            _prepend_str_list(pe, "unknowns",
                              "Mint/freeze authority could not be verified.")
        for key in ("summary", "text", "action_line", "verdict_line"):
            _clean_field(pe, key, code, target)
        _append_sentence(pe, "headline", sentence, code, target)
    else:
        _append_sentence(d, "plain_english", sentence, code, target,
                         prepend=True)
    for key in _TEXT_KEYS:
        _append_sentence(d, key, sentence, code, target)


def apply(body, result):
    code, target, human = result
    parts = []
    keys = ("decision", "filter", "result", "data", "token", "analysis",
            "card", "agent", "view")
    candidates = [body] + [body.get(k) for k in keys]
    for p in candidates:
        if isinstance(p, dict) and all(p is not q for q in parts):
            parts.append(p)
    if not _needs_cap(parts, target):
        return False
    capped_from = None
    for p in parts:
        if capped_from is None and p.get("verdict") is not None:
            capped_from = p.get("verdict")
        part_needs = _needs_cap([p], target)
        _downgrade(p, code, target)
        if p is body or part_needs:
            _fix_text(p, code, target, human)
    for p in parts:
        p.pop("attestation", None)
        p.pop("signature", None)
    body["safety_gate"] = code
    body["safety_gate_detail"] = {
        "version": VERSION, "reason": code, "human": human,
        "capped_from": capped_from,
        "capped_to": _TARGET_NAME.get(target, "caution"),
        "text_synced": True,
    }
    return True


def _mint_of(d):
    if not isinstance(d, dict):
        return ""
    for key in ("mint", "token_mint", "mint_address", "address"):
        v = d.get(key)
        if isinstance(v, str) and len(v.strip()) >= 32:
            return v.strip()
    return ""


def _looks_like_token(d):
    return bool(_mint_of(d)) and any(
        k in d for k in ("verdict", "action", "pass", "label", "grade"))


def _apply_for_mint(node, mint, seen):
    if not isinstance(node, dict) or not mint or mint in MAJORS:
        return False
    seen.add(id(node))
    result = reason_for(mint)
    return bool(result and apply(node, result))


def _walk(node, seen):
    changed = False
    if isinstance(node, list):
        for item in node:
            changed = _walk(item, seen) or changed
        return changed
    if not isinstance(node, dict):
        return False
    if id(node) not in seen and _looks_like_token(node):
        changed = _apply_for_mint(node, _mint_of(node), seen) or changed
    text = node.get("text")
    if node.get("type") == "text" and isinstance(text, str):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, (dict, list)) and apply_recursive(parsed, []):
            node["text"] = json.dumps(parsed)
            changed = True
    structured = node.get("structuredContent")
    if isinstance(structured, (dict, list)) \
            and apply_recursive(structured, []):
        changed = True
    for value in list(node.values()):
        changed = _walk(value, seen) or changed
    return changed


def _risk_num(d):
    try:
        return float(d.get("risk_score"))
    except (TypeError, ValueError):
        return 999.0


def _fix_compare_batch(body):
    changed = False
    if not isinstance(body, dict):
        return False
    a, b = body.get("a"), body.get("b")
    if isinstance(a, dict) and isinstance(b, dict) and "winner" in body:
        def key(d):
            r = _rank(d.get("verdict"))
            return (2 if r is None else r, _risk_num(d))
        winner = min((a, b), key=key).get("symbol")
        if body.get("winner") != winner:
            body["winner"] = winner
            changed = True
        note = body.get("note")
        suffix = "Safety gate cap applied; winner uses capped verdicts."
        if isinstance(note, str) and note and suffix not in note:
            body["note"] = note.rstrip() + " " + suffix
            changed = True
    ranked = body.get("sorted_safest_first")
    if isinstance(ranked, list) and ranked \
            and all(isinstance(x, dict) for x in ranked):
        def key(d):
            r = _rank(d.get("verdict"))
            return (2 if r is None else r, _risk_num(d))
        resorted = sorted(ranked, key=key)
        if resorted != ranked:
            body["sorted_safest_first"] = resorted
            changed = True
    return changed


def apply_recursive(body, query_mints):
    """Cap every token verdict in a JSON body, however deeply nested."""
    changed = False
    seen = set()
    if isinstance(body, dict):
        top_mint = _mint_of(body)
        if not top_mint and len(query_mints) == 1:
            top_mint = query_mints[0]
        if top_mint and any(k in body for k in
                            ("verdict", "action", "pass", "label", "grade")):
            changed = _apply_for_mint(body, top_mint, seen) or changed
        if len(query_mints) >= 2:
            for key, mint in (("a", query_mints[0]), ("b", query_mints[1])):
                node = body.get(key)
                if isinstance(node, dict) and id(node) not in seen \
                        and not _mint_of(node):
                    changed = _apply_for_mint(node, mint, seen) or changed
    changed = _walk(body, seen) or changed
    if changed:
        changed = _fix_compare_batch(body) or changed
    return changed


def selftest():
    cases = []

    body = {
        "mint": "FakeMint1111111111111111111111111111111111",
        "verdict": "caution-low", "action": "consider",
        "label": "CAUTION-LOW", "pass": True, "grade": "B",
        "plain_english": "Looks OK. Liquidity is fine.",
        "summary": "Verdict: OK. Clean pass.",
        "share_text": "TEST PASS - safe to buy",
        "positives": ["Mint authority revoked", "Liquidity is deep"],
        "decision": {"verdict": "ok", "action": "pass", "pass": True},
        "filter": {"verdict": "ok", "label": "PASS", "pass": True},
    }
    ok = apply(body, ("mint_authority_active", 2,
                      "Mint authority is still active, supply can be inflated."))
    ok = ok and body["verdict"] == "caution" and body["pass"] is False
    ok = ok and "Looks OK" not in body["plain_english"]
    ok = ok and "Clean pass" not in body["summary"]
    ok = ok and "Capped to CAUTION" in body["summary"]
    ok = ok and "safe to buy" not in body["share_text"]
    ok = ok and "PASS" not in body["share_text"]
    ok = ok and body["decision"]["action"] == "review"
    ok = ok and body["filter"]["pass"] is False
    ok = ok and body["filter"]["label"] == "REVIEW"
    ok = ok and "Mint authority revoked" not in body["positives"]
    ok = ok and "Liquidity is deep" in body["positives"]
    cases.append({"case": "mint_authority_caps_and_syncs_text",
                  "pass": bool(ok)})

    body = {
        "verdict": "caution", "action": "review", "label": "CAUTION",
        "pass": False, "grade": "C",
        "summary": "Mixed risk. Safe to buy small.",
    }
    ok = apply(body, ("permanent_delegate", 4,
                      "A permanent delegate can take tokens from any wallet."))
    ok = ok and body["verdict"] == "avoid" and body["action"] == "skip"
    ok = ok and body["label"] == "AVOID" and body["grade"] == "D"
    ok = ok and "Safe to buy" not in body["summary"]
    cases.append({"case": "permanent_delegate_caps_to_avoid",
                  "pass": bool(ok)})

    body = {"verdict": "ok", "action": "pass", "pass": True,
            "summary": "Looks OK."}
    snapshot = json.dumps(body, sort_keys=True)
    result = None
    if result:
        apply(body, result)
    ok = json.dumps(body, sort_keys=True) == snapshot
    cases.append({"case": "no_reason_no_change", "pass": bool(ok)})

    global _lookup
    original_lookup = _lookup
    _cache.clear()
    try:
        _lookup = lambda mint: {  # noqa: E731 - selftest stub, no RPC
            "available": True, "exists": True,
            "mint_authority": "SomeAuthority111111111111111111111111111",
            "freeze_authority": None, "extensions": [],
        }
        fake = "FakeMint2222222222222222222222222222222222"
        token = {"mint": fake, "symbol": "FAKE", "verdict": "ok",
                 "action": "pass", "pass": True, "risk_score": 10,
                 "summary": "Looks OK."}
        batch = {"count": 1, "all": [dict(token)],
                 "sorted_safest_first": [dict(token)]}
        changed = apply_recursive(batch, [fake])
        ok = changed and batch["all"][0]["verdict"] == "caution"
        ok = ok and batch["sorted_safest_first"][0]["pass"] is False
        ok = ok and "Looks OK" not in batch["all"][0]["summary"]
    finally:
        _lookup = original_lookup
        _cache.clear()
    cases.append({"case": "batch_recursive_cap", "pass": bool(ok)})

    return {"safety_gate": VERSION, "selftest": True,
            "pass": all(c["pass"] for c in cases), "cases": cases}


class _Gated:
    """ASGI wrapper that still exposes .router, .state, .routes of the real app."""

    def __init__(self, asgi, inner):
        self._asgi, self._inner = asgi, inner

    async def __call__(self, scope, receive, send):
        await self._asgi(scope, receive, send)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def wrap(app):
    _silence_http_logs()

    async def gated(scope, receive, send):
        if scope.get("type") == "http" and scope.get("method") == "GET" \
                and scope.get("path") in (HEALTH_PATH, SELFTEST_PATH):
            if scope.get("path") == SELFTEST_PATH:
                payload = selftest()
            else:
                payload = {
                    "safety_gate": VERSION, "installed": True,
                    "paths": sorted(PATHS), "cache_entries": len(_cache),
                    "http_logs_silenced": all(
                        logging.getLogger(n).level >= logging.WARNING
                        for n in ("httpx", "httpcore", "urllib3")),
                    "selftest_path": SELFTEST_PATH,
                }
            raw = json.dumps(payload).encode()
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(raw)).encode())]})
            await send({"type": "http.response.body", "body": raw})
            return
        if scope.get("type") != "http" or scope.get("method") not in ("GET", "POST") \
                or scope.get("path") not in PATHS:
            return await app(scope, receive, send)
        scope = dict(scope)
        scope["headers"] = [h for h in scope.get("headers", [])
                            if h[0].lower() != b"accept-encoding"]
        start, chunks = {}, []

        async def capture(msg):
            if msg["type"] == "http.response.start":
                start.update(msg)
                return
            if msg["type"] != "http.response.body":
                return
            chunks.append(msg.get("body", b""))
            if msg.get("more_body"):
                return
            raw = b"".join(chunks)
            changed = False
            try:
                body = json.loads(raw)
                query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
                query_mints = []
                for key in ("mint", "mint1", "mint2"):
                    value = (query.get(key) or [""])[0].strip()
                    if value:
                        query_mints.append(value)
                for value in (query.get("mints") or [""])[0].split(","):
                    value = value.strip()
                    if value and value not in query_mints:
                        query_mints.append(value)
                if start.get("status") == 200 \
                        and isinstance(body, (dict, list)):
                    changed = await asyncio.to_thread(
                        apply_recursive, body, query_mints)
                    if changed:
                        raw = json.dumps(body).encode()
            except (ValueError, AttributeError):
                pass
            headers = [h for h in start.get("headers", [])
                       if h[0].lower() != b"content-length"
                       and not (changed and h[0].lower() in (b"etag", b"content-md5"))]
            headers.append((b"content-length", str(len(raw)).encode()))
            await send({**start, "headers": headers})
            await send({"type": "http.response.body", "body": raw})

        await app(scope, receive, capture)

    print("[v145] safety gate installed: text-synced cap on "
          + ", ".join(sorted(p for p in PATHS if not p.endswith("/")))
          + "; http logs silenced; health at " + HEALTH_PATH
          + "; selftest at " + SELFTEST_PATH)
    return _Gated(gated, app)


__all__ = ["wrap", "apply", "apply_recursive", "reason_for", "selftest",
           "VERSION", "PATHS"]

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
    sentence = "Capped to %s by safety gate: %s" % (name, human)
    _prepend_str_list(d, "cautions", human)
    _prepend_str_list(d, "warnings", human)
    if code == "authority_unverified":
        _prepend_str_list(d, "unknowns", "Mint/freeze authority could not be verified.")
    flags = d.get("flags")
    if isinstance(flags, list) and (not flags or isinstance(flags[0], str)):
        flag = "safety_gate:" + code
        if flag not in flags:
            flags.append(flag)
    positives = d.get("positives")
    if isinstance(positives, list):
        drop = []
        if "mint_authority_active" in code:
            drop.append("mint authority revoked")
        if "freeze_authority_active" in code:
            drop.append("freeze authority revoked")
            drop.append("freeze revoked")
        if drop:
            d["positives"] = [p for p in positives
                              if not (isinstance(p, str)
                                      and any(x in p.lower() for x in drop))]
    pe = d.get("plain_english")
    if isinstance(pe, dict):
        _prepend_str_list(pe, "top_reasons", human)
        if code == "authority_unverified":
            _prepend_str_list(pe, "unknowns",
                              "Mint/freeze authority could not be verified.")
        _append_sentence(pe, "headline", sentence)
    else:
        _append_sentence(d, "plain_english", sentence, prepend=True)
    for key in ("summary", "summary_text", "share_text", "copy_text",
                "why", "reason", "explanation", "headline", "action_line"):
        _append_sentence(d, key, sentence)


def apply(body, result):
    code, target, human = result
    parts = []
    for p in (body, body.get("decision"), body.get("filter")):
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
    }
    return True


class _Gated:
    """ASGI wrapper that still exposes .router, .state, .routes of the real app."""

    def __init__(self, asgi, inner):
        self._asgi, self._inner = asgi, inner

    async def __call__(self, scope, receive, send):
        await self._asgi(scope, receive, send)

    def __getattr__(self, name):
        return getattr(self._inner, name)


def _selftest():
    """Synthetic cap tests, no RPC. GET /safety-gate-selftest."""
    cases = []
    body = {"mint": "selftest1", "verdict": "caution-low", "action": "pass",
            "plain_english": "Looks OK.", "cautions": ["Thin liquidity"],
            "positives": ["Mint authority revoked"],
            "decision": {"verdict": "caution-low", "action": "pass"}}
    fired = apply(body, ("mint_authority_active", 2,
                         "Mint authority is still active, supply can be inflated."))
    cases.append({"case": "caution-low + mint active", "fired": fired,
                  "verdict": body["verdict"], "action": body["action"],
                  "cautions_first": body["cautions"][0],
                  "plain_english": body["plain_english"],
                  "positives": body["positives"],
                  "capped_from": body["safety_gate_detail"]["capped_from"],
                  "pass": fired and body["verdict"] == "caution"
                          and body["decision"]["verdict"] == "caution"
                          and body["positives"] == []})
    body = {"mint": "selftest2", "verdict": "ok", "action": "pass", "cautions": []}
    fired = apply(body, ("permanent_delegate", 4,
                         "A permanent delegate can take tokens from any wallet."))
    cases.append({"case": "ok + permanent delegate", "fired": fired,
                  "verdict": body["verdict"], "action": body["action"],
                  "pass": fired and body["verdict"] == "avoid"})
    body = {"mint": "selftest3", "verdict": "avoid", "action": "skip", "cautions": []}
    fired = apply(body, ("permanent_delegate", 4,
                         "A permanent delegate can take tokens from any wallet."))
    cases.append({"case": "avoid already", "fired": fired,
                  "verdict": body["verdict"],
                  "pass": (not fired) and "safety_gate" not in body})
    return {"safety_gate": VERSION, "selftest": cases,
            "pass": all(c["pass"] for c in cases)}


def wrap(app):
    async def gated(scope, receive, send):
        if scope.get("type") == "http" and scope.get("method") == "GET" \
                and scope.get("path") == SELFTEST_PATH:
            raw = json.dumps(_selftest()).encode()
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(raw)).encode())]})
            await send({"type": "http.response.body", "body": raw})
            return
        if scope.get("type") == "http" and scope.get("method") == "GET" \
                and scope.get("path") == HEALTH_PATH:
            raw = json.dumps({
                "safety_gate": VERSION, "installed": True,
                "paths": sorted(PATHS), "cache_entries": len(_cache),
            }).encode()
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
                mint = ""
                if isinstance(body, dict):
                    mint = str(body.get("mint") or "").strip()
                if not mint:
                    mint = (query.get("mint") or [""])[0].strip()
                if start.get("status") == 200 and mint and mint not in MAJORS \
                        and isinstance(body, dict):
                    result = await asyncio.to_thread(reason_for, mint)
                    if result and apply(body, result):
                        raw = json.dumps(body).encode()
                        changed = True
            except (ValueError, AttributeError):
                pass
            headers = [h for h in start.get("headers", [])
                       if h[0].lower() != b"content-length"
                       and not (changed and h[0].lower() in (b"etag", b"content-md5"))]
            headers.append((b"content-length", str(len(raw)).encode()))
            await send({**start, "headers": headers})
            await send({"type": "http.response.body", "body": raw})

        await app(scope, receive, capture)

    print("[v144] safety gate installed: cap ok/caution-low to caution on "
          "mint/freeze active or unverified, permanent delegate / "
          "non-transferable to avoid; health at " + HEALTH_PATH)
    return _Gated(gated, app)


__all__ = ["wrap", "apply", "reason_for", "VERSION", "PATHS"]

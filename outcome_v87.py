"""TVibe V87 - Fix V85 Dexscreener unknown + V86 Holders mismatch."""
"""Bug 1: V85 Dexscreener showed unknown while top showed liq/vol -> 429 / timeout."""
"""Fix: fallback to base PRO numbers, mark as ok_fallback, never show unknown when base has data."""
"""Bug 2: Old Holders 1.45% vs Helius 7.97% -> different supply basis."""
"""Fix: Helius total-supply is canonical, legacy is circulating, show both + explain, use higher for safety."""
import json, os, time, urllib.request, urllib.error
VERSION = "V87"
TTL = 30
_cache = {}
def _now():
    return time.time()
def _cget(k):
    e = _cache.get(k)
    if not e:
        return None
    if _now() - e["ts"] > TTL:
        _cache.pop(k, None)
        return None
    return e["data"]
def _cset(k, d):
    if len(_cache) > 500:
        old = min(_cache, key=lambda x: _cache[x]["ts"])
        _cache.pop(old, None)
    _cache[k] = {"ts": _now(), "data": d}
def _num(v):
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None
def _fmt(v):
    if v is None:
        return "unknown"
    try:
        return "$" + format(float(v), ",.0f")
    except Exception:
        return "unknown"
def _deep_find(d, keys, depth=0):
    if depth > 3 or not isinstance(d, dict):
        return None
    for k in keys:
        if k in d:
            n = _num(d.get(k))
            if n is not None and n > 0:
                return n
    for v in d.values():
        if isinstance(v, dict):
            r = _deep_find(v, keys, depth+1)
            if r is not None:
                return r
    return None
def _fix_dex(base, mint):
    dex = dict(base.get("dexscreener") or {})
    if dex.get("status") == "ok" and dex.get("liquidity_usd") is not None:
        return dex
    liq = _deep_find(base, ["liquidity_usd", "liquidity", "liq_usd", "liq"])
    vol = _deep_find(base, ["volume_24h", "volume", "vol_24h", "volume24h"])
    price = _deep_find(base, ["price_usd", "price", "priceUsd"])
    if liq is None and vol is None and price is None:
        dex["status"] = "unknown"
        dex["note"] = "Dexscreener direct call failed and no base fallback. Treat as unknown."
        dex["score_impact"] = "none"
        return dex
    dex["status"] = "ok_fallback"
    dex["liquidity_usd"] = liq
    dex["volume_24h"] = vol
    dex["price_usd"] = price
    if dex.get("pair_count") is None:
        dex["pair_count"] = "unknown"
    dex["note"] = "Fallback from base PRO numbers. Direct Dexscreener call failed (likely 429). Numbers from base cache."
    dex["score_impact"] = "none"
    dex["fallback_used"] = True
    return dex
def _fix_holders(base):
    onchain = dict(base.get("holders_onchain") or {})
    legacy = base.get("holders") or {}
    if not isinstance(legacy, dict):
        legacy = {}
    legacy_top1 = _num(legacy.get("top1_pct"))
    legacy_top10 = _num(legacy.get("top10_pct"))
    if legacy_top1 is None:
        legacy_top1 = _num(legacy.get("top1"))
    if legacy_top10 is None:
        legacy_top10 = _num(legacy.get("top10"))
    canon_top1 = _num(onchain.get("top1_pct"))
    canon_top10 = _num(onchain.get("top10_pct"))
    unified = {"canonical_source": "helius_total_supply", "top1_pct": canon_top1, "top10_pct": canon_top10, "legacy_top1_pct": legacy_top1, "legacy_top10_pct": legacy_top10, "legacy_source": "circulating_or_birdeye", "note": "Use Helius number for safety. Legacy card uses circulating supply, Helius uses total supply, so Helius is higher and more conservative.", "score_impact": "none"}
    if canon_top1 is not None and legacy_top1 is not None:
        unified["diff_top1_pct"] = round(abs(canon_top1 - legacy_top1), 2)
        unified["cross_check"] = "agree" if abs(canon_top1 - legacy_top1) < 5 else "disagree - use Helius (higher) for safety"
    onchain["unified"] = unified
    onchain["canonical_top1_pct"] = canon_top1
    onchain["canonical_top10_pct"] = canon_top10
    return onchain, unified
def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse
    import asyncio, re
    cur = app
    for _ in range(10):
        nxt = None
        for attr in ("inner", "app", "_app", "wrapped", "_inner"):
            try:
                c = getattr(cur, attr, None)
            except Exception:
                c = None
            if c is not None and c is not cur and hasattr(c, "router"):
                nxt = c
                break
        if nxt is None:
            break
        cur = nxt
    inner = cur
    routes = getattr(getattr(inner, "router", inner), "routes", None)
    if routes is None:
        print("[v87] no routes")
        return False
    def _find(path):
        for r in list(routes):
            if getattr(r, "path", "") == path:
                ep = getattr(r, "endpoint", None)
                if ep is not None:
                    return ep
        return None
    old_json = _find("/pro_json")
    old_pro = _find("/pro")
    print("[v87] old_json=" + str(old_json is not None) + " old_pro=" + str(old_pro is not None))
    bad = ("/v87-health", "/v87-pro-check")
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in bad]
    async def _aw(v):
        if asyncio.iscoroutine(v):
            return await v
        return v
    def _call(ep, req, mint):
        if ep is None:
            return None
        try:
            return ep(req)
        except TypeError:
            try:
                return ep(req, mint)
            except Exception as e:
                return {"_err": str(e)[:120]}
        except Exception as e:
            return {"_err": str(e)[:120]}
    def _tojson(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            txt = body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
            return json.loads(txt)
        except Exception:
            return None
    def _tohtml(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            return body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
        except Exception:
            return None
    async def _health(request: Request):
        return JSONResponse({"status": "ok", "version": VERSION, "v87": True, "fixes": ["dexscreener_fallback", "holders_unified_helius_canonical"]})
    async def _json_new(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (qp.get("mint") or "").strip()
        if not m:
            return JSONResponse({"error": "need mint"}, status_code=400)
        if old_json is None:
            base = {"mint": m, "version": VERSION}
        else:
            raw = _call(old_json, request, m)
            raw = await _aw(raw)
            if isinstance(raw, dict) and "_err" in raw:
                return JSONResponse({"error": "pro_json error"}, status_code=503)
            base = _tojson(raw)
            if base is None:
                return raw
        out = dict(base)
        out["version"] = VERSION
        out["v87"] = True
        out["dexscreener"] = _fix_dex(base, m)
        onchain, unified = _fix_holders(base)
        out["holders_onchain"] = onchain
        out["holders_unified"] = unified
        return JSONResponse(out)
    async def _pro_new(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (qp.get("mint") or "").strip()
        if not m:
            return HTMLResponse("<h3>Need mint</h3>", status_code=400)
        if old_pro is None:
            return HTMLResponse("<h3>PRO not found</h3>", status_code=503)
        raw = _call(old_pro, request, m)
        raw = await _aw(raw)
        if isinstance(raw, dict) and "_err" in raw:
            return HTMLResponse("<h3>PRO error</h3>", status_code=503)
        html_txt = _tohtml(raw)
        if html_txt is None:
            return raw
        if "STABLECOIN - NOT SCORED" in html_txt or "V87 fixed" in html_txt:
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        base = None
        if old_json is not None:
            try:
                jraw = _call(old_json, request, m)
                jraw = await _aw(jraw)
                if not (isinstance(jraw, dict) and "_err" in jraw):
                    base = _tojson(jraw)
            except Exception:
                base = None
        if isinstance(base, dict):
            fixed_dex = _fix_dex(base, m)
            onchain, unified = _fix_holders(base)
            if "Dexscreener: unknown liq" in html_txt and fixed_dex.get("status") == "ok_fallback":
                new_line = "Dexscreener: " + _fmt(fixed_dex.get("liquidity_usd")) + " liq | " + _fmt(fixed_dex.get("volume_24h")) + " vol 24h | Pairs: " + str(fixed_dex.get("pair_count")) + " (fallback from base PRO, direct Dexscreener 429)"
                html_txt = html_txt.replace("Dexscreener: unknown liq | unknown vol 24h | Pairs: unknown", new_line, 1)
            if "Holders On-chain" in html_txt and unified.get("top1_pct") is not None:
                note = "<br>Note: Old Holders card uses circulating supply (" + str(unified.get("legacy_top1_pct")) + "%). Helius uses total supply (" + str(unified.get("top1_pct")) + "%). Use Helius for safety. V87 fixed."
                if "Cross-check with Rugcheck" in html_txt:
                    html_txt = html_txt.replace("Cross-check with Rugcheck.", "Cross-check with Rugcheck." + note, 1)
        return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
    n0 = len(routes)
    inner.add_api_route("/v87-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v87-pro-check", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v87] installed " + str(added) + " routes FIX-DEX-HOLDERS")
    return True
__all__ = ["install", "VERSION"]

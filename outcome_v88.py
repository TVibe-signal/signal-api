"""TVibe V88 - Fix stablecoin USDC unknown liq/vol, keep NOT SCORED."""
"""V87 fixed meme but early-returned stablecoin, so USDC stayed unknown on 429."""
"""V88: stablecoin gets same Dexscreener fallback, but NO extra cards, NO grade."""
"""Rule: stablecoin never scored, never gets Jupiter/Rugcheck/Holders cards."""
import json, os, time, urllib.request, urllib.parse, urllib.error
VERSION = "V88"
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
def _http_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "TVibe/1.0", "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode(errors="ignore"))
    except urllib.error.HTTPError as e:
        return {"_http_error": e.code}
    except Exception as e:
        return {"_error": str(e)[:100]}
def _dex_direct(mint):
    ck = "v88:dex:direct:" + mint
    c = _cget(ck)
    if c is not None:
        return dict(c)
    for attempt in range(2):
        url = "https://api.dexscreener.com/latest/dex/tokens/" + urllib.parse.quote(mint)
        j = _http_json(url, timeout=8)
        if "_error" in j or "_http_error" in j:
            if attempt == 0:
                time.sleep(0.6)
                continue
            out = {"status": "unknown", "note": "Dexscreener direct failed after retry.", "score_impact": "none"}
            _cset(ck, out)
            return out
        pairs = j.get("pairs") or []
        if not pairs:
            out = {"status": "unknown", "note": "No Dexscreener pair.", "score_impact": "none"}
            _cset(ck, out)
            return out
        best = None
        best_liq = -1
        for p in pairs:
            liq = _num((p.get("liquidity") or {}).get("usd"))
            if liq is not None and liq > best_liq:
                best_liq = liq
                best = p
        if best is None:
            best = pairs[0]
        out = {"status": "ok", "pair_count": len(pairs), "dex": best.get("dexId"), "price_usd": _num(best.get("priceUsd")), "liquidity_usd": _num((best.get("liquidity") or {}).get("usd")), "volume_24h": _num((best.get("volume") or {}).get("h24")), "fdv": _num(best.get("fdv")), "note": "Direct Dexscreener.", "score_impact": "none"}
        _cset(ck, out)
        return out
    out = {"status": "unknown", "note": "Dexscreener failed.", "score_impact": "none"}
    _cset(ck, out)
    return out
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
    dex_old = dict(base.get("dexscreener") or {})
    if dex_old.get("status") == "ok" and dex_old.get("liquidity_usd") is not None:
        return dex_old
    direct = _dex_direct(mint)
    if direct.get("status") == "ok" and direct.get("liquidity_usd") is not None:
        return direct
    liq = _deep_find(base, ["liquidity_usd", "liquidity", "liq_usd", "liq"])
    vol = _deep_find(base, ["volume_24h", "volume", "vol_24h", "volume24h"])
    price = _deep_find(base, ["price_usd", "price", "priceUsd"])
    if dex_old.get("status") == "ok_fallback" and dex_old.get("liquidity_usd") is not None:
        return dex_old
    if liq is None and vol is None and price is None:
        return {"status": "unknown", "note": "Dexscreener direct + base fallback both empty. Keep unknown, do not invent.", "score_impact": "none", "fallback_used": False}
    return {"status": "ok_fallback", "liquidity_usd": liq, "volume_24h": vol, "price_usd": price, "pair_count": dex_old.get("pair_count") or "unknown", "note": "Fallback from base PRO numbers. Direct Dexscreener failed (likely 429).", "score_impact": "none", "fallback_used": True}
def _fix_holders(base):
    onchain = dict(base.get("holders_onchain") or {})
    legacy = base.get("holders") or {}
    if not isinstance(legacy, dict):
        legacy = {}
    legacy_top1 = _num(legacy.get("top1_pct")) or _num(legacy.get("top1"))
    canon_top1 = _num(onchain.get("top1_pct"))
    unified = {"canonical_source": "helius_total_supply", "top1_pct": canon_top1, "top10_pct": _num(onchain.get("top10_pct")), "legacy_top1_pct": legacy_top1, "legacy_top10_pct": _num(legacy.get("top10_pct")), "note": "Use Helius for safety. Legacy uses circulating supply.", "score_impact": "none"}
    onchain["unified"] = unified
    onchain["canonical_top1_pct"] = canon_top1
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
        print("[v88] no routes")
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
    print("[v88] old_json=" + str(old_json is not None) + " old_pro=" + str(old_pro is not None))
    bad = ("/v88-health", "/v88-pro-check")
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
        return JSONResponse({"status": "ok", "version": VERSION, "v88": True, "fixes": ["stablecoin_dex_fallback", "dex_retry", "holders_unified"]})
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
        out["v88"] = True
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
        is_stable = "STABLECOIN - NOT SCORED" in html_txt
        base = None
        if old_json is not None:
            try:
                jraw = _call(old_json, request, m)
                jraw = await _aw(jraw)
                if not (isinstance(jraw, dict) and "_err" in jraw):
                    base = _tojson(jraw)
            except Exception:
                base = None
        if is_stable:
            if isinstance(base, dict):
                fixed = _fix_dex(base, m)
                if fixed.get("status") in ("ok", "ok_fallback") and (fixed.get("liquidity_usd") is not None or fixed.get("volume_24h") is not None):
                    new_line = "Liquidity: " + _fmt(fixed.get("liquidity_usd")) + " | Volume 24h: " + _fmt(fixed.get("volume_24h")) + " | Age: unknown"
                    html_txt = re.sub(r"Liquidity:\s*unknown\s*\|\s*Volume 24h:\s*unknown\s*\|\s*Age:\s*unknown", new_line, html_txt, count=1)
                    if "Liquidity: unknown" in html_txt:
                        html_txt = html_txt.replace("Liquidity: unknown", "Liquidity: " + _fmt(fixed.get("liquidity_usd")), 1)
                    if "Volume 24h: unknown" in html_txt:
                        html_txt = html_txt.replace("Volume 24h: unknown", "Volume 24h: " + _fmt(fixed.get("volume_24h")), 1)
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        if "V88 fixed" in html_txt:
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        if isinstance(base, dict):
            fixed_dex = _fix_dex(base, m)
            onchain, unified = _fix_holders(base)
            if "Dexscreener: unknown liq" in html_txt and fixed_dex.get("status") in ("ok", "ok_fallback"):
                new_line = "Dexscreener: " + _fmt(fixed_dex.get("liquidity_usd")) + " liq | " + _fmt(fixed_dex.get("volume_24h")) + " vol 24h | Pairs: " + str(fixed_dex.get("pair_count")) + " (fallback from base PRO, direct Dexscreener 429)"
                html_txt = html_txt.replace("Dexscreener: unknown liq | unknown vol 24h | Pairs: unknown", new_line, 1)
            if "Holders On-chain" in html_txt and "V87 fixed" not in html_txt and unified.get("top1_pct") is not None:
                note = "<br>Note: Old Holders card uses circulating supply (" + str(unified.get("legacy_top1_pct")) + "%). Helius uses total supply (" + str(unified.get("top1_pct")) + "%). Use Helius for safety. V88 fixed."
                if "Cross-check with Rugcheck." in html_txt:
                    html_txt = html_txt.replace("Cross-check with Rugcheck.", "Cross-check with Rugcheck." + note, 1)
        return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
    n0 = len(routes)
    inner.add_api_route("/v88-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v88-pro-check", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v88] installed " + str(added) + " routes FIX-STABLECOIN-DEX")
    return True
__all__ = ["install", "VERSION"]

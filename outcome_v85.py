"""TVibe V85 - Combine ALL free sources: Dexscreener + Jupiter + Rugcheck."""
"""V84 fixed UI. V85 adds missing free sources, info-only, never changes grade."""
"""Sources after V85:"""
"""- Dexscreener (free, no key): price / liquidity / volume / pairs"""
"""- Jupiter Quote (free, no key): tradable? route exists? price impact"""
"""- Rugcheck (free, no key): score + risks list"""
"""- Birdeye / Helius / Quicknode / Exa via V79 PRO (paid/optional)"""
"""- VC Backing + Unlock via V83 (info-only)"""
"""Rule: missing = unknown / null, never invented. score_impact = none for all V85 fields."""
"""Fix 2026-12-18: signature-aware _call. V80-V83 wrappers are off, so V85 now"""
"""calls the original pro endpoint directly; it takes mint, not request."""
import inspect, json, time, urllib.request, urllib.parse, urllib.error
VERSION = "V85"
TTL = 15
_cache = {}
SOL_MINT = "So11111111111111111111111111111111111111112"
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
def _http_json(url, timeout=6):
    req = urllib.request.Request(url, headers={"User-Agent": "TVibe/1.0", "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode(errors="ignore")
            try:
                return json.loads(raw)
            except Exception:
                return {"_raw": raw[:500]}
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode(errors="ignore")[:500]
        except Exception:
            body = ""
        return {"_http_error": e.code, "_body": body}
    except Exception as e:
        return {"_error": str(e)[:120]}
def _num(v):
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None
def _fetch_dex(mint):
    ck = "v85:dex:" + mint
    c = _cget(ck)
    if c is not None:
        return dict(c)
    url = "https://api.dexscreener.com/latest/dex/tokens/" + urllib.parse.quote(mint)
    j = _http_json(url, timeout=6)
    if "_error" in j or "_http_error" in j:
        out = {"status": "unknown", "note": "Dexscreener unreachable. Treat as unknown.", "score_impact": "none"}
        _cset(ck, out)
        return out
    pairs = j.get("pairs") or []
    if not pairs:
        out = {"status": "unknown", "note": "No Dexscreener pair found yet. Token may be too new or no pool.", "pair_count": 0, "score_impact": "none"}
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
    vol = _num((best.get("volume") or {}).get("h24"))
    liq = _num((best.get("liquidity") or {}).get("usd"))
    price = _num(best.get("priceUsd"))
    out = {"status": "ok", "pair_count": len(pairs), "dex": best.get("dexId"), "pair_address": best.get("pairAddress"), "price_usd": price, "liquidity_usd": liq, "volume_24h": vol, "fdv": _num(best.get("fdv")), "price_change_24h_pct": _num((best.get("priceChange") or {}).get("h24")), "note": "Best pair by liquidity.", "score_impact": "none"}
    _cset(ck, out)
    return out
def _fetch_jupiter(mint):
    ck = "v85:jup:" + mint
    c = _cget(ck)
    if c is not None:
        return dict(c)
    if mint == SOL_MINT:
        out = {"status": "not_applicable", "tradable": True, "note": "SOL itself, always tradable.", "score_impact": "none"}
        _cset(ck, out)
        return out
    urls = []
    urls.append("https://quote-api.jup.ag/v6/quote?inputMint=" + urllib.parse.quote(mint) + "&outputMint=" + SOL_MINT + "&amount=1000000&slippageBps=100")
    urls.append("https://api.jup.ag/swap/v1/quote?inputMint=" + urllib.parse.quote(mint) + "&outputMint=" + SOL_MINT + "&amount=1000000&slippageBps=100")
    last_err = ""
    for url in urls:
        j = _http_json(url, timeout=6)
        if "_error" in j:
            last_err = j.get("_error", "")
            continue
        if "_http_error" in j:
            body = str(j.get("_body", "")).lower()
            if "no route" in body or "route" in body and "not found" in body:
                out = {"status": "ok", "tradable": False, "route_count": 0, "note": "No Jupiter route found. Token may be untradable / no pool / honeypot risk. Check manually.", "score_impact": "none"}
                _cset(ck, out)
                return out
            last_err = "http " + str(j.get("_http_error"))
            continue
        data = j.get("data") or j
        routes = []
        if isinstance(data, list):
            routes = data
        elif isinstance(data, dict):
            routes = data.get("routePlan") or data.get("routes") or []
            if routes and isinstance(routes[0], dict) and "swapInfo" not in routes[0] and "outAmount" in data:
                routes = [data]
        if isinstance(j, dict) and j.get("outAmount") is not None:
            routes = [j]
        if not routes:
            out = {"status": "ok", "tradable": False, "route_count": 0, "note": "No Jupiter route found. Token may be untradable / no pool.", "score_impact": "none"}
            _cset(ck, out)
            return out
        first = routes[0] if isinstance(routes[0], dict) else {}
        out_amt = _num(first.get("outAmount") or j.get("outAmount"))
        impact = _num(first.get("priceImpactPct") or j.get("priceImpactPct"))
        out = {"status": "ok", "tradable": True, "route_count": len(routes), "out_amount": out_amt, "price_impact_pct": impact, "note": "Jupiter found a route. Tradable at quote time.", "score_impact": "none"}
        _cset(ck, out)
        return out
    out = {"status": "unknown", "tradable": None, "note": "Jupiter unreachable: " + last_err[:80] + ". Treat as unknown.", "score_impact": "none"}
    _cset(ck, out)
    return out
def _fetch_rugcheck(mint):
    ck = "v85:rug:" + mint
    c = _cget(ck)
    if c is not None:
        return dict(c)
    url = "https://api.rugcheck.xyz/v1/tokens/" + urllib.parse.quote(mint) + "/report"
    j = _http_json(url, timeout=7)
    if "_error" in j:
        out = {"status": "unknown", "note": "Rugcheck unreachable. Treat as unknown.", "score_impact": "none"}
        _cset(ck, out)
        return out
    if "_http_error" in j:
        if j.get("_http_error") == 404:
            out = {"status": "unknown", "note": "Token not indexed on Rugcheck yet. Too new or no data.", "score_impact": "none"}
        else:
            out = {"status": "unknown", "note": "Rugcheck error. Treat as unknown.", "score_impact": "none"}
        _cset(ck, out)
        return out
    score = _num(j.get("score"))
    risks_raw = j.get("risks") or []
    risks = []
    for r in risks_raw[:8]:
        if isinstance(r, dict):
            risks.append({"name": r.get("name") or r.get("type") or "risk", "level": r.get("level") or r.get("severity"), "score": _num(r.get("score")), "description": (str(r.get("description") or r.get("message") or "")[:160])})
        elif isinstance(r, str):
            risks.append({"name": r})
    token_meta = j.get("tokenMeta") or {}
    top_holders = j.get("topHolders") or []
    top1 = None
    if top_holders and isinstance(top_holders[0], dict):
        top1 = _num(top_holders[0].get("pct") or top_holders[0].get("percent") or top_holders[0].get("share"))
    out = {"status": "ok", "score": score, "score_note": "Rugcheck score: higher = riskier. Use as cross-check, not as grade.", "risks": risks, "risk_count": len(risks_raw), "top_holder_pct": top1, "token_name": token_meta.get("name"), "token_symbol": token_meta.get("symbol"), "mint_authority": j.get("mintAuthority"), "freeze_authority": j.get("freezeAuthority"), "note": "Rugcheck cross-check. If Rugcheck disagrees with TVibe, check manually.", "score_impact": "none"}
    _cset(ck, out)
    return out
def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse
    import asyncio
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
        print("[v85] no routes")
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
    print("[v85] old_json=" + str(old_json is not None) + " old_pro=" + str(old_pro is not None))
    bad = ("/v85-health", "/v85-pro-check")
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in bad]
    async def _aw(v):
        if asyncio.iscoroutine(v):
            return await v
        return v
    def _call(ep, req, mint):
        if ep is None:
            return None
        try:
            params = inspect.signature(ep).parameters
        except Exception:
            params = {}
        kwargs = {}
        if "mint" in params:
            kwargs["mint"] = mint
        if "request" in params:
            kwargs["request"] = req
        if "req" in params:
            kwargs["req"] = req
        if "token" in params:
            kwargs["token"] = ""
        try:
            if kwargs:
                return ep(**kwargs)
            if len(params) == 0:
                return ep()
            return ep(req)
        except Exception as e:
            print("[v85] old endpoint error: " + type(e).__name__ + ": " + str(e)[:160])
            return {"_err": type(e).__name__ + ": " + str(e)[:120]}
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
    def _enrich(data, mint):
        if not isinstance(data, dict):
            return data
        out = dict(data)
        out["version"] = VERSION
        out["v85"] = True
        out["dexscreener"] = _fetch_dex(mint)
        out["jupiter_quote"] = _fetch_jupiter(mint)
        out["rugcheck"] = _fetch_rugcheck(mint)
        out["free_sources"] = {"dexscreener": out["dexscreener"].get("status"), "jupiter": out["jupiter_quote"].get("status"), "rugcheck": out["rugcheck"].get("status"), "note": "All V85 free sources are info-only. score_impact none."}
        return out
    async def _health(request: Request):
        return JSONResponse({"status": "ok", "version": VERSION, "v85": True, "sources": ["dexscreener", "jupiter", "rugcheck", "birdeye", "helius", "quicknode", "exa", "vc", "unlock"]})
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
        enriched = _enrich(base, m)
        return JSONResponse(enriched)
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
        if "STABLECOIN - NOT SCORED" in html_txt:
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        if "Jupiter Quote" in html_txt:
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        jup = _fetch_jupiter(m)
        rug = _fetch_rugcheck(m)
        dex = _fetch_dex(m)
        def _fmt(v):
            if v is None:
                return "unknown"
            try:
                return "$" + format(float(v), ",.0f")
            except Exception:
                return "unknown"
        if jup.get("tradable") is True:
            jup_line = "Tradable: <b>YES</b> - Jupiter found route | Routes: " + str(jup.get("route_count") or "?")
        elif jup.get("tradable") is False:
            jup_line = "Tradable: <b>NO ROUTE</b> - No Jupiter route. May be untradable / no pool."
        else:
            jup_line = "Tradable: <b>unknown</b> - Jupiter unreachable."
        if rug.get("status") == "ok":
            rug_line = "Rugcheck score: <b>" + str(rug.get("score")) + "</b> (higher = riskier) | Risks: " + str(rug.get("risk_count"))
        else:
            rug_line = "Rugcheck: <b>unknown</b> - " + str(rug.get("note", ""))
        dex_line = "Dexscreener: " + _fmt(dex.get("liquidity_usd")) + " liq | " + _fmt(dex.get("volume_24h")) + " vol 24h | Pairs: " + str(dex.get("pair_count") if dex.get("pair_count") is not None else "unknown")
        card_style = "background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0;color:#111;position:relative;z-index:2;"
        h_style = "margin:0 0 6px;color:#111;"
        p_style = "margin:0;color:#333;"
        sub_style = "margin:6px 0 0;color:#888;font-size:12px;"
        c1 = "<div style=\"" + card_style + "\"><h3 style=\"" + h_style + "\">Jupiter Quote - Info only, does not change grade</h3><p style=\"" + p_style + "\">" + jup_line + "</p><p style=\"" + sub_style + "\">Free source. If no route, check manually before buying.</p></div>"
        c2 = "<div style=\"" + card_style + "\"><h3 style=\"" + h_style + "\">Rugcheck + Dexscreener - Info only, does not change grade</h3><p style=\"" + p_style + "\">" + rug_line + "</p><p style=\"" + p_style + "\">" + dex_line + "</p><p style=\"" + sub_style + "\">Cross-check only. TVibe grade stays from Hard-Fail + core checks.</p></div>"
        inject = c1 + c2
        if "Not financial advice" in html_txt:
            fixed = html_txt.replace("Not financial advice", inject + "Not financial advice", 1)
        elif "</body>" in html_txt:
            fixed = html_txt.replace("</body>", inject + "</body>", 1)
        else:
            fixed = html_txt + inject
        return HTMLResponse(fixed, status_code=getattr(raw, "status_code", 200) or 200)
    n0 = len(routes)
    inner.add_api_route("/v85-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v85-pro-check", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v85] installed " + str(added) + " routes ALL-FREE-SOURCES")
    return True
__all__ = ["install", "VERSION"]

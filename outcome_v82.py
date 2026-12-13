"""TVibe V82 FIXED - MINIMAL SAFE, no long lines."""
"""Why previous V82 failed on Render: long HTML lines got wrapped on mobile GitHub upload -> unterminated string."""
"""This FIXED version has NO long HTML, NO triple-quoted blocks, only short lines."""
"""It only ADDS routes, never touches /pro /pro_json."""
import json, os, time, urllib.request, urllib.parse
VERSION = "V82"
CACHE_TTL = 15
_cache = {}
VC = {}
VC["SOL"] = ("a16z", "Solana", "a16z early investor in Solana.")
VC["JTO"] = ("a16z", "Jito", "a16z invested in Jito, MEV staking infra.")
VC["JUP"] = ("Tier-1", "Jupiter", "Tier-1 backed aggregator.")
VC["PYTH"] = ("Tier-1", "Pyth", "Tier-1 backed oracle.")
VC["W"] = ("Tier-1", "Wormhole", "Tier-1 backed bridge.")
STABLES = {"USDC","USDT","USDS","DAI","USDE","PYUSD","FDUSD","TUSD","USD1","EURC"}
MINTS = {}
MINTS["EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"] = ("USDC", "Circle")
MINTS["Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"] = ("USDT", "Tether")
MINTS["2b1kV6DkPAnxd5ixFnxCpjxmKwqjjaYmCZfHsFu24"] = ("PYUSD", "PayPal")
ISSUER = {}
ISSUER["USDC"] = "Circle"
ISSUER["USDT"] = "Tether"
ISSUER["PYUSD"] = "PayPal"
ISSUER["USDS"] = "Sky"
ISSUER["DAI"] = "MakerDAO"
ISSUER["USDE"] = "Ethena"
def _now():
    return time.time()
def _cget(k):
    e = _cache.get(k)
    if not e:
        return None
    if _now() - e["ts"] > CACHE_TTL:
        _cache.pop(k, None)
        return None
    return e["data"]
def _cset(k, d):
    if len(_cache) > 500:
        old = min(_cache, key=lambda x: _cache[x]["ts"])
        _cache.pop(old, None)
    _cache[k] = {"ts": _now(), "data": d}
def _is_none(v):
    if v is None:
        return True
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("none", "none%", "null", "nan", ""):
            return True
    return False
def _pct(v):
    if _is_none(v):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            t = v.strip().replace("%", "").replace(",", "")
            return float(t)
        except Exception:
            return None
    return None
def _fix(d):
    if not isinstance(d, dict):
        return d
    out = dict(d)
    if isinstance(out.get("holders"), dict):
        h = dict(out["holders"])
        for k in ("top1_pct", "top10_pct"):
            if k in h:
                h[k] = _pct(h.get(k))
        out["holders"] = h
    if isinstance(out.get("dev"), dict):
        dv = dict(out["dev"])
        if _is_none(dv.get("dev_holds_pct")):
            dv["dev_holds_pct"] = None
        out["dev"] = dv
    return out
def _vc(sym, mint):
    s = str(sym or "").strip().upper()
    if s in VC:
        f, p, n = VC[s]
        return {"backed": True, "symbol": s, "fund": f, "project": p, "note": n, "score_impact": "none"}
    return {"backed": False, "symbol": s or None, "fund": None, "project": None, "note": "No known Tier-1 VC backing. Not a negative.", "score_impact": "none"}
def _birdeye(mint):
    key = os.environ.get("BIRDEYE_API_KEY") or ""
    if not key:
        return {"status": "unknown", "reason": "missing_BIRDEYE_API_KEY"}
    try:
        q = urllib.parse.quote(mint)
        url = "https://public-api.birdeye.so/defi/token_overview?address=" + q
        req = urllib.request.Request(url, headers={"X-API-KEY": key, "accept": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            j = json.loads(r.read().decode())
        data = j.get("data") or j or {}
        total = None
        circ = None
        for k in ("supply", "totalSupply", "total_supply", "total"):
            if data.get(k) is not None:
                try:
                    total = float(data.get(k))
                    break
                except Exception:
                    pass
        for k in ("circulatingSupply", "circulating_supply", "circulating"):
            if data.get(k) is not None:
                try:
                    circ = float(data.get(k))
                    break
                except Exception:
                    pass
        return {"status": "ok", "total": total, "circ": circ}
    except Exception as e:
        return {"status": "unknown", "reason": str(e)[:80]}
def _unlock(mint, sym):
    s = str(sym or "").strip().upper()
    if mint in MINTS or s in STABLES:
        return {"status": "not_applicable", "level": "not_applicable", "circulating_ratio": None, "note": "Stablecoins have no meme unlocks.", "score_impact": "none"}
    ck = "v82:unlock:" + mint
    c = _cget(ck)
    if c is not None:
        o = dict(c)
        o["from_cache"] = True
        return o
    r = _birdeye(mint)
    if r.get("status") != "ok":
        out = {"status": "unknown", "level": "unknown", "circulating_ratio": None, "note": "Supply unavailable. Treat as unknown, not safe.", "score_impact": "none"}
        _cset(ck, out)
        return out
    total = r.get("total")
    circ = r.get("circ")
    if total is None or circ is None or float(total or 0) <= 0:
        out = {"status": "unknown", "level": "unknown", "circulating_ratio": None, "note": "Supply unavailable.", "score_impact": "none"}
        _cset(ck, out)
        return out
    ratio = max(0.0, min(1.0, float(circ) / float(total)))
    if ratio >= 0.80:
        lvl = "low"
        note = "Most supply already circulating. Unlock pressure looks low."
    elif ratio >= 0.50:
        lvl = "medium"
        note = "A lot still locked. Future unlocks could pressure price."
    else:
        lvl = "high"
        note = "Majority not circulating yet. Large unlocks ahead."
    out = {"status": "ok", "level": lvl, "circulating_ratio": round(ratio, 3), "total_supply": total, "circulating_supply": circ, "note": note, "score_impact": "none", "source": "birdeye"}
    _cset(ck, out)
    return out
def _stable(mint, sym, issuer, base):
    out = {}
    out["mint"] = mint
    out["symbol"] = sym
    out["version"] = VERSION
    out["v82"] = True
    out["is_stablecoin"] = True
    out["issuer"] = issuer
    out["grade"] = "STABLE"
    out["verdict"] = "stablecoin"
    out["decision"] = "stablecoin_not_scored"
    out["risk_score"] = None
    out["risk_note"] = "Not scored. Stablecoins are not meme trades."
    out["breakdown"] = {"market": 0, "holder": 0, "lp": 0, "dev": 0, "authority": 0}
    if isinstance(base, dict):
        for k in ("price", "liquidity_usd", "volume_24h", "volume", "age"):
            if k in base:
                out[k] = base[k]
        if "sources" in base:
            out["sources"] = base["sources"]
    out["holders"] = {"top1_pct": None, "top10_pct": None, "status": "not_applicable", "note": "Holder concentration is not a rug signal for stablecoin."}
    out["lp_lock"] = {"status": "not_applicable", "note": "LP lock does not apply like meme tokens."}
    out["dev"] = {"creator_short": issuer, "tx_count": None, "dev_holds_pct": None, "note": "Issuer holds / mints by design."}
    out["authority"] = {"mint_authority": "issuer-controlled", "freeze_authority": "issuer-controlled", "note": "Mint/freeze by issuer is by design, not rug."}
    out["reasons"] = ["Centralized stablecoin issued by " + issuer + ".", "Mint/freeze by issuer is by design.", "LP lock does not apply like meme tokens.", "Do not use TVibe score for stablecoins."]
    out["vc_backing"] = {"backed": False, "symbol": sym, "fund": None, "note": "Stablecoin. VC not relevant.", "score_impact": "none"}
    out["unlock_vesting"] = {"status": "not_applicable", "level": "not_applicable", "circulating_ratio": None, "note": "No meme unlocks.", "score_impact": "none"}
    out["note"] = "missing key = unknown, never fake."
    return out
def _helius():
    for k in ("HELIUS_RPC_URL", "SOLANA_RPC_URL", "HELIUS_RPC", "RPC_URL"):
        if os.environ.get(k):
            return True
    for k, v in list(os.environ.items()):
        if isinstance(v, str) and "helius" in v.lower() and len(v) > 20:
            return True
    return False
def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse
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
        print("[v82] no routes")
        return False
    keep = ("/v82-health", "/v82-pro-check", "/v82-stable-check")
    keep2 = ("/v82-unlock-check", "/v82-vc-check")
    bad = keep + keep2
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in bad]
    def _find(path):
        for r in list(routes):
            if getattr(r, "path", "") == path:
                return getattr(r, "endpoint", None)
        return None
    def _call(ep, req, mint):
        if ep is None:
            return None
        try:
            return ep(req, mint)
        except TypeError:
            try:
                return ep(req)
            except Exception:
                try:
                    return ep(mint)
                except Exception as e2:
                    return {"_err": str(e2)[:120]}
        except Exception as e:
            return {"_err": str(e)[:120]}
    async def _aw(v):
        if asyncio.iscoroutine(v):
            return await v
        return v
    def _tojson(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            txt = body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
            if not txt:
                return None
            j = json.loads(txt)
            return j if isinstance(j, dict) else None
        except Exception:
            return None
    async def _health(request: Request):
        keys = {"birdeye": bool(os.environ.get("BIRDEYE_API_KEY")), "helius": _helius(), "quicknode": bool(os.environ.get("QUICKNODE_RPC_URL")), "exa": bool(os.environ.get("EXA_API_KEY"))}
        return JSONResponse({"status": "ok", "version": VERSION, "keys_configured": keys, "safe_mode": "no_override_pro", "v82": True})
    async def _procheck(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        if not mint:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint is required"}}, status_code=400)
        if mint in MINTS:
            sym, issuer = MINTS[mint]
            base = {}
            ep = _find("/pro_json")
            if ep is not None:
                try:
                    raw = _call(ep, request, mint)
                    raw = await _aw(raw)
                    if isinstance(raw, dict) and "_err" not in raw:
                        base = raw
                    else:
                        base = _tojson(raw) or {}
                except Exception:
                    base = {}
            return JSONResponse(_stable(mint, sym, issuer, base))
        base = None
        ep = _find("/pro_json")
        if ep is not None:
            try:
                raw = _call(ep, request, mint)
                raw = await _aw(raw)
                if isinstance(raw, dict) and "_err" not in raw:
                    base = raw
                else:
                    base = _tojson(raw)
            except Exception:
                base = None
        if base is None:
            base = {"mint": mint}
        sym = str(base.get("symbol") or base.get("token") or "").strip().upper()
        if sym in STABLES:
            iss = ISSUER.get(sym, "Issuer")
            return JSONResponse(_stable(mint, sym, iss, base))
        fixed = _fix(base)
        fixed["vc_backing"] = _vc(sym, mint)
        fixed["unlock_vesting"] = _unlock(mint, sym)
        fixed["version"] = VERSION
        fixed["v82"] = True
        fixed["v82_note"] = "VC + Unlock are info only."
        return JSONResponse(fixed)
    async def _unlockonly(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        sym = (qp.get("symbol") or "").strip().upper()
        if not mint:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint required"}}, status_code=400)
        if not sym:
            ep = _find("/pro_json")
            if ep is not None:
                try:
                    raw = _call(ep, request, mint)
                    raw = await _aw(raw)
                    bj = raw if isinstance(raw, dict) and "_err" not in raw else _tojson(raw)
                    if isinstance(bj, dict):
                        sym = str(bj.get("symbol") or "").strip().upper()
                except Exception:
                    pass
        return JSONResponse({"mint": mint, "symbol": sym or None, "unlock_vesting": _unlock(mint, sym), "version": VERSION, "v82": True})
    async def _vconly(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        sym = (qp.get("symbol") or "").strip().upper()
        if not mint and not sym:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint or symbol required"}}, status_code=400)
        if not sym and mint:
            ep = _find("/pro_json")
            if ep is not None:
                try:
                    raw = _call(ep, request, mint)
                    raw = await _aw(raw)
                    bj = raw if isinstance(raw, dict) and "_err" not in raw else _tojson(raw)
                    if isinstance(bj, dict):
                        sym = str(bj.get("symbol") or "").strip().upper()
                except Exception:
                    pass
        return JSONResponse({"mint": mint or None, "symbol": sym or None, "vc_backing": _vc(sym, mint), "version": VERSION, "v82": True})
    n0 = len(routes)
    inner.add_api_route("/v82-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v82-pro-check", _procheck, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v82-stable-check", _procheck, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v82-unlock-check", _unlockonly, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v82-vc-check", _vconly, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v82] installed " + str(added) + " routes SAFE")
    return True
__all__ = ["install", "VERSION"]

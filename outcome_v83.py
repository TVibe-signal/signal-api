"""TVibe V83 - Fix /pro directly, SAFE shadow, no removal."""
"""V82 did NOT touch /pro, so /pro still showed DON'T BUY for USDC."""
"""V83 adds a NEW /pro + /pro_json at FRONT, shadows old, never removes old."""
"""If V83 fails, old /pro still exists, no Not Found."""
import json, os, time, urllib.request, urllib.parse
VERSION = "V83"
TTL = 15
_cache = {}
VC = {}
VC["SOL"] = ("a16z", "Solana", "a16z early investor in Solana.")
VC["JTO"] = ("a16z", "Jito", "a16z invested in Jito.")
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
    if _now() - e["ts"] > TTL:
        _cache.pop(k, None)
        return None
    return e["data"]
def _cset(k, d):
    if len(_cache) > 500:
        old = min(_cache, key=lambda x: _cache[x]["ts"])
        _cache.pop(old, None)
    _cache[k] = {"ts": _now(), "data": d}
def _isnone(v):
    if v is None:
        return True
    if isinstance(v, str):
        s = v.strip().lower()
        return s in ("none", "none%", "null", "nan", "")
    return False
def _pct(v):
    if _isnone(v):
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
        if _isnone(dv.get("dev_holds_pct")):
            dv["dev_holds_pct"] = None
        out["dev"] = dv
    return out
def _vc(sym, mint):
    s = str(sym or "").strip().upper()
    if s in VC:
        f, p, n = VC[s]
        return {"backed": True, "symbol": s, "fund": f}
    return {"backed": False, "symbol": s or None, "fund": None}
def _vc_full(sym):
    s = str(sym or "").strip().upper()
    if s in VC:
        f, p, n = VC[s]
        return {"backed": True, "symbol": s, "fund": f, "project": p, "note": n, "score_impact": "none"}
    return {"backed": False, "symbol": s or None, "fund": None, "project": None, "note": "No known Tier-1 VC backing. Not a negative.", "score_impact": "none"}
def _birdeye(mint):
    key = os.environ.get("BIRDEYE_API_KEY") or ""
    if not key:
        return {"status": "unknown"}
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
    ck = "v83:unlock:" + mint
    c = _cget(ck)
    if c is not None:
        return dict(c)
    r = _birdeye(mint)
    if r.get("status") != "ok":
        out = {"status": "unknown", "level": "unknown", "circulating_ratio": None, "note": "Supply unavailable. Treat as unknown.", "score_impact": "none"}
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
    out = {"status": "ok", "level": lvl, "circulating_ratio": round(ratio, 3)}
    out["total_supply"] = total
    out["circulating_supply"] = circ
    out["note"] = note
    out["score_impact"] = "none"
    _cset(ck, out)
    return out
def _stable_json(mint, sym, issuer, base):
    out = {}
    out["mint"] = mint
    out["symbol"] = sym
    out["version"] = VERSION
    out["v83"] = True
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
    out["holders"] = {"top1_pct": None, "top10_pct": None, "status": "not_applicable"}
    out["lp_lock"] = {"status": "not_applicable"}
    out["dev"] = {"creator_short": issuer, "tx_count": None, "dev_holds_pct": None}
    out["authority"] = {"mint_authority": "issuer-controlled", "freeze_authority": "issuer-controlled"}
    out["reasons"] = ["Centralized stablecoin issued by " + issuer + "."]
    out["reasons"].append("Mint/freeze by issuer is by design.")
    out["reasons"].append("LP lock does not apply like meme tokens.")
    out["vc_backing"] = {"backed": False, "symbol": sym, "note": "Stablecoin. VC not relevant.", "score_impact": "none"}
    out["unlock_vesting"] = {"status": "not_applicable", "level": "not_applicable"}
    return out
def _fmt(v):
    try:
        if v is None:
            return "unknown"
        return "$" + format(float(v), ",.0f")
    except Exception:
        return "unknown"
def _stable_html(mint, sym, issuer, base):
    parts = []
    parts.append("<!DOCTYPE html><html><head><meta charset=" + chr(34) + "utf-8" + chr(34) + ">")
    parts.append("<meta name=" + chr(34) + "viewport" + chr(34) + " content=" + chr(34) + "width=device-width,initial-scale=1" + chr(34) + ">")
    parts.append("<title>" + sym + " Stablecoin</title>")
    parts.append("<style>body{margin:0;background:#FFF8E6;font-family:system-ui;padding:20px}")
    parts.append(".card{max-width:560px;margin:20px auto;background:#fff;border-radius:18px;padding:20px}")
    parts.append(".badge{display:inline-block;background:#E8F4FF;border:1.5px solid #9BC8FF;color:#0B5CAD;border-radius:999px;padding:6px 14px;font-weight:700}")
    parts.append(".mini{background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0}")
    parts.append(".btn{display:inline-block;background:#111;color:#fff;padding:10px 16px;border-radius:999px;text-decoration:none;margin:4px}")
    parts.append("</style></head><body><div class=" + chr(34) + "card" + chr(34) + ">")
    parts.append("<div style=" + chr(34) + "text-align:center" + chr(34) + ">")
    parts.append("<span class=" + chr(34) + "badge" + chr(34) + ">" + sym + " - STABLECOIN - NOT SCORED</span>")
    parts.append("<h1>NOT A MEME TRADE</h1>")
    parts.append("<p style=" + chr(34) + "color:#666" + chr(34) + ">Do not use TVibe risk score for stablecoins.</p>")
    liq = _fmt(base.get("liquidity_usd") if isinstance(base, dict) else None)
    vol = _fmt((base.get("volume_24h") or base.get("volume")) if isinstance(base, dict) else None)
    age = str((base.get("age") if isinstance(base, dict) else None) or "unknown")
    parts.append("<p>Liquidity: " + liq + " | Volume 24h: " + vol + " | Age: " + age + "</p>")
    parts.append("</div>")
    parts.append("<div class=" + chr(34) + "mini" + chr(34) + "><h3>Why in plain English:</h3>")
    parts.append("<ul><li>" + sym + " is a centralized stablecoin issued by " + issuer + ".</li>")
    parts.append("<li>Mint / freeze by issuer is by design for compliance, not a rug signal.</li>")
    parts.append("<li>LP lock does not apply like meme tokens.</li></ul></div>")
    parts.append("<div class=" + chr(34) + "mini" + chr(34) + "><h3>Breakdown</h3>")
    parts.append("<p>Market: 0 | Holder: 0 | LP: 0 | Dev: 0 | Authority: 0</p>")
    parts.append("<p>All zero = not scored, not broken.</p></div>")
    parts.append("<p style=" + chr(34) + "color:#888;font-size:12px" + chr(34) + ">Mint: " + mint + "</p>")
    parts.append("<div style=" + chr(34) + "text-align:center" + chr(34) + ">")
    parts.append("<a class=" + chr(34) + "btn" + chr(34) + " href=" + chr(34) + "/" + chr(34) + ">Back home</a> ")
    parts.append("<a class=" + chr(34) + "btn" + chr(34) + " href=" + chr(34) + "/pro_json?mint=" + mint + chr(34) + ">Agent JSON</a>")
    parts.append("</div></div></body></html>")
    return "".join(parts)
def _helius():
    for k in ("HELIUS_RPC_URL", "SOLANA_RPC_URL", "HELIUS_RPC", "RPC_URL"):
        if os.environ.get(k):
            return True
    return False
def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse, HTMLResponse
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
        print("[v83] no routes")
        return False
    def _find(path):
        for r in list(routes):
            if getattr(r, "path", "") == path:
                return getattr(r, "endpoint", None)
        return None
    old_pro = _find("/pro")
    old_json = _find("/pro_json")
    print("[v83] captured old_pro=" + str(old_pro is not None))
    print("[v83] captured old_json=" + str(old_json is not None))
    bad = ("/v83-health", "/v83-pro-check")
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in bad]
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
    def _tohtml(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            return body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
        except Exception:
            return None
    async def _health(request: Request):
        keys = {"birdeye": bool(os.environ.get("BIRDEYE_API_KEY"))}
        keys["helius"] = _helius()
        return JSONResponse({"status": "ok", "version": VERSION, "keys": keys, "v83": True})
    async def _json_new(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        if not mint:
            return JSONResponse({"error": "mint required"}, status_code=400)
        if mint in MINTS:
            sym, issuer = MINTS[mint]
            base = {}
            if old_json is not None:
                try:
                    raw = _call(old_json, request, mint)
                    raw = await _aw(raw)
                    if isinstance(raw, dict) and "_err" not in raw:
                        base = raw
                    else:
                        base = _tojson(raw) or {}
                except Exception:
                    base = {}
            return JSONResponse(_stable_json(mint, sym, issuer, base))
        base = None
        if old_json is not None:
            try:
                raw = _call(old_json, request, mint)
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
            return JSONResponse(_stable_json(mint, sym, iss, base))
        fixed = _fix(base)
        fixed["vc_backing"] = _vc_full(sym)
        fixed["unlock_vesting"] = _unlock(mint, sym)
        fixed["version"] = VERSION
        fixed["v83"] = True
        return JSONResponse(fixed)
    async def _pro_new(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (qp.get("mint") or "").strip()
        if not m:
            return HTMLResponse("<h3>Need mint</h3>", status_code=400)
        if m in MINTS:
            sym, issuer = MINTS[m]
            base = {}
            if old_json is not None:
                try:
                    raw = _call(old_json, request, m)
                    raw = await _aw(raw)
                    if isinstance(raw, dict) and "_err" not in raw:
                        base = raw
                    else:
                        base = _tojson(raw) or {}
                except Exception:
                    base = {}
            return HTMLResponse(_stable_html(m, sym, issuer, base))
        if old_pro is None:
            return HTMLResponse("<h3>PRO not found</h3>", status_code=503)
        raw = _call(old_pro, request, m)
        raw = await _aw(raw)
        if isinstance(raw, dict) and "_err" in raw:
            return HTMLResponse("<h3>PRO error</h3>", status_code=503)
        html_txt = _tohtml(raw)
        if html_txt is None:
            return raw
        sym = ""
        vc = {"backed": False}
        unlock = {"level": "unknown", "circulating_ratio": None}
        try:
            if old_json is not None:
                rawj = _call(old_json, request, m)
                rawj = await _aw(rawj)
                bj = rawj if isinstance(rawj, dict) and "_err" not in rawj else _tojson(rawj)
                if isinstance(bj, dict):
                    sym = str(bj.get("symbol") or bj.get("token") or "").strip().upper()
                    if sym in STABLES:
                        iss = ISSUER.get(sym, "Issuer")
                        return HTMLResponse(_stable_html(m, sym, iss, bj))
                    vc = _vc_full(sym)
                    unlock = _unlock(m, sym)
        except Exception:
            pass
        html_txt = html_txt.replace("None%", "unknown")
        html_txt = html_txt.replace("Tx: None", "Tx: unknown")
        html_txt = html_txt.replace(">None<", ">unknown<")
        if vc.get("backed"):
            vc_h = "<div><h3>VC Backing - Info only</h3><p>Backed by " + str(vc.get("fund")) + "</p></div>"
        else:
            vc_h = "<div><h3>VC Backing - Info only</h3><p>No known Tier-1 VC backing</p></div>"
        ratio = unlock.get("circulating_ratio")
        if isinstance(ratio, (int, float)):
            rs = str(round(float(ratio) * 100, 1)) + "% circulating"
        else:
            rs = "unknown circulating"
        ul_h = "<div><h3>Unlock / Vesting - Info only</h3><p>Unlock risk: " + str(unlock.get("level")) + " | " + rs + "</p></div>"
        inject = vc_h + ul_h
        if "Back home" in html_txt:
            fixed = html_txt.replace("Back home", inject + "Back home", 1)
        else:
            fixed = html_txt + inject
        sc = getattr(raw, "status_code", 200) or 200
        return HTMLResponse(fixed, status_code=sc)
    n0 = len(routes)
    inner.add_api_route("/v83-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v83-pro-check", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v83] installed " + str(added) + " routes SHADOW, no removal")
    return True
__all__ = ["install", "VERSION"]

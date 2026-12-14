"""TVibe V86 - On-chain holders via Helius, info-only, cross-check Rugcheck."""
"""Direction: honest + explainable + self-correcting. Do NOT trust one source."""
"""V86 adds holders_onchain: top1 / top10 from Helius RPC, never changes grade."""
"""Missing RPC / error -> unknown, never invented."""
import json, os, time, urllib.request, urllib.error
VERSION = "V86"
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
def _rpc_url():
    for n in ("SOLANA_RPC_URL", "HELIUS_RPC_URL", "HELIUS_RPC", "RPC_URL"):
        v = (os.environ.get(n) or "").strip()
        if v and "http" in v:
            return v
    return ""
def _rpc(method, params):
    url = _rpc_url()
    if not url:
        return {"_error": "no_rpc"}
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "User-Agent": "TVibe/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode(errors="ignore"))
    except urllib.error.HTTPError as e:
        return {"_error": "http " + str(e.code)}
    except Exception as e:
        return {"_error": str(e)[:100]}
def _num(v):
    if v is None:
        return None
    try:
        return float(v)
    except Exception:
        return None
def _fetch_holders(mint):
    ck = "v86:holders:" + mint
    c = _cget(ck)
    if c is not None:
        return dict(c)
    if not _rpc_url():
        out = {"status": "unknown", "note": "Helius RPC not configured. Holders on-chain unknown.", "score_impact": "none"}
        _cset(ck, out)
        return out
    sup = _rpc("getTokenSupply", [mint])
    if "_error" in sup or sup.get("error"):
        out = {"status": "unknown", "note": "Helius getTokenSupply failed. Treat as unknown.", "score_impact": "none"}
        _cset(ck, out)
        return out
    supply = _num((sup.get("result") or {}).get("value", {}).get("uiAmount"))
    if not supply or supply <= 0:
        out = {"status": "unknown", "note": "Supply unknown, cannot compute holder pct.", "score_impact": "none"}
        _cset(ck, out)
        return out
    large = _rpc("getTokenLargestAccounts", [mint, {"commitment": "finalized"}])
    if "_error" in large or large.get("error"):
        out = {"status": "unknown", "note": "Helius getTokenLargestAccounts failed. Treat as unknown.", "score_impact": "none"}
        _cset(ck, out)
        return out
    vals = (large.get("result") or {}).get("value") or []
    if not vals:
        out = {"status": "unknown", "note": "No holder data on-chain yet.", "score_impact": "none"}
        _cset(ck, out)
        return out
    top = []
    for v in vals[:10]:
        amt = _num(v.get("uiAmount"))
        if amt is None:
            continue
        top.append({"address": v.get("address"), "amount": amt, "pct": round(amt / supply * 100, 2)})
    if not top:
        out = {"status": "unknown", "note": "Holder amounts unparsable.", "score_impact": "none"}
        _cset(ck, out)
        return out
    top1 = top[0]["pct"]
    top10 = round(sum(x["pct"] for x in top), 2)
    warn = None
    if top1 is not None and top1 > 50:
        warn = "Top 1 holder > 50% - very concentrated, high dump risk."
    elif top10 is not None and top10 > 80:
        warn = "Top 10 holders > 80% - concentrated."
    out = {"status": "ok", "supply": supply, "top1_pct": top1, "top10_pct": top10, "top_holders": top[:5], "warning": warn, "note": "On-chain via Helius. Cross-check with Rugcheck. Info-only.", "score_impact": "none"}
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
        print("[v86] no routes")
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
    print("[v86] old_json=" + str(old_json is not None) + " old_pro=" + str(old_pro is not None))
    bad = ("/v86-health", "/v86-pro-check")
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
        return JSONResponse({"status": "ok", "version": VERSION, "v86": True, "sources": ["holders_onchain_helius", "dexscreener", "jupiter", "rugcheck", "birdeye", "helius", "vc", "unlock"]})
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
        out["v86"] = True
        out["holders_onchain"] = _fetch_holders(m)
        rug = base.get("rugcheck") or {}
        if isinstance(rug, dict) and rug.get("top_holder_pct") is not None and out["holders_onchain"].get("top1_pct") is not None:
            diff = abs(float(rug.get("top_holder_pct")) - float(out["holders_onchain"]["top1_pct"]))
            out["holders_onchain"]["rugcheck_diff_pct"] = round(diff, 2)
            out["holders_onchain"]["cross_check"] = "agree" if diff < 5 else "disagree - check manually"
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
        if "STABLECOIN - NOT SCORED" in html_txt or "Holders On-chain" in html_txt:
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        h = _fetch_holders(m)
        if h.get("status") == "ok":
            line = "Top 1: <b>" + str(h.get("top1_pct")) + "%</b> | Top 10: <b>" + str(h.get("top10_pct")) + "%</b>"
            if h.get("warning"):
                line += "<br>" + str(h.get("warning"))
        else:
            line = "On-chain holders: <b>unknown</b> - " + str(h.get("note", ""))
        card_style = "background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0;color:#111;position:relative;z-index:2;"
        h_style = "margin:0 0 6px;color:#111;"
        p_style = "margin:0;color:#333;"
        sub_style = "margin:6px 0 0;color:#888;font-size:12px;"
        card = "<div style=\"" + card_style + "\"><h3 style=\"" + h_style + "\">Holders On-chain (Helius) - Info only</h3><p style=\"" + p_style + "\">" + line + "</p><p style=\"" + sub_style + "\">Cross-check with Rugcheck. Does not change grade.</p></div>"
        if "Not financial advice" in html_txt:
            fixed = html_txt.replace("Not financial advice", card + "Not financial advice", 1)
        elif "</body>" in html_txt:
            fixed = html_txt.replace("</body>", card + "</body>", 1)
        else:
            fixed = html_txt + card
        return HTMLResponse(fixed, status_code=getattr(raw, "status_code", 200) or 200)
    n0 = len(routes)
    inner.add_api_route("/v86-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v86-pro-check", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v86] installed " + str(added) + " routes HOLDERS-ONCHAIN")
    return True
__all__ = ["install", "VERSION"]

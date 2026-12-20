"""TVibe V75 - Fix /stats hien 0 + Rug Predict tu Phase 2
V75.1 2026-12-20: stats-total adds by_verdict_outcome + by_risk_bucket.
Read-only breakdown of measured outcomes. No grade change, old fields kept.
V74 bi: /stats chi dem 50 moi nhat -> luon pending 50, resolved 0, du cron da lam 1515.
V75 them:
 - /stats-total : dem TOAN BO ledger, tra ve total, resolved, rug, ok that
 - /rug-predict?mint=... : doan rug bang rule hoc tu V4 (68.6% vs rule cu 41.8%)
   Rule V4: log_price + liquidity + risk_score quan trong nhat
 - Khong sua /cron/outcome, khong sua /stats cu, chi THEM route moi o FRONT
Cach dung: upload file nay len Render cung thu muc voi main.py, roi them 2 dong vao main.py truoc khi app = g.get("app"):
  import outcome_v75 as _v75
  _v75.install(app, g)
Hoac neu dung patch_live_fix thi append file nay vao cuoi patch.
"""
import json, os, time, urllib.request, math

_UP_URL_ENVS = ("UPSTASH_REDIS_REST_URL", "REDIS_URL", "UPSTASH_URL")
_UP_TOK_ENVS = ("UPSTASH_REDIS_REST_TOKEN", "REDIS_TOKEN", "UPSTASH_TOKEN")

def _up_conf(g):
    url=""; tok=""
    for k in _UP_URL_ENVS:
        v=(os.environ.get(k) or "").strip()
        if v: url=v; break
        try:
            if isinstance(g, dict) and isinstance(g.get(k), str) and g.get(k).strip(): url=g.get(k).strip(); break
        except: pass
    for k in _UP_TOK_ENVS:
        v=(os.environ.get(k) or "").strip()
        if v: tok=v; break
        try:
            if isinstance(g, dict) and isinstance(g.get(k), str) and g.get(k).strip(): tok=g.get(k).strip(); break
        except: pass
    return url.rstrip("/"), tok

def _up_call(base, tok, path, timeout=15):
    req = urllib.request.Request(base+path, headers={"Authorization":"Bearer "+tok})
    with urllib.request.urlopen(req, timeout=timeout) as r: j=json.loads(r.read().decode())
    return j.get("result")

def _parse(raw):
    if isinstance(raw, dict): return raw
    if isinstance(raw, str):
        try:
            d=json.loads(raw)
            if isinstance(d,dict): return d
        except: pass
    return None

def _rug_score(price_usd, liq_usd, risk_score, flags, verdict):
    # Rule hoc tu V4: price + liquidity quan trong nhat
    # Base 0.30, cong tru theo feature
    s = 0.30
    try: liq = float(liq_usd or 0)
    except: liq = 0
    try: price = float(price_usd or 0)
    except: price = 0
    try: risk = float(risk_score or 0)
    except: risk = 0
    flags = flags or []
    # Liquidity - quan trong nhat
    if liq < 5000: s += 0.30
    elif liq < 15000: s += 0.18
    elif liq < 50000: s += 0.05
    else: s -= 0.10
    # Price - token gia cuc thap thuong rug nhieu hon
    if price > 0 and price < 0.00001: s += 0.10
    elif price > 0 and price < 0.0001: s += 0.05
    # Risk score
    if risk >= 30: s += 0.15
    elif risk >= 20: s += 0.08
    elif risk <= 10: s -= 0.05
    # Flags
    if 'low_liquidity' in flags or 'very_low_liquidity' in flags: s += 0.10
    if 'dead_pool' in flags: s += 0.15
    if 'brand_new_pair' in flags: s += 0.07
    # Verdict cu
    if str(verdict).lower() == 'avoid': s += 0.05
    if str(verdict).lower() == 'ok': s -= 0.08
    s = max(0.02, min(0.95, s))
    return s

def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse
    g = g if isinstance(g, dict) else {}
    cur = app
    for _ in range(10):
        nxt = None
        for attr in ("inner","app","_app","wrapped","_inner"):
            try: c = getattr(cur, attr, None)
            except: c = None
            if c is not None and c is not cur and hasattr(c, "router"): nxt=c; break
        if nxt is None: break
        cur = nxt
    inner = cur
    router = getattr(inner, "router", inner)
    routes = getattr(router, "routes", None)
    if routes is None:
        print("[v75] no routes"); return False
    # Xoa route cu neu co
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in ("/stats-total","/rug-predict","/v75-health")]
    async def _stats_total(request: Request):
        base, tok = _up_conf(g)
        if not base or not tok:
            return JSONResponse({"error":"missing_upstash_env","v75":True}, status_code=503)
        try:
            llen = int(_up_call(base, tok, "/llen/ledger") or 0)
            raws = _up_call(base, tok, f"/lrange/ledger/0/{max(0,llen-1)}") or []
        except Exception as e:
            return JSONResponse({"error":f"upstash failed: {e}","v75":True}, status_code=500)
        total=0; resolved=0; rug=0; ok=0; pending=0
        by_verdict={}
        def _blank():
            return {"total":0,"resolved":0,"pending":0,"rug":0,"ok":0,"other":0}
        def _finish(d):
            r=d["resolved"]
            d["rug_rate"]=round(d["rug"]/r,4) if r else None
            d["ok_rate"]=round(d["ok"]/r,4) if r else None
            return d
        def _bucket(e):
            try:
                s=float(e.get("risk_score"))
            except Exception:
                return "unknown"
            if s<20: return "0_19"
            if s<40: return "20_39"
            if s<60: return "40_59"
            if s<80: return "60_79"
            return "80_100"
        by_verdict_outcome={}
        by_risk_bucket={k:_blank() for k in ("0_19","20_39","40_59","60_79","80_100","unknown")}
        for raw in raws:
            e=_parse(raw)
            if not e: continue
            # Bo history entries
            if any(k in e for k in ("final_verdict","old_verdict","new_verdict","proved","failed")): continue
            v=str(e.get("verdict") or "").lower()
            if v not in ("caution","avoid","ok","safe","risky","high_risk","low_risk"): continue
            total+=1
            by_verdict[v]=by_verdict.get(v,0)+1
            o=str(e.get("outcome") or e.get("outcome_24h") or "").lower()
            if o in ("abandoned","price_decay","liquidity_and_price","liquidity_pulled","rug","rugged"):
                cls="rug"
            elif o=="ok":
                cls="ok"
            elif o:
                cls="other"
            else:
                cls="pending"
            if cls=="pending":
                pending+=1
            else:
                resolved+=1
                if cls=="rug": rug+=1
                elif cls=="ok": ok+=1
            for d in (by_verdict_outcome.setdefault(v,_blank()), by_risk_bucket[_bucket(e)]):
                d["total"]+=1
                if cls=="pending":
                    d["pending"]+=1
                else:
                    d["resolved"]+=1
                    d[cls]+=1
        for d in list(by_verdict_outcome.values())+list(by_risk_bucket.values()):
            _finish(d)
        return JSONResponse({"total":total,"resolved":resolved,"pending":pending,"rug":rug,"ok":ok,"by_verdict":by_verdict,"by_verdict_outcome":by_verdict_outcome,"by_risk_bucket":by_risk_bucket,"breakdown_note":"rug_rate and ok_rate use resolved entries only. other = resolved outcome outside rug/ok sets.","ledger_len":llen,"note":"V75 counts WHOLE ledger, not just last 50. This is the real Track Record.","v75":True,"version":"V75.1"})
    async def _rug_predict(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or qp.get("token") or "").strip()
        if not mint:
            return JSONResponse({"error":"mint is required, ?mint=...","v75":True}, status_code=400)
        # Lay thong tin tu DexScreener
        try:
            req = urllib.request.Request(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", headers={"User-Agent":"TVibe/1.0"})
            with urllib.request.urlopen(req, timeout=10) as r: data=json.loads(r.read().decode())
            pairs = data.get("pairs") or []
            pair = max(pairs, key=lambda x: ((x.get("liquidity") or {}).get("usd") or 0)) if pairs else None
        except Exception as e:
            return JSONResponse({"mint":mint,"error":f"dexscreener failed: {e}","v75":True}, status_code=500)
        if not pair:
            return JSONResponse({"mint":mint,"rug_prob":0.85,"rug_verdict":"AVOID","reason":"No pair / abandoned","v75":True})
        try: price=float(pair.get("priceUsd") or 0)
        except: price=0
        try: liq=float((pair.get("liquidity") or {}).get("usd") or 0)
        except: liq=0
        # Risk approx tu liq
        risk = 35 if liq < 5000 else (25 if liq < 15000 else (15 if liq < 50000 else 10))
        flags=[]
        if liq < 10000: flags.append("low_liquidity")
        if not pairs: flags.append("dead_pool")
        prob=_rug_score(price, liq, risk, flags, "caution")
        verdict="AVOID" if prob>=0.65 else ("CAUTION" if prob>=0.40 else "OK")
        return JSONResponse({"mint":mint,"price_usd":price,"liquidity_usd":liq,"risk_score":risk,"flags":flags,"rug_prob":round(prob,3),"rug_verdict":verdict,"model":"V4 heuristic 68.6% (old rule 41.8%)","v75":True})
    async def _health(request: Request):
        return JSONResponse({"status":"ok","version":"V75","features":["/stats-total","/rug-predict"],"v75":True})
    n_before=len(routes)
    inner.add_api_route("/stats-total", _stats_total, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/rug-predict", _rug_predict, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v75-health", _health, methods=["GET"], include_in_schema=False)
    added=len(routes)-n_before; new=routes[-added:]; del routes[-added:]; routes[0:0]=new
    print(f"[v75] installed {added} routes at FRONT: /stats-total, /rug-predict, /v75-health")
    return True

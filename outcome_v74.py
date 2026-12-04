"""TVibe outcome_v74 - fix V73 processing history entries.
V73 da chay: processed 15, wrote 15, errors [], outcomes 6 -> 66 (da chay 4 lan).
Nhung V73 duyet tu cu nhat len, ma ledger_oldest_3 la history entries:
 - mint = So111... (SOL), price null, liquidity null
 - co field final_verdict / old_verdict / proved / failed / new_verdict = "NOT A CLEAR YES" / "HOLD-BUY"
 -> do khong phai check that, V73 phi 15 slot vao history.

V74: chi xu ly check that:
 - co token + verdict in (caution, avoid, ok, safe, risky)
 - khong co final_verdict / proved / failed
 - co price_usd hoac liquidity_usd (neu ca 2 null thi skip - khong phai check)
 - duyet tu MOI NHAT -> CU (de /stats dem 50 moi nhat se nhich som nhat), neu moi nhat <24h thi skip va di tiep xuong cu hon.
"""
import hmac, json, os, time, urllib.request
_KEY_ENVS = ("CRON_KEY", "CRON_SECRET", "ADMIN_KEY", "TVIBE_ADMIN_KEY", "API_KEY")
_UP_URL_ENVS = ("UPSTASH_REDIS_REST_URL", "REDIS_URL", "UPSTASH_URL")
_UP_TOK_ENVS = ("UPSTASH_REDIS_REST_TOKEN", "REDIS_TOKEN", "UPSTASH_TOKEN")
_SOL = "So11111111111111111111111111111111111111112"
_REAL_VERDICTS = {"caution","avoid","ok","safe","risky","high_risk","low_risk","warn","warning"}

def _expected():
    for k in _KEY_ENVS:
        v = os.environ.get(k)
        if v: return v
    return ""
def _provided(request):
    try:
        qp = request.query_params
        v = qp.get("key") or qp.get("cron_key") or request.headers.get("x-cron-key") or ""
    except Exception:
        v = ""
    return str(v)
def _auth(request):
    exp = _expected()
    if not exp: return 503, "CRON_KEY is not configured"
    if not hmac.compare_digest(_provided(request).encode(), exp.encode()): return 401, "unauthorized"
    return 0, ""
def _up_conf(g):
    url=""; tok=""
    for k in _UP_URL_ENVS:
        v=(os.environ.get(k) or "").strip()
        if v: url=v; break
        try:
            if isinstance(g, dict) and isinstance(g.get(k), str) and g.get(k).strip(): url=g.get(k).strip(); break
        except Exception: pass
    for k in _UP_TOK_ENVS:
        v=(os.environ.get(k) or "").strip()
        if v: tok=v; break
        try:
            if isinstance(g, dict) and isinstance(g.get(k), str) and g.get(k).strip(): tok=g.get(k).strip(); break
        except Exception: pass
    return url.rstrip("/"), tok
def _up_call(base, tok, path, timeout=10):
    req = urllib.request.Request(base+path, headers={"Authorization":"Bearer "+tok})
    with urllib.request.urlopen(req, timeout=timeout) as r: j=json.loads(r.read().decode())
    return j.get("result")
def _up_pipeline(base, tok, cmds, timeout=15):
    data=json.dumps(cmds).encode()
    req=urllib.request.Request(base+"/pipeline", data=data, headers={"Authorization":"Bearer "+tok,"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r: j=json.loads(r.read().decode())
    out=[]
    for item in (j if isinstance(j,list) else j.get("result") or []): out.append(item.get("result") if isinstance(item,dict) else item)
    return out
def _parse(raw):
    if isinstance(raw, dict): return raw
    if isinstance(raw, str):
        try:
            d=json.loads(raw)
            if isinstance(d,dict): return d
        except Exception: pass
    return None
def _fetch_pair(mint, timeout=10):
    try:
        req=urllib.request.Request(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", headers={"User-Agent":"TVibe/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r: data=json.loads(r.read().decode())
        pairs=data.get("pairs") or []
        if not pairs: return None
        return max(pairs, key=lambda x: ((x.get("liquidity") or {}).get("usd") or 0))
    except Exception: return None
def _classify(entry, pair):
    price_then=entry.get("price_usd") or entry.get("price") or entry.get("price_then")
    liq_then=entry.get("liquidity_usd") or entry.get("liquidity") or entry.get("liq") or entry.get("liquidity_then")
    mkt=entry.get("market") if isinstance(entry.get("market"), dict) else {}
    if price_then is None and mkt: price_then=mkt.get("price") or mkt.get("price_usd")
    if liq_then is None and mkt: liq_then=mkt.get("liq") or mkt.get("liquidity_usd") or mkt.get("liquidity")
    try: price_then=float(price_then or 0)
    except Exception: price_then=0
    try: liq_then=float(liq_then or 0)
    except Exception: liq_then=0
    if pair is None: return True,"abandoned",None,None,0,0
    try: price_now=float(pair.get("priceUsd") or 0); liq_now=float((pair.get("liquidity") or {}).get("usd") or 0)
    except Exception: price_now=0; liq_now=0
    p_chg=(price_now-price_then)/price_then*100.0 if price_then>0 else None
    l_ratio=liq_now/liq_then if liq_then>0 else None
    l_chg=(liq_now-liq_then)/liq_then*100.0 if liq_then>0 else None
    if price_now==0 and liq_now==0: return True,"abandoned",p_chg,l_chg,price_now,liq_now
    price_bad=(p_chg is not None and p_chg<=-50.0)
    liq_bad=(l_ratio is not None and l_ratio<=0.3)
    if price_bad and liq_bad: return True,"liquidity_and_price",p_chg,l_chg,price_now,liq_now
    if liq_bad: return True,"liquidity_pulled",p_chg,l_chg,price_now,liq_now
    if price_bad: return True,"price_decay",p_chg,l_chg,price_now,liq_now
    return False,"ok",p_chg,l_chg,price_now,liq_now

def _is_history(entry):
    # History entries: co final_verdict / proved / failed / old_verdict / new_verdict
    if any(k in entry for k in ("final_verdict","old_verdict","new_verdict","proved","failed","proof_hash")): return True
    if str(entry.get("verdict") or "").upper() in ("HOLD-BUY","HOLD","NOT A CLEAR YES","NOT_A_CLEAR_YES"): return True
    return False

def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse
    g=g if isinstance(g,dict) else {}
    cur=app
    for _ in range(10):
        nxt=None
        for attr in ("inner","app","_app","wrapped","_inner"):
            try: c=getattr(cur,attr,None)
            except Exception: c=None
            if c is not None and c is not cur and hasattr(c,"router"): nxt=c; break
        if nxt is None: break
        cur=nxt
    inner=cur
    router=getattr(inner,"router",inner)
    routes=getattr(router,"routes",None)
    if routes is None: print("[outcome-v74] no routes"); return False
    paths=("/cron/outcome","/cron/outcome/")
    routes[:]=[r for r in list(routes) if getattr(r,"path","") not in paths+("/__v72_scan","/__v73_scan","/__v74_scan","/__outcome_debug")]
    async def _do(limit):
        base,tok=_up_conf(g)
        if not base or not tok: return {"status":"failed","error":"missing_upstash_env","processed":0,"v74":True},503
        now=int(time.time())
        try: llen=int(_up_call(base,tok,"/llen/ledger") or 0)
        except Exception as e: return {"status":"failed","error":f"upstash_llen_failed: {e}","processed":0,"v74":True},500
        try: raws=_up_call(base,tok,f"/lrange/ledger/0/{max(0,llen-1)}") or []
        except Exception as e: return {"status":"failed","error":f"upstash_lrange_failed: {e}","processed":0,"v74":True},500
        total=len(raws); done=0; checked=0; skipped_young=0; skipped_has_outcome=0; skipped_history=0; skipped_no_mint_ts=0; errors=[]
        # Duyet tu MOI NHAT (idx 0) -> CU, de /stats (50 moi nhat) nhich som nhat
        for idx in range(0, total):
            if checked>=limit: break
            entry=_parse(raws[idx])
            if not entry: skipped_no_mint_ts+=1; continue
            if _is_history(entry): skipped_history+=1; continue
            mint=str(entry.get("mint") or entry.get("token") or entry.get("address") or "")
            if not mint or mint==_SOL: skipped_history+=1; continue
            # Chi xu ly check that: co token + verdict real
            token=str(entry.get("token") or "")
            verdict=str(entry.get("verdict") or "").lower()
            if not token or verdict not in _REAL_VERDICTS:
                # Neu khong co token/verdict real thi coi nhu history, khong phai check
                skipped_history+=1; continue
            # Neu ca price va liq deu null thi khong phai check that
            if entry.get("price_usd") is None and entry.get("liquidity_usd") is None and entry.get("price") is None and entry.get("liquidity") is None:
                skipped_history+=1; continue
            existing=str(entry.get("outcome") or entry.get("outcome_24h") or entry.get("result") or "").lower()
            if existing in ("rug","safe","decided","ok","abandoned","liquidity_and_price","liquidity_pulled","price_decay"): skipped_has_outcome+=1; continue
            ts=entry.get("ts") or entry.get("time") or entry.get("timestamp") or entry.get("created_at") or 0
            try: ts=int(float(ts))
            except Exception: ts=0
            if not ts: skipped_no_mint_ts+=1; continue
            if now-ts<86400: skipped_young+=1; continue
            done_key=f"outcome_done:{mint}:{ts}"
            try:
                if _up_call(base,tok,f"/get/{done_key}"): skipped_has_outcome+=1; continue
            except Exception: pass
            checked+=1
            pair=_fetch_pair(mint)
            try: is_bad,otype,p_chg,l_chg,price_now,liq_now=_classify(entry,pair)
            except Exception as e: errors.append(f"{mint[:8]} classify {e}"); continue
            new_entry=dict(entry); new_entry["outcome"]=otype; new_entry["outcome_24h"]=otype; new_entry["is_bad"]=bool(is_bad); new_entry["price_chg_24h_plus"]=p_chg; new_entry["liq_chg"]=l_chg; new_entry["price_now"]=price_now; new_entry["liquidity_now"]=liq_now; new_entry["check_ts"]=now; new_entry["outcome_source"]="v74_ledger"
            new_json=json.dumps(new_entry, ensure_ascii=False)
            try:
                _up_pipeline(base,tok,[["LSET","ledger",str(idx),new_json],["RPUSH","outcomes",new_json],["SET",done_key,"1"],["SET",f"outcome:{mint}:{ts}",new_json]])
                done+=1
            except Exception as e: errors.append(f"{mint[:8]} write {e}"); continue
        try:
            if isinstance(g,dict):
                c=g.get("_OUTCOME_BINS_CACHE")
                if isinstance(c,dict): c["ts"]=0
        except Exception: pass
        return {"status":"done","processed":done,"limit":limit,"mode":"v74_ledger","checked":checked,"wrote":done,"skipped_young":skipped_young,"skipped_has_outcome":skipped_has_outcome,"skipped_history":skipped_history,"skipped_no_mint_ts":skipped_no_mint_ts,"debug":{"ledger_len":total,"errors":errors[:5]},"v74":True},200
    async def _cron_v74(request: Request):
        code,msg=_auth(request)
        if code: return JSONResponse({"status":"failed","error":msg}, status_code=code)
        try: limit=int(dict(getattr(request,"query_params",{}) or {}).get("limit") or 15)
        except Exception: limit=15
        limit=max(1,min(20,limit))
        try: body,status=await _do(limit)
        except Exception as e: return JSONResponse({"status":"failed","error":f"{type(e).__name__}: {str(e)[:300]}","v74":True}, status_code=500)
        return JSONResponse(body, status_code=status)
    async def _scan_v74(request: Request):
        code,msg=_auth(request)
        if code: return JSONResponse({"error":msg}, status_code=code)
        base,tok=_up_conf(g)
        if not base or not tok: return JSONResponse({"error":"missing_upstash_env"}, status_code=503)
        out={}
        try:
            res=_up_pipeline(base,tok,[["LLEN","ledger"],["LLEN","outcomes"],["LRANGE","ledger","0","2"],["LRANGE","ledger","-3","-1"]])
            out["ledger_len"]=res[0]; out["outcomes_len"]=res[1]; out["ledger_newest_3"]=res[2]; out["ledger_oldest_3"]=res[3]
        except Exception as e: out["error"]=f"{type(e).__name__}: {e}"
        out["v74"]=True
        return JSONResponse(out)
    n_before=len(routes)
    inner.add_api_route("/cron/outcome",_cron_v74,methods=["GET","POST","HEAD"],include_in_schema=False)
    inner.add_api_route("/cron/outcome/",_cron_v74,methods=["GET","POST","HEAD"],include_in_schema=False)
    inner.add_api_route("/__v74_scan",_scan_v74,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/__outcome_debug",_scan_v74,methods=["GET"],include_in_schema=False)
    added=len(routes)-n_before; new=routes[-added:]; del routes[-added:]; routes[0:0]=new
    print(f"[outcome-v74] installed: {added} routes at FRONT, ledger mode, skip history")
    return True

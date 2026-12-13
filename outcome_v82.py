"""TVibe V82 - SAFE: No Override, No Crash on Paste CA
Root cause of "Dan CA cai sap web - Not Found":
- V80/V81 removed /pro + /pro_json and re-added wrapped versions.
- On Render the outer wrapper (patch_live_fix) still serves the OLD router,
  so the re-added /pro was not found -> 404 Not Found on paste CA.
- Fix: V82 NEVER removes or replaces /pro /pro_json /v79 /v80.
  It only ADDS new routes. /pro stays exactly as before, so paste CA cannot crash.

What V82 gives (all new routes, safe):
- /v82-health
- /v82-pro-check?mint=... (JSON: stablecoin fix + VC + Unlock + None% fix)
- /v82-stable-check?mint=... (alias)
- /v82-unlock-check?mint=... (JSON unlock only)
- /v82-vc-check?mint=... or ?symbol=... (JSON VC only)
- /v82-pro?mint=... (HTML safe version, same layout as /pro + 2 extra cards, does NOT touch /pro)

Stablecoin: USDC/USDT/PYUSD/USDS -> STABLE, NOT SCORED, breakdown 0, issuer note.
VC + Unlock: info only, never changes grade / risk_score.
Missing data / key = unknown, never fake, never 404.

USAGE: upload this file, add at END of app.py AFTER V81 (or alone if you rolled back):
  try:
      import outcome_v82 as _v82
      _v82.install(app, globals())
      print("[v82] installed")
  except Exception as e:
      print(f"[v82] skip: {e}")

ROLLBACK FIRST if web is down:
  Comment out V80 + V81 installs in app.py, redeploy, check /pro works again,
  then add ONLY V82.
"""
import json, os, time, urllib.request, urllib.parse

VERSION = "V82"
CACHE_TTL_SEC = 15
_cache = {}

VC_BACKED = {
    "SOL": {"fund": "a16z", "project": "Solana", "note": "a16z early investor in Solana. Not a partnership with TVibe."},
    "WSOL": {"fund": "a16z", "project": "Solana (Wrapped)", "note": "Wrapped SOL. Same as SOL."},
    "JTO": {"fund": "a16z", "project": "Jito", "note": "a16z invested $50M in Jito (public). MEV / staking infra on Solana."},
    "JITOSOL": {"fund": "a16z", "project": "JitoSOL", "note": "Jito liquid staking token. Same team as JTO."},
    "JUP": {"fund": "Tier-1", "project": "Jupiter", "note": "Tier-1 backed aggregator. Not a safety guarantee."},
    "PYTH": {"fund": "Tier-1", "project": "Pyth", "note": "Tier-1 backed oracle. Not a safety guarantee."},
    "W": {"fund": "Tier-1", "project": "Wormhole", "note": "Tier-1 backed bridge. Bridges carry extra risk."},
}
STABLE_SYMBOLS = {"USDC","USDT","USDS","DAI","USDE","PYUSD","FDUSD","TUSD","USD1","EURC","USDC.E","USDT.E","CUSD","USDH"}
TRUSTED_STABLE_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC","Circle"),
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT","Tether"),
    "2b1kV6DkPAnxd5ixFnxCpjxmKwqjjaYmCZfHsFu24": ("PYUSD","PayPal"),
    "USDSwr9ApdHk5bvJKMjzff41FfuX8bS9oKxAGwLxN": ("USDS","Sky"),
}
ISSUER_BY_SYMBOL = {"USDC":"Circle","EURC":"Circle","USDT":"Tether","PYUSD":"PayPal","USDS":"Sky","DAI":"MakerDAO","USDE":"Ethena","FDUSD":"First Digital","TUSD":"TrueUSD","USD1":"World Liberty Financial"}

def _now(): return time.time()
def _cache_get(k):
    e=_cache.get(k)
    if not e: return None
    if _now()-e["ts"]>CACHE_TTL_SEC:
        _cache.pop(k,None); return None
    return e["data"]
def _cache_set(k,d):
    if len(_cache)>500:
        oldest=min(_cache,key=lambda x:_cache[x]["ts"]); _cache.pop(oldest,None)
    _cache[k]={"ts":_now(),"data":d}

def _is_none(v):
    if v is None: return True
    if isinstance(v,str) and v.strip().lower() in ("none","none%","null","nan",""): return True
    return False
def _clean_pct(v):
    if _is_none(v): return None
    if isinstance(v,(int,float)): return float(v)
    if isinstance(v,str):
        try: return float(v.strip().replace("%","").replace(",",""))
        except Exception: return None
    return None
def _fix_json_any(d):
    if not isinstance(d,dict): return d
    out=dict(d)
    if isinstance(out.get("holders"),dict):
        h=dict(out["holders"])
        for k in ("top1_pct","top10_pct","top_1_pct","top_10_pct","dev_holds_pct"):
            if k in h: h[k]=_clean_pct(h.get(k))
        out["holders"]=h
    if isinstance(out.get("dev"),dict):
        dv=dict(out["dev"])
        if _is_none(dv.get("tx_count")): dv["tx_count"]=None
        if _is_none(dv.get("dev_holds_pct")): dv["dev_holds_pct"]=None
        out["dev"]=dv
    for k in ("top1_pct","top10_pct","dev_holds_pct"):
        if k in out: out[k]=_clean_pct(out.get(k))
    return out
def _is_stable(mint,sym):
    if (mint or "").strip() in TRUSTED_STABLE_MINTS: return True
    if str(sym or "").strip().upper() in STABLE_SYMBOLS: return True
    return False
def _vc_info(sym,mint):
    s=str(sym or "").strip().upper()
    if s in VC_BACKED:
        i=dict(VC_BACKED[s]); return {"backed":True,"symbol":s,"fund":i["fund"],"project":i["project"],"note":i["note"],"score_impact":"none - info only"}
    return {"backed":False,"symbol":s or None,"fund":None,"project":None,"note":"No known Tier-1 VC backing in curated list. Not a negative - most meme tokens have none.","score_impact":"none"}
def _fetch_birdeye(mint):
    key=os.environ.get("BIRDEYE_API_KEY") or ""
    if not key: return {"status":"unknown","reason":"missing_BIRDEYE_API_KEY"}
    try:
        url=f"https://public-api.birdeye.so/defi/token_overview?address={urllib.parse.quote(mint)}"
        req=urllib.request.Request(url,headers={"X-API-KEY":key,"accept":"application/json"})
        with urllib.request.urlopen(req,timeout=8) as r:
            j=json.loads(r.read().decode())
        data=j.get("data") or j or {}
        total=None; circ=None
        for k in ("supply","totalSupply","total_supply","total","maxSupply"):
            if data.get(k) is not None:
                try: total=float(data.get(k)); break
                except Exception: pass
        for k in ("circulatingSupply","circulating_supply","circulating"):
            if data.get(k) is not None:
                try: circ=float(data.get(k)); break
                except Exception: pass
        return {"status":"ok","total_supply":total,"circulating_supply":circ}
    except Exception as e:
        return {"status":"unknown","reason":f"birdeye_failed:{str(e)[:80]}"}
def _unlock(mint,sym):
    if _is_stable(mint,sym):
        return {"status":"not_applicable","level":"not_applicable","circulating_ratio":None,"note":"Stablecoins do not have meme-style unlocks.","score_impact":"none"}
    ck=f"v82:unlock:{mint}"; c=_cache_get(ck)
    if c is not None: return {**c,"from_cache":True}
    r=_fetch_birdeye(mint)
    if r.get("status")!="ok":
        out={"status":"unknown","level":"unknown","circulating_ratio":None,"note":"Supply data unavailable - cannot judge unlock. Treat as unknown, not safe.","score_impact":"none","source":"birdeye","from_cache":False}
        _cache_set(ck,out); return out
    total=r.get("total_supply"); circ=r.get("circulating_supply")
    if total is None or circ is None or float(total or 0)<=0:
        out={"status":"unknown","level":"unknown","circulating_ratio":None,"note":"Supply data unavailable - cannot judge unlock.","score_impact":"none","source":"birdeye","from_cache":False}
        _cache_set(ck,out); return out
    ratio=max(0.0,min(1.0,float(circ)/float(total)))
    if ratio>=0.80: lvl,note="low","Most supply already circulating. Unlock pressure looks low."
    elif ratio>=0.50: lvl,note="medium","A lot still locked. Future unlocks could pressure price. Use small size."
    else: lvl,note="high","Majority not circulating yet. Large unlocks ahead could dump. Be careful."
    out={"status":"ok","level":lvl,"circulating_ratio":round(ratio,3),"total_supply":total,"circulating_supply":circ,"note":note,"score_impact":"none - info only","source":"birdeye","from_cache":False}
    _cache_set(ck,out); return out
def _stable_json(mint,sym,issuer,base):
    base=base if isinstance(base,dict) else {}
    out={"mint":mint,"symbol":sym,"version":VERSION,"v82":True,"is_stablecoin":True,"stablecoin":True,"issuer":issuer,"grade":"STABLE","label":"STABLE","verdict":"stablecoin","decision":"stablecoin_not_scored","risk_score":None,"risk_note":"Not scored. Stablecoins are not meme trades. Mint/freeze by issuer is by design, not a rug signal.","breakdown":{"market":0,"holder":0,"lp":0,"dev":0,"authority":0}}
    for k in ("price","liquidity_usd","volume_24h","volume","age","age_hours"):
        if k in base: out[k]=base[k]
    out["holders"]={"top1_pct":None,"top10_pct":None,"status":"not_applicable_for_stablecoin_score","holders_unknown":True,"note":"Holder concentration is not a rug signal for a centralized stablecoin."}
    out["lp_lock"]={"status":"not_applicable","note":"Stablecoins do not use locked LP like meme tokens."}
    out["dev"]={"creator_short":issuer,"tx_count":None,"dev_holds_pct":None,"note":"Issuer holds / mints supply by design."}
    out["authority"]={"mint_authority":"issuer-controlled","freeze_authority":"issuer-controlled","note":f"Mint/freeze by {issuer} is by design for compliance, not a rug signal."}
    out["onchain"]=base.get("onchain") if isinstance(base.get("onchain"),dict) else {}
    out["risks"]={"bundle":"not_applicable","honeypot":"not_applicable","sniper":"not_applicable"}
    out["reasons"]=[f"{sym} is a centralized stablecoin issued by {issuer}.","Mint/freeze by issuer is by design for compliance, not a rug signal.","LP lock does not apply like meme tokens.","Do not use TVibe risk score to buy/sell stablecoins."]
    out["vc_backing"]={"backed":False,"symbol":sym,"fund":None,"project":None,"note":f"Stablecoin issued by {issuer}. VC backing not relevant.","score_impact":"none"}
    out["unlock_vesting"]={"status":"not_applicable","level":"not_applicable","circulating_ratio":None,"note":"Stablecoins do not have meme-style unlocks.","score_impact":"none"}
    out["note"]="missing key = unknown, never fake. Stablecoin = not scored."
    if "sources" in base: out["sources"]=base["sources"]
    return out
def _stable_html(mint,sym,issuer,base):
    base=base if isinstance(base,dict) else {}
    def _fmt(v):
        try:
            if v is None: return "unknown"
            return f"${float(v):,.0f}"
        except Exception: return "unknown"
    liq=_fmt(base.get("liquidity_usd")); vol=_fmt(base.get("volume_24h") or base.get("volume")); age=str(base.get("age") or base.get("age_hours") or "unknown")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{sym} - Stablecoin - TVibe</title><style>body{{margin:0;background:#FFF8E6;font-family:system-ui;padding:20px}} .card{{max-width:560px;margin:20px auto;background:#fff;border-radius:18px;padding:20px;box-shadow:0 4px 20px rgba(0,0,0,.06)}} .badge{{display:inline-block;background:#E8F4FF;border:1.5px solid #9BC8FF;color:#0B5CAD;border-radius:999px;padding:6px 14px;font-weight:700}} h1{{margin:12px 0 6px}} .grid{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin:14px 0}} .cell{{background:#FFF8E6;border-radius:12px;padding:10px;text-align:center}} .cell b{{display:block;font-size:15px}} .cell span{{font-size:12px;color:#888}} .mini{{background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0}} .btn{{display:inline-block;background:#111;color:#fff;padding:10px 16px;border-radius:999px;text-decoration:none;margin:4px}} </style></head><body><div class="card"><div style="text-align:center"><span class="badge">{sym} - STABLECOIN - NOT SCORED</span><h1>NOT A MEME TRADE</h1><p style="color:#666">Do not use TVibe risk score for stablecoins.</p><div class="grid"><div class="cell"><b>{liq}</b><span>Liquidity (pool)</span></div><div class="cell"><b>{vol}</b><span>Volume 24h (pool)</span></div><div class="cell"><b>{age}</b><span>Age</span></div></div></div><div class="mini"><h3>Why in plain English:</h3><ul style="margin:6px 0 0 18px;padding:0;font-size:13px;color:#333"><li>{sym} is a centralized stablecoin issued by {issuer}.</li><li>Mint / freeze by issuer is by design for compliance, not a rug signal.</li><li>LP lock does not apply like meme tokens.</li></ul></div><div class="mini"><h3>Breakdown</h3><p>Market: 0 | Holder: 0 | LP: 0 | Dev: 0 | Authority: 0</p><p style="color:#888;font-size:12px">All zero = not scored, not broken.</p></div><p style="text-align:center;color:#888;font-size:12px">Mint: {mint}</p><div style="text-align:center"><a class="btn" href="/">Back home</a> <a class="btn" href="/v82-pro-check?mint={mint}">Agent JSON</a></div></div></body></html>"""
def _get_helius():
    try:
        if os.environ.get("HELIUS_API_KEY") or os.environ.get("HELIUS_KEY"): return True
        for k,v in list(os.environ.items()):
            if isinstance(v,str) and "helius" in v.lower() and len(v)>20: return True
        for n in ("HELIUS_RPC_URL","SOLANA_RPC_URL","HELIUS_RPC","RPC_URL","SOLANA_RPC"):
            if os.environ.get(n): return True
    except Exception: pass
    return False

def install(app,g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse, HTMLResponse
    import asyncio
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
    routes=getattr(getattr(inner,"router",inner),"routes",None)
    if routes is None:
        print("[v82] no routes"); return False
    # SAFE: only remove V82 routes if re-installing, NEVER touch /pro /pro_json
    routes[:]=[r for r in list(routes) if getattr(r,"path","") not in ("/v82-health","/v82-pro-check","/v82-stable-check","/v82-unlock-check","/v82-vc-check","/v82-pro")]
    def _find_old(path):
        for r in list(routes):
            if getattr(r,"path","")==path:
                return getattr(r,"endpoint",None)
        return None
    def _call_old(ep,request,mint):
        if ep is None: return None
        try:
            res=ep(request,mint); return res
        except TypeError:
            try: return ep(request)
            except Exception:
                try: return ep(mint)
                except Exception as e2: return {"_v82_call_error":str(e2)[:120]}
        except Exception as e: return {"_v82_call_error":str(e)[:120]}
    async def _await(v):
        if asyncio.iscoroutine(v): return await v
        return v
    def _to_json(resp):
        try:
            body=getattr(resp,"body",None)
            if body is None: return None
            txt=body.decode(errors="ignore") if isinstance(body,(bytes,bytearray)) else str(body)
            if not txt: return None
            j=json.loads(txt); return j if isinstance(j,dict) else None
        except Exception: return None
    def _to_html(resp):
        try:
            body=getattr(resp,"body",None)
            if body is None: return None
            return body.decode(errors="ignore") if isinstance(body,(bytes,bytearray)) else str(body)
        except Exception: return None
    async def _health(request:Request):
        keys={"birdeye":bool(os.environ.get("BIRDEYE_API_KEY")),"helius":_get_helius(),"quicknode":bool(os.environ.get("QUICKNODE_RPC_URL")),"exa":bool(os.environ.get("EXA_API_KEY"))}
        return JSONResponse({"status":"ok","version":VERSION,"keys_configured":keys,"fixes":["stablecoin_not_scored","holders_None_percent_to_unknown","vc_info_only","unlock_info_only"],"safe_mode":"no_override_pro","note":"missing key = unknown, never fake","v82":True})
    async def _pro_check(request:Request):
        qp=dict(getattr(request,"query_params",{}) or {}); mint=(qp.get("mint") or "").strip()
        if not mint: return JSONResponse({"error":{"code":"BAD_REQUEST","message":"mint is required","retryable":False}},status_code=400)
        # Trusted mint fast path
        if mint in TRUSTED_STABLE_MINTS:
            sym,issuer=TRUSTED_STABLE_MINTS[mint]
            base={}
            ep=_find_old("/pro_json")
            if ep is not None:
                try:
                    raw=_call_old(ep,request,mint); raw=await _await(raw)
                    base=raw if isinstance(raw,dict) and "_v82_call_error" not in raw else (_to_json(raw) or {})
                except Exception: base={}
            return JSONResponse(_stable_json(mint,sym,issuer,base))
        # Normal: call original /pro_json if exists, else unknown
        base=None
        ep=_find_old("/pro_json")
        if ep is not None:
            try:
                raw=_call_old(ep,request,mint); raw=await _await(raw)
                base=raw if isinstance(raw,dict) and "_v82_call_error" not in raw else _to_json(raw)
            except Exception: base=None
        if base is None: base={"mint":mint}
        # Stable by symbol?
        sym=str(base.get("symbol") or base.get("token") or "").strip().upper()
        if sym in STABLE_SYMBOLS:
            return JSONResponse(_stable_json(mint,sym,ISSUER_BY_SYMBOL.get(sym,"Issuer"),base))
        fixed=_fix_json_any(base)
        fixed["vc_backing"]=_vc_info(sym,mint)
        fixed["unlock_vesting"]=_unlock(mint,sym)
        fixed["version"]=VERSION; fixed["v82"]=True; fixed["v82_note"]="VC + Unlock are info only. They do not change grade / risk_score."
        return JSONResponse(fixed)
    async def _unlock_only(request:Request):
        qp=dict(getattr(request,"query_params",{}) or {}); mint=(qp.get("mint") or "").strip(); sym=(qp.get("symbol") or qp.get("token") or "").strip().upper()
        if not mint: return JSONResponse({"error":{"code":"BAD_REQUEST","message":"mint is required","retryable":False}},status_code=400)
        if not sym:
            ep=_find_old("/pro_json")
            if ep is not None:
                try:
                    raw=_call_old(ep,request,mint); raw=await _await(raw)
                    bj=raw if isinstance(raw,dict) and "_v82_call_error" not in raw else _to_json(raw)
                    if isinstance(bj,dict): sym=str(bj.get("symbol") or bj.get("token") or "").strip().upper()
                except Exception: pass
        return JSONResponse({"mint":mint,"symbol":sym or None,"unlock_vesting":_unlock(mint,sym),"version":VERSION,"v82":True})
    async def _vc_only(request:Request):
        qp=dict(getattr(request,"query_params",{}) or {}); mint=(qp.get("mint") or "").strip(); sym=(qp.get("symbol") or qp.get("token") or "").strip().upper()
        if not mint and not sym: return JSONResponse({"error":{"code":"BAD_REQUEST","message":"mint or symbol is required","retryable":False}},status_code=400)
        if not sym and mint:
            ep=_find_old("/pro_json")
            if ep is not None:
                try:
                    raw=_call_old(ep,request,mint); raw=await _await(raw)
                    bj=raw if isinstance(raw,dict) and "_v82_call_error" not in raw else _to_json(raw)
                    if isinstance(bj,dict): sym=str(bj.get("symbol") or bj.get("token") or "").strip().upper()
                except Exception: pass
        return JSONResponse({"mint":mint or None,"symbol":sym or None,"vc_backing":_vc_info(sym,mint),"version":VERSION,"v82":True})
    async def _pro_safe_html(request:Request):
        qp=dict(getattr(request,"query_params",{}) or {}); m=(qp.get("mint") or "").strip()
        if not m: return HTMLResponse("<h3>Need mint</h3><p>Paste Solana mint: /v82-pro?mint=...</p>",status_code=400)
        if m in TRUSTED_STABLE_MINTS:
            sym,issuer=TRUSTED_STABLE_MINTS[m]; base={}
            ep=_find_old("/pro_json")
            if ep is not None:
                try:
                    raw=_call_old(ep,request,m); raw=await _await(raw)
                    base=raw if isinstance(raw,dict) and "_v82_call_error" not in raw else (_to_json(raw) or {})
                except Exception: base={}
            return HTMLResponse(_stable_html(m,sym,issuer,base))
        ep=_find_old("/pro")
        if ep is None: return HTMLResponse("<h3>PRO not found</h3><p>Use /v
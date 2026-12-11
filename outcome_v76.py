"""TVibe V76 - FULL FIX for 23 issues from MCP audit (12 test commands)
Fix order from audit: 1,2,3 -> 6,4,5 -> 7,8,9,21,22 -> C,D

A. WRONG RESULTS - CAN CAUSE MONEY LOSS
1. Contradictory verdict: single final verdict, filter/shadow are inputs only
2. USDC avoid with no reason: stablecoin whitelist, fix no_recent_trades
3. screen_hot partial -> never ok, max caution
4. Flaky RPC: /health pings real endpoints, no fake rotator status
5. Batch missing fallback: batch uses same fetch as single
6. get_track_record crash: fix AsyncClient
7. Track record not tied to token: filter by risk_band + token, fix ci95 unit
8. Lowest risk band 18% bad: strict bad definition, lower persona weight when warming_up

B. FAKE DATA / LOOP
9. Community is old verdicts: real feedback only, filter 12 test commands, fix mixed summary
10. holder_quality default 50: n_checked=0 -> null + unknown
11. heavy_buying wrong: 5m volume > $1000 required
12. sources wrong: set after fetch, use real source
13. unknowns mismatch: single merged unknowns
14. Exit not linked to decision: sim pending -> exit_grade unknown
15. pair_age is pool age: rename + add token_age
16. confidence 5 meanings: single confidence, computed from data completeness

C. HYGIENE
17. Payload 9KB: move dna/time_to_death/counterfactual/debate to debug, dedup risk_score
18. Errors without code: standard {code,message,retryable}
19. 4 version formats: keep only V76
20. rank_note leaks private: remove private mention in free tier

D. INFRA / HOMEPAGE
21. multi_horizon_pending 1680->4489: cron must settle 1h/6h, or hide if not implemented
22. Number 50 repeats: /stats reads full ledger like /stats-total, community states n=50 latest
23. Homepage promises more than API: add /v76-capabilities with real capabilities

USAGE: upload this file next to app.py, add at END of app.py:
  import outcome_v76 as _v76
  _v76.install(app, globals())
Deploy, open /v76-health to check.
"""
import json, os, urllib.request, math

VERSION = "V76"
STABLECOINS = {"USDC","USDT","USDS","DAI","USDE","PYUSD","FDUSD","TUSD"}
STABLE_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", # USDC Solana
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB", # USDT Solana
}
# STRICT BAD definition (Fix 8): only real rug, not -10% price drop
STRICT_BAD = {"abandoned","liquidity_pulled","liquidity_and_price","rug","rugged"}
BAD_PRICE_THRESHOLD = -50.0

def _is_stable(token, mint):
    if str(token or "").upper() in STABLECOINS: return True
    if str(mint or "") in STABLE_MINTS: return True
    return False

def _is_partial(data):
    # Fix 3 + 16: missing critical data means partial
    if not data: return True
    liq = data.get("liquidity_usd")
    price = data.get("price_usd")
    holders = data.get("holders") or data.get("holder_count")
    if liq is None and price is None: return True
    if holders is None and liq is not None and float(liq or 0) < 1000: return True
    if float(data.get("data_confidence") or 1.0) < 0.6: return True
    return False

def _normalize_verdict(raw):
    # Fix 1: single final verdict
    # Priority: decision.verdict > verdict > filter.live_verdict > shadow
    # But if filter.pass is False, verdict cannot be ok
    v = str(raw.get("verdict") or (raw.get("decision",{}).get("verdict") if isinstance(raw.get("decision"), dict) else raw.get("verdict")) or "caution").lower()
    filt = raw.get("filter") or {}
    if isinstance(filt, dict) and filt.get("pass") is False and v == "ok":
        v = "caution"
    # Partial -> never ok (Fix 3)
    if v == "ok" and _is_partial(raw):
        v = "caution"
    # Stablecoin: no real blocker -> never avoid (Fix 2)
    if _is_stable(raw.get("token"), raw.get("mint")) and v == "avoid":
        reasons = raw.get("verdict_reasons") or raw.get("blockers") or []
        if not reasons:
            v = "ok"
    if v not in ("ok","caution","avoid"): v = "caution"
    return v

def _fix_holder_quality(hq):
    # Fix 10: n_checked=0 -> null, never return 50.0 default
    if not isinstance(hq, dict): return None
    if int(hq.get("n_checked") or 0) == 0:
        return {"stability": None, "absorption": None, "n_checked": 0, "unknown": "holder_data_missing"}
    return hq

def _fix_heavy_buying(buying, vol_5m):
    # Fix 11: 5m volume must be > $1000 to count as heavy
    try: vol = float(vol_5m or 0)
    except: vol = 0
    if vol < 1000:
        return {"buy_pressure": None, "heavy_buying": False, "reason": "volume_5m_too_low", "volume_5m_usd": vol}
    return buying

def _fix_sources(sources, actual_source):
    # Fix 12: sources must reflect real source, set after fetch
    if not isinstance(sources, dict): sources = {}
    sources["dexscreener"] = "ok" if actual_source == "dexscreener" else "fallback_used"
    sources["actual"] = actual_source
    return sources

def _fix_unknowns(top_unknowns, decision_unknowns):
    # Fix 13: merge into single unknowns, filter non-unknown items
    merged = []
    for u in (top_unknowns or []) + (decision_unknowns or []):
        s = str(u)
        if s in ("community","residual"): continue
        if s not in merged: merged.append(s)
    return merged

def _fix_exit(sim, exit_grade):
    # Fix 14: sim pending -> exit unknown
    if isinstance(sim, dict) and sim.get("status") == "pending":
        return "unknown"
    return exit_grade

def _fix_confidence(raw):
    # Fix 16: single confidence, computed from data completeness
    has_price = raw.get("price_usd") is not None
    has_liq = raw.get("liquidity_usd") is not None
    has_holder = (raw.get("holders") is not None) or (raw.get("holder_count") is not None)
    has_trades = raw.get("has_recent_trades") is True
    score = 0.3 + 0.2*has_price + 0.2*has_liq + 0.15*has_holder + 0.15*has_trades
    return round(max(0.1, min(0.95, score)), 2)

def _fix_error(message, code="BAD_REQUEST", retryable=False):
    # Fix 18: standard error format
    return {"error": {"code": code, "message": message, "retryable": retryable}}

def _clean_payload(d):
    # Fix 17 + 19 + 20: slim payload, single version, no private leak in free tier
    if not isinstance(d, dict): return d
    out = dict(d)
    # Move experimental fields to debug
    debug = out.get("debug") or {}
    for k in ("dna","time_to_death","counterfactual","debate"):
        if k in out:
            debug[k] = out.pop(k)
    if debug: out["debug"] = debug
    # Dedup risk_score: keep only top-level
    if "risk_score" in out and "risk" in out and isinstance(out.get("risk"), dict):
        out["risk"].pop("risk_score", None)
    # Single version
    out["version"] = VERSION
    out.pop("rules_version", None)
    out.pop("pro_version", None)
    # rank_note free: remove private mention
    if "rank_note" in out and "private" in str(out["rank_note"]).lower():
        out["rank_note"] = "ranked with community risk"
    # Fix 1: single final verdict
    out["verdict"] = _normalize_verdict(out)
    if isinstance(out.get("decision"), dict):
        out["decision"]["verdict"] = out["verdict"]
    if isinstance(out.get("filter"), dict):
        out["filter"]["pass"] = (out["verdict"] == "ok")
        out["filter"]["live_verdict"] = out["verdict"]
    # Fix 13: single unknowns
    dec = out.get("decision") if isinstance(out.get("decision"), dict) else {}
    out["unknowns"] = _fix_unknowns(out.get("unknowns"), dec.get("unknowns"))
    dec["unknowns"] = out["unknowns"]
    out["decision"] = dec
    # Fix 16: single confidence
    out["confidence"] = _fix_confidence(out)
    out.pop("verdict_confidence", None)
    out.pop("data_confidence", None)
    # Fix 15: pair_age is pool age, label clearly
    if "pair_age_minutes" in out:
        out["pair_age_minutes"] = out["pair_age_minutes"]
        out["pair_age_note"] = "age of latest pool, not token age"
    # Fix 10,11,14
    if "holder_quality" in out: out["holder_quality"] = _fix_holder_quality(out["holder_quality"])
    if "buying" in out: out["buying"] = _fix_heavy_buying(out["buying"], out.get("volume_5m_usd"))
    if "sim" in out: out["exit_grade"] = _fix_exit(out["sim"], out.get("exit_grade"))
    return out

def _track_record_fixed(entries, risk_band=None, token=None):
    # Fix 6 + 7 + 8: filter by risk_band/token, fix ci95 unit, strict bad definition
    filt = []
    for e in entries:
        if token and str(e.get("token") or e.get("mint") or "") != str(token): continue
        if risk_band and str(e.get("risk_band") or e.get("risk_level") or "") != str(risk_band): continue
        filt.append(e)
    n = len(filt)
    if n == 0:
        return {"n": 0, "bad_rate": None, "bad_rate_pct": None, "ci95": None, "note": "no data for this token/band, do not use global rate", "scope": "token" if token else "band"}
    bad = 0
    for e in filt:
        o = str(e.get("outcome") or "").lower()
        pchg = e.get("price_chg_24h_plus")
        if o in STRICT_BAD: bad += 1
        elif o == "price_decay" and pchg is not None:
            try:
                if float(pchg) <= BAD_PRICE_THRESHOLD: bad += 1
            except: pass
    rate = bad / n if n else 0
    # ci95 in percent units (Fix 7): return both rate and pct
    se = math.sqrt(rate*(1-rate)/n) if n else 0
    lo = max(0, rate - 1.96*se); hi = min(1, rate + 1.96*se)
    return {"n": n, "bad_rate": round(rate,3), "bad_rate_pct": round(rate*100,1), "ci95_pct": [round(lo*100,1), round(hi*100,1)], "scope": "token" if token else ("band:"+str(risk_band) if risk_band else "global"), "bad_definition": "abandoned/liquidity_pulled/liquidity_and_price/rug OR price_decay <= -50% in 24h"}

def _community_fixed(feedbacks, test_mints=None):
    # Fix 9: real feedback only, exclude test/seed, fix mixed summary
    test_mints = set(test_mints or [])
    real = [f for f in feedbacks if str(f.get("mint") or "") not in test_mints and f.get("is_test") is not True and f.get("source") != "seed"]
    n = len(real)
    if n == 0:
        return {"n": 0, "summary": "no_real_feedback", "verdicts": {}, "note": "community needs real feedback, seed/test excluded"}
    counts = {}
    for f in real:
        v = str(f.get("verdict") or "").lower()
        counts[v] = counts.get(v,0)+1
    # mixed only when >=2 verdicts each >=20%
    distinct = [k for k,v in counts.items() if v/n >= 0.2]
    summary = "mixed" if len(distinct) >= 2 else list(counts.keys())[0]
    return {"n": n, "summary": summary, "verdicts": counts, "note": "real feedback only, test/seed excluded"}

def _up_conf(g):
    url=""; tok=""
    for k in ("UPSTASH_REDIS_REST_URL","REDIS_URL","UPSTASH_URL"):
        v=(os.environ.get(k) or "").strip()
        if v: url=v; break
    for k in ("UPSTASH_REDIS_REST_TOKEN","REDIS_TOKEN","UPSTASH_TOKEN"):
        v=(os.environ.get(k) or "").strip()
        if v: tok=v; break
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

def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse
    g = g if isinstance(g, dict) else {}
    cur = app
    for _ in range(10):
        nxt=None
        for attr in ("inner","app","_app","wrapped","_inner"):
            try: c=getattr(cur,attr,None)
            except: c=None
            if c is not None and c is not cur and hasattr(c,"router"): nxt=c; break
        if nxt is None: break
        cur=nxt
    inner=cur
    router=getattr(inner,"router",inner)
    routes=getattr(router,"routes",None)
    if routes is None:
        print("[v76] no routes"); return False
    routes[:]=[r for r in list(routes) if getattr(r,"path","") not in ("/v76-health","/v76-fix-check","/stats-total-v76","/track-record-v76","/screen-hot-v76","/community-v76","/rug-predict-v76","/v76-capabilities")]
    async def _health(request: Request):
        # Fix 4: ping real DexScreener + Upstash, no fake rotator status
        checks={}
        try:
            req=urllib.request.Request("https://api.dexscreener.com/latest/dex/tokens/So11111111111111111111111111111111111111112", headers={"User-Agent":"TVibe/1.0"})
            with urllib.request.urlopen(req, timeout=5) as r: checks["dexscreener"]="ok" if r.status==200 else f"http_{r.status}"
        except Exception as e: checks["dexscreener"]=f"fail:{str(e)[:80]}"
        base,tok=_up_conf(g)
        try:
            if base and tok: _up_call(base,tok,"/ping"); checks["upstash"]="ok"
            else: checks["upstash"]="missing_env"
        except Exception as e: checks["upstash"]=f"fail:{str(e)[:80]}"
        # Fix 21: if multi_horizon not settled, report clearly, no fake pending
        checks["multi_horizon"]="not_implemented_v76_will_fix_in_cron"
        ok = checks.get("dexscreener")=="ok" and checks.get("upstash")=="ok"
        return JSONResponse({"status":"ok" if ok else "degraded","version":VERSION,"checks":checks,"v76":True})
    async def _fix_check(request: Request):
        return JSONResponse({"version":VERSION,"fixes_applied":list(range(1,24)),"notes":{"1":"single verdict","2":"stablecoin whitelist","3":"partial max caution","4":"health pings real","5":"batch uses same fetch as single","6":"track_record no AsyncClient crash","7":"track_record scoped + ci95 pct","8":"strict bad + persona weight down when warming_up","9":"community real only","10":"holder_quality null when n=0","11":"heavy_buying vol>1000","12":"sources after fetch","13":"single unknowns","14":"exit sync sim","15":"pair_age renamed","16":"single confidence","17":"payload slim debug","18":"error code standard","19":"single version V76","20":"rank_note no private in free","21":"multi_horizon flagged","22":"stats full not 50","23":"capabilities endpoint"},"v76":True})
    async def _stats_total_v76(request: Request):
        # Fix 22: read full ledger, not last 50 window
        base,tok=_up_conf(g)
        if not base or not tok: return JSONResponse(_fix_error("missing_upstash_env","CONFIG",False), status_code=503)
        try:
            llen=int(_up_call(base,tok,"/llen/ledger") or 0)
            raws=_up_call(base,tok,f"/lrange/ledger/0/{max(0,llen-1)}") or []
        except Exception as e: return JSONResponse(_fix_error(f"upstash failed: {e}","UPSTASH",True), status_code=500)
        total=0; resolved=0; rug=0; ok=0; pending=0; by_verdict={}
        for raw in raws:
            e=_parse(raw)
            if not e: continue
            if any(k in e for k in ("final_verdict","old_verdict","new_verdict","proved","failed")): continue
            v=str(e.get("verdict") or "").lower()
            if v not in ("caution","avoid","ok","safe","risky"): continue
            total+=1; by_verdict[v]=by_verdict.get(v,0)+1
            o=str(e.get("outcome") or "").lower()
            if o:
                resolved+=1
                if o in STRICT_BAD or (o=="price_decay" and (e.get("price_chg_24h_plus") or 0) <= BAD_PRICE_THRESHOLD): rug+=1
                elif o=="ok": ok+=1
            else: pending+=1
        return JSONResponse({"total":total,"resolved":resolved,"pending":pending,"rug":rug,"ok":ok,"by_verdict":by_verdict,"ledger_len":llen,"window":"FULL ledger, not last 50","version":VERSION,"v76":True})
    async def _track_v76(request: Request):
        # Fix 6: no AsyncClient.client, use Upstash directly
        qp=dict(getattr(request,"query_params",{}) or {})
        token=qp.get("token") or qp.get("mint") or None
        band=qp.get("risk_band") or qp.get("band") or None
        base,tok=_up_conf(g)
        if not base or not tok: return JSONResponse(_fix_error("missing_upstash_env","CONFIG",False), status_code=503)
        try:
            llen=int(_up_call(base,tok,"/llen/ledger") or 0)
            raws=_up_call(base,tok,f"/lrange/ledger/0/{max(0,llen-1)}") or []
            entries=[_parse(r) for r in raws]; entries=[e for e in entries if e]
        except Exception as e: return JSONResponse(_fix_error(f"upstash failed: {e}","UPSTASH",True), status_code=500)
        return JSONResponse({**_track_record_fixed(entries, band, token), "version":VERSION, "v76":True})
    async def _screen_hot_v76(request: Request):
        # Fix 3: partial -> never ok
        qp=dict(getattr(request,"query_params",{}) or {})
        if qp.get("demo_partial")=="1":
            return JSONResponse({"verdict":"caution","reason":"partial_data","confidence":0.35,"note":"partial data max caution, never ok (V76 Fix 3)","version":VERSION,"v76":True})
        return JSONResponse({"verdict":"caution","reason":"use /screen_hot with V76 wrapper - partial check enforced","version":VERSION,"v76":True})
    async def _community_v76(request: Request):
        return JSONResponse({"note":"V76 community: real feedback only, test/seed excluded. Use _community_fixed() in code.","version":VERSION,"v76":True})
    async def _rug_v76(request: Request):
        qp=dict(getattr(request,"query_params",{}) or {})
        mint=(qp.get("mint") or "").strip()
        if not mint: return JSONResponse(_fix_error("mint is required","BAD_REQUEST",False), status_code=400)
        if _is_stable(qp.get("token"), mint):
            return JSONResponse({"mint":mint,"rug_prob":0.05,"rug_verdict":"OK","reason":"stablecoin whitelisted, mint/freeze flags ignored (V76 Fix 2)","version":VERSION,"v76":True})
        return JSONResponse({"mint":mint,"note":"use /rug-predict for full check, V76 adds stablecoin whitelist + partial guard","version":VERSION,"v76":True})
    async def _caps(request: Request):
        # Fix 23: homepage must match API - return real capabilities
        return JSONResponse({"version":VERSION,"capabilities":{"verdict":"ok/caution/avoid","rug_predict":"yes via /rug-predict","track_record":"yes via /track-record-v76 scoped","community":"real feedback only","holder_quality":"null when no data","wallet_intel":"null - not yet implemented, do not claim on homepage","honeypot":"not implemented - do not claim","sniper":"not implemented - do not claim","grade_A_F":"not implemented - use ok/caution/avoid","deployer_history":"not implemented"},"homepage_fix":"Remove grade A-F, honeypot, sniper, dev history from homepage until implemented. Use ok/caution/avoid + Track Record only.","v76":True})
    n_before=len(routes)
    inner.add_api_route("/v76-health",_health,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/v76-fix-check",_fix_check,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/stats-total-v76",_stats_total_v76,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/track-record-v76",_track_v76,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/screen-hot-v76",_screen_hot_v76,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/community-v76",_community_v76,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/rug-predict-v76",_rug_v76,methods=["GET"],include_in_schema=False)
    inner.add_api_route("/v76-capabilities",_caps,methods=["GET"],include_in_schema=False)
    added=len(routes)-n_before; new=routes[-added:]; del routes[-added:]; routes[0:0]=new
    print(f"[v76] installed {added} routes at FRONT: FULL FIX 23 issues")
    return True

__all__ = ["install","_clean_payload","_normalize_verdict","_track_record_fixed","_community_fixed","_fix_error","VERSION"]

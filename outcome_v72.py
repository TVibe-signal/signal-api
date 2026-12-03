"""TVibe outcome_v72 - SELF-CONTAINED, no helpers needed.
File nay la outcome_v72.py RIENG, KHONG phai app.py.
app.py chi them 4 dong hook o cuoi cung (doi outcome_v71 -> outcome_v72).

V71 chi goi lai handler goc -> handler goc tra no_batch_worker_and_missing_helpers.
V72 KHONG goi handler goc nua. Tu doc Upstash REST truc tiep, tu fetch DexScreener,
tu tinh outcome, tu ghi lai. Khong fake outcome.

Upstash keys ho tro ca 2 schema:
 - V70 schema: snap_list (list), outcomes (list), outcome_done:{mint}:{ts}
 - Ledger schema: ledger (list), ledger_head, snap:{mint}:{ts}, snaps:{mint}
Neu khong thay snap nao, tra done + debug keys de biet storage dang chua gi.
"""
import hmac
import json
import os
import time
import urllib.request
import urllib.error

_KEY_ENVS = ("CRON_KEY", "CRON_SECRET", "ADMIN_KEY", "TVIBE_ADMIN_KEY", "API_KEY")
_UP_URL_ENVS = ("UPSTASH_REDIS_REST_URL", "REDIS_URL", "UPSTASH_URL")
_UP_TOK_ENVS = ("UPSTASH_REDIS_REST_TOKEN", "REDIS_TOKEN", "UPSTASH_TOKEN")


def _expected():
    for k in _KEY_ENVS:
        v = os.environ.get(k)
        if v:
            return v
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
    if not exp:
        return 503, "CRON_KEY is not configured on the server (set it in Render env)"
    if not hmac.compare_digest(_provided(request).encode(), exp.encode()):
        return 401, "unauthorized"
    return 0, ""


def _up_conf(g):
    url = ""
    tok = ""
    for k in _UP_URL_ENVS:
        v = (os.environ.get(k) or "").strip()
        if v:
            url = v
            break
        try:
            if isinstance(g, dict):
                v2 = (g.get(k) or "").strip() if isinstance(g.get(k), str) else ""
                if v2:
                    url = v2
                    break
        except Exception:
            pass
    for k in _UP_TOK_ENVS:
        v = (os.environ.get(k) or "").strip()
        if v:
            tok = v
            break
        try:
            if isinstance(g, dict):
                v2 = (g.get(k) or "").strip() if isinstance(g.get(k), str) else ""
                if v2:
                    tok = v2
                    break
        except Exception:
            pass
    return url.rstrip("/"), tok


def _up_call(base, tok, path, timeout=8):
    req = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode())
    return j.get("result")


def _up_pipeline(base, tok, cmds, timeout=12):
    data = json.dumps(cmds).encode()
    req = urllib.request.Request(base + "/pipeline", data=data, headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode())
    # Upstash pipeline returns list of {result: ...}
    out = []
    for item in (j if isinstance(j, list) else j.get("result") or []):
        if isinstance(item, dict):
            out.append(item.get("result"))
        else:
            out.append(item)
    return out


def _parse_snap(raw):
    # raw co the la str JSON hoac dict
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            d = json.loads(raw)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return None


def _snap_mint_ts(s):
    mint = (s.get("mint") or s.get("token") or s.get("address") or "")
    ts = s.get("ts") or s.get("time") or s.get("timestamp") or s.get("created_at") or 0
    try:
        ts = int(ts)
    except Exception:
        try:
            ts = int(float(ts))
        except Exception:
            ts = 0
    return str(mint), ts


def _classify(snap, now_pair):
    # now_pair: dict tu DexScreener hoac None
    # Lay gia / liq luc snap
    price_then = snap.get("price_usd") or snap.get("price") or (snap.get("market") or {}).get("price") if isinstance(snap.get("market"), dict) else snap.get("price_usd")
    liq_then = snap.get("liquidity_usd") or snap.get("liquidity") or (snap.get("market") or {}).get("liq") if isinstance(snap.get("market"), dict) else snap.get("liquidity_usd")
    try:
        price_then = float(price_then or 0)
    except Exception:
        price_then = 0
    try:
        liq_then = float(liq_then or 0)
    except Exception:
        liq_then = 0
    if now_pair is None:
        # Khong con pair = bien mat -> abandoned
        return True, "abandoned", None, None, 0, 0
    price_now = 0
    liq_now = 0
    try:
        price_now = float(now_pair.get("priceUsd") or 0)
        liq_now = float((now_pair.get("liquidity") or {}).get("usd") or 0)
    except Exception:
        pass
    if price_then > 0:
        p_chg = (price_now - price_then) / price_then * 100.0
    else:
        p_chg = None
    if liq_then > 0:
        l_ratio = liq_now / liq_then if liq_then else None
        l_chg = (liq_now - liq_then) / liq_then * 100.0
    else:
        l_ratio = None
        l_chg = None
    # Rule giong export_ledger.py - khong fake
    disappeared = False
    if price_now == 0 and liq_now == 0:
        disappeared = True
    if disappeared:
        return True, "abandoned", p_chg, l_chg, price_now, liq_now
    price_bad = (p_chg is not None and p_chg <= -50.0)
    liq_bad = (l_ratio is not None and l_ratio <= 0.3)
    if price_bad and liq_bad:
        return True, "liquidity_and_price", p_chg, l_chg, price_now, liq_now
    if liq_bad:
        return True, "liquidity_pulled", p_chg, l_chg, price_now, liq_now
    if price_bad:
        return True, "price_decay", p_chg, l_chg, price_now, liq_now
    return False, "ok", p_chg, l_chg, price_now, liq_now


def _fetch_pair(mint, timeout=10):
    try:
        req = urllib.request.Request(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", headers={"User-Agent": "TVibe/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read().decode())
        pairs = data.get("pairs") or []
        if not pairs:
            return None
        # Lay pair co liq cao nhat
        best = max(pairs, key=lambda x: ((x.get("liquidity") or {}).get("usd") or 0))
        return best
    except Exception:
        return None


def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response

    g = g if isinstance(g, dict) else {}
    # Unwrap app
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
    router = getattr(inner, "router", inner)
    routes = getattr(router, "routes", None)
    if routes is None:
        print("[outcome-v72] no routes list - cannot install")
        return False

    paths = ("/cron/outcome", "/cron/outcome/")
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in paths + ("/__outcome_debug", "/__outcome_debug_v72", "/__v72_scan")]

    async def _do_outcome(limit):
        base, tok = _up_conf(g)
        if not base or not tok:
            return {"status": "failed", "error": "missing_upstash_env", "detail": "UPSTASH_REDIS_REST_URL / TOKEN not set on Render", "processed": 0, "v72": True}, 503
        now = int(time.time())
        # 1) Thu lay snap_list + ledger + outcomes count bang pipeline
        try:
            res = _up_pipeline(base, tok, [["LRANGE", "snap_list", "0", "-1"], ["LRANGE", "ledger", "0", "-1"], ["LLEN", "outcomes"], ["GET", "ledger_head"]])
        except Exception as e:
            return {"status": "failed", "error": f"upstash_read_failed: {type(e).__name__}: {str(e)[:200]}", "processed": 0, "v72": True}, 500
        snap_raws = res[0] or []
        ledger_raws = res[1] or []
        outcomes_len = res[2] or 0
        # 2) Neu snap_list rong, thu SCAN snap:* (ledger schema)
        scanned = []
        snap_star_count = 0
        if not snap_raws:
            try:
                cursor = "0"
                for _ in range(10):
                    sc = _up_call(base, tok, f"/scan/{cursor}/match/snap:*/count/100")
                    if isinstance(sc, list) and len(sc) == 2:
                        cursor, keys = sc[0], sc[1]
                    else:
                        break
                    snap_star_count += len(keys or [])
                    for k in (keys or [])[:30]:
                        try:
                            v = _up_call(base, tok, f"/get/{k}")
                            if v:
                                scanned.append(v)
                        except Exception:
                            pass
                    if str(cursor) == "0":
                        break
            except Exception:
                pass
        # 3) Gop candidates
        candidates = []
        for raw in (snap_raws or []):
            s = _parse_snap(raw)
            if s:
                candidates.append(s)
        for raw in scanned:
            s = _parse_snap(raw)
            if s:
                candidates.append(s)
        # Ledger entries cung co mint + ts -> dung lam candidate neu khong co snap
        ledger_candidates = []
        for raw in (ledger_raws or [])[:200]:
            s = _parse_snap(raw)
            if s and s.get("mint"):
                ledger_candidates.append(s)
        if not candidates and ledger_candidates:
            candidates = ledger_candidates
        if not candidates:
            return {
                "status": "done", "processed": 0, "limit": limit, "mode": "v72_self_contained",
                "checked": 0, "skipped_not_ready": 0,
                "debug": {
                    "snap_list_len": len(snap_raws or []),
                    "ledger_len": len(ledger_raws or []),
                    "outcomes_len": outcomes_len,
                    "snap_star_scanned": snap_star_count,
                    "note": "No snap/ledger candidate found. Check /__v72_scan for full key list."
                },
                "v72": True
            }, 200
        # 4) Xu ly tung snap >24h
        done = 0
        checked = 0
        skipped = 0
        errors = []
        for snap in candidates[:500]:
            if checked >= limit:
                break
            mint, ts = _snap_mint_ts(snap)
            if not mint or not ts:
                continue
            if now - ts < 86400:
                skipped += 1
                continue
            done_key = f"outcome_done:{mint}:{ts}"
            try:
                already = _up_call(base, tok, f"/get/{done_key}")
                if already:
                    skipped += 1
                    continue
            except Exception:
                pass
            checked += 1
            try:
                pair = _fetch_pair(mint)
            except Exception as e:
                errors.append(f"{mint[:8]} fetch failed {e}")
                continue
            try:
                is_bad, otype, p_chg, l_chg, price_now, liq_now = _classify(snap, pair)
            except Exception as e:
                errors.append(f"{mint[:8]} classify failed {e}")
                continue
            rec = {
                "mint": mint, "snap_ts": ts, "check_ts": now,
                "is_bad": bool(is_bad), "outcome": otype,
                "price_chg_24h_plus": p_chg, "liq_chg": l_chg,
                "risk_score": snap.get("risk_score") or snap.get("score"),
                "verdict": snap.get("verdict"),
                "price_then": snap.get("price_usd") or snap.get("price"),
                "liquidity_then": snap.get("liquidity_usd") or snap.get("liquidity"),
                "price_now": price_now, "liquidity_now": liq_now,
                "source": "v72_self_contained"
            }
            try:
                _up_pipeline(base, tok, [["RPUSH", "outcomes", json.dumps(rec, ensure_ascii=False)], ["SET", done_key, "1"], ["SET", f"outcome:{mint}:{ts}", json.dumps(rec, ensure_ascii=False)]])
                done += 1
            except Exception as e:
                errors.append(f"{mint[:8]} write failed {e}")
                continue
        # Clear cache neu co
        try:
            if isinstance(g, dict):
                c = g.get("_OUTCOME_BINS_CACHE")
                if isinstance(c, dict):
                    c["ts"] = 0
        except Exception:
            pass
        return {
            "status": "done", "processed": done, "limit": limit, "mode": "v72_self_contained",
            "checked": checked, "wrote": done, "skipped_not_ready": skipped,
            "debug": {
                "snap_list_len": len(snap_raws or []),
                "ledger_len": len(ledger_raws or []),
                "outcomes_len_before": outcomes_len,
                "snap_star_scanned": snap_star_count,
                "errors": errors[:5]
            },
            "v72": True
        }, 200

    async def _cron_v72(request: Request):
        code, msg = _auth(request)
        if code:
            return JSONResponse({"status": "failed", "error": msg}, status_code=code)
        try:
            qp = dict(getattr(request, "query_params", {}) or {})
            limit = int(qp.get("limit") or 15)
        except Exception:
            limit = 15
        limit = max(1, min(20, limit))
        try:
            body, status = await _do_outcome(limit)
        except Exception as e:
            return JSONResponse({"status": "failed", "error": f"{type(e).__name__}: {str(e)[:300]}", "v72": True}, status_code=500)
        return JSONResponse(body, status_code=status)

    async def _scan_v72(request: Request):
        code, msg = _auth(request)
        if code:
            return JSONResponse({"error": msg}, status_code=code)
        base, tok = _up_conf(g)
        if not base or not tok:
            return JSONResponse({"error": "missing_upstash_env"}, status_code=503)
        out = {}
        try:
            res = _up_pipeline(base, tok, [["LRANGE", "snap_list", "0", "5"], ["LRANGE", "ledger", "0", "5"], ["LLEN", "snap_list"], ["LLEN", "ledger"], ["LLEN", "outcomes"], ["GET", "ledger_head"]])
            out["snap_list_sample"] = res[0]
            out["ledger_sample"] = res[1]
            out["snap_list_len"] = res[2]
            out["ledger_len"] = res[3]
            out["outcomes_len"] = res[4]
            out["ledger_head"] = res[5]
        except Exception as e:
            out["pipeline_error"] = f"{type(e).__name__}: {e}"
        # SCAN all keys sample
        try:
            cursor = "0"
            all_keys = []
            for _ in range(5):
                sc = _up_call(base, tok, f"/scan/{cursor}/match/*/count/100")
                if isinstance(sc, list) and len(sc) == 2:
                    cursor, keys = sc[0], sc[1]
                    all_keys.extend(keys or [])
                else:
                    break
                if str(cursor) == "0":
                    break
            out["all_keys_sample"] = all_keys[:100]
            out["all_keys_count_sample"] = len(all_keys)
        except Exception as e:
            out["scan_error"] = f"{type(e).__name__}: {e}"
        try:
            front = [getattr(r, "path", "?") for r in list(routes)[:12]]
        except Exception:
            front = []
        out["v72"] = True
        out["routes_front"] = front
        return JSONResponse(out)

    n_before = len(routes)
    inner.add_api_route("/cron/outcome", _cron_v72, methods=["GET", "POST", "HEAD"], include_in_schema=False)
    inner.add_api_route("/cron/outcome/", _cron_v72, methods=["GET", "POST", "HEAD"], include_in_schema=False)
    inner.add_api_route("/__v72_scan", _scan_v72, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/__outcome_debug", _scan_v72, methods=["GET"], include_in_schema=False)
    added = len(routes) - n_before
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print(f"[outcome-v72] installed: {added} routes at FRONT, self-contained, no helpers, no orig handler")
    return True

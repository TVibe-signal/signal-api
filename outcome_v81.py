"""TVibe V81 - VC Backing + Unlock / Vesting (Smooth, Info-Only)
Goal from user: "lam sao muot phu hop voi ung dung chung ta la ok"
So V81 does NOT change risk score, grade, or hard-fail.
It only ADDS 2 info panels, same style as existing PRO UI:

1. VC Backing (info only, never adds safety points)
   - If symbol/mint is in curated Tier-1 list -> show "Backed by a16z / Tier-1"
   - Else -> "No known VC backing" (NOT a negative, most meme tokens have none)
   - Curated list is NOT exhaustive. It only contains public, high-confidence
     a16z / Tier-1 Solana bets (SOL, JTO). Never claim partnership.
   - Why useful: VC-backed = team is real, less likely instant rug, BUT
     VC-backed still dumps / unlocks. So info only, no score change.

2. Unlock / Vesting (unknown if data missing, never fake)
   - Uses Birdeye token_overview (supply vs circulating) if BIRDEYE_API_KEY exists.
   - If no key or API returns no supply data -> status "unknown".
   - Logic (smooth, conservative):
       circulating / total_supply >= 0.80 -> low (most supply already out)
       0.50 - 0.80 -> medium (a lot still locked, will unlock)
       < 0.50 -> high (majority not circulating yet, unlock pressure)
       missing data -> unknown
   - Why useful: a16z-style check. Meme rug often = team holds huge locked
     supply then unlocks + dumps. This check surfaces that without inventing data.

Stablecoins: V81 respects V80. If stablecoin, VC = issuer, Unlock = not_applicable.

What V81 adds (FRONT override, does not delete PRO engine):
- /v81-health, /v81-pro-check, /v81-unlock-check, /v81-vc-check
- FRONT wrapper for /pro (HTML) + /pro_json (JSON) + /v80-pro-check (JSON)
  Wrapper calls OLD endpoint first, then adds vc_backing + unlock_vesting.
  Existing score / grade / breakdown untouched.

Env: same as V79/V80. Missing Birdeye key = unlock unknown, never fake.

USAGE: upload this file, add at END of app.py AFTER V80:
  try:
      import outcome_v81 as _v81
      _v81.install(app, globals())
      print("[v81] installed")
  except Exception as e:
      print(f"[v81] skip: {e}")
"""
import json, os, time, urllib.request, urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed

VERSION = "V81"
CACHE_TTL_SEC = 15
_cache = {}

# --- VC Backing: curated, symbol-based, high-confidence only ---
# Do NOT add a token here unless you are sure it is Tier-1 VC backed.
# Symbol match is used (not mint) to avoid wrong-mint false positives.
# Source: public a16z portfolio (Coinbase, Uniswap, Solana, Jito) + Tier-1 Solana.
VC_BACKED = {
    # Solana itself - a16z early investor
    "SOL": {"fund": "a16z", "project": "Solana", "note": "a16z early investor in Solana. Not a partnership with TVibe."},
    "WSOL": {"fund": "a16z", "project": "Solana (Wrapped)", "note": "Wrapped SOL. Same as SOL."},
    # Jito - a16z invested $50M (public)
    "JTO": {"fund": "a16z", "project": "Jito", "note": "a16z invested $50M in Jito (public). MEV / staking infra on Solana."},
    "JITOSOL": {"fund": "a16z", "project": "JitoSOL", "note": "Jito liquid staking token. Same team as JTO."},
    # Jupiter - Tier-1, widely backed, but NOT claimed as a16z-only
    "JUP": {"fund": "Tier-1", "project": "Jupiter", "note": "Tier-1 backed aggregator. Not a safety guarantee."},
    # Pyth - Tier-1 oracle, widely backed
    "PYTH": {"fund": "Tier-1", "project": "Pyth", "note": "Tier-1 backed oracle. Not a safety guarantee."},
    # Wormhole - Tier-1 cross-chain
    "W": {"fund": "Tier-1", "project": "Wormhole", "note": "Tier-1 backed bridge. Bridges carry extra risk, check separately."},
}

STABLE_SYMBOLS = {"USDC", "USDT", "USDS", "DAI", "USDE", "PYUSD", "FDUSD", "TUSD", "USD1", "EURC", "USDC.E", "USDT.E", "CUSD", "USDH"}
TRUSTED_STABLE_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC", "Circle"),
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT", "Tether"),
    "2b1kV6DkPAnxd5ixFnxCpjxmKwqjjaYmCZfHsFu24": ("PYUSD", "PayPal"),
    "USDSwr9ApdHk5bvJKMjzff41FfuX8bS9oKxAGwLxN": ("USDS", "Sky"),
}
ISSUER_BY_SYMBOL = {"USDC": "Circle", "EURC": "Circle", "USDT": "Tether", "PYUSD": "PayPal", "USDS": "Sky", "DAI": "MakerDAO", "USDE": "Ethena", "FDUSD": "First Digital", "TUSD": "TrueUSD", "USD1": "World Liberty Financial"}

def _now():
    return time.time()

def _cache_get(k):
    e = _cache.get(k)
    if not e:
        return None
    if _now() - e["ts"] > CACHE_TTL_SEC:
        _cache.pop(k, None)
        return None
    return e["data"]

def _cache_set(k, d):
    if len(_cache) > 500:
        oldest = min(_cache, key=lambda x: _cache[x]["ts"])
        _cache.pop(oldest, None)
    _cache[k] = {"ts": _now(), "data": d}

def _is_stable(mint, symbol):
    if (mint or "").strip() in TRUSTED_STABLE_MINTS:
        return True
    if str(symbol or "").strip().upper() in STABLE_SYMBOLS:
        return True
    return False

def _vc_info(symbol, mint):
    sym = str(symbol or "").strip().upper()
    if sym in VC_BACKED:
        info = dict(VC_BACKED[sym])
        return {"backed": True, "symbol": sym, "fund": info["fund"], "project": info["project"], "note": info["note"], "score_impact": "none - info only, does not change grade"}
    return {"backed": False, "symbol": sym or None, "fund": None, "project": None, "note": "No known Tier-1 VC backing in curated list. Not a negative - most meme tokens have none.", "score_impact": "none"}

def _fetch_birdeye_overview(mint):
    key = os.environ.get("BIRDEYE_API_KEY") or ""
    if not key:
        return {"status": "unknown", "reason": "missing_BIRDEYE_API_KEY"}
    try:
        url = f"https://public-api.birdeye.so/defi/token_overview?address={urllib.parse.quote(mint)}"
        req = urllib.request.Request(url, headers={"X-API-KEY": key, "accept": "application/json"})
        with urllib.request.urlopen(req, timeout=8) as r:
            j = json.loads(r.read().decode())
        data = j.get("data") or j or {}
        # Birdeye token_overview fields vary: supply, circulatingSupply, totalSupply, etc.
        total = None
        circ = None
        for k in ("supply", "totalSupply", "total_supply", "total", "maxSupply"):
            if data.get(k) is not None:
                try:
                    total = float(data.get(k))
                    break
                except Exception:
                    pass
        for k in ("circulatingSupply", "circulating_supply", "circulating", "circulatingSupplyUSD"):
            if data.get(k) is not None:
                try:
                    circ = float(data.get(k))
                    break
                except Exception:
                    pass
        return {"status": "ok", "total_supply": total, "circulating_supply": circ, "raw": data}
    except Exception as e:
        return {"status": "unknown", "reason": f"birdeye_failed:{str(e)[:80]}"}

def _unlock_from_supply(total, circ):
    # Returns (level, ratio, note)
    if total is None or circ is None:
        return ("unknown", None, "Supply data unavailable - cannot judge unlock. Treat as unknown, not safe.")
    try:
        total_f = float(total)
        circ_f = float(circ)
    except Exception:
        return ("unknown", None, "Supply data invalid - cannot judge unlock.")
    if total_f <= 0:
        return ("unknown", None, "Total supply is 0 or invalid - cannot judge unlock.")
    ratio = circ_f / total_f
    # Clamp ratio to 0-1 for display (some APIs return circulating > total due to wrapping)
    ratio_clamped = max(0.0, min(1.0, ratio))
    if ratio_clamped >= 0.80:
        return ("low", round(ratio_clamped, 3), "Most supply already circulating. Unlock pressure looks low on this check.")
    if ratio_clamped >= 0.50:
        return ("medium", round(ratio_clamped, 3), "A lot still locked. Future unlocks could pressure price. Use small size.")
    return ("high", round(ratio_clamped, 3), "Majority not circulating yet. Large unlocks ahead could dump. Be careful.")

def _get_unlock(mint, symbol):
    if _is_stable(mint, symbol):
        return {"status": "not_applicable", "level": "not_applicable", "circulating_ratio": None, "note": "Stablecoins do not have meme-style unlocks. Issuer mints/burns by design.", "score_impact": "none"}
    cache_key = f"v81:unlock:{mint}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return {**cached, "from_cache": True}
    res = _fetch_birdeye_overview(mint)
    if res.get("status") != "ok":
        out = {"status": "unknown", "level": "unknown", "circulating_ratio": None, "note": "Supply data unavailable - cannot judge unlock. Treat as unknown, not safe.", "score_impact": "none", "source": "birdeye", "from_cache": False}
        _cache_set(cache_key, out)
        return out
    level, ratio, note = _unlock_from_supply(res.get("total_supply"), res.get("circulating_supply"))
    out = {"status": "ok" if level != "unknown" else "unknown", "level": level, "circulating_ratio": ratio, "total_supply": res.get("total_supply"), "circulating_supply": res.get("circulating_supply"), "note": note, "score_impact": "none - info only, does not change grade", "source": "birdeye", "from_cache": False}
    _cache_set(cache_key, out)
    return out

def _get_helius_configured():
    try:
        if os.environ.get("HELIUS_API_KEY") or os.environ.get("HELIUS_KEY"):
            return True
        for k, v in list(os.environ.items()):
            if isinstance(v, str) and "helius" in v.lower() and len(v) > 20:
                return True
        for name in ("HELIUS_RPC_URL", "SOLANA_RPC_URL", "HELIUS_RPC", "RPC_URL", "SOLANA_RPC"):
            if os.environ.get(name):
                return True
    except Exception:
        pass
    return False

def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse, HTMLResponse
    import asyncio
    g = g if isinstance(g, dict) else {}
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
        print("[v81] no routes")
        return False

    old_endpoints = {}
    for r in list(routes):
        p = getattr(r, "path", "")
        if p in ("/pro", "/pro_json", "/v80-pro-check", "/v79-pro-check"):
            old_endpoints[p] = getattr(r, "endpoint", None)

    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in ("/v81-health", "/v81-pro-check", "/v81-unlock-check", "/v81-vc-check", "/pro", "/pro_json", "/v80-pro-check")]

    def _call_old(endpoint, request, mint):
        if endpoint is None:
            return None
        try:
            res = endpoint(request, mint)
            return res
        except TypeError:
            try:
                return endpoint(request)
            except Exception:
                try:
                    return endpoint(mint)
                except Exception as e2:
                    return {"_v81_call_error": str(e2)[:120]}
        except Exception as e:
            return {"_v81_call_error": str(e)[:120]}

    async def _await_if_needed(v):
        if asyncio.iscoroutine(v):
            return await v
        return v

    def _resp_to_json(resp):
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

    def _resp_to_html(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            return body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
        except Exception:
            return None

    def _enrich_json(base, mint):
        base = base if isinstance(base, dict) else {"mint": mint}
        # Symbol from base, fallback to mint stable map
        sym = str(base.get("symbol") or base.get("token") or "").strip().upper()
        if not sym and (mint or "").strip() in TRUSTED_STABLE_MINTS:
            sym = TRUSTED_STABLE_MINTS[(mint or "").strip()][0]
        # If base is already a stablecoin result from V80, keep it stable
        if base.get("is_stablecoin") or base.get("stablecoin"):
            base["vc_backing"] = {"backed": False, "symbol": sym or None, "fund": None, "project": None, "note": f"Stablecoin issued by {base.get('issuer') or ISSUER_BY_SYMBOL.get(sym, 'Issuer')}. VC backing not relevant.", "score_impact": "none"}
            base["unlock_vesting"] = {"status": "not_applicable", "level": "not_applicable", "circulating_ratio": None, "note": "Stablecoins do not have meme-style unlocks.", "score_impact": "none"}
            base["v81"] = True
            return base
        base["vc_backing"] = _vc_info(sym, mint)
        base["unlock_vesting"] = _get_unlock(mint, sym)
        base["v81"] = True
        base["v81_note"] = "VC + Unlock are info only. They do not change grade / risk_score."
        return base

    async def _health(request: Request):
        keys = {"birdeye": bool(os.environ.get("BIRDEYE_API_KEY")), "helius": _get_helius_configured(), "quicknode": bool(os.environ.get("QUICKNODE_RPC_URL")), "exa": bool(os.environ.get("EXA_API_KEY"))}
        return JSONResponse({"status": "ok", "version": VERSION, "keys_configured": keys, "features": ["vc_backing_info_only", "unlock_vesting_info_only"], "score_impact": "none - V81 never changes grade or risk_score", "note": "missing key = unknown, never fake. Stablecoin = not scored.", "v81": True})

    async def _pro_check_v81(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        if not mint:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint is required", "retryable": False}}, status_code=400)
        # Try old pro_json first (it already has V80 stable fix)
        old_json_ep = old_endpoints.get("/pro_json")
        base = None
        if old_json_ep is not None:
            try:
                raw = _call_old(old_json_ep, request, mint)
                raw = await _await_if_needed(raw)
                if isinstance(raw, dict) and "_v81_call_error" not in raw:
                    base = raw
                else:
                    base = _resp_to_json(raw)
            except Exception:
                base = None
        if base is None:
            # Fallback to V80 pro-check
            old_v80_ep = old_endpoints.get("/v80-pro-check")
            if old_v80_ep is not None:
                try:
                    raw2 = _call_old(old_v80_ep, request, mint)
                    raw2 = await _await_if_needed(raw2)
                    if isinstance(raw2, dict) and "_v81_call_error" not in raw2:
                        base = raw2
                    else:
                        base = _resp_to_json(raw2)
                except Exception:
                    base = None
        if base is None:
            base = {"mint": mint}
        enriched = _enrich_json(base, mint)
        enriched["version"] = VERSION
        return JSONResponse(enriched)

    async def _unlock_only(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        sym = (qp.get("symbol") or qp.get("token") or "").strip().upper()
        if not mint:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint is required", "retryable": False}}, status_code=400)
        # If symbol not given, try to get it from pro_json
        if not sym:
            old_json_ep = old_endpoints.get("/pro_json")
            if old_json_ep is not None:
                try:
                    raw = _call_old(old_json_ep, request, mint)
                    raw = await _await_if_needed(raw)
                    bj = raw if isinstance(raw, dict) and "_v81_call_error" not in raw else _resp_to_json(raw)
                    if isinstance(bj, dict):
                        sym = str(bj.get("symbol") or bj.get("token") or "").strip().upper()
                except Exception:
                    pass
        return JSONResponse({"mint": mint, "symbol": sym or None, "unlock_vesting": _get_unlock(mint, sym), "version": VERSION, "v81": True})

    async def _vc_only(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        sym = (qp.get("symbol") or qp.get("token") or "").strip().upper()
        if not mint and not sym:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint or symbol is required", "retryable": False}}, status_code=400)
        if not sym and mint:
            old_json_ep = old_endpoints.get("/pro_json")
            if old_json_ep is not None:
                try:
                    raw = _call_old(old_json_ep, request, mint)
                    raw = await _await_if_needed(raw)
                    bj = raw if isinstance(raw, dict) and "_v81_call_error" not in raw else _resp_to_json(raw)
                    if isinstance(bj, dict):
                        sym = str(bj.get("symbol") or bj.get("token") or "").strip().upper()
                except Exception:
                    pass
        return JSONResponse({"mint": mint or None, "symbol": sym or None, "vc_backing": _vc_info(sym, mint), "version": VERSION, "v81": True})

    async def _pro_json_wrapped(request: Request, mint: str = ""):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (mint or qp.get("mint") or "").strip()
        if not m:
            return JSONResponse({"error": "need mint"}, status_code=400)
        old_ep = old_endpoints.get("/pro_json")
        if old_ep is None:
            base = {"mint": m}
            return JSONResponse(_enrich_json(base, m))
        raw = _call_old(old_ep, request, m)
        raw = await _await_if_needed(raw)
        base = None
        if isinstance(raw, dict) and "_v81_call_error" not in raw:
            base = raw
        else:
            base = _resp_to_json(raw)
        if base is None:
            return raw if not isinstance(raw, dict) else JSONResponse(base)
        return JSONResponse(_enrich_json(base, m))

    async def _v80_wrapped(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (qp.get("mint") or "").strip()
        if not m:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint is required", "retryable": False}}, status_code=400)
        old_ep = old_endpoints.get("/v80-pro-check")
        if old_ep is None:
            return JSONResponse(_enrich_json({"mint": m}, m))
        raw = _call_old(old_ep, request, m)
        raw = await _await_if_needed(raw)
        base = None
        if isinstance(raw, dict) and "_v81_call_error" not in raw:
            base = raw
        else:
            base = _resp_to_json(raw)
        if base is None:
            return raw if not isinstance(raw, dict) else JSONResponse(base)
        return JSONResponse(_enrich_json(base, m))

    async def _pro_html_wrapped(request: Request, mint: str = ""):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (mint or qp.get("mint") or "").strip()
        if not m:
            return HTMLResponse("<h3>Need mint</h3><p>Paste Solana mint: /pro?mint=...</p>", status_code=400)
        old_ep = old_endpoints.get("/pro")
        if old_ep is None:
            return HTML
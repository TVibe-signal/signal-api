"""TVibe V89 - Fix /ledger OFFSET ignored + LIMIT 5000 422

ROOT CAUSE found from Colab test Dec 15:
- Old /ledger signature was def ledger(request, limit=50) - NO offset param.
  FastAPI silently ignores ?offset=... so every page returned same 100 newest.
  Loop OFFSET 0/2000/4000/5000 all returned same $WIF entry, 6000 rows = duplicates.
- Old /ledger also allowed LIMIT=5000 then 422, no clear message.
- /stats only counts last 50, so resolved stays 0. V89 does NOT touch /stats,
  it fixes /ledger pagination so Colab can actually fetch full ledger.

FIX:
- New /ledger accepts limit (1-100, default 100) + offset (>=0, default 0).
  limit > 100 -> 422 with clear message, use pagination.
- Ledger in Upstash is RPUSH: index 0 = oldest, last = newest.
  newest_first: offset 0 = newest 100, offset 100 = next 100, etc.
  Implemented via LRANGE from the end, no full scan duplication.
- Response shape kept: enabled, head, total_kept, returned, offset, limit,
  newest_first, entries. Also adds n/items for old clients.
- Adds /v89-health to verify.

USAGE: Upload this file next to main.py, then add at END of main.py (before final app):
  import patch_ledger_offset_v89 as _v89
  _v89.install(app, globals())
Deploy, open /v89-health and test:
  /ledger?limit=100&offset=0  vs  /ledger?limit=100&offset=100  must differ.
"""
import json, os, urllib.request

VERSION = "V89.1"

def _up_conf(g):
    url = ""
    tok = ""
    for k in ("UPSTASH_REDIS_REST_URL", "REDIS_URL", "UPSTASH_URL"):
        v = (os.environ.get(k) or "").strip()
        if v:
            url = v
            break
    for k in ("UPSTASH_REDIS_REST_TOKEN", "REDIS_TOKEN", "UPSTASH_TOKEN"):
        v = (os.environ.get(k) or "").strip()
        if v:
            tok = v
            break
    # Also check globals for Upstash vars set in code
    if g:
        for k in ("UPSTASH_REDIS_REST_URL", "UPSTASH_URL"):
            if not url and g.get(k):
                url = str(g.get(k)).strip()
        for k in ("UPSTASH_REDIS_REST_TOKEN", "UPSTASH_TOKEN"):
            if not tok and g.get(k):
                tok = str(g.get(k)).strip()
    return url.rstrip("/"), tok

def _up_call(base, tok, path, timeout=15):
    req = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + tok})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        j = json.loads(r.read().decode())
    return j.get("result")

def _parse(raw):
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            d = json.loads(raw)
            if isinstance(d, dict):
                return d
        except:
            pass
    return None

def _is_verdict_entry(e):
    # Skip history / proof / internal entries, keep only verdict entries
    if not isinstance(e, dict):
        return False
    if any(k in e for k in ("final_verdict", "old_verdict", "new_verdict", "proved", "failed")):
        return False
    if "verdict" not in e:
        return False
    if "mint" not in e and "token" not in e:
        return False
    return True

def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse
    g = g if isinstance(g, dict) else {}
    cur = app
    for _ in range(10):
        nxt = None
        for attr in ("inner", "app", "_app", "wrapped", "_inner"):
            try:
                c = getattr(cur, attr, None)
            except:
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
        print("[v89] no routes")
        return False
    # Remove old /ledger and /v89-health if present, we reinstall at FRONT
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in ("/ledger", "/v89-health", "/ledger-v89")]

    async def _ledger_v89(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        # Parse limit / offset safely, never 500
        try:
            limit = int(qp.get("limit", 100))
        except:
            limit = 100
        try:
            offset = int(qp.get("offset", 0))
        except:
            offset = 0
        if offset < 0:
            offset = 0
        if limit < 1:
            limit = 1
        if limit > 100:
            return JSONResponse(
                {"error": {"code": "LIMIT_TOO_LARGE", "message": "LIMIT max is 100. Use offset pagination: /ledger?limit=100&offset=0 then offset=100, 200...", "retryable": False},
                 "limit": limit, "max_limit": 100, "example": "/ledger?limit=100&offset=100"},
                status_code=422,
            )
        base, tok = _up_conf(g)
        if not base or not tok:
            return JSONResponse({"error": {"code": "CONFIG", "message": "missing_upstash_env", "retryable": False}}, status_code=503)
        try:
            llen = int(_up_call(base, tok, "/llen/ledger") or 0)
            head = _up_call(base, tok, "/get/ledger_head") or ""
        except Exception as e:
            return JSONResponse({"error": {"code": "UPSTASH", "message": f"upstash failed: {e}", "retryable": True}}, status_code=500)
        if llen == 0:
            return JSONResponse({"enabled": True, "head": head, "total_kept": 0, "returned": 0, "offset": offset, "limit": limit, "newest_first": True, "entries": [], "n": 0, "items": [], "version": VERSION})
        # FIX V89.1: Ledger is LPUSH (index 0 = newest), NOT RPUSH.
        # Proof: offset=0 first ts 179129... (old, has outcome), offset=100 first ts 179164... (newer, no outcome)
        # So offset 0 must be LRANGE 0-99, offset 100 = 100-199, keep order as-is, NO reverse.
        start_idx = offset
        end_idx = offset + limit - 1
        if start_idx >= llen:
            return JSONResponse({"enabled": True, "head": head, "total_kept": llen, "returned": 0, "offset": offset, "limit": limit, "newest_first": True, "entries": [], "n": 0, "items": [], "version": VERSION})
        if end_idx >= llen:
            end_idx = llen - 1
        try:
            raws = _up_call(base, tok, f"/lrange/ledger/{start_idx}/{end_idx}") or []
        except Exception as e:
            return JSONResponse({"error": {"code": "UPSTASH", "message": f"upstash failed: {e}", "retryable": True}}, status_code=500)
        entries = []
        for raw in raws:
            e = _parse(raw)
            if e and _is_verdict_entry(e):
                entries.append(e)
        # raws already newest_first (LPUSH), keep order, do NOT reverse
        return JSONResponse({
            "enabled": True,
            "head": head,
            "total_kept": llen,
            "returned": len(entries),
            "offset": offset,
            "limit": limit,
            "newest_first": True,
            "entries": entries,
            "n": len(entries),
            "items": entries,
            "version": VERSION,
            "v89": True,
        })

    async def _health(request: Request):
        base, tok = _up_conf(g)
        checks = {}
        checks["upstash"] = "ok" if (base and tok) else "missing_env"
        if base and tok:
            try:
                llen = int(_up_call(base, tok, "/llen/ledger") or 0)
                checks["ledger_len"] = llen
                checks["ledger_offset"] = "fixed_v89"
            except Exception as e:
                checks["ledger_len"] = f"fail:{str(e)[:80]}"
        return JSONResponse({"status": "ok", "version": VERSION, "checks": checks, "v89": True, "fix": "ledger offset pagination FIXED LPUSH, limit max 100"})

    n_before = len(routes)
    inner.add_api_route("/ledger", _ledger_v89, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v89-health", _health, methods=["GET"], include_in_schema=False)
    added = len(routes) - n_before
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print(f"[v89] installed {added} routes at FRONT: /ledger offset fix + /v89-health")
    return True

def apply(g):
    # For main.py loader that calls apply(g) with shared dict
    app = g.get("app") if isinstance(g, dict) else None
    if app is None:
        print("[v89] apply skipped: no app in g")
        return
    install(app, g)

__all__ = ["install", "apply", "VERSION"]

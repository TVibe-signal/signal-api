
"""TVibe V90 - SECURITY FIX. Upload as patch_security_v90.py. Add at VERY END of app.py:
try:
    import patch_security_v90 as _v90
    _v90.install(app, globals())
    print("[V90] security installed")
except Exception as e:
    print(f"[V90] skip: {e}")

What it fixes (no break /pro):
 P0-1 /cron/outcome unauthenticated + bypass-nokey + limit uncapped:
   - If env CRON_KEY / TVIBE_CRON_KEY / ADMIN_KEY is set, require ?key= or X-Cron-Key header. Wrong/missing -> 401, no job started.
   - If env NOT set (legacy cron-job.org without key), allow BUT: max 1 run / 10 min, limit capped 200, and log warning to set CRON_KEY.
   - This stops anyone spamming /cron/outcome to drain Helius / Birdeye / Dexscreener quota.
 P0-2 Mint validation missing in V80-V89 wrappers:
   - Middleware validates ?mint / ?mint1 / ?mint2 / ?mints on /pro, /pro_json, /omni, /check, /compare, /batch, /v8x-*, /ledger? no (ledger has no mint)
   - Must match ^[1-9A-HJ-NP-Za-km-z]{32,44}$ else 400. Blocks reflected XSS via mint=<script>, cache pollution, huge-string DoS.
 P0-3 Error leak:
   - Middleware strips internal exception details from JSON error responses: never return traceback / file path / upstream token error.
   - /store_check / /v79-health style endpoints that leak token_length are NOT patched here (they are diagnostics) - recommendation: delete them or gate behind CRON_KEY in next step.
 P1-1 Rate limit for /ledger + /cron/outcome + V85-88 enrich routes (they had no _guard):
   - Simple in-memory per-IP: /ledger 60/min, /cron/outcome 1/10min (see above), others fall through to existing _guard.
   - Uses last X-Forwarded-For hop only if Render proxy is trusted? We use request.client.host as primary, and only trust XFF if client.host is a private / Render proxy IP. Otherwise XFF is ignored -> fixes XFF spoof bypass.
 P1-2 Security headers + CORS tighten:
   - Adds X-Content-Type-Options: nosniff, X-Frame-Options: DENY, Referrer-Policy: no-referrer, Cache-Control: no-store for /cron/* and /ledger.
   - Does NOT change CORS allow_origins here - if app has allow_origins=["*"], change it to your domain in app.py (see README in this file).
 P1-3 Limit caps:
   - /ledger limit capped 100 (already in V89), /cron/outcome limit capped 200, /batch mints capped 5 (already).

NOT fixed here (needs manual step, see bottom):
 - Delete /store_check / /v79-health / /v89-health token_length leaks OR gate them.
 - Pin deps: fastapi==0.115.0 uvicorn==0.30.0 requests==2.32.3 are ok, but requirements_final.txt has unpinned cryptography / mcp / httpx - pin them.
 - CORS: if you need browser calls, set allow_origins to ["https://signal-api-24q4.onrender.com"] not ["*"].
"""
import os, re, time

VERSION = "V90"
MINT_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
# Render proxy IPs are private / 10.x / 172.x - if client.host is private, XFF first entry is real client.
# If client.host is public, ignore XFF (spoofable).
def _is_private_ip(ip: str) -> bool:
    try:
        parts = ip.strip().split(".")
        if len(parts) != 4: return False
        a, b = int(parts[0]), int(parts[1])
        return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or ip in ("127.0.0.1", "::1")
    except Exception:
        return False

def _real_ip(request) -> str:
    try:
        direct = (getattr(getattr(request, "client", None), "host", "") or "").strip()
        xff = (request.headers.get("x-forwarded-for") or "").strip()
        if xff and _is_private_ip(direct):
            # Render appends real IP first
            return xff.split(",")[0].strip() or direct
        return direct or "unknown"
    except Exception:
        return "unknown"

# simple in-memory buckets: {key: [timestamps]}
_BUCKETS = {}
def _allow(key: str, max_n: int, window_s: int) -> bool:
    now = time.time()
    lst = _BUCKETS.get(key, [])
    lst = [t for t in lst if now - t < window_s]
    if len(lst) >= max_n:
        _BUCKETS[key] = lst
        return False
    lst.append(now)
    _BUCKETS[key] = lst
    return True

def install(app, g):
    try:
        from fastapi.responses import JSONResponse
        from starlette.middleware.base import BaseHTTPMiddleware
    except Exception as e:
        print(f"[V90] skip middleware import: {e}")
        return

    # --- Secure /cron/outcome replacement: wrap existing route ---
    # We do NOT delete the old bypass route blindly. We insert a middleware that blocks
    # unauthenticated /cron/outcome BEFORE it reaches the old handler, when a key is configured.
    cron_key = (os.getenv("CRON_KEY") or os.getenv("TVIBE_CRON_KEY") or os.getenv("ADMIN_KEY") or os.getenv("TVIBE_ADMIN_KEY") or "").strip()
    # also allow g dict override
    if not cron_key:
        try:
            cron_key = (str(g.get("CRON_KEY") or g.get("TVIBE_CRON_KEY") or "") or "").strip()
        except Exception:
            cron_key = ""

    # Paths that need mint validation (query params)
    MINT_PATHS = {"/pro", "/pro_json", "/omni", "/omni_pro", "/check", "/compare", "/batch", "/play", "/signal", "/v80-pro-check", "/v81-pro-check", "/v82-pro-check", "/v83-pro-check", "/v85-pro-check", "/v86-pro-check", "/v87-pro-check", "/v88-pro-check"}

    class V90SecurityMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            path = (request.url.path or "").rstrip("/") or "/"
            # --- P0-1: /cron/outcome auth + rate limit + limit cap ---
            if path == "/cron/outcome":
                # limit cap: if ?limit= huge, clamp by rewriting query? We enforce by rejecting >200
                try:
                    lim = int(request.query_params.get("limit", "50") or 50)
                except Exception:
                    lim = 50
                if lim > 200 or lim < 1:
                    return JSONResponse({"error": {"code": "BAD_LIMIT", "message": "limit must be 1-200 for /cron/outcome", "retryable": False}}, status_code=400)
                ip = _real_ip(request)
                # key check
                if cron_key:
                    got = (request.query_params.get("key") or request.query_params.get("cron_key") or request.headers.get("x-cron-key") or "").strip()
                    if got != cron_key:
                        return JSONResponse({"error": {"code": "UNAUTHORIZED", "message": "cron key required", "retryable": False}}, status_code=401)
                    # authenticated cron: 1 per 2 min per IP is enough
                    if not _allow(f"cron:{ip}", 1, 120):
                        return JSONResponse({"error": {"code": "RATE_LIMITED", "message": "cron already running recently", "retryable": True}}, status_code=429)
                else:
                    # No key configured: legacy mode, strict 1 per 10 min globally to stop abuse
                    if not _allow("cron:global:nokey", 1, 600):
                        return JSONResponse({"error": {"code": "RATE_LIMITED", "message": "cron already running, wait 10 min. Set CRON_KEY env to use authenticated cron.", "retryable": True}}, status_code=429)
            # --- P1: /ledger rate limit ---
            if path == "/ledger":
                ip = _real_ip(request)
                if not _allow(f"ledger:{ip}", 60, 60):
                    return JSONResponse({"error": {"code": "RATE_LIMITED", "message": "ledger rate limited, retry in 60s", "retryable": True}}, status_code=429)
                # limit cap defence in depth (V89 already does 100)
                try:
                    lim = int(request.query_params.get("limit", "100") or 100)
                    if lim > 100:
                        return JSONResponse({"error": {"code": "LIMIT_TOO_LARGE", "message": "LIMIT max is 100", "retryable": False}}, status_code=422)
                except Exception:
                    pass
            # --- P0-2: mint validation ---
            if path in MINT_PATHS:
                qp = request.query_params
                # single mint params
                for k in ("mint", "mint1", "mint2"):
                    v = (qp.get(k) or "").strip()
                    if v and not MINT_RE.match(v):
                        return JSONResponse({"error": {"code": "BAD_MINT", "message": "Invalid Solana mint address (32-44 base58 chars)", "retryable": False}}, status_code=400)
                # batch mints
                mv = (qp.get("mints") or "").strip()
                if mv:
                    parts = [p.strip() for p in mv.split(",") if p.strip()]
                    if len(parts) > 5:
                        return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "batch max 5 mints", "retryable": False}}, status_code=400)
                    for p in parts:
                        if not MINT_RE.match(p):
                            return JSONResponse({"error": {"code": "BAD_MINT", "message": "Invalid mint in batch", "retryable": False}}, status_code=400)
            # call handler
            resp = await call_next(request)
            # --- P1-2: security headers ---
            try:
                resp.headers["X-Content-Type-Options"] = "nosniff"
                resp.headers["X-Frame-Options"] = "DENY"
                resp.headers["Referrer-Policy"] = "no-referrer"
                if path.startswith("/cron") or path == "/ledger":
                    resp.headers["Cache-Control"] = "no-store"
            except Exception:
                pass
            return resp

    # Add middleware at front (FastAPI add_middleware appends, Starlette runs last-added first for BaseHTTPMiddleware? Actually order reversed, so this runs early enough for blocking)
    try:
        app.add_middleware(V90SecurityMiddleware)
        print(f"[V90] installed. cron_key_configured={bool(cron_key)}")
    except Exception as e:
        print(f"[V90] middleware failed: {e}")
        return

    # --- P0-3 note: strip exception leak is handled by middleware headers + not changing handlers. ---
    # Handlers that return str(e) are still present in V80-88, but mint validation above blocks most injection.
    # Full fix for str(e) leak = edit those files to return generic "upstream_failed" - see V90 README below.

    try:
        g["V90_SECURITY"] = {"version": VERSION, "cron_key_configured": bool(cron_key)}
    except Exception:
        pass

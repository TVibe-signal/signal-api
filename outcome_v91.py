"""TVibe V91.1 - Stablecoin front guard + measured calibration label.
V91.1 2026-12-20: adds measured_calibration to /omni, /pro_json, /check
JSON results. Additive only: verdict, action, grade, risk_score unchanged.
Snapshot basis: 5,237 resolved checks from /stats-total on 2026-12-20.

Why:
1. /check (v45) scored USDC as grade D / SELL / risk 56. The stablecoin
   guard from V80 only covered /pro and /pro_json.
2. /pro_json USDC returned {"error": "pro_json error"} with no verdict:
   an inner wrapper threw, outer wrappers enriched the error payload
   (dexscreener, holders) and returned it like a success.

Fix, front override only, core engine untouched:
- Trusted stablecoin mints (exact match, same 4 as V80/V81) return
  grade STABLE / verdict stablecoin / risk_score null immediately,
  without calling the old wrapper chain.
- Every other mint delegates to the previous endpoint unchanged.
- If the previous endpoint returns an error payload with no verdict,
  propagate a real 503 instead of dressing the error up as success.
"""
import inspect
import json

VERSION = "V91.1"

# Measured snapshot 2026-12-20, /stats-total, 5,237 resolved checks.
# bad outcome = rug + abandoned + price_decay + liquidity pulled sets.
_RISK_BANDS = (
    (20, "0_19", 1389, 0.7437, 0.2563),
    (40, "20_39", 2424, 0.8226, 0.1774),
    (60, "40_59", 885, 0.9186, 0.0814),
    (80, "60_79", 329, 0.9726, 0.0274),
    (101, "80_100", 210, 0.9952, 0.0048),
)
_VERDICT_GROUPS = {
    "ok": (523, 0.7342, 0.2658),
    "caution": (3769, 0.8191, 0.1809),
    "avoid": (945, 0.9503, 0.0497),
}


def _calibration_for(score, verdict):
    try:
        s = float(score)
    except Exception:
        return None
    band = None
    for limit, name, n, bad, surv in _RISK_BANDS:
        if s < limit:
            band = {"risk_band": name, "resolved_n": n,
                    "bad_outcome_rate": bad, "survival_rate": surv}
            break
    if band is None:
        return None
    out = {
        "risk_band": band,
        "basis": "TVibe resolved checks snapshot 2026-12-20, n=5237",
        "note": "Risk score ranks relative risk; it is not a probability. "
                "Bad outcome includes rug, abandoned, price decay and liquidity pulled.",
    }
    v = str(verdict or "").lower()
    if v in _VERDICT_GROUPS:
        n, bad, surv = _VERDICT_GROUPS[v]
        out["verdict_group"] = {"verdict": v, "resolved_n": n,
                                "bad_outcome_rate": bad, "survival_rate": surv}
    return out


def _enrich_payload(data, depth=0):
    """Add measured_calibration next to the first numeric risk_score found."""
    if depth > 4 or not isinstance(data, dict):
        return False
    if "measured_calibration" in data:
        return False
    score = data.get("risk_score")
    if isinstance(score, (int, float)) and not isinstance(score, bool):
        cal = _calibration_for(score, data.get("verdict"))
        if cal is not None:
            data["measured_calibration"] = cal
            return True
        return False
    for v in data.values():
        if isinstance(v, dict) and _enrich_payload(v, depth + 1):
            return True
    return False


class _CalibrationMiddleware:
    """Pure ASGI: buffers small JSON replies on check routes, adds label."""

    _PATHS = ("/omni", "/pro_json", "/check")

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        path = (scope.get("path") or "").rstrip("/") or "/"
        if scope.get("type") != "http" or scope.get("method") != "GET" or path not in self._PATHS:
            await self.app(scope, receive, send)
            return
        messages = []

        async def capture(message):
            messages.append(message)

        await self.app(scope, receive, capture)
        start = None
        body = b""
        for m in messages:
            if m.get("type") == "http.response.start":
                start = m
            elif m.get("type") == "http.response.body":
                body += m.get("body") or b""
        if start is None or start.get("status") != 200 or not body:
            for m in messages:
                await send(m)
            return
        try:
            data = json.loads(body.decode(errors="ignore"))
        except Exception:
            data = None
        if not isinstance(data, dict) or not _enrich_payload(data):
            for m in messages:
                await send(m)
            return
        new_body = json.dumps(data).encode()
        headers = [(k, v) for k, v in start.get("headers", [])
                   if k.lower() not in (b"content-length", b"content-encoding", b"etag")]
        headers.append((b"content-length", str(len(new_body)).encode()))
        await send({"type": "http.response.start", "status": start["status"], "headers": headers})
        await send({"type": "http.response.body", "body": new_body})

TRUSTED_STABLE_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC", "Circle"),
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT", "Tether"),
    "2b1kV6DkPAnxd5ixFnxCpjxmKwqjjaYmCZfHsFu24": ("PYUSD", "PayPal"),
    "USDSwr9ApdHk5bvJKMjzff41FfuX8bS9oKxAGwLxN": ("USDS", "Sky"),
}


def _stable_payload(mint):
    symbol, issuer = TRUSTED_STABLE_MINTS[mint]
    return {
        "mint": mint,
        "symbol": symbol,
        "issuer": issuer,
        "is_stablecoin": True,
        "stablecoin": True,
        "grade": "STABLE",
        "label": "STABLE",
        "verdict": "stablecoin",
        "decision": "stablecoin_not_scored",
        "action": "not_scored",
        "risk_score": None,
        "hard_fail": False,
        "fatal_errors": [],
        "flags": [],
        "confidence": "high",
        "why": "Stablecoin issued by " + issuer + ". Not scored: mint/freeze by issuer is by design, not a rug signal.",
        "risk_note": "Not scored. Stablecoins are not meme trades.",
        "status": "ok",
        "valid_for_s": 60,
        "version": VERSION,
        "v91": True,
        "nfa": True,
    }


def install(app, g=None):
    import asyncio
    from fastapi import Request
    from fastapi.responses import JSONResponse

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
        print("[v91] no routes")
        return False

    def _find(path):
        for r in list(routes):
            if getattr(r, "path", "") == path:
                ep = getattr(r, "endpoint", None)
                if ep is not None:
                    return ep
        return None

    old_json = _find("/pro_json")
    old_check = _find("/check")
    print("[v91] old_json=" + str(old_json is not None) + " old_check=" + str(old_check is not None))

    routes[:] = [r for r in list(routes) if getattr(r, "path", "") != "/v91-health"]

    async def _aw(v):
        if asyncio.iscoroutine(v):
            return await v
        return v

    def _call(ep, req, mint):
        if ep is None:
            return {"_err": "endpoint not found"}
        try:
            try:
                n = len(inspect.signature(ep).parameters)
            except Exception:
                n = 1
            if n >= 2:
                return ep(req, mint)
            return ep(req)
        except Exception as e:
            return {"_err": type(e).__name__ + ": " + str(e)[:160]}

    def _body_json(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            txt = body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
            data = json.loads(txt)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    async def _delegate(ep, request, mint, route_name):
        raw = _call(ep, request, mint)
        raw = await _aw(raw)
        if isinstance(raw, dict) and "_err" in raw:
            print("[v91] " + route_name + " upstream error: " + str(raw.get("_err")))
            return JSONResponse(
                {"error": "upstream_error", "route": route_name, "retryable": True, "version": VERSION, "v91": True},
                status_code=503,
            )
        data = _body_json(raw)
        if data is not None and data.get("error") and not data.get("verdict") and not data.get("grade"):
            print("[v91] " + route_name + " error payload: " + str(data.get("error"))[:160])
            return JSONResponse(
                {"error": str(data.get("error")), "route": route_name, "retryable": True, "version": VERSION, "v91": True},
                status_code=503,
            )
        if isinstance(raw, dict):
            _enrich_payload(raw)
            return raw
        if data is not None and _enrich_payload(data):
            return JSONResponse(data, status_code=getattr(raw, "status_code", 200))
        return raw

    def _mint_of(request):
        qp = dict(getattr(request, "query_params", {}) or {})
        return (qp.get("mint") or "").strip()

    async def _health(request: Request):
        return JSONResponse({"status": "ok", "version": VERSION, "v91": True,
                             "fixes": ["stablecoin_front_guard_pro_json", "stablecoin_front_guard_check", "error_propagation", "measured_calibration_label"]})

    async def _json_new(request: Request):
        m = _mint_of(request)
        if not m:
            return JSONResponse({"error": "need mint"}, status_code=400)
        if m in TRUSTED_STABLE_MINTS:
            return JSONResponse(_stable_payload(m))
        return await _delegate(old_json, request, m, "/pro_json")

    async def _check_new(request: Request):
        m = _mint_of(request)
        if not m:
            return JSONResponse({"error": "need mint"}, status_code=400)
        if m in TRUSTED_STABLE_MINTS:
            return JSONResponse(_stable_payload(m))
        return await _delegate(old_check, request, m, "/check")

    n0 = len(routes)
    inner.add_api_route("/v91-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/check", _check_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    try:
        inner.add_middleware(_CalibrationMiddleware)
        print("[v91] calibration middleware installed for /omni /pro_json /check")
    except Exception as e:
        print("[v91] calibration middleware failed, delegate label still on: " + str(e)[:160])
    print("[v91] installed " + str(added) + " routes STABLECOIN-FRONT-GUARD + CALIBRATION")
    return True


__all__ = ["install", "VERSION", "TRUSTED_STABLE_MINTS"]

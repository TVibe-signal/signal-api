"""TVibe outcome_v71 - diagnostic + honest /cron/outcome.
File nay la outcome_v71.py RIENG, KHONG phai app.py.
app.py chi them 4 dong hook o cuoi cung.
"""
import asyncio
import hmac
import inspect
import os
import re
import sys

_KEY_ENVS = ("CRON_KEY", "CRON_SECRET", "ADMIN_KEY", "TVIBE_ADMIN_KEY", "API_KEY")
_HELPERS = ("up_lrange", "up_get", "up_rpush", "up_set", "fetch_pair", "classify_outcome")
_PAT = re.compile(r"outcome|snap|^_?up(_|stash)|redis|fetch_pair|classify|ledger|cron", re.I)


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


def _unwrap(a):
    seen = set()
    cur = a
    for _ in range(10):
        if cur is None or id(cur) in seen:
            break
        seen.add(id(cur))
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
    return cur


def _describe(mname, n, o):
    try:
        sig = str(inspect.signature(o))
    except Exception:
        sig = "?"
    try:
        is_async = bool(inspect.iscoroutinefunction(o))
    except Exception:
        is_async = False
    return {"module": mname, "name": n, "async": is_async, "sig": sig[:160],
            "defined_in": getattr(o, "__module__", None)}


def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import JSONResponse, Response

    g = g if isinstance(g, dict) else {}
    inner = _unwrap(app)
    router = getattr(inner, "router", inner)
    routes = getattr(router, "routes", None)
    if routes is None:
        print("[outcome-v71] no routes list - cannot install")
        return False

    paths = ("/cron/outcome", "/cron/outcome/")
    orig = None
    for r in list(routes):
        if getattr(r, "path", "") == "/cron/outcome" and orig is None:
            ep = getattr(r, "endpoint", None)
            if callable(ep):
                orig = ep
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in paths + ("/__outcome_debug",)]

    async def _cron_v71(request: Request):
        code, msg = _auth(request)
        if code:
            return JSONResponse({"status": "failed", "error": msg}, status_code=code)
        if orig is None:
            return JSONResponse({"status": "failed", "error": "no previous /cron/outcome handler found"}, status_code=501)
        try:
            if inspect.iscoroutinefunction(orig):
                res = await orig(request)
            else:
                res = await asyncio.to_thread(orig, request)
        except Exception as e:
            return JSONResponse({"status": "failed", "error": f"{type(e).__name__}: {str(e)[:300]}"}, status_code=500)
        if isinstance(res, Response):
            return res
        if not isinstance(res, dict):
            return JSONResponse({"status": "done", "detail": str(res)[:300], "v71": True})
        detail = res.get("detail")
        bad = (
            res.get("status") == "failed"
            or bool(res.get("error"))
            or (isinstance(detail, dict) and (detail.get("status") == "failed" or bool(detail.get("error"))))
        )
        if bad:
            return JSONResponse({**res, "status": "failed", "v71": True}, status_code=500)
        return JSONResponse({**res, "v71": True})

    async def _debug_v71(request: Request):
        code, msg = _auth(request)
        if code:
            return JSONResponse({"error": msg}, status_code=code)
        found = []
        seen = set()
        cwd = os.getcwd()
        sources = []
        for mname, mod in list(sys.modules.items()):
            try:
                mf = getattr(mod, "__file__", None) or ""
                if mname != "__main__" and not (mf and os.path.abspath(mf).startswith(cwd)):
                    continue
                sources.append((mname, vars(mod)))
            except Exception:
                continue
        sources.append(("app_globals", g))
        helper_locations = {h: [] for h in _HELPERS}
        for mname, d in sources:
            for n, o in list(d.items()):
                if n.startswith("__"):
                    continue
                if n in helper_locations and callable(o):
                    helper_locations[n].append(mname)
                if not callable(o) or not _PAT.search(n):
                    continue
                key = (mname, n)
                if key in seen or len(found) >= 400:
                    continue
                seen.add(key)
                found.append(_describe(mname, n, o))
        env_names = {k: bool(v) for k, v in os.environ.items() if re.search(r"UPSTASH|REDIS|CRON|ADMIN", k, re.I)}
        try:
            front = [getattr(r, "path", "?") for r in list(routes)[:12]]
        except Exception:
            front = []
        return JSONResponse({
            "v71": True,
            "cwd_modules": [m for m, _ in sources],
            "helper_locations": helper_locations,
            "env_set": env_names,
            "routes_front": front,
            "total_routes": len(routes),
            "callables": found,
        })

    n_before = len(routes)
    inner.add_api_route("/cron/outcome", _cron_v71, methods=["GET", "POST", "HEAD"], include_in_schema=False)
    inner.add_api_route("/cron/outcome/", _cron_v71, methods=["GET", "POST", "HEAD"], include_in_schema=False)
    inner.add_api_route("/__outcome_debug", _debug_v71, methods=["GET"], include_in_schema=False)
    added = len(routes) - n_before
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print(f"[outcome-v71] installed: {added} routes at FRONT, orig handler={'found' if orig else 'MISSING'}, fail-closed key check on")
    return True

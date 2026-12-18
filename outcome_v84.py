"""TVibe V84 - Fix V83 black-circle CSS bug."""
"""V83 injected VC+Unlock right before Back home text."""
"""Back home sits inside a black circular footer, so inject got trapped inside it."""
"""V84: call V83 /pro, extract bad inject, re-insert before Not financial advice with white card style."""
"""Fix 2026-12-18: signature-aware _call, V83 is off so this calls the original"""
"""pro endpoint directly; it takes mint, not (request, mint)."""
import inspect, re
VERSION = "V84"
def install(app, g=None):
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse
    import asyncio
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
        print("[v84] no routes")
        return False
    def _find_all(path):
        out = []
        for r in list(routes):
            if getattr(r, "path", "") == path:
                ep = getattr(r, "endpoint", None)
                if ep is not None:
                    out.append(ep)
        return out
    all_pro = _find_all("/pro")
    old_pro = all_pro[0] if all_pro else None
    print("[v84] found /pro count=" + str(len(all_pro)))
    bad = ("/v84-health",)
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in bad]
    def _call(ep, req, mint):
        if ep is None:
            return None
        try:
            params = inspect.signature(ep).parameters
        except Exception:
            params = {}
        kwargs = {}
        if "mint" in params:
            kwargs["mint"] = mint
        if "request" in params:
            kwargs["request"] = req
        if "req" in params:
            kwargs["req"] = req
        if "token" in params:
            kwargs["token"] = ""
        try:
            if kwargs:
                return ep(**kwargs)
            if len(params) == 0:
                return ep()
            return ep(req)
        except Exception as e:
            print("[v84] old endpoint error: " + type(e).__name__ + ": " + str(e)[:160])
            return {"_err": type(e).__name__ + ": " + str(e)[:120]}
    async def _aw(v):
        if asyncio.iscoroutine(v):
            return await v
        return v
    def _tohtml(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            return body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
        except Exception:
            return None
    async def _health(request: Request):
        return JSONResponse({"status": "ok", "version": VERSION, "v84": True})
    async def _pro_fix(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        m = (qp.get("mint") or "").strip()
        if not m:
            return HTMLResponse("<h3>Need mint</h3>", status_code=400)
        if old_pro is None:
            return HTMLResponse("<h3>PRO not found</h3>", status_code=503)
        raw = _call(old_pro, request, m)
        raw = await _aw(raw)
        if isinstance(raw, dict) and "_err" in raw:
            return HTMLResponse("<h3>PRO error</h3>", status_code=503)
        html_txt = _tohtml(raw)
        if html_txt is None:
            return raw
        if "STABLECOIN - NOT SCORED" in html_txt:
            return HTMLResponse(html_txt, status_code=getattr(raw, "status_code", 200) or 200)
        vc_backed = "Backed by" in html_txt and "VC Backing" in html_txt
        vc_fund = ""
        if vc_backed:
            mm = re.search(r"Backed by ([^<]+)", html_txt)
            if mm:
                vc_fund = mm.group(1).strip()
        unlock_lvl = "unknown"
        unlock_rs = "unknown circulating"
        mm2 = re.search(r"Unlock risk:\s*([^<|]+)\|\s*([^<]+)", html_txt)
        if mm2:
            unlock_lvl = mm2.group(1).strip()
            unlock_rs = mm2.group(2).strip()
        else:
            mm3 = re.search(r"Unlock risk:\s*([^<]+)", html_txt)
            if mm3:
                unlock_lvl = mm3.group(1).strip()
        html_txt = re.sub(r"<div><h3>VC Backing.*?</div>", "", html_txt, flags=re.DOTALL)
        html_txt = re.sub(r"<div><h3>Unlock / Vesting.*?</div>", "", html_txt, flags=re.DOTALL)
        if vc_backed:
            vc_card = "<div style=" + chr(34) + "background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0;color:#111;position:relative;z-index:2;" + chr(34) + "><h3 style=" + chr(34) + "margin:0 0 6px;color:#111;" + chr(34) + ">VC Backing - Info only, does not change grade</h3><p style=" + chr(34) + "margin:0;color:#333;" + chr(34) + ">Backed by <b>" + vc_fund + "</b></p></div>"
        else:
            vc_card = "<div style=" + chr(34) + "background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0;color:#111;position:relative;z-index:2;" + chr(34) + "><h3 style=" + chr(34) + "margin:0 0 6px;color:#111;" + chr(34) + ">VC Backing - Info only, does not change grade</h3><p style=" + chr(34) + "margin:0;color:#333;" + chr(34) + ">No known Tier-1 VC backing</p><p style=" + chr(34) + "margin:6px 0 0;color:#888;font-size:12px;" + chr(34) + ">Not a negative - most meme tokens have none.</p></div>"
        ul_card = "<div style=" + chr(34) + "background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0;color:#111;position:relative;z-index:2;" + chr(34) + "><h3 style=" + chr(34) + "margin:0 0 6px;color:#111;" + chr(34) + ">Unlock / Vesting - Info only, does not change grade</h3><p style=" + chr(34) + "margin:0;color:#333;" + chr(34) + ">Unlock risk: <b>" + unlock_lvl + "</b> | " + unlock_rs + "</p></div>"
        inject = vc_card + ul_card
        if "Not financial advice" in html_txt:
            fixed = html_txt.replace("Not financial advice", inject + "Not financial advice", 1)
        elif "</body>" in html_txt:
            fixed = html_txt.replace("</body>", inject + "</body>", 1)
        else:
            fixed = html_txt + inject
        sc = getattr(raw, "status_code", 200) or 200
        return HTMLResponse(fixed, status_code=sc)
    n0 = len(routes)
    inner.add_api_route("/v84-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_fix, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v84] installed " + str(added) + " routes FIX-CSS")
    return True
__all__ = ["install", "VERSION"]

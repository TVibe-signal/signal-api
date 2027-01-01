"""Outermost guard: /cron/* fails closed, and the ledger records the gated verdict."""
import asyncio
import hmac
import os
from urllib.parse import parse_qs

KEY_NAMES = ("CRON_KEY", "TVIBE_CRON_KEY", "CRON_SECRET", "OUTCOME_KEY", "ADMIN_KEY", "TVIBE_ADMIN_KEY")


def _cron_keys():
    return [v.encode() for v in (os.getenv(n, "").strip() for n in KEY_NAMES) if v]


async def _deny(send, status, error):
    body = ('{"error":"%s"}' % error).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"),
                            (b"cache-control", b"no-store"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


class _Guard:
    def __init__(self, app):
        self.app = app

    def __getattr__(self, name):
        return getattr(self.app, name)

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path", "").startswith("/cron"):
            keys = _cron_keys()
            if not keys:
                return await _deny(send, 503, "cron_disabled_set_CRON_KEY")
            given = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("key", [""])[0]
            given = given or dict(scope.get("headers", [])).get(b"x-cron-key", b"").decode("latin-1")
            if not any(hmac.compare_digest(given.encode(), k) for k in keys):
                return await _deny(send, 401, "unauthorized")
        return await self.app(scope, receive, send)


def gate_records(g):
    """Wrap record_prediction so stored verdicts match what users are shown."""
    original = g.get("record_prediction")
    if original is None:
        raise RuntimeError("record_prediction not found")
    import safety_gate

    async def record_prediction(client, r):
        mint, verdict = r.get("mint"), r.get("verdict")
        if mint and verdict and mint not in safety_gate.MAJORS and float(r.get("price_usd") or 0) > 0:
            hit = await asyncio.to_thread(safety_gate.reason_for, mint)
            if hit:
                code, target, _ = hit
                rank = safety_gate._rank(verdict)
                if rank is not None and rank < target:
                    flags = list(r.get("flags") or [])
                    r = dict(r, verdict=safety_gate._TARGET_NAME.get(target, "caution"),
                             flags=flags + ["gate_capped_from_" + str(verdict)])
        return await original(client, r)

    g["record_prediction"] = record_prediction


def wrap(app, g):
    try:
        gate_records(g)
        print("[hardening] ledger records gated verdict")
    except Exception as exc:  # never lose the cron guard because of the ledger hook
        print(f"[hardening] ledger hook NOT installed: {exc}")
    print(f"[hardening] /cron guard on, key configured={bool(_cron_keys())}")
    return _Guard(app)

"""Outcome labels: ask DexScreener for ONE mint per request, and never label a
batch when any of those requests failed. Also adds shadow rule hybrid_v1."""
import asyncio

import httpx

PREFIX = "https://api.dexscreener.com/latest/dex/tokens/"


class _Resp:
    status_code = 200

    def __init__(self, pairs):
        self._pairs = pairs

    def raise_for_status(self):
        return None

    def json(self):
        return {"pairs": self._pairs}


class PerMintClient:
    """Wraps the real client. Only multi-mint token lookups are changed."""

    def __init__(self, inner, pause=0.25):
        self._inner, self._pause = inner, pause

    def __getattr__(self, name):
        return getattr(self._inner, name)

    async def get(self, url, *args, **kwargs):
        url = str(url)
        if not (url.startswith(PREFIX) and "," in url):
            return await self._inner.get(url, *args, **kwargs)
        pairs, seen = [], set()
        for mint in url[len(PREFIX):].split(","):
            resp = await self._inner.get(PREFIX + mint, *args, **kwargs)
            if resp.status_code != 200:
                raise httpx.HTTPError("dexscreener %s: batch not labelled" % resp.status_code)
            for p in resp.json().get("pairs") or []:
                if p.get("pairAddress") is None or p.get("pairAddress") not in seen:
                    seen.add(p.get("pairAddress"))
                    pairs.append(p)
            await asyncio.sleep(self._pause)
        return _Resp(pairs)


def hybrid_v1(flags, score, liq):
    """Shadow only: avoid from score_35, ok from graded_liq_age, else caution."""
    if score >= 35:
        return "avoid"
    thin = {"very_low_liquidity", "brand_new_pair", "low_liquidity", "very_new_pair"}
    return "caution" if thin & flags else "ok"


def _wrap(fn):
    async def run(client, *args, **kwargs):
        return await fn(PerMintClient(client), *args, **kwargs)
    return run


def install(g):
    for name in ("resolve_due", "_resolve_early_one"):
        if callable(g.get(name)):
            g[name] = _wrap(g[name])
    if isinstance(g.get("SHADOW_RULES"), dict):
        g["SHADOW_RULES"]["hybrid_v1"] = hybrid_v1
    print("[label_fix] per-mint outcome labels + shadow hybrid_v1")

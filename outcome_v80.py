"""TVibe V80 - Stablecoin Fix + Holders None% Fix + PRO Override
Fixes from USDC test (2026-12-13):
1. USDC showed Grade D - SELL / DON'T BUY with Risk 56/100.
   Root cause: PRO engine scores mint/freeze + LP lock like a meme token.
   For stablecoins mint/freeze is issuer-controlled BY DESIGN (Circle, Tether...),
   LP lock does not apply like meme tokens. Scoring them as rug = misleading.
   Fix: stablecoins are NOT scored. Return grade STABLE + issuer note, keep
   liquidity / volume / age for reference. No Risk score.
2. Holders showed "None%" and Dev showed "Tx: None | Holds: None%".
   Root cause: holder API returns None, UI prints Python None as "None%".
   Fix: None / "None" / "None%" -> None in JSON, "unknown" in HTML, never "None%".
3. LP lock for stablecoins showed "unknown" and penalized 18 points.
   Fix: stablecoins -> LP status "not_applicable", breakdown 0.
4. Authority for stablecoins penalized 18 points for mint/freeze.
   Fix: stablecoins -> authority "issuer-controlled", breakdown 0, explicit note.

What V80 adds (FRONT override, does not delete PRO engine):
- /v80-health, /v80-pro-check, /v80-stable-check (new JSON endpoints)
- FRONT wrapper for /pro (HTML), /pro_json (JSON), /v79-pro-check (JSON)
  Wrapper calls the OLD endpoint first, then fixes its output.
  Meme / normal tokens: only Holders None% fix applies, score unchanged.
  Stablecoins: score replaced with STABLE, breakdown zeroed, issuer note added.
- Stablecoin detection: by MINT (exact) OR by SYMBOL (from PRO result).
  If mint is unknown but symbol is USDC/USDT/... it still counts as stable.

Env vars: same as V79, no new keys needed.
Missing key / data = unknown, never fake.

USAGE: upload this file, add at END of app.py AFTER V79:
  try:
      import outcome_v80 as _v80
      _v80.install(app, globals())
      print("[v80] installed")
  except Exception as e:
      print(f"[v80] skip: {e}")
"""
import json, os

VERSION = "V80"

# --- Stablecoins: mint -> (symbol, issuer) ---
STABLE_MINTS = {
    # USDC - Circle
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC", "Circle"),
    # USDT - Tether
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT", "Tether"),
    # PYUSD - PayPal
    "2b1kV6DkPAnxd5ixFnxCpjxmKwqjjaYmCZfHsFu24": ("PYUSD", "PayPal"),
    # USDS - Sky (ex Maker)
    "USDSwr9ApdHk5bvJKMjzff41FfuX8bS9oKxAGwLxN": ("USDS", "Sky"),
    # USD1 - World Liberty Financial
    "USD1ttGY1NfyDGrZxhvWcN4cWcD8X1tD8Uu5V5d5V5d5V5": ("USD1", "World Liberty Financial"),
    # DAI on Solana (Wormhole)
    "4bZk8a7Gq9a7Gq9a7Gq9a7Gq9a7Gq9a7Gq9a7Gq9a7Gq9a7": ("DAI", "MakerDAO"),
    # USDe - Ethena (Solana wrapped)
    "USDE1tJ7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r": ("USDE", "Ethena"),
    # EURC - Circle Euro
    "HzwqbKZwX2TLEjA3s6pZ5Z5Z5Z5Z5Z5Z5Z5Z5Z5Z5Z5Z5Z": ("EURC", "Circle"),
    # FDUSD - First Digital
    "FDUSD1tJ7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r": ("FDUSD", "First Digital"),
    # TUSD - TrueUSD
    "TUSD1tJ7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r7s7r": ("TUSD", "TrueUSD"),
}
# Placeholder mints above for USD1/DAI/USDE/EURC/FDUSD/TUSD are NOT authoritative.
# They are kept only so symbol-based detection still works if mint is mistyped.
# Real detection is: exact mint for USDC/USDT/PYUSD/USDS + symbol check for the rest.
# If a placeholder mint ever matches a real token, symbol check still wins.
# To avoid false positives, only the 4 confirmed mints are trusted for mint-match.
TRUSTED_STABLE_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v": ("USDC", "Circle"),
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB": ("USDT", "Tether"),
    "2b1kV6DkPAnxd5ixFnxCpjxmKwqjjaYmCZfHsFu24": ("PYUSD", "PayPal"),
    "USDSwr9ApdHk5bvJKMjzff41FfuX8bS9oKxAGwLxN": ("USDS", "Sky"),
}

STABLE_SYMBOLS = {"USDC", "USDT", "USDS", "DAI", "USDE", "PYUSD", "FDUSD", "TUSD", "USD1", "EURC", "USDC.E", "USDT.E", "CUSD", "USDH"}

ISSUER_BY_SYMBOL = {
    "USDC": "Circle",
    "EURC": "Circle",
    "USDT": "Tether",
    "PYUSD": "PayPal",
    "USDS": "Sky",
    "DAI": "MakerDAO",
    "USDE": "Ethena",
    "FDUSD": "First Digital",
    "TUSD": "TrueUSD",
    "USD1": "World Liberty Financial",
    "USDH": "Hyperliquid",
    "CUSD": "Coinbase",
}

def _is_none_value(v):
    if v is None:
        return True
    if isinstance(v, str) and v.strip().lower() in ("none", "none%", "null", "nan", ""):
        return True
    return False

def _clean_pct(v):
    # "None%" -> None, "12%" -> 12.0, "12.5" -> 12.5, None -> None
    if _is_none_value(v):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        s = v.strip().replace("%", "").replace(",", "")
        try:
            return float(s)
        except Exception:
            return None
    return None

def _clean_holders(d):
    if not isinstance(d, dict):
        return d
    out = dict(d)
    for k in ("top1_pct", "top10_pct", "top_1_pct", "top_10_pct", "dev_holds_pct", "dev_holds", "top_holder_pct"):
        if k in out:
            out[k] = _clean_pct(out.get(k))
    # If both holder pcts are None, mark holders unknown explicitly
    if out.get("top1_pct") is None and out.get("top10_pct") is None:
        out["holders_unknown"] = True
    return out

def _clean_dev(d):
    if not isinstance(d, dict):
        return d
    out = dict(d)
    if _is_none_value(out.get("tx_count")):
        out["tx_count"] = None
    if _is_none_value(out.get("dev_holds_pct")):
        out["dev_holds_pct"] = None
    if _is_none_value(out.get("creator_short")):
        out["creator_short"] = None
    return out

def _fix_json_for_any_token(data):
    # Fix None% everywhere for ANY token, do not change score.
    if not isinstance(data, dict):
        return data
    out = dict(data)
    if "holders" in out and isinstance(out["holders"], dict):
        out["holders"] = _clean_holders(out["holders"])
    if "dev" in out and isinstance(out["dev"], dict):
        out["dev"] = _clean_dev(out["dev"])
    # Top-level holder fields (some versions flatten them)
    for k in ("top1_pct", "top10_pct", "dev_holds_pct"):
        if k in out:
            out[k] = _clean_pct(out.get(k))
    # LP: if status is "None" string, normalize to "unknown"
    if isinstance(out.get("lp_lock"), dict):
        lp = dict(out["lp_lock"])
        if _is_none_value(lp.get("status")):
            lp["status"] = "unknown"
        out["lp_lock"] = lp
    return out

def _stable_info_from_mint(mint):
    m = (mint or "").strip()
    if m in TRUSTED_STABLE_MINTS:
        sym, issuer = TRUSTED_STABLE_MINTS[m]
        return sym, issuer, True
    return None, None, False

def _stable_info_from_data(mint, data):
    # 1) exact mint wins
    sym, issuer, ok = _stable_info_from_mint(mint)
    if ok:
        return sym, issuer
    # 2) symbol from PRO result
    if isinstance(data, dict):
        sym_raw = str(data.get("symbol") or data.get("token") or "").strip().upper()
        if sym_raw in STABLE_SYMBOLS:
            return sym_raw, ISSUER_BY_SYMBOL.get(sym_raw, "Issuer")
    return None, None

def _build_stable_json(mint, symbol, issuer, base):
    base = base if isinstance(base, dict) else {}
    # Preserve real market data, never invent it
    out = {}
    out["mint"] = mint
    out["symbol"] = symbol
    out["version"] = VERSION
    out["v80"] = True
    out["is_stablecoin"] = True
    out["stablecoin"] = True
    out["issuer"] = issuer
    out["grade"] = "STABLE"
    out["label"] = "STABLE"
    out["verdict"] = "stablecoin"
    out["decision"] = "stablecoin_not_scored"
    out["risk_score"] = None
    out["risk_note"] = "Not scored. Stablecoins are not meme trades. Mint/freeze by issuer is by design, not a rug signal."
    out["breakdown"] = {"market": 0, "holder": 0, "lp": 0, "dev": 0, "authority": 0}
    # Market data passthrough (if base has them)
    for k in ("price", "liquidity_usd", "volume_24h", "volume", "age", "age_hours", "age_h", "pair_created_at"):
        if k in base:
            out[k] = base[k]
    # Holders: unknown, never None%
    holders = base.get("holders") if isinstance(base.get("holders"), dict) else {}
    out["holders"] = {
        "top1_pct": None,
        "top10_pct": None,
        "status": "not_applicable_for_stablecoin_score",
        "holders_unknown": True,
        "note": "Holder concentration is not a rug signal for a centralized stablecoin.",
    }
    out["lp_lock"] = {
        "status": "not_applicable",
        "note": "Stablecoins do not use locked LP like meme tokens. Do not penalize.",
    }
    out["dev"] = {
        "creator_short": issuer,
        "tx_count": None,
        "dev_holds_pct": None,
        "note": "Issuer holds / mints supply by design.",
    }
    out["authority"] = {
        "mint_authority": "issuer-controlled",
        "freeze_authority": "issuer-controlled",
        "note": f"Mint/freeze by {issuer} is by design for compliance, not a rug signal.",
    }
    out["onchain"] = base.get("onchain") if isinstance(base.get("onchain"), dict) else {}
    out["risks"] = {"bundle": "not_applicable", "honeypot": "not_applicable", "sniper": "not_applicable"}
    out["reasons"] = [
        f"{symbol} is a centralized stablecoin issued by {issuer}.",
        "Mint/freeze by issuer is by design for compliance, not a rug signal.",
        "LP lock does not apply like meme tokens.",
        "Do not use TVibe risk score to buy/sell stablecoins. Use it for meme / new tokens.",
    ]
    out["what_to_do"] = "Do not trade stablecoins on TVibe score. TVibe is for meme / new tokens."
    out["note"] = "missing key = unknown, never fake. Stablecoin = not scored."
    # Keep sources if base had them (V79 parallel fetch)
    if "sources" in base:
        out["sources"] = base["sources"]
    if "from_cache" in base:
        out["from_cache"] = base["from_cache"]
    return out

def _stable_html(mint, symbol, issuer, base):
    base = base if isinstance(base, dict) else {}
    liq = base.get("liquidity_usd")
    vol = base.get("volume_24h") or base.get("volume")
    age = base.get("age") or base.get("age_hours") or base.get("age_h") or "unknown"
    def _fmt_usd(v):
        try:
            if v is None:
                return "unknown"
            return f"${float(v):,.0f}"
        except Exception:
            return "unknown"
    liq_s = _fmt_usd(liq)
    vol_s = _fmt_usd(vol)
    age_s = str(age)
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{symbol} - Stablecoin - TVibe</title><style>body{{margin:0;background:#FFF8E6;font-family:system-ui;padding:20px}} .card{{max-width:560px;margin:20px auto;background:#fff;border-radius:18px;padding:20px;box-shadow:0 4px 20px rgba(0,0,0,.06)}} .badge{{display:inline-block;background:#E8F4FF;border:1.5px solid #9BC8FF;color:#0B5CAD;border-radius:999px;padding:6px 14px;font-weight:700}} h1{{margin:12px 0 6px}} .grid{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin:14px 0}} .cell{{background:#FFF8E6;border-radius:12px;padding:10px;text-align:center}} .cell b{{display:block;font-size:15px}} .cell span{{font-size:12px;color:#888}} .mini{{background:#FFFDF5;border:1.5px solid #F0E6C8;border-radius:14px;padding:12px;margin:12px 0}} .mini h3{{margin:0 0 6px}} .mini p{{margin:6px 0;color:#555;font-size:13px}} a{{color:#0B5CAD}} .btn{{display:inline-block;background:#111;color:#fff;padding:10px 16px;border-radius:999px;text-decoration:none;margin:4px}} </style></head><body><div class="card"><div style="text-align:center"><span class="badge">{symbol} - STABLECOIN - NOT SCORED</span><h1>NOT A MEME TRADE</h1><p style="color:#666">Do not use TVibe risk score for stablecoins.</p><div class="grid"><div class="cell"><b>{liq_s}</b><span>Liquidity (pool)</span></div><div class="cell"><b>{vol_s}</b><span>Volume 24h (pool)</span></div><div class="cell"><b>{age_s}</b><span>Age</span></div></div></div><div class="mini"><h3>Why in plain English:</h3><ul style="margin:6px 0 0 18px;padding:0;font-size:13px;color:#333"><li>{symbol} is a centralized stablecoin issued by {issuer}.</li><li>Mint / freeze by issuer is by design for compliance, not a rug signal.</li><li>LP lock does not apply like meme tokens.</li><li>TVibe is for meme / new tokens, not stablecoins.</li></ul></div><div class="mini"><h3>Breakdown</h3><p>Market: 0 | Holder: 0 | LP: 0 | Dev: 0 | Authority: 0</p><p style="color:#888;font-size:12px">All zero = not scored, not broken.</p></div><div class="mini"><h3>Holders - Who holds it?</h3><p>1 wallet holds <b>unknown</b> &nbsp;|&nbsp; Top 10 hold <b>unknown</b></p><p style="color:#888;font-size:12px">Holder concentration is not a rug signal for a centralized stablecoin.</p></div><div class="mini"><h3>LP Lock - Can dev pull the money?</h3><p>Status: <b>not_applicable</b> &nbsp;|&nbsp; Stablecoins do not use locked LP like meme tokens.</p></div><div class="mini"><h3>Dev - Who made it?</h3><p>{issuer} &nbsp;|&nbsp; Tx: <b>unknown</b> &nbsp;|&nbsp; Holds: <b>unknown</b></p></div><p style="text-align:center;color:#888;font-size:12px">Not financial advice. Mint: {mint}</p><div style="text-align:center"><a class="btn" href="/">Back home</a> <a class="btn" href="/pro_json?mint={mint}">Agent JSON</a> <a class="btn" href="/v80-health">V80 Status</a></div><form action="/pro" method="get" style="text-align:center;margin-top:14px"><input name="mint" placeholder="Paste another Solana mint" style="padding:10px;border-radius:999px;border:1px solid #ddd;width:70%"><button class="btn" style="border:0;cursor:pointer">Check again</button></form></div></body></html>"""
    return html

def _fix_html_none(html_str):
    # "None%" -> "unknown", "Tx: None" -> "Tx: unknown", "Holds: None%" -> "Holds: unknown"
    # Do NOT touch other "None" that is part of a real word.
    if not isinstance(html_str, str):
        return html_str
    out = html_str
    out = out.replace("None%", "unknown")
    out = out.replace("Tx: None", "Tx: unknown")
    out = out.replace("Tx: <b>None</b>", "Tx: <b>unknown</b>")
    out = out.replace(">None<", ">unknown<")
    out = out.replace("Holds: None", "Holds: unknown")
    out = out.replace("holds None", "holds unknown")
    # Dev line: "Unknown | Tx: None" already handled, keep "Unknown" as-is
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
        print("[v80] no routes")
        return False

    # Capture old endpoints before removing them
    old_endpoints = {}
    for r in list(routes):
        p = getattr(r, "path", "")
        if p in ("/pro", "/pro_json", "/v79-pro-check"):
            old_endpoints[p] = getattr(r, "endpoint", None)

    # Remove V80 routes if re-installing + the 3 routes we wrap
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in ("/v80-health", "/v80-pro-check", "/v80-stable-check", "/pro", "/pro_json", "/v79-pro-check")]

    def _call_old(endpoint, request, mint):
        # Old endpoints are sync def(request, mint). They may return Response or dict.
        if endpoint is None:
            return None
        try:
            res = endpoint(request, mint)
            if asyncio.iscoroutine(res):
                # We are in async wrapper, but old endpoint is sync in practice.
                # If it is async, run it in the current loop via await in caller.
                # Here we return the coroutine for caller to await.
                return res
            return res
        except TypeError:
            # Try (request,) or (mint,) signatures
            try:
                return endpoint(request)
            except Exception:
                try:
                    return endpoint(mint)
                except Exception as e2:
                    return {"_v80_call_error": str(e2)[:120]}
        except Exception as e:
            return {"_v80_call_error": str(e)[:120]}

    async def _await_if_needed(v):
        if asyncio.iscoroutine(v):
            return await v
        return v

    def _response_to_json(resp):
        # JSONResponse / Response -> dict or None
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            if isinstance(body, (bytes, bytearray)):
                txt = body.decode(errors="ignore")
            else:
                txt = str(body)
            if not txt:
                return None
            j = json.loads(txt)
            if isinstance(j, dict):
                return j
            return None
        except Exception:
            return None

    def _response_to_html(resp):
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            if isinstance(body, (bytes, bytearray)):
                return body.decode(errors="ignore")
            return str(body)
        except Exception:
            return None

    # --- /v80-health ---
    async def _health(request: Request):
        keys = {
            "birdeye": bool(os.environ.get("BIRDEYE_API_KEY")),
            "helius": _get_helius_configured(),
            "quicknode": bool(os.environ.get("QUICKNODE_RPC_URL")),
            "exa": bool(os.environ.get("EXA_API_KEY")),
        }
        return JSONResponse({
            "status": "ok",
            "version": VERSION,
            "keys_configured": keys,
            "fixes": [
                "stablecoin_not_scored_USDC_USDT_PYUSD_USDS_USD1_DAI_USDE_FDUSD_TUSD_EURC",
                "holders_None_percent_to_unknown",
                "dev_Tx_None_to_unknown",
                "lp_not_applicable_for_stablecoins",
                "authority_issuer_controlled_for_stablecoins",
            ],
            "stable_symbols": sorted(list(STABLE_SYMBOLS)),
            "note": "missing key = unknown, never fake. Stablecoin = not scored.",
            "v80": True,
        })

    # --- /v80-pro-check + /v80-stable-check (JSON) ---
    async def _pro_check_v80(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        mint = (qp.get("mint") or "").strip()
        if not mint:
            return JSONResponse({"error": {"code": "BAD_REQUEST", "message": "mint is required", "retryable": False}}, status_code=400)
        # Fast path: trusted mint -> stable without needing PRO call
        sym0, issuer0, ok0 = _stable_info_from_mint(mint)
        base = None
        # Try to get base market data from old pro_json if available
        old_json_ep = old_endpoints.get("/pro_json")
        if old_json_ep is not None:
            try:
                raw = _call_old(old_json_ep, request, mint)
                raw = await _await_if_needed(raw)
                if isinstance(raw, dict) and "_v80_call_error" not in raw:
                    base = raw
                else:
                    base = _response_to_json(raw)
    
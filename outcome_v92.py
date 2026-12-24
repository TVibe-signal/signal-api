# TVibe V97 dynamic share preview + measured-proof wording + best-pair transparency. Plain-English result layer + ASGI intercept.
# Rename this file to outcome_v92.py on GitHub for install compatibility.
# Install AFTER outcome_v91:
#     import outcome_v92
#     outcome_v92.install(app)
import html
import inspect
import json
import re
import time
import urllib.parse
from datetime import datetime, timezone

VERSION = "V97"

# V95 measurement: counts only, no IP/user data. Unknown names ignored.
_EVENTS = {
    "landing_view": 0,
    "pro_view": 0,
    "copy_summary": 0,
    "share_x": 0,
    "example_click": 0,
    "invalid_mint": 0,
}
_EVENTS_BY_REF = {}
_RESULT_CACHE = {}


def _event(name):
    if name in _EVENTS:
        _EVENTS[name] += 1


def _clean_ref(value):
    cleaned = re.sub(r"[^a-z0-9_-]", "", str(value or "").strip().lower())[:32]
    return cleaned or "direct"


def _event_ref(name, ref):
    if name not in ("landing_view", "pro_view"):
        return
    cleaned = _clean_ref(ref)
    if cleaned not in _EVENTS_BY_REF and len(_EVENTS_BY_REF) >= 50:
        cleaned = "other"
    bucket = _EVENTS_BY_REF.setdefault(cleaned, {})
    bucket[name] = bucket.get(name, 0) + 1


def _cache_get(mint):
    entry = _RESULT_CACHE.get(mint)
    if entry is None:
        return None
    expires_at, data, status = entry
    if expires_at <= time.time():
        _RESULT_CACHE.pop(mint, None)
        return None
    return dict(data), status


def _cache_put(mint, data, status):
    now = time.time()
    for key in [k for k, v in _RESULT_CACHE.items() if v[0] <= now]:
        _RESULT_CACHE.pop(key, None)
    _RESULT_CACHE.pop(mint, None)
    _RESULT_CACHE[mint] = (now + 120, dict(data), status)
    while len(_RESULT_CACHE) > 200:
        _RESULT_CACHE.pop(next(iter(_RESULT_CACHE)), None)


def _valid_mint(mint):
    return bool(mint and re.fullmatch(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$", str(mint).strip()))


def _num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except Exception:
        return None


def _d(v):
    return v if isinstance(v, dict) else {}


def _is_stable(data):
    return bool(
        data.get("is_stablecoin")
        or data.get("stablecoin")
        or str(data.get("verdict") or "").lower() == "stablecoin"
        or str(data.get("grade") or "").upper() == "STABLE"
    )


def _esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def _pair_line(data):
    dex = (
        data.get("dex")
        or _d(data.get("lp_lock")).get("dex")
        or _d(data.get("dexscreener")).get("dex")
        or _d(data.get("dexscreener")).get("dex_id")
    )
    pair_count = _d(data.get("dexscreener")).get("pair_count")
    if dex:
        text = "Checked pair: " + str(dex) + "."
    else:
        text = "Checked pair DEX is unknown."
    pair_count_num = _num(pair_count)
    if pair_count_num is not None:
        text += " DexScreener sees " + format(pair_count_num, ".0f") + " pairs."
    elif pair_count:
        text += " DexScreener sees " + str(pair_count) + " pairs."
    dex_best_liq = _num(_d(data.get("dexscreener")).get("liquidity_usd"))
    checked_liq = _num(data.get("liquidity_usd"))
    if dex_best_liq is not None and (checked_liq is None or dex_best_liq > checked_liq * 1.2 or dex_best_liq < checked_liq * 0.8):
        text += " DexScreener best-pair liquidity is " + _money(dex_best_liq) + "."
    text += " The score uses this checked pair; a different pair can move the score."
    return text


def _money(v):
    n = _num(v)
    if n is None:
        return "Unknown"
    if abs(n) >= 1000000:
        return "$" + format(n / 1000000, ".2f").rstrip("0").rstrip(".") + "M"
    return "$" + format(n, ",.0f")


def _pct(v):
    n = _num(v)
    return "Unknown" if n is None else format(n, ".2f").rstrip("0").rstrip(".") + "%"


def _ratio_text(v):
    n = _num(v)
    if n is None:
        return "Unknown"
    if n < 10:
        return format(n, ".1f").rstrip("0").rstrip(".")
    return format(n, ".0f")


def _age(v):
    n = _num(v)
    if n is None:
        return "Unknown"
    if n < 48:
        return format(n, ".1f").rstrip("0").rstrip(".") + "h"
    days = n / 24
    if days >= 730:
        return format(days / 365, ".1f").rstrip("0").rstrip(".") + "y"
    if days >= 90:
        return format(days, ".0f") + "d"
    return format(days, ".1f").rstrip("0").rstrip(".") + "d"


def _status_from_points(points):
    n = _num(points)
    if n is None:
        return "Unknown"
    if n <= 0:
        return "OK"
    if n <= 11:
        return "Watch"
    return "Danger"


def _holder_view(data):
    legacy = _d(data.get("holders"))
    onchain = _d(data.get("holders_onchain"))
    unified = _d(data.get("holders_unified")) or _d(onchain.get("unified"))
    wallet_top1 = _num(legacy.get("top1_pct"))
    if wallet_top1 is None:
        wallet_top1 = _num(unified.get("legacy_top1_pct"))
    wallet_top10 = _num(legacy.get("top10_pct"))
    if wallet_top10 is None:
        wallet_top10 = _num(unified.get("legacy_top10_pct"))
    raw_top1 = _num(unified.get("top1_pct"))
    if raw_top1 is None:
        raw_top1 = _num(onchain.get("canonical_top1_pct"))
    if raw_top1 is None:
        raw_top1 = _num(onchain.get("top1_pct"))
    raw_top10 = _num(unified.get("top10_pct"))
    if raw_top10 is None:
        raw_top10 = _num(onchain.get("top10_pct"))
    pool_pct = _num(legacy.get("pool_pct"))
    burned_pct = _num(legacy.get("burned_pct"))
    raw_looks_like_pool = (
        raw_top1 is not None and pool_pct is not None and abs(raw_top1 - pool_pct) <= 2
    )
    conflict = (
        wallet_top1 is not None and raw_top1 is not None
        and abs(raw_top1 - wallet_top1) >= 5 and not raw_looks_like_pool
    )
    if conflict:
        status = "Unknown"
        plain = (
            "Largest wallet view is " + _pct(wallet_top1) +
            ", but the largest raw on-chain account is " + _pct(raw_top1) +
            ". We cannot tell yet if that account is a pool or a person, "
            "so whale risk is not treated as zero."
        )
    elif wallet_top1 is not None:
        status = "Danger" if wallet_top1 >= 20 else ("Watch" if wallet_top1 >= 10 else "OK")
        plain = (
            "Largest wallet holds " + _pct(wallet_top1) +
            "; top 10 wallets hold " + _pct(wallet_top10) + "."
        )
        if raw_looks_like_pool:
            plain += " The largest raw account matches the pool share and is excluded."
    elif raw_top1 is not None:
        status = "Unknown"
        plain = (
            "Largest raw account holds " + _pct(raw_top1) +
            ", but it has not been classified as pool, burn or wallet."
        )
    else:
        status = "Unknown"
        plain = "Holder data is missing, so whale risk cannot be judged."
    return {
        "status": status,
        "plain": plain,
        "wallet_top1_pct": wallet_top1,
        "wallet_top10_pct": wallet_top10,
        "raw_top1_pct": raw_top1,
        "raw_top10_pct": raw_top10,
        "pool_pct": pool_pct,
        "burned_pct": burned_pct,
        "conflict": conflict,
    }


def _headline(data):
    verdict = str(data.get("verdict") or "").lower()
    action = str(data.get("action") or "").lower()
    label = str(data.get("label") or "").upper()
    risk = _num(data.get("risk_score"))
    status = str(data.get("status") or "").lower()
    if _is_stable(data):
        return {
            "headline": "STABLECOIN - NOT SCORED",
            "tone": "stable",
            "if_not_bought": "This is a dollar stablecoin, not a meme trade.",
            "if_holding": "Mint and freeze controls belong to the issuer by design.",
        }
    if verdict in ("unverified", "unknown") or status in ("source_error", "error") or data.get("error"):
        return {
            "headline": "CANNOT JUDGE YET",
            "tone": "unknown",
            "if_not_bought": "Wait. Key market data is missing or the source is busy.",
            "if_holding": "Do not add until a fresh check succeeds.",
        }
    if verdict == "avoid" or action in ("avoid", "sell", "exit") or label in ("DON'T BUY", "SELL") or (risk is not None and risk >= 60):
        return {
            "headline": "DON'T BUY",
            "tone": "danger",
            "if_not_bought": "Skip this setup. The risk checks are too weak.",
            "if_holding": "Consider exiting and do not add. This is separate from the buy decision.",
        }
    if verdict == "caution" or action == "review" or label == "HOLD-BUY" or (risk is not None and risk >= 35):
        return {
            "headline": "WAIT - NOT CLEAN",
            "tone": "watch",
            "if_not_bought": "Do not rush in. Wait for cleaner data or use only size you can lose.",
            "if_holding": "Do not add. Reduce size if this position is too big to lose.",
        }
    return {
        "headline": "NO HARD FAIL FOUND",
        "tone": "ok",
        "if_not_bought": "No hard fail was found. This is not a buy signal.",
        "if_holding": "Keep checking liquidity and holders. Conditions can change fast.",
    }


def _check_rows(data):
    breakdown = _d(data.get("breakdown"))
    holder = _holder_view(data)
    liq = _num(data.get("liquidity_usd"))
    vol = _num(data.get("volume_24h"))
    age = _num(data.get("age_h"))
    ratio = (vol / liq) if (vol is not None and liq not in (None, 0)) else None
    if age is None:
        market_plain = "Checked-pair liquidity " + _money(liq) + ", checked-pair volume " + _money(vol) + ". Age data is unavailable."
    else:
        market_plain = "Age " + _age(age) + ", checked-pair liquidity " + _money(liq) + ", checked-pair volume " + _money(vol) + "."
    if ratio is not None:
        market_plain += " Checked-pair volume is " + _ratio_text(ratio) + "x checked-pair liquidity."
    if age is not None and age < 3:
        market_plain += " Very new tokens can change or vanish fast."

    lp = _d(data.get("lp_lock"))
    lp_status_raw = str(lp.get("status") or "unknown").lower()
    lp_points = _num(breakdown.get("lp"))
    if lp_status_raw in ("locked", "burned", "verified"):
        lp_status = "OK"
        lp_plain = "Liquidity lock is verified"
        if _num(lp.get("pct_locked")) is not None:
            lp_plain += " at " + _pct(lp.get("pct_locked"))
        lp_plain += "."
    elif lp_status_raw in ("unlocked", "not_locked"):
        lp_status = "Danger"
        lp_plain = "Liquidity is not locked. It can be pulled."
    else:
        lp_status = "Unverified"
        dex = lp.get("dex") or "this DEX"
        lp_plain = (
            "Lock cannot be verified on " + str(dex) + " yet. "
            "That does not prove it is unlocked, but assume liquidity can be pulled."
        )

    dev = _d(data.get("dev"))
    creator = dev.get("creator")
    dev_holds = _num(dev.get("dev_holds_pct"))
    if creator:
        dev_status = "Danger" if (dev_holds is not None and dev_holds >= 10) else "Watch"
        dev_plain = "Creator found. Creator holds " + _pct(dev_holds) + "."
    else:
        dev_status = "Unknown"
        dev_plain = (
            "Creator not identified, so creator holdings are unknown. "
            "Unknown adds caution points; it does not prove the creator is bad."
        )

    onchain = _d(data.get("onchain"))
    mint_auth = onchain.get("mint_authority")
    freeze_auth = onchain.get("freeze_authority")
    authority_checked = (
        onchain.get("available") is True
        or onchain.get("renounced") is True
        or "mint_authority" in onchain
        or "freeze_authority" in onchain
    )
    if not authority_checked or onchain.get("available") is False:
        auth_status = "Unknown"
        auth_plain = "Mint and freeze controls could not be checked."
    elif mint_auth or freeze_auth:
        auth_status = "Danger"
        parts = []
        if mint_auth:
            parts.append("new tokens can still be minted")
        if freeze_auth:
            parts.append("wallets can still be frozen")
        auth_plain = "Control risk: " + " and ".join(parts) + "."
    else:
        auth_status = "OK"
        auth_plain = "Mint and freeze authority are renounced."

    rows = [
        {
            "key": "market",
            "name": "Market heat",
            "question": "Is it too new or overheated?",
            "status": _status_from_points(breakdown.get("market")),
            "points": _num(breakdown.get("market")),
            "plain": market_plain,
        },
        {
            "key": "holders",
            "name": "Whale control",
            "question": "Can one wallet dump on you?",
            "status": holder["status"],
            "points": _num(breakdown.get("holder")),
            "plain": holder["plain"],
            "conflict": holder["conflict"],
        },
        {
            "key": "liquidity",
            "name": "Liquidity lock",
            "question": "Can the liquidity be pulled?",
            "status": lp_status,
            "points": lp_points,
            "plain": lp_plain,
        },
        {
            "key": "creator",
            "name": "Creator",
            "question": "Who made it and how much do they hold?",
            "status": dev_status,
            "points": _num(breakdown.get("dev")),
            "plain": dev_plain,
        },
        {
            "key": "controls",
            "name": "Mint / freeze controls",
            "question": "Can the team mint more or freeze wallets?",
            "status": auth_status,
            "points": _num(breakdown.get("authority")),
            "plain": auth_plain,
        },
    ]
    return rows, holder


def _reasons(data, rows, holder):
    out = []
    flags = [str(x).lower() for x in (data.get("flags") or [])]
    liq = _num(data.get("liquidity_usd"))
    vol = _num(data.get("volume_24h"))
    age = _num(data.get("age_h"))
    ratio = (vol / liq) if (vol is not None and liq not in (None, 0)) else None
    if age is not None and age < 3:
        out.append("Only " + _age(age) + " old, so there is almost no track record.")
    if liq is not None and liq < 25000:
        out.append("Checked-pair liquidity is only " + _money(liq) + ", so exits can move price hard.")
    if ratio is not None and ratio >= 10:
        out.append("Checked-pair volume is " + _ratio_text(ratio) + "x checked-pair liquidity, which can mean wash trading or extreme churn.")
    if holder.get("conflict"):
        out.append("Holder sources conflict, so whale risk is unknown, not zero.")
    if "lp_unverified_dex" in flags or "lp_unverified" in flags:
        out.append("Liquidity lock is unverified, so assume it can be pulled.")
    if "dev_unknown" in flags:
        out.append("Creator is unknown, so creator holdings cannot be checked.")
    wallet_top1 = _num(holder.get("wallet_top1_pct"))
    if wallet_top1 is not None and wallet_top1 >= 10:
        out.append("Largest wallet holds " + _pct(wallet_top1) + ", so one seller can move price.")
    if "honeypot" in flags:
        out.append("Sellability risk was flagged.")
    if "mint_authority" in flags:
        out.append("Mint authority is still active.")
    if "freeze_authority" in flags:
        out.append("Freeze authority is still active.")
    if not out:
        why = str(data.get("why") or "").strip()
        if why:
            out.append(why)
    clean = []
    for item in out:
        if item not in clean:
            clean.append(item)
    return clean[:4]


def _unknowns(data, holder):
    out = []
    dq = _d(data.get("data_quality"))
    missing = dq.get("missing") or []
    if isinstance(missing, list):
        for item in missing:
            out.append("Missing data: " + str(item).replace("_", " ") + ".")
    if holder.get("conflict"):
        out.append("Largest raw holder account is not classified yet.")
    dev = _d(data.get("dev"))
    if not dev.get("creator"):
        out.append("Creator identity and holdings.")
    lp = _d(data.get("lp_lock"))
    if str(lp.get("status") or "").lower() not in ("locked", "burned", "verified"):
        out.append("Liquidity lock status.")
    jup = _d(data.get("jupiter_quote"))
    if jup.get("tradable") is True:
        out.append("Real exit cost for your position size. The route test uses a tiny quote.")
    clean = []
    for item in out:
        if item not in clean:
            clean.append(item)
    return clean[:5]


def _confidence(data, holder, unknowns):
    base = str(data.get("confidence") or "unknown").lower()
    if holder.get("conflict"):
        return "low", "Holder sources conflict."
    if base == "high" and unknowns:
        return "medium", "Some checks are still unknown."
    if base in ("high", "medium", "low"):
        return base, ""
    return "unknown", "Confidence was not provided by the engine."


def plain_summary(data):
    if not isinstance(data, dict):
        data = {}
    head = _headline(data)
    if _is_stable(data):
        issuer = data.get("issuer") or "the issuer"
        return {
            "headline": head["headline"],
            "tone": head["tone"],
            "scored": False,
            "if_not_bought": head["if_not_bought"],
            "if_holding": head["if_holding"],
            "top_reasons": [
                "Issued by " + str(issuer) + ". Mint and freeze controls are issuer-managed by design.",
                "TVibe does not score stablecoins with meme-token rug checks.",
            ],
            "checks": [],
            "unknowns": [],
            "confidence": "high",
            "confidence_note": "Stablecoin identity matched by exact mint.",
            "holder_conflict": False,
            "risk_score_note": "Not scored. Issuer and reserve risk are not assessed here.",
        }
    rows, holder = _check_rows(data)
    unknowns = _unknowns(data, holder)
    confidence, confidence_note = _confidence(data, holder, unknowns)
    return {
        "headline": head["headline"],
        "tone": head["tone"],
        "scored": True,
        "if_not_bought": head["if_not_bought"],
        "if_holding": head["if_holding"],
        "top_reasons": _reasons(data, rows, holder),
        "checks": rows,
        "unknowns": unknowns,
        "confidence": confidence,
        "confidence_note": confidence_note,
        "holder_conflict": bool(holder.get("conflict")),
        "risk_score_note": "Risk score ranks danger. It is not a probability.",
    }


def _exit_plain(data):
    jup = _d(data.get("jupiter_quote"))
    impact = _num(jup.get("price_impact_pct"))
    if jup.get("tradable") is True:
        text = "A sell route was found on Jupiter for a tiny test quote."
        if impact is not None:
            text += (
                " Quoted price impact: " + _pct(impact) + ". "
                "That does not prove a larger position can exit at the same cost."
            )
        else:
            text += " Exit cost is still unknown because price impact is missing."
        if impact is not None and impact >= 10:
            return "Danger", text
        return "Watch", text
    if jup.get("tradable") is False:
        return "Danger", "No Jupiter sell route was found. Treat exit as unsafe until proven otherwise."
    return "Unknown", "Sell route could not be checked."


def _outside_plain(data):
    rug = _d(data.get("rugcheck"))
    dex = _d(data.get("dexscreener"))
    if rug.get("status") == "ok":
        score = _num(rug.get("score"))
        score_text = str(rug.get("score")) if score is None else format(score, ".10f").rstrip("0").rstrip(".")
        risk_count = _num(rug.get("risk_count", 0))
        risk_count_text = str(rug.get("risk_count", 0)) if risk_count is None else format(risk_count, ".10f").rstrip("0").rstrip(".")
        risk_word = "risk" if risk_count == 1 else "risks"
        text = (
            "RugCheck score " + score_text +
            " with " + risk_count_text + " listed " + risk_word + ". " +
            "That score uses different rules, so it can disagree with TVibe."
        )
        status = "Watch"
    else:
        text = "RugCheck has no usable result yet."
        status = "Unknown"
    pair_count = _num(dex.get("pair_count"))
    if pair_count is not None:
        text += " DexScreener sees " + format(pair_count, ".0f") + " pairs."
    return status, text


def _advanced_plain(data):
    risks = _d(data.get("risks"))
    labels = {
        "bundle": "Many wallets controlled by one person",
        "honeypot": "Cannot sell",
        "sniper": "Bots bought first",
    }
    out = []
    for key, label in labels.items():
        if key in risks:
            out.append(label + ": " + str(risks.get(key)))
    return out


_CSS = (
    "*{box-sizing:border-box}"
    "body{margin:0;background:#f6f1e7;color:#171717;font-family:system-ui,-apple-system,Segoe UI,sans-serif}"
    "main{max-width:760px;margin:0 auto;padding:18px 14px 36px}"
    ".brand{text-align:center;letter-spacing:.14em;font-size:12px;color:#6b6252;margin:4px 0 12px}"
    ".card{background:#fffdf7;border:1px solid #eadfc8;border-radius:18px;padding:18px;margin:12px 0;box-shadow:0 2px 10px rgba(80,60,20,.05)}"
    ".token{text-align:center;color:#6b6252;font-size:13px}"
    ".hero{text-align:center}.hero h1{font-size:40px;line-height:1.05;margin:10px 0}"
    ".hero.danger h1{color:#b42318}.hero.watch h1{color:#9a6700}.hero.ok h1{color:#067647}"
    ".hero.unknown h1,.hero.stable h1{color:#344054}"
    ".metrics{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:16px}"
    ".metric{background:#fbf3df;border-radius:12px;padding:10px 6px;text-align:center}"
    ".metric b{display:block;font-size:16px}.metric span{font-size:11px;color:#6b6252}"
    ".answers{display:grid;grid-template-columns:1fr 1fr;gap:10px}"
    ".answer{background:#fff;border:1px solid #eadfc8;border-radius:14px;padding:13px}"
    ".answer h2,.card>h2{font-size:18px;margin:0 0 8px}"
    "p{line-height:1.5}.muted{color:#6b6252;font-size:13px}"
    "ul{padding-left:20px;line-height:1.55}"
    ".check{border-top:1px solid #eee2cb;padding:14px 0}.check:first-of-type{border-top:0}"
    ".check-head{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}"
    ".check h3{margin:0;font-size:17px}.question{margin:3px 0 0;color:#6b6252;font-size:13px}"
    ".pill{border-radius:999px;padding:5px 10px;font-size:12px;font-weight:800;white-space:nowrap}"
    ".pill.ok{background:#dcfae6;color:#067647}.pill.watch{background:#fef0c7;color:#93370d}"
    ".pill.danger{background:#fee4e2;color:#b42318}.pill.unknown,.pill.unverified{background:#eaecf0;color:#344054}"
    ".points{display:inline-block;margin-right:8px;color:#6b6252;font-size:12px}"
    ".points.warn{color:#b42318;font-weight:700}"
    "details{margin-top:12px}summary{cursor:pointer;font-weight:800;padding:8px 0}"
    "code{background:#f2ead8;padding:2px 5px;border-radius:5px}"
    "button{border:1px solid #d8c9a8;background:#fff;border-radius:999px;padding:5px 10px;cursor:pointer}"
    ".check-form{display:flex;gap:8px;margin:18px 0 10px;text-align:left}"
    ".check-form input[type=text]{flex:1;min-width:0;width:100%;border:1px solid #d8c9a8;border-radius:12px;background:#fff;padding:14px;font-size:16px;color:#171717}"
    ".primary-button{display:inline-block;border:1px solid #9a6700;background:#9a6700;color:#fff;border-radius:12px;padding:14px 18px;font-size:16px;font-weight:800;cursor:pointer;text-decoration:none;text-align:center}"
    ".example-links{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin:10px 0 4px}"
    ".example-links a{border:1px solid #d8c9a8;background:#fff;border-radius:999px;padding:7px 12px;color:#171717;text-decoration:none;font-weight:700;font-size:14px}"
    ".share-textarea{width:100%;min-height:96px;border:1px solid #d8c9a8;border-radius:12px;background:#fff;padding:12px;font:inherit;font-size:15px;line-height:1.45;color:#171717;resize:vertical}"
    ".share-actions{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}"
    ".share-actions .primary-button{padding:11px 16px;font-size:15px}"
    ".nav-link{display:inline-block;margin:8px 0;color:#9a6700;font-weight:800;text-decoration:none}"
    "@media(max-width:560px){.metrics{grid-template-columns:repeat(2,1fr)}.answers{grid-template-columns:1fr}.hero h1{font-size:34px}.check-form{flex-direction:column}.check-form .primary-button{width:100%}.share-actions .primary-button{flex:1}}"
)


def _page_open(symbol, title=None, description=None, url=None):
    meta_title = title or "TVibe Check Before You Buy"
    meta_description = description or "Plain-English Solana token risk checks. Unknown is never green."
    page_title = title or (("" if symbol is None else str(symbol)) + " - TVibe Check")
    og_url = '<meta property="og:url" content="' + _esc(url) + '">' if url else ""
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="description" content="' + _esc(meta_description) + '">'
        '<meta property="og:title" content="' + _esc(meta_title) + '">'
        '<meta property="og:description" content="' + _esc(meta_description) + '">'
        '<meta property="og:type" content="website">'
        + og_url +
        '<meta name="twitter:card" content="summary">'
        '<meta name="twitter:title" content="' + _esc(meta_title) + '">'
        '<meta name="twitter:description" content="' + _esc(meta_description) + '">'
        "<title>" + _esc(page_title) + "</title>"
        "<style>" + _CSS + "</style></head><body><main>"
        '<div class="brand">TVIBE CHECK BEFORE YOU BUY</div>'
    )


def _share_section(share_text):
    x_url = "https://twitter.com/intent/tweet?text=" + urllib.parse.quote(share_text)
    copy_js = (
        "(function(b){var t=document.getElementById('share-text');"
        "if(navigator.sendBeacon){navigator.sendBeacon('/tvibe-event?name=copy_summary');}"
        "else{fetch('/tvibe-event?name=copy_summary',{method:'POST',keepalive:true}).catch(function(){});}"
        "b.textContent='Copied';"
        "if(navigator.clipboard&&navigator.clipboard.writeText){"
        "navigator.clipboard.writeText(t.value).then(function(){b.textContent='Copied';})"
        ".catch(function(){t.focus();t.select();});"
        "}else{t.focus();t.select();}})(this)"
    )
    share_x_js = "fetch('/tvibe-event?name=share_x',{method:'POST',keepalive:true}).catch(function(){});"
    return (
        '<section class="card"><h2>Share this check</h2>'
        '<textarea id="share-text" class="share-textarea" readonly>' + _esc(share_text) + "</textarea>"
        '<div class="share-actions">'
        '<button type="button" class="primary-button" onclick="' + _esc(copy_js) + '">Copy summary</button>'
        '<a class="primary-button" href="' + _esc(x_url) + '" target="_blank" rel="noopener" onclick="' + _esc(share_x_js) + '">Share on X</a>'
        "</div></section>"
    )


def _landing_html(error=""):
    parts = [_page_open("Check a token")]
    if error:
        parts.append(
            '<section class="card"><p><b>' + _esc(error) + "</b></p></section>"
        )
    parts.extend([
        '<section class="card hero">',
        "<h1>Check before you buy.</h1>",
        "<p>Plain-English Solana token risk checks. Unknown is never green.</p>",
        '<form class="check-form" method="GET" action="/pro">',
        '<input type="text" name="mint" required placeholder="Paste Solana mint address" autocomplete="off" spellcheck="false">',
        '<input type="hidden" name="ref" id="ref-field" value="">',
        '<button type="submit" class="primary-button">Check token</button>',
        "</form>",
        "<script>(function(){var p=new URLSearchParams(window.location.search);var r=p.get('ref')||p.get('utm_source')||'';var f=document.getElementById('ref-field');if(f&&r){f.value=r;}})();</script>",
        '<div class="example-links">',
        "<a href=\"/pro?mint=DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263&ref=example_bonk\" onclick=\"fetch('/tvibe-event?name=example_click',{method:'POST',keepalive:true}).catch(function(){});\">Example: BONK</a>",
        "<a href=\"/pro?mint=EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v&ref=example_usdc\" onclick=\"fetch('/tvibe-event?name=example_click',{method:'POST',keepalive:true}).catch(function(){});\">Example: USDC</a>",
        "</div>",
        "</section>",
        '<section class="card"><h2>Five checks</h2><ul>',
        "<li><b>Market heat</b> - Is it too new or overheated?</li>",
        "<li><b>Whale control</b> - Can one wallet dump on you?</li>",
        "<li><b>Liquidity lock</b> - Can the liquidity be pulled?</li>",
        "<li><b>Creator</b> - Who made it and how much do they hold?</li>",
        "<li><b>Mint / freeze controls</b> - Can the team mint more or freeze wallets?</li>",
        "</ul>",
        "<p><b>Can you exit?</b> TVibe also checks whether a sell route was found. A tiny test quote does not prove a larger position can exit at the same cost.</p>",
        "</section>",
        '<section class="card"><h2>Measured proof</h2>',
        "<p>Bad-outcome rate in 5,237 resolved TVibe-checked tokens: OK group 73.42% (n=523), CAUTION 81.91% (n=3,769), AVOID 95.03% (n=945).</p>",
        '<p class="muted">Checked tokens are already risky, so the base rate is high. Measured outcomes on TVibe-checked tokens only. This is not a promise or a probability for the next token.</p>',
        "</section>",
        '<section class="card"><h2>Want help setting up your checks?</h2>',
        '<p>$9 Risk Setup Session. <a href="https://x.com/realTVibe" target="_blank" rel="noopener">DM SETUP on X</a>.</p>',
        '<p class="muted">For agents: MCP <a href="https://signal-api-24q4.onrender.com/mcp">https://signal-api-24q4.onrender.com/mcp</a></p>',
        "</section>",
        '<p class="muted">Not financial advice. Even NO HARD FAIL FOUND does not mean safe. Always check yourself.</p>',
        "</main></body></html>",
    ])
    return "".join(parts)


def _mint_line(mint, short_mint):
    return (
        '<div class="muted">Mint ' + _esc(short_mint) +
        ' <button onclick="navigator.clipboard.writeText(this.dataset.mint)" data-mint="' +
        _esc(mint) + '">Copy</button></div>'
    )


def _metric(value, label):
    return '<div class="metric"><b>' + _esc(value) + "</b><span>" + _esc(label) + "</span></div>"


def _render_stable(data, mint):
    summary = plain_summary(data)
    symbol = data.get("symbol") or "Stablecoin"
    issuer = data.get("issuer") or "Issuer"
    checked = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    short_mint = (mint[:6] + "..." + mint[-6:]) if len(mint) > 14 else mint
    reasons_html = "".join("<li>" + _esc(x) + "</li>" for x in summary["top_reasons"])
    share_text = (
        str(symbol) + ": STABLECOIN - NOT SCORED. "
        "Mint and freeze controls are issuer-managed by design; "
        "depeg and reserve risk are separate and not scored here. "
        "Unknown is never green. Check before you buy: "
        "https://signal-api-24q4.onrender.com/pro?mint=" + mint + "&ref=share"
    )
    parts = [
        _page_open(
            symbol,
            title=str(symbol) + ": STABLECOIN - NOT SCORED | TVibe",
            description="Stablecoin identity matched by exact mint. Issuer, reserve and depeg risk are not scored here. Unknown is never green.",
            url="https://signal-api-24q4.onrender.com/pro?mint=" + mint + "&ref=share",
        ),
        '<section class="card hero stable">',
        '<div class="token"><b>' + _esc(symbol) + "</b></div>",
        "<h1>STABLECOIN - NOT SCORED</h1>",
        _mint_line(mint, short_mint),
        '<div class="metrics">',
        _metric(issuer, "Issuer"),
        _metric("Dollar stablecoin", "Type"),
        _metric("Not scored", "Risk score"),
        _metric("Issuer-managed", "Mint / freeze controls"),
        "</div>",
        '<p class="muted">Checked just now (' + _esc(checked) + "). Identity matched by exact mint.</p>",
        "</section>",
        '<section class="answers">',
        '<div class="answer"><h2>What this is</h2><p>This is a dollar stablecoin, not a meme trade.</p></div>',
        '<div class="answer"><h2>What TVibe does not score</h2>'
        "<p>Issuer, reserve and depeg risk are not assessed on this page.</p></div>",
        "</section>",
        '<section class="card"><h2>Why</h2><ul>' + reasons_html + "</ul>",
        '<p class="muted">Confidence: High - Stablecoin identity matched by exact mint.</p>',
        '<p><a href="/pro_json?mint=' + _esc(mint) + '">Open raw JSON</a></p></section>',
        _share_section(share_text),
        '<p><a class="nav-link" href="/home?ref=again">Check another token</a></p>',
        '<p class="muted">Not financial advice. Not scored does not mean risk-free.</p>',
        "</main></body></html>",
    ]
    return "".join(parts)


def _render(data, mint):
    if _is_stable(data):
        return _render_stable(data, mint)
    summary = plain_summary(data)
    symbol = data.get("symbol") or data.get("name") or "Token"
    name = data.get("name") or ""
    risk = _num(data.get("risk_score"))
    checked = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    valid = data.get("valid_for_s")
    short_mint = (mint[:6] + "..." + mint[-6:]) if len(mint) > 14 else mint
    exit_status, exit_text = _exit_plain(data)
    outside_status, outside_text = _outside_plain(data)
    advanced = _advanced_plain(data)
    flags = data.get("flags") or []

    reasons_html = "".join("<li>" + _esc(x) + "</li>" for x in summary["top_reasons"])
    if not reasons_html:
        reasons_html = "<li>No single dominant reason was returned.</li>"

    rows_html = ""
    for row in summary["checks"]:
        points = row.get("points")
        points_text = ""
        if points is not None:
            points_text = "<span class='points'>+" + format(points, ".0f") + " risk points</span>"
            if row.get("conflict"):
                points_text += "<span class='points warn'>engine points do not resolve the conflict</span>"
        rows_html += (
            "<section class='check'>"
            "<div class='check-head'><div><h3>" + _esc(row["name"]) + "</h3>"
            "<p class='question'>" + _esc(row["question"]) + "</p></div>"
            "<span class='pill " + _esc(row["status"].lower()) + "'>" + _esc(row["status"]) + "</span></div>"
            "<p>" + _esc(row["plain"]) + "</p>" + points_text + "</section>"
        )

    unknowns_html = "".join("<li>" + _esc(x) + "</li>" for x in summary["unknowns"])
    if not unknowns_html:
        unknowns_html = "<li>No major unknown was reported.</li>"
    advanced_html = "".join("<li>" + _esc(x) + "</li>" for x in advanced)
    flags_html = "".join("<li><code>" + _esc(x) + "</code></li>" for x in flags)
    confidence_line = summary["confidence"].title()
    if summary["confidence_note"]:
        confidence_line += " - " + summary["confidence_note"]

    risk_text = "Not scored" if risk is None else format(risk, ".0f") + "/100"
    share_text = str(symbol) + ": " + summary["headline"] + ", risk " + risk_text + ". "
    if summary["top_reasons"]:
        share_text += str(summary["top_reasons"][0]) + " "
    share_text += (
        "Unknown is never green. Check before you buy: "
        "https://signal-api-24q4.onrender.com/pro?mint=" + mint + "&ref=share"
    )
    meta_title = str(symbol) + ": " + summary["headline"] + ", risk " + risk_text + " | TVibe"
    if summary["top_reasons"]:
        meta_description = str(summary["top_reasons"][0]) + " Unknown is never green. Check before you buy."
    else:
        meta_description = summary["headline"] + ", risk " + risk_text + ". Unknown is never green. Check before you buy."
    if len(meta_description) > 200:
        meta_description = meta_description[:197].rstrip() + "..."
    token_line = '<div class="token"><b>' + _esc(symbol) + "</b>"
    if name and name != symbol:
        token_line += " - " + _esc(name)
    token_line += "</div>"
    if data.get("_tvibe_cache_hit"):
        checked_line = '<p class="muted">Checked moments ago (' + _esc(checked) + ") - same result held for 120s so reloads do not flip the score. Risk score ranks danger; it is not a probability.</p>"
    else:
        checked_line = '<p class="muted">Checked just now (' + _esc(checked) + ")"
        if valid:
            checked_line += " - valid about " + _esc(valid) + "s"
        checked_line += ". Risk score ranks danger; it is not a probability.</p>"

    parts = [
        _page_open(
            symbol,
            title=meta_title,
            description=meta_description,
            url="https://signal-api-24q4.onrender.com/pro?mint=" + mint + "&ref=share",
        ),
        '<section class="card hero ' + _esc(summary["tone"]) + '">',
        token_line,
        "<h1>" + _esc(summary["headline"]) + "</h1>",
        _mint_line(mint, short_mint),
        '<div class="metrics">',
        _metric(risk_text, "Risk score"),
        _metric(_money(data.get("liquidity_usd")), "Pair liquidity"),
        _metric(_money(data.get("volume_24h")), "Pair volume, 24h"),
        _metric(_age(data.get("age_h")), "Age"),
        "</div>",
        checked_line,
        '<p class="muted">' + _esc(_pair_line(data)) + '</p>',
        "</section>",
        '<section class="answers">',
        '<div class="answer"><h2>If you have not bought</h2><p>' + _esc(summary["if_not_bought"]) + "</p></div>",
        '<div class="answer"><h2>If you already hold</h2><p>' + _esc(summary["if_holding"]) + "</p></div>",
        "</section>",
        '<section class="card"><h2>Why</h2><ul>' + reasons_html + "</ul>",
        '<p class="muted">Confidence: ' + _esc(confidence_line) + "</p></section>",
        _share_section(share_text),
        '<section class="card"><h2>Five checks</h2>' + rows_html + "</section>",
        '<section class="card"><h2>Can you exit?</h2>',
        '<p><span class="pill ' + _esc(exit_status.lower()) + '">' + _esc(exit_status) + "</span></p>",
        "<p>" + _esc(exit_text) + "</p></section>",
        '<section class="card"><h2>Outside cross-check</h2>',
        '<p><span class="pill ' + _esc(outside_status.lower()) + '">' + _esc(outside_status) + "</span></p>",
        "<p>" + _esc(outside_text) + "</p>",
        "<details><summary>More data</summary>",
        "<h3>What we still do not know</h3><ul>" + unknowns_html + "</ul>",
    ]
    if advanced_html:
        parts.append("<h3>Advanced risks</h3><ul>" + advanced_html + "</ul>")
    if flags_html:
        parts.append("<h3>Raw flags</h3><ul>" + flags_html + "</ul>")
    parts.extend([
        '<p><a href="/pro_json?mint=' + _esc(mint) + '">Open raw JSON</a></p>',
        "</details></section>",
        '<p><a class="nav-link" href="/home?ref=again">Check another token</a></p>',
        '<p class="muted">Not financial advice. Even NO HARD FAIL FOUND does not mean safe. Always check yourself.</p>',
        "</main></body></html>",
    ])
    return "".join(parts)


def install(app, g=None):
    import asyncio
    from fastapi import Request
    from fastapi.responses import HTMLResponse, JSONResponse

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
        print("[v97] no routes")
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
    print("[v97] old_json=" + str(old_json is not None) + " old_check=" + str(old_check is not None))
    routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in ("/v92-health", "/v94-health", "/v95-health", "/v96-health", "/v97-health", "/tvibe-event", "/tvibe-events", "/home", "/start")]

    async def _aw(v):
        if asyncio.iscoroutine(v):
            return await v
        return v

    def _call(ep, req, mint):
        if ep is None:
            return {"_err": "endpoint not found"}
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
            return {"_err": type(e).__name__ + ": " + str(e)[:160]}

    def _body_json(resp):
        if isinstance(resp, dict):
            return resp
        try:
            body = getattr(resp, "body", None)
            if body is None:
                return None
            txt = body.decode(errors="ignore") if isinstance(body, (bytes, bytearray)) else str(body)
            data = json.loads(txt)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _mint_of(request):
        qp = dict(getattr(request, "query_params", {}) or {})
        return (qp.get("mint") or "").strip()

    def _error_json(code, message, status, retryable, route=None):
        payload = {
            "error": code,
            "error_code": code,
            "message": message,
            "retryable": retryable,
            "version": VERSION,
        }
        if route:
            payload["route"] = route
        return JSONResponse(payload, status_code=status)

    async def _health(request: Request):
        return JSONResponse({
            "status": "ok",
            "version": VERSION,
            "v92": True,
            "v94": True,
            "v95": True,
            "v96": True,
            "v97": True,
            "fixes": [
                "plain_english_result_page",
                "plain_english_json_summary",
                "holder_conflict_unknown",
                "split_buy_and_holding_actions",
                "unknown_never_green",
                "stablecoin_short_page",
                "authority_unknown_not_renounced",
                "exit_tiny_quote_watch",
                "display_accuracy_polish",
                "landing_check_entry",
                "share_copy_summary",
                "example_checks",
                "event_counters",
                "invalid_mint_guard",
                "normalized_json_errors",
                "ref_attribution",
                "result_cache_120s",
                "checked_pair_transparency",
                "ref_split_counters",
                "copy_feedback_immediate",
                "dynamic_share_preview",
                "measured_proof_wording",
                "best_pair_transparency",
            ],
        })

    async def _landing(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        ref = qp.get("ref") or qp.get("utm_source") or ""
        _event("landing_view")
        _event_ref("landing_view", ref)
        return HTMLResponse(_landing_html())

    async def _event_endpoint(request: Request):
        qp = dict(getattr(request, "query_params", {}) or {})
        name = (qp.get("name") or "").strip()
        _event(name)
        return JSONResponse({"ok": True, "event": name})

    async def _events_endpoint(request: Request):
        return JSONResponse({
            "version": VERSION,
            "since_boot": True,
            "events": dict(_EVENTS),
            "by_ref": {k: dict(v) for k, v in _EVENTS_BY_REF.items()},
        })

    async def _json_delegate(ep, request, route_name):
        mint = _mint_of(request)
        if not mint:
            return _error_json("need_mint", "Mint is required.", 400, False)
        if not _valid_mint(mint):
            _event("invalid_mint")
            return _error_json("invalid_mint", "Mint must be a Solana base58 address.", 400, False)
        cached = _cache_get(mint)
        if cached is not None:
            data, status = cached
            data["_tvibe_cache_hit"] = True
            out = dict(data)
            out["plain_english"] = plain_summary(out)
            out["ui_version"] = VERSION
            out["cache"] = {"hit": True, "ttl_s": 120}
            return JSONResponse(out, status_code=status)
        raw = _call(ep, request, mint)
        raw = await _aw(raw)
        if isinstance(raw, dict) and "_err" in raw:
            print("[v97] " + route_name + " upstream error: " + str(raw.get("_err")))
            return _error_json(
                "upstream_error",
                "Token data source failed. Try again.",
                503,
                True,
                route=route_name,
            )
        data = _body_json(raw)
        if data is None:
            return raw
        status = getattr(raw, "status_code", 200) or 200
        _cache_put(mint, data, status)
        out = dict(data)
        out["plain_english"] = plain_summary(out)
        out["ui_version"] = VERSION
        out["cache"] = {"hit": False, "ttl_s": 120}
        return JSONResponse(out, status_code=status)

    async def _pro_json_new(request: Request):
        return await _json_delegate(old_json, request, "/pro_json")

    async def _check_new(request: Request):
        return await _json_delegate(old_check, request, "/check")

    async def _pro_new(request: Request):
        mint = _mint_of(request)
        qp = dict(getattr(request, "query_params", {}) or {})
        ref = qp.get("ref") or qp.get("utm_source") or ""
        if not mint:
            return HTMLResponse(_landing_html(), status_code=200)
        if not _valid_mint(mint):
            _event("invalid_mint")
            return HTMLResponse(
                _landing_html("Invalid mint address. Paste a Solana mint and try again."),
                status_code=400,
            )
        cached = _cache_get(mint)
        if cached is not None:
            data, status = cached
            data["_tvibe_cache_hit"] = True
            _event("pro_view")
            _event_ref("pro_view", ref)
            return HTMLResponse(_render(data, mint), status_code=status)
        raw = _call(old_json, request, mint)
        raw = await _aw(raw)
        if isinstance(raw, dict) and "_err" in raw:
            data = {"mint": mint, "verdict": "unverified", "status": "source_error", "why": str(raw.get("_err"))}
            return HTMLResponse(_render(data, mint), status_code=503)
        data = _body_json(raw)
        if data is None:
            return HTMLResponse("<h3>Cannot read token data yet. Try again.</h3>", status_code=503)
        status = getattr(raw, "status_code", 200) or 200
        _cache_put(mint, data, status)
        _event("pro_view")
        _event_ref("pro_view", ref)
        return HTMLResponse(_render(data, mint), status_code=status)

    # V92.2: route registration alone proved unreliable live (installed log,
    # but /v92-health returned plain Not Found). Intercept the paths at
    # ASGI level on the OUTER app object install() was handed, so the paths
    # are served regardless of which inner router owns the old routes.
    # V95: /home and /start are landing. /check stays JSON, never landing.
    _handlers = {
        "/home": _landing,
        "/start": _landing,
        "/v97-health": _health,
        "/v96-health": _health,
        "/v95-health": _health,
        "/v94-health": _health,
        "/v92-health": _health,
        "/tvibe-events": _events_endpoint,
        "/pro": _pro_new,
        "/simple": _pro_new,
        "/pro_json": _pro_json_new,
        "/check": _check_new,
    }

    class _V92ASGI:
        def __init__(self, inner_app):
            self.inner = inner_app
            self.app = inner_app

        async def __call__(self, scope, receive, send):
            if scope.get("type") == "http" and scope.get("method") == "GET":
                handler = _handlers.get(scope.get("path") or "")
                if handler is not None:
                    req = Request(scope, receive=receive)
                    resp = await handler(req)
                    await resp(scope, receive, send)
                    return
            if scope.get("type") == "http" and scope.get("method") == "POST" and (scope.get("path") or "") == "/tvibe-event":
                req = Request(scope, receive=receive)
                resp = await _event_endpoint(req)
                await resp(scope, receive, send)
                return
            await self.inner(scope, receive, send)

    mode = "route-only"
    try:
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V92ASGI):
            app.inner = _V92ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V92ASGI)
            mode = "middleware"
    except Exception as e:
        print("[v97] ASGI intercept failed: " + type(e).__name__ + ": " + str(e)[:160])

    n0 = len(routes)
    inner.add_api_route("/home", _landing, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/start", _landing, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v97-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v96-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v95-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v94-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/v92-health", _health, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/tvibe-event", _event_endpoint, methods=["POST"], include_in_schema=False)
    inner.add_api_route("/tvibe-events", _events_endpoint, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro", _pro_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/simple", _pro_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/pro_json", _pro_json_new, methods=["GET"], include_in_schema=False)
    inner.add_api_route("/check", _check_new, methods=["GET"], include_in_schema=False)
    added = len(routes) - n0
    new = routes[-added:]
    del routes[-added:]
    routes[0:0] = new
    print("[v97] installed ASGI intercept mode=" + mode + " app=" + type(app).__name__ + " inner=" + type(inner).__name__ + " routes=" + str(added) + " PLAIN-ENGLISH LANDING+SHARE MEASUREMENT+INPUT-GUARD STABLE-RESULT+PAIR-TRANSPARENCY+REF-SPLIT+DYNAMIC-SHARE-PREVIEW+MEASURED-PROOF-WORDING+BEST-PAIR-TRANSPARENCY")
    return True


__all__ = ["install", "VERSION", "plain_summary"]

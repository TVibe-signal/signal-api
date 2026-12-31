# ============================================================
# TVibe RESCUE HEADER - paste at the VERY TOP of outcome_v92.py
# Reason: the V97 base part of the file is missing, so the V100
# patch cannot find the original install() and the whole module
# fails with: name 'install' is not defined
# This header restores a minimal base install() plus the imports
# V100 relies on (json, time, urllib.parse).
# Temporary rescue: V100 routes come back first.
# /home and /v97-health stay missing until the full V97 base
# file is restored over outcome_v92.py.
# ============================================================
import json
import time
import urllib
import urllib.parse

VERSION = "V100-rescue-base"


def install(app, g=None):
    print("[rescue] base stub install (V97 base missing, V100 chain only)")
    return app



# ============================================================
# TVibe V100 APPEND PATCH - Full Upstash data mining, one shot
# Paste this whole block at the END of outcome_v92.py on GitHub.
# If V98/V99 patches are already there, paste V100 after them.
# V100 is standalone: it does not need V99.
#
# Verified live ledger schema:
#   flags, hash, id, liquidity_usd, mint, prev, price_usd,
#   risk_score, src, token, ts, verdict, version
# Resolved entries also carry:
#   outcome, outcome_24h, is_bad, price_chg_24h_plus, liq_chg,
#   price_now, liquidity_now, check_ts, outcome_source
#
# New read-only routes:
#   /data-map        scan Upstash, group every key by prefix
#   /ledger-insights flag precision + verdict calibration
#   /ledger-deep     full mining: time, bands, flag pairs,
#                    threshold sweep, false-safe examples
#   /proof-pack      plain-English numbers for posts/proof
#   /v100-health
# Scoring, verdict and existing routes are unchanged.
# ============================================================
import os as _v100_os
import urllib.request as _v100_urllib_request
from itertools import combinations as _v100_combinations

VERSION = "V100"
_V100_CACHE = {"at": 0, "entries": None, "datamap": None}
_V100_CACHE_TTL = 600


def _v100_num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        return float(v)
    except Exception:
        return None


def _v100_median(values):
    vals = sorted(values)
    if not vals:
        return None
    mid = len(vals) // 2
    if len(vals) % 2:
        return round(vals[mid], 2)
    return round((vals[mid - 1] + vals[mid]) / 2, 2)


def _v100_pct(values, p):
    vals = sorted(values)
    if not vals:
        return None
    idx = int(round((p / 100.0) * (len(vals) - 1)))
    return round(vals[max(0, min(len(vals) - 1, idx))], 2)


def _v100_bucket():
    return {"n": 0, "bad": 0, "price_chg": []}


def _v100_finish(bucket, base_bad_rate):
    n = bucket["n"]
    bad = bucket["bad"]
    rate = round(bad / n, 4) if n else None
    out = {
        "n": n,
        "bad": bad,
        "bad_rate": rate,
        "median_price_chg_24h_plus": _v100_median(bucket["price_chg"]),
    }
    if rate is not None and base_bad_rate:
        out["lift_vs_base"] = round(rate / base_bad_rate, 2)
    return out


def _v100_is_resolved(entry):
    if isinstance(entry.get("is_bad"), bool):
        return True
    return bool(str(entry.get("outcome") or entry.get("outcome_24h") or "").strip())


def _v100_is_bad(entry):
    if isinstance(entry.get("is_bad"), bool):
        return entry["is_bad"]
    outcome = str(entry.get("outcome") or entry.get("outcome_24h") or "").lower()
    return outcome in (
        "abandoned", "price_decay", "liquidity_and_price",
        "liquidity_pulled", "rug", "rugged",
    )


def _v100_score(entry):
    score = _v100_num(entry.get("risk_score"))
    if score is None:
        score = _v100_num(entry.get("score"))
    return score


def _v100_risk_band(entry):
    score = _v100_score(entry)
    if score is None:
        return "unknown"
    if score < 20:
        return "0_19"
    if score < 40:
        return "20_39"
    if score < 60:
        return "40_59"
    if score < 80:
        return "60_79"
    return "80_100"


def _v100_liq_band(entry):
    liq = _v100_num(entry.get("liquidity_usd"))
    if liq is None:
        return "unknown"
    if liq <= 0:
        return "0"
    if liq < 5000:
        return "1_5k"
    if liq < 15000:
        return "5k_15k"
    if liq < 50000:
        return "15k_50k"
    if liq < 200000:
        return "50k_200k"
    return "200k_plus"


def _v100_price_band(entry):
    price = _v100_num(entry.get("price_usd"))
    if price is None or price <= 0:
        return "unknown"
    if price < 0.000001:
        return "lt_1e-6"
    if price < 0.00001:
        return "1e-6_1e-5"
    if price < 0.0001:
        return "1e-5_1e-4"
    if price < 0.001:
        return "1e-4_1e-3"
    if price < 0.01:
        return "1e-3_1e-2"
    return "gte_0.01"


def _v100_clean_entries(entries):
    clean = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        if any(k in entry for k in ("final_verdict", "old_verdict", "new_verdict", "proved", "failed")):
            continue
        verdict = str(entry.get("verdict") or "").lower()
        if verdict not in ("ok", "caution", "avoid", "safe", "risky", "high_risk", "low_risk"):
            continue
        clean.append(entry)
    return clean


def _v100_group(resolved_entries, key_fn, base_bad_rate):
    table = {}
    for entry in resolved_entries:
        key = key_fn(entry)
        if key is None:
            continue
        bucket = table.setdefault(str(key), _v100_bucket())
        bucket["n"] += 1
        if _v100_is_bad(entry):
            bucket["bad"] += 1
        price_chg = _v100_num(entry.get("price_chg_24h_plus"))
        if price_chg is not None:
            bucket["price_chg"].append(price_chg)
    return {k: _v100_finish(v, base_bad_rate) for k, v in sorted(table.items())}


def _v100_flag_rows(resolved_entries, base_bad_rate, min_n):
    table = {}
    for entry in resolved_entries:
        flags = entry.get("flags")
        if not isinstance(flags, list):
            continue
        for flag in flags:
            if not isinstance(flag, str) or not flag:
                continue
            bucket = table.setdefault(flag, _v100_bucket())
            bucket["n"] += 1
            if _v100_is_bad(entry):
                bucket["bad"] += 1
            price_chg = _v100_num(entry.get("price_chg_24h_plus"))
            if price_chg is not None:
                bucket["price_chg"].append(price_chg)
    rows = [
        dict({"flag": flag}, **_v100_finish(bucket, base_bad_rate))
        for flag, bucket in table.items()
        if bucket["n"] >= min_n
    ]
    warning = sorted(rows, key=lambda r: (r["bad_rate"] or 0, r["n"]), reverse=True)[:15]
    protective = sorted(
        rows, key=lambda r: (r["bad_rate"] if r["bad_rate"] is not None else 1, -r["n"])
    )[:15]
    return warning, protective


def _v100_insights(entries, min_n=30):
    clean = _v100_clean_entries(entries)
    resolved_entries = [e for e in clean if _v100_is_resolved(e)]
    resolved = len(resolved_entries)
    bad_total = sum(1 for e in resolved_entries if _v100_is_bad(e))
    base_bad_rate = round(bad_total / resolved, 4) if resolved else None
    warning, protective = _v100_flag_rows(resolved_entries, base_bad_rate, min_n)
    by_outcome = {}
    for entry in resolved_entries:
        outcome = str(entry.get("outcome") or entry.get("outcome_24h") or "unknown").lower()
        by_outcome[outcome] = by_outcome.get(outcome, 0) + 1
    plain = []
    if resolved and base_bad_rate is not None:
        plain.append(
            "Measured on %d resolved ledger entries: %.1f%% ended bad after 24h+."
            % (resolved, base_bad_rate * 100)
        )
    if warning:
        top = warning[0]
        plain.append(
            "Strongest warning flag: %s (%.1f%% bad, n=%d)."
            % (top["flag"], (top["bad_rate"] or 0) * 100, top["n"])
        )
    if protective:
        low = protective[0]
        plain.append(
            "Lowest-risk flag: %s (%.1f%% bad, n=%d)."
            % (low["flag"], (low["bad_rate"] or 0) * 100, low["n"])
        )
    return {
        "version": VERSION,
        "total": len(clean),
        "resolved": resolved,
        "pending": len(clean) - resolved,
        "bad": bad_total,
        "base_bad_rate": base_bad_rate,
        "by_verdict": _v100_group(
            resolved_entries, lambda e: str(e.get("verdict") or "").lower(), base_bad_rate
        ),
        "by_risk_band": _v100_group(resolved_entries, _v100_risk_band, base_bad_rate),
        "by_src": _v100_group(
            resolved_entries, lambda e: str(e.get("src") or "unknown"), base_bad_rate
        ),
        "by_outcome": by_outcome,
        "warning_flags": warning,
        "protective_flags": protective,
        "min_n": min_n,
        "plain_english": plain,
    }


def _v100_day(entry):
    ts = _v100_num(entry.get("ts"))
    if ts is None:
        ts = _v100_num(entry.get("time"))
    if ts is None:
        return None
    try:
        return time.strftime("%Y-%m-%d", time.gmtime(int(ts)))
    except Exception:
        return None


def _v100_flag_pair_rows(resolved_entries, base_bad_rate, min_n):
    table = {}
    for entry in resolved_entries:
        flags = entry.get("flags")
        if not isinstance(flags, list):
            continue
        uniq = sorted({f for f in flags if isinstance(f, str) and f})
        if len(uniq) < 2 or len(uniq) > 12:
            continue
        for pair in _v100_combinations(uniq, 2):
            key = pair[0] + " + " + pair[1]
            bucket = table.setdefault(key, _v100_bucket())
            bucket["n"] += 1
            if _v100_is_bad(entry):
                bucket["bad"] += 1
            price_chg = _v100_num(entry.get("price_chg_24h_plus"))
            if price_chg is not None:
                bucket["price_chg"].append(price_chg)
    rows = [
        dict({"flags": key}, **_v100_finish(bucket, base_bad_rate))
        for key, bucket in table.items()
        if bucket["n"] >= min_n
    ]
    return sorted(rows, key=lambda r: (r["bad_rate"] or 0, r["n"]), reverse=True)[:15]


def _v100_threshold_sweep(resolved_entries):
    scored = []
    for entry in resolved_entries:
        score = _v100_score(entry)
        if score is not None:
            scored.append((score, _v100_is_bad(entry)))
    rows = []
    best = None
    for threshold in range(0, 101, 5):
        tp = sum(1 for s, bad in scored if s >= threshold and bad)
        fp = sum(1 for s, bad in scored if s >= threshold and not bad)
        fn = sum(1 for s, bad in scored if s < threshold and bad)
        tn = sum(1 for s, bad in scored if s < threshold and not bad)
        precision = round(tp / (tp + fp), 4) if (tp + fp) else None
        recall = round(tp / (tp + fn), 4) if (tp + fn) else None
        specificity = round(tn / (tn + fp), 4) if (tn + fp) else None
        f1 = None
        if precision and recall:
            f1 = round(2 * precision * recall / (precision + recall), 4)
        youden = None
        if recall is not None and specificity is not None:
            youden = round(recall + specificity - 1, 4)
        row = {
            "threshold": threshold,
            "flagged": tp + fp,
            "precision_bad": precision,
            "recall_bad": recall,
            "specificity_ok": specificity,
            "f1": f1,
            "youden": youden,
        }
        rows.append(row)
        if youden is not None and (best is None or youden > best["youden"]):
            best = row
    return {"scored_resolved": len(scored), "best_by_youden": best, "sweep": rows}


def _v100_example(entry):
    return {
        "token": entry.get("token"),
        "mint": entry.get("mint"),
        "verdict": entry.get("verdict"),
        "risk_score": entry.get("risk_score"),
        "flags": entry.get("flags"),
        "liquidity_usd": entry.get("liquidity_usd"),
        "outcome": entry.get("outcome") or entry.get("outcome_24h"),
        "price_chg_24h_plus": entry.get("price_chg_24h_plus"),
        "liq_chg": entry.get("liq_chg"),
        "ts": entry.get("ts"),
    }


def _v100_deep(entries, min_n=30):
    clean = _v100_clean_entries(entries)
    resolved_entries = [e for e in clean if _v100_is_resolved(e)]
    resolved = len(resolved_entries)
    bad_total = sum(1 for e in resolved_entries if _v100_is_bad(e))
    base_bad_rate = round(bad_total / resolved, 4) if resolved else None

    price_chg_all = [
        v for v in (_v100_num(e.get("price_chg_24h_plus")) for e in resolved_entries)
        if v is not None
    ]
    liq_chg_all = [
        v for v in (_v100_num(e.get("liq_chg")) for e in resolved_entries)
        if v is not None
    ]
    delays_h = []
    for entry in resolved_entries:
        ts = _v100_num(entry.get("ts"))
        check_ts = _v100_num(entry.get("check_ts"))
        if ts is not None and check_ts is not None and check_ts > ts:
            delays_h.append((check_ts - ts) / 3600.0)

    mint_counts = {}
    for entry in clean:
        mint = entry.get("mint")
        if isinstance(mint, str) and mint:
            mint_counts[mint] = mint_counts.get(mint, 0) + 1
    repeat_mints = sum(1 for c in mint_counts.values() if c > 1)
    max_checks_one_mint = max(mint_counts.values()) if mint_counts else 0

    false_safe = [
        e for e in resolved_entries
        if str(e.get("verdict") or "").lower() == "ok" and _v100_is_bad(e)
    ]
    false_safe.sort(key=lambda e: _v100_num(e.get("price_chg_24h_plus")) or 0)
    false_alarm = [
        e for e in resolved_entries
        if str(e.get("verdict") or "").lower() == "avoid" and not _v100_is_bad(e)
    ]
    false_alarm.sort(
        key=lambda e: _v100_num(e.get("price_chg_24h_plus")) or 0, reverse=True
    )

    flag_count_groups = _v100_group(
        resolved_entries,
        lambda e: str(len(e.get("flags"))) if isinstance(e.get("flags"), list) else "unknown",
        base_bad_rate,
    )

    return {
        "version": VERSION,
        "total": len(clean),
        "resolved": resolved,
        "pending": len(clean) - resolved,
        "bad": bad_total,
        "base_bad_rate": base_bad_rate,
        "unique_mints": len(mint_counts),
        "repeat_mints": repeat_mints,
        "max_checks_one_mint": max_checks_one_mint,
        "by_day": _v100_group(resolved_entries, _v100_day, base_bad_rate),
        "by_version": _v100_group(
            resolved_entries, lambda e: str(e.get("version") or "unknown"), base_bad_rate
        ),
        "by_src": _v100_group(
            resolved_entries, lambda e: str(e.get("src") or "unknown"), base_bad_rate
        ),
        "by_liquidity_band": _v100_group(resolved_entries, _v100_liq_band, base_bad_rate),
        "by_price_band": _v100_group(resolved_entries, _v100_price_band, base_bad_rate),
        "by_flag_count": flag_count_groups,
        "by_outcome_source": _v100_group(
            resolved_entries,
            lambda e: str(e.get("outcome_source") or "unknown"),
            base_bad_rate,
        ),
        "flag_pairs_warning": _v100_flag_pair_rows(
            resolved_entries, base_bad_rate, max(10, min_n // 2)
        ),
        "threshold_sweep": _v100_threshold_sweep(resolved_entries),
        "price_chg_percentiles": {
            "p5": _v100_pct(price_chg_all, 5),
            "p25": _v100_pct(price_chg_all, 25),
            "p50": _v100_pct(price_chg_all, 50),
            "p75": _v100_pct(price_chg_all, 75),
            "p95": _v100_pct(price_chg_all, 95),
        },
        "liq_chg_percentiles": {
            "p5": _v100_pct(liq_chg_all, 5),
            "p25": _v100_pct(liq_chg_all, 25),
            "p50": _v100_pct(liq_chg_all, 50),
            "p75": _v100_pct(liq_chg_all, 75),
            "p95": _v100_pct(liq_chg_all, 95),
        },
        "outcome_check_delay_hours": {
            "median": _v100_median(delays_h),
            "p90": _v100_pct(delays_h, 90),
            "n": len(delays_h),
        },
        "false_safe_count": len(false_safe),
        "false_safe_worst": [_v100_example(e) for e in false_safe[:10]],
        "false_alarm_count": len(false_alarm),
        "false_alarm_best": [_v100_example(e) for e in false_alarm[:10]],
        "min_n": min_n,
    }


def _v100_proof(entries):
    insights = _v100_insights(entries, min_n=30)
    by_verdict = insights["by_verdict"]
    lines = list(insights["plain_english"])
    avoid = by_verdict.get("avoid") or {}
    ok = by_verdict.get("ok") or {}
    caution = by_verdict.get("caution") or {}
    if avoid.get("bad_rate") is not None:
        lines.append(
            "Tokens marked AVOID: %.1f%% ended bad (n=%d)."
            % (avoid["bad_rate"] * 100, avoid["n"])
        )
    if caution.get("bad_rate") is not None:
        lines.append(
            "Tokens marked CAUTION: %.1f%% ended bad (n=%d)."
            % (caution["bad_rate"] * 100, caution["n"])
        )
    if ok.get("bad_rate") is not None:
        lines.append(
            "Tokens marked OK: %.1f%% ended bad, %.1f%% survived (n=%d)."
            % (ok["bad_rate"] * 100, (1 - ok["bad_rate"]) * 100, ok["n"])
        )
    return {
        "version": VERSION,
        "total_checked": insights["total"],
        "resolved": insights["resolved"],
        "base_bad_rate": insights["base_bad_rate"],
        "by_verdict": by_verdict,
        "warning_flags_top5": insights["warning_flags"][:5],
        "plain_english": lines,
        "note": "Bad = stored is_bad label at 24h+ outcome check. Past measured outcomes, not a guarantee.",
    }


def _v100_upstash_conf():
    url = ""
    tok = ""
    for key in ("UPSTASH_REDIS_REST_URL", "REDIS_URL", "UPSTASH_URL"):
        url = (_v100_os.environ.get(key) or "").strip()
        if url:
            break
    for key in ("UPSTASH_REDIS_REST_TOKEN", "REDIS_TOKEN", "UPSTASH_TOKEN"):
        tok = (_v100_os.environ.get(key) or "").strip()
        if tok:
            break
    return url.rstrip("/"), tok


def _v100_call(base, tok, path, timeout=20):
    req = _v100_urllib_request.Request(
        base + path, headers={"Authorization": "Bearer " + tok}
    )
    with _v100_urllib_request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode())
    return payload.get("result")


def _v100_fetch_ledger():
    now = time.time()
    if _V100_CACHE["entries"] is not None and now - _V100_CACHE["at"] < _V100_CACHE_TTL:
        return _V100_CACHE["entries"]
    base, tok = _v100_upstash_conf()
    if not base or not tok:
        raise RuntimeError("missing_upstash_env")
    length = int(_v100_call(base, tok, "/llen/ledger") or 0)
    raws = _v100_call(base, tok, "/lrange/ledger/0/%d" % max(0, length - 1)) or []
    entries = []
    for raw in raws:
        if isinstance(raw, dict):
            entries.append(raw)
        elif isinstance(raw, str):
            try:
                parsed = json.loads(raw)
            except Exception:
                continue
            if isinstance(parsed, dict):
                entries.append(parsed)
    _V100_CACHE["at"] = now
    _V100_CACHE["entries"] = entries
    return entries


def _v100_data_map():
    now = time.time()
    cached = _V100_CACHE.get("datamap")
    if cached is not None and now - cached[0] < _V100_CACHE_TTL:
        return cached[1]
    base, tok = _v100_upstash_conf()
    if not base or not tok:
        raise RuntimeError("missing_upstash_env")
    cursor = "0"
    groups = {}
    total_keys = 0
    scans = 0
    for _ in range(60):
        result = _v100_call(base, tok, "/scan/%s/count/200" % cursor)
        scans += 1
        if not isinstance(result, list) or len(result) != 2:
            break
        cursor = str(result[0])
        keys = result[1] or []
        for key in keys:
            if not isinstance(key, str):
                continue
            total_keys += 1
            prefix = key.split(":", 1)[0] if ":" in key else key
            group = groups.setdefault(prefix, {"count": 0, "sample_keys": []})
            group["count"] += 1
            if len(group["sample_keys"]) < 3:
                group["sample_keys"].append(key)
        if cursor == "0":
            break
    out = {
        "version": VERSION,
        "total_keys_seen": total_keys,
        "scan_rounds": scans,
        "complete": cursor == "0",
        "groups_by_prefix": dict(
            sorted(groups.items(), key=lambda kv: kv[1]["count"], reverse=True)
        ),
        "note": "Prefix = text before first colon. Use this to see every data family stored in Upstash.",
    }
    _V100_CACHE["datamap"] = (now, out)
    return out


_v100_orig_install = install


def install(app, g=None):
    result = _v100_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        cur = app
        for _ in range(10):
            nxt = None
            for attr in ("inner", "app", "_app", "wrapped", "_inner"):
                try:
                    cand = getattr(cur, attr, None)
                except Exception:
                    cand = None
                if cand is not None and cand is not cur and hasattr(cand, "router"):
                    nxt = cand
                    break
            if nxt is None:
                break
            cur = nxt
        inner = cur
        routes = getattr(getattr(inner, "router", inner), "routes", None)
        if routes is None:
            print("[v100] no routes")
            return result
        paths = ("/data-map", "/ledger-insights", "/ledger-deep", "/proof-pack", "/v100-health")
        routes[:] = [r for r in list(routes) if getattr(r, "path", "") not in paths]

        def _min_n(request):
            try:
                value = int(request.query_params.get("min_n") or 30)
            except Exception:
                value = 30
            return max(1, min(1000, value))

        async def _v100_health(request):
            return JSONResponse({"ok": True, "version": VERSION, "feature": "full-upstash-mining"})

        async def _v100_datamap_route(request):
            try:
                return JSONResponse(_v100_data_map())
            except Exception as exc:
                return JSONResponse(
                    {"error": "datamap_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        async def _v100_insights_route(request):
            try:
                return JSONResponse(_v100_insights(_v100_fetch_ledger(), min_n=_min_n(request)))
            except Exception as exc:
                return JSONResponse(
                    {"error": "ledger_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        async def _v100_deep_route(request):
            try:
                return JSONResponse(_v100_deep(_v100_fetch_ledger(), min_n=_min_n(request)))
            except Exception as exc:
                return JSONResponse(
                    {"error": "ledger_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        async def _v100_proof_route(request):
            try:
                return JSONResponse(_v100_proof(_v100_fetch_ledger()))
            except Exception as exc:
                return JSONResponse(
                    {"error": "ledger_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        n0 = len(routes)
        inner.add_api_route("/data-map", _v100_datamap_route, methods=["GET"], include_in_schema=False)
        inner.add_api_route("/ledger-insights", _v100_insights_route, methods=["GET"], include_in_schema=False)
        inner.add_api_route("/ledger-deep", _v100_deep_route, methods=["GET"], include_in_schema=False)
        inner.add_api_route("/proof-pack", _v100_proof_route, methods=["GET"], include_in_schema=False)
        inner.add_api_route("/v100-health", _v100_health, methods=["GET"], include_in_schema=False)
        added = len(routes) - n0
        if added:
            new = routes[-added:]
            del routes[-added:]
            routes[0:0] = new
        print("[v100] installed DATA-MAP LEDGER-INSIGHTS LEDGER-DEEP PROOF-PACK")
    except Exception as exc:
        print("[v100] install failed: " + str(exc))
    return result
# ============================================================
# TVibe V100.1 FIX - ASGI intercept for V100 routes
# Paste this whole block at the END of outcome_v92.py, AFTER V100.
# Reason: route registration alone returned plain Not Found live
# for /v92-health in the past, which is why V97 intercepts at
# ASGI level. V100 routes need the same treatment.
# ============================================================

_v1001_orig_install = install


def install(app, g=None):
    result = _v1001_orig_install(app, g)
    try:
        from fastapi import Request
        from fastapi.responses import JSONResponse

        def _min_n(request):
            try:
                value = int(request.query_params.get("min_n") or 30)
            except Exception:
                value = 30
            return max(1, min(1000, value))

        async def _health(request):
            return JSONResponse({"ok": True, "version": VERSION, "feature": "full-upstash-mining", "via": "asgi-intercept"})

        async def _datamap(request):
            try:
                return JSONResponse(_v100_data_map())
            except Exception as exc:
                return JSONResponse(
                    {"error": "datamap_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        async def _insights(request):
            try:
                return JSONResponse(_v100_insights(_v100_fetch_ledger(), min_n=_min_n(request)))
            except Exception as exc:
                return JSONResponse(
                    {"error": "ledger_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        async def _deep(request):
            try:
                return JSONResponse(_v100_deep(_v100_fetch_ledger(), min_n=_min_n(request)))
            except Exception as exc:
                return JSONResponse(
                    {"error": "ledger_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        async def _proof(request):
            try:
                return JSONResponse(_v100_proof(_v100_fetch_ledger()))
            except Exception as exc:
                return JSONResponse(
                    {"error": "ledger_unavailable", "detail": str(exc), "version": VERSION},
                    status_code=503,
                )

        _handlers = {
            "/v100-health": _health,
            "/data-map": _datamap,
            "/ledger-insights": _insights,
            "/ledger-deep": _deep,
            "/proof-pack": _proof,
        }

        class _V100ASGI:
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
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V100ASGI):
            app.inner = _V100ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V100ASGI)
            mode = "middleware"
        print("[v100.1] ASGI intercept installed mode=" + mode)
    except Exception as exc:
        print("[v100.1] intercept failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V101 APPEND PATCH - Era split + false-safe mining
# Paste at the END of outcome_v92.py, AFTER the V100.1 fix.
# Reason: pooled calibration mixes two regimes. Oct/Nov entries
# died ~95-100%, from 2026-12-05 bad rate drops to ~40-65%.
# Retuning weights on pooled data would tune to a dead regime.
# New read-only routes:
#   /v101-health
#   /era-split     pre/post 2026-12-05 + last 7/14/30d windows
#   /false-safe    OK verdict that still died vs OK that survived
#   /dead-guard    already-dead flags that still got ok/caution
# Scoring and existing routes are unchanged.
# ============================================================
from datetime import datetime as _v101_datetime, timezone as _v101_timezone, timedelta as _v101_timedelta

VERSION = "V101"
_V101_ERA_CUT = "2026-12-05"
_V101_DEAD_FLAGS = ("dead_pool", "no_recent_trades", "price_collapse_24h", "heavy_selling")


def _v101_resolved(entries):
    clean = _v100_clean_entries(entries)
    return [e for e in clean if _v100_is_resolved(e)]


def _v101_summary(rows):
    n = len(rows)
    bad = sum(1 for e in rows if _v100_is_bad(e))
    base = round(bad / n, 4) if n else None
    outcomes = {}
    for e in rows:
        key = str(e.get("outcome") or e.get("outcome_24h") or "unknown")
        outcomes[key] = outcomes.get(key, 0) + 1
    return {
        "n": n,
        "bad": bad,
        "base_bad_rate": base,
        "by_verdict": _v100_group(rows, lambda e: str(e.get("verdict") or "unknown").lower(), base),
        "by_risk_band": _v100_group(rows, _v100_risk_band, base),
        "by_outcome": dict(sorted(outcomes.items(), key=lambda kv: -kv[1])),
    }


def _v101_era_split(entries):
    rows = _v101_resolved(entries)
    dated = [( _v100_day(e), e) for e in rows]
    dated = [(d, e) for d, e in dated if d]
    pre = [e for d, e in dated if d < _V101_ERA_CUT]
    post = [e for d, e in dated if d >= _V101_ERA_CUT]
    out = {
        "version": VERSION,
        "era_cut": _V101_ERA_CUT,
        "pre_cut": _v101_summary(pre),
        "post_cut": _v101_summary(post),
    }
    if dated:
        max_day = max(d for d, _ in dated)
        max_dt = _v101_datetime.strptime(max_day, "%Y-%m-%d").replace(tzinfo=_v101_timezone.utc)
        out["max_day_in_ledger"] = max_day
        for days in (7, 14, 30):
            start = (max_dt - _v101_timedelta(days=days - 1)).strftime("%Y-%m-%d")
            window = [e for d, e in dated if d >= start]
            out["last_%dd" % days] = dict({"from": start}, **_v101_summary(window))
    out["note"] = "Windows anchor on the newest ledger day, not today, to avoid pending-entry bias."
    return out


def _v101_flag_prevalence(rows, min_count=10):
    counts = {}
    for e in rows:
        flags = e.get("flags")
        if not isinstance(flags, list):
            continue
        for f in {x for x in flags if isinstance(x, str) and x}:
            counts[f] = counts.get(f, 0) + 1
    n = len(rows) or 1
    return {
        f: {"count": c, "prevalence": round(c / n, 4)}
        for f, c in counts.items() if c >= min_count
    }


def _v101_false_safe(entries):
    rows = _v101_resolved(entries)
    ok_rows = [e for e in rows if str(e.get("verdict") or "").lower() == "ok"]
    ok_bad = [e for e in ok_rows if _v100_is_bad(e)]
    ok_survived = [e for e in ok_rows if not _v100_is_bad(e)]
    prev_bad = _v101_flag_prevalence(ok_bad)
    prev_surv = _v101_flag_prevalence(ok_survived)
    diffs = []
    for flag in set(prev_bad) | set(prev_surv):
        pb = prev_bad.get(flag, {}).get("prevalence", 0.0)
        ps = prev_surv.get(flag, {}).get("prevalence", 0.0)
        diffs.append({
            "flag": flag,
            "in_ok_bad": pb,
            "in_ok_survived": ps,
            "diff": round(pb - ps, 4),
            "count_ok_bad": prev_bad.get(flag, {}).get("count", 0),
            "count_ok_survived": prev_surv.get(flag, {}).get("count", 0),
        })
    diffs.sort(key=lambda r: -abs(r["diff"]))
    def _med(rows_, key):
        vals = [v for v in (_v100_num(e.get(key)) for e in rows_) if v is not None]
        return _v100_median(vals)
    recent_bad = sorted(ok_bad, key=lambda e: _v100_num(e.get("ts")) or 0, reverse=True)[:10]
    return {
        "version": VERSION,
        "ok_total": len(ok_rows),
        "ok_bad": len(ok_bad),
        "ok_survived": len(ok_survived),
        "ok_bad_rate": round(len(ok_bad) / len(ok_rows), 4) if ok_rows else None,
        "median_risk_score": {"ok_bad": _med(ok_bad, "risk_score"), "ok_survived": _med(ok_survived, "risk_score")},
        "median_liquidity_usd": {"ok_bad": _med(ok_bad, "liquidity_usd"), "ok_survived": _med(ok_survived, "liquidity_usd")},
        "flag_prevalence_diff_top20": diffs[:20],
        "recent_false_safe_examples": [_v100_example(e) for e in recent_bad],
        "note": "Positive diff = flag appears more in OK tokens that died. Candidate guard rules come from the top of this list.",
    }


def _v101_dead_guard(entries):
    rows = _v101_resolved(entries)
    out = {"version": VERSION, "dead_flags": list(_V101_DEAD_FLAGS), "by_flag": {}}
    for flag in _V101_DEAD_FLAGS:
        hit = [e for e in rows if isinstance(e.get("flags"), list) and flag in e["flags"]]
        by_verdict = {}
        for e in hit:
            v = str(e.get("verdict") or "unknown").lower()
            by_verdict[v] = by_verdict.get(v, 0) + 1
        bad = sum(1 for e in hit if _v100_is_bad(e))
        out["by_flag"][flag] = {
            "n": len(hit),
            "bad_rate": round(bad / len(hit), 4) if hit else None,
            "by_verdict": by_verdict,
            "median_price_chg_24h_plus": _v100_median(
                [v for v in (_v100_num(e.get("price_chg_24h_plus")) for e in hit) if v is not None]
            ),
        }
    out["note"] = "Already-dead tokens cannot die twice, so they look protective in pooled stats. They need their own DEAD verdict, not OK/CAUTION."
    return out


_v101_orig_install = install


def install(app, g=None):
    result = _v101_orig_install(app, g)
    try:
        from fastapi import Request
        from fastapi.responses import JSONResponse

        async def _health(request):
            return JSONResponse({"ok": True, "version": VERSION, "feature": "era-split-false-safe", "via": "asgi-intercept"})

        def _wrap(fn, err):
            async def _handler(request):
                try:
                    return JSONResponse(fn(_v100_fetch_ledger()))
                except Exception as exc:
                    return JSONResponse({"error": err, "detail": str(exc), "version": VERSION}, status_code=503)
            return _handler

        _handlers = {
            "/v101-health": _health,
            "/era-split": _wrap(_v101_era_split, "era_split_unavailable"),
            "/false-safe": _wrap(_v101_false_safe, "false_safe_unavailable"),
            "/dead-guard": _wrap(_v101_dead_guard, "dead_guard_unavailable"),
        }

        class _V101ASGI:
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
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V101ASGI):
            app.inner = _V101ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V101ASGI)
            mode = "middleware"
        print("[v101] ASGI intercept installed mode=" + mode + " routes=/era-split,/false-safe,/dead-guard")
    except Exception as exc:
        print("[v101] intercept failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V102 APPEND PATCH - Label audit + guard simulation
# Paste at the END of outcome_v92.py, AFTER the V101 patch.
# Findings driving this:
# 1) OK verdict + hype/new flags (new_pair, high_activity,
#    high_turnover, dip_absorbed, very_new_pair, volume_spike)
#    died 100% in false-safe mining: 0 survivors with those flags.
# 2) Established high-liquidity tokens (TRUMP, PENGU, WIF) got
#    outcome=abandoned with price_chg=null. Suspect label bug:
#    missing price data counted as death.
# New read-only routes (simulation only, scoring unchanged):
#   /v102-health
#   /label-audit   suspect abandoned labels by liquidity band
#   /guard-sim     what OK bad-rate becomes if hype guard applied
# ============================================================

VERSION = "V102"
_V102_HYPE_FLAGS = (
    "new_pair", "very_new_pair", "brand_new_pair",
    "high_activity", "high_turnover", "extreme_turnover",
    "dip_absorbed", "volume_spike", "extreme_volume_spike",
    "strong_momentum", "late_entry_risk",
)
_V102_ERA_CUT = "2026-12-05"


def _v102_flags(e):
    flags = e.get("flags")
    return flags if isinstance(flags, list) else []


def _v102_rate(rows):
    n = len(rows)
    bad = sum(1 for e in rows if _v100_is_bad(e))
    return {
        "n": n,
        "bad": bad,
        "bad_rate": round(bad / n, 4) if n else None,
        "median_price_chg_24h_plus": _v100_median(
            [v for v in (_v100_num(e.get("price_chg_24h_plus")) for e in rows) if v is not None]
        ),
    }


def _v102_label_audit(entries):
    rows = _v101_resolved(entries)
    abandoned = [e for e in rows if str(e.get("outcome") or e.get("outcome_24h") or "").lower() == "abandoned"]
    null_price = [e for e in abandoned if _v100_num(e.get("price_chg_24h_plus")) is None]
    def _liq_over(rows_, threshold):
        return [e for e in rows_ if (_v100_num(e.get("liquidity_usd")) or 0) > threshold]
    suspect = _liq_over(null_price, 100000)
    by_verdict = {}
    for e in suspect:
        v = str(e.get("verdict") or "unknown").lower()
        by_verdict[v] = by_verdict.get(v, 0) + 1
    examples = sorted(suspect, key=lambda e: _v100_num(e.get("liquidity_usd")) or 0, reverse=True)[:15]
    return {
        "version": VERSION,
        "resolved": len(rows),
        "abandoned_total": len(abandoned),
        "abandoned_null_price": len(null_price),
        "suspect_liq_over_100k": len(suspect),
        "suspect_liq_over_500k": len(_liq_over(null_price, 500000)),
        "suspect_liq_over_1m": len(_liq_over(null_price, 1000000)),
        "suspect_by_verdict": by_verdict,
        "suspect_share_of_all_bad": round(
            len(suspect) / max(1, sum(1 for e in rows if _v100_is_bad(e))), 4
        ),
        "top_suspect_examples": [_v100_example(e) for e in examples],
        "note": "Abandoned + no price data + high liquidity at check time looks like a data-fetch failure labeled as death, not a real death.",
    }


def _v102_guard_sim(entries):
    rows = _v101_resolved(entries)
    ok_rows = [e for e in rows if str(e.get("verdict") or "").lower() == "ok"]
    def _has_hype(e):
        return any(f in _V102_HYPE_FLAGS for f in _v102_flags(e))
    def _sim(label, subset):
        kept = [e for e in subset if not _has_hype(e)]
        downgraded = [e for e in subset if _has_hype(e)]
        return {
            "window": label,
            "ok_before": _v102_rate(subset),
            "ok_after_guard": _v102_rate(kept),
            "downgraded_to_caution": _v102_rate(downgraded),
        }
    post = [e for e in ok_rows if (_v100_day(e) or "") >= _V102_ERA_CUT]
    per_flag = {}
    for flag in _V102_HYPE_FLAGS:
        hit = [e for e in ok_rows if flag in _v102_flags(e)]
        if hit:
            per_flag[flag] = _v102_rate(hit)
    return {
        "version": VERSION,
        "hype_flags": list(_V102_HYPE_FLAGS),
        "pooled": _sim("all", ok_rows),
        "post_era_cut": _sim("from " + _V102_ERA_CUT, post),
        "per_flag_inside_ok": per_flag,
        "note": "Simulation only. If ok_after_guard bad_rate drops hard while downgraded group is near 100% bad, the guard is safe to apply to live scoring.",
    }


_v102_orig_install = install


def install(app, g=None):
    result = _v102_orig_install(app, g)
    try:
        from fastapi import Request
        from fastapi.responses import JSONResponse

        async def _health(request):
            return JSONResponse({"ok": True, "version": VERSION, "feature": "label-audit-guard-sim", "via": "asgi-intercept"})

        def _wrap(fn, err):
            async def _handler(request):
                try:
                    return JSONResponse(fn(_v100_fetch_ledger()))
                except Exception as exc:
                    return JSONResponse({"error": err, "detail": str(exc), "version": VERSION}, status_code=503)
            return _handler

        _handlers = {
            "/v102-health": _health,
            "/label-audit": _wrap(_v102_label_audit, "label_audit_unavailable"),
            "/guard-sim": _wrap(_v102_guard_sim, "guard_sim_unavailable"),
        }

        class _V102ASGI:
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
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V102ASGI):
            app.inner = _V102ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V102ASGI)
            mode = "middleware"
        print("[v102] ASGI intercept installed mode=" + mode + " routes=/label-audit,/guard-sim")
    except Exception as exc:
        print("[v102] intercept failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V103 APPEND PATCH - Hype guard applied to live /omni
# Paste at the END of outcome_v92.py, AFTER the V102 patch.
# Evidence (ledger, resolved n=5491):
#   OK + new_pair        62/63 bad, median -99.3%
#   OK + high_activity   47/50 bad, median -99.9%
#   OK + high_turnover   30/31 bad, median -99.8%
#   OK + dip_absorbed    22/23 bad, median -99.7%
#   OK + very_new_pair   21/22 bad, median -99.8%
# Rule: verdict ok + any hard hype flag -> downgrade to caution.
# volume_spike / extreme_volume_spike excluded: only ~65% bad
# inside OK, too weak for a hard guard.
# Original verdict preserved in original_verdict + guard_applied.
# ============================================================

VERSION = "V103"
_V103_HARD_FLAGS = (
    "new_pair", "very_new_pair", "brand_new_pair",
    "high_activity", "high_turnover", "extreme_turnover",
    "dip_absorbed", "strong_momentum", "late_entry_risk",
)


def _v103_apply_guard(data):
    if not isinstance(data, dict):
        return False
    verdict = str(data.get("verdict") or "").lower()
    if verdict != "ok":
        return False
    flags = data.get("flags")
    if not isinstance(flags, list):
        return False
    matched = [f for f in flags if isinstance(f, str) and f in _V103_HARD_FLAGS]
    if not matched:
        return False
    data["original_verdict"] = "ok"
    data["verdict"] = "caution"
    if str(data.get("action") or "").lower() in ("ok", "pass", "buy", "hold", ""):
        data["action"] = "review"
    decision = data.get("decision")
    if isinstance(decision, dict) and str(decision.get("verdict") or "").lower() == "ok":
        decision["original_verdict"] = "ok"
        decision["verdict"] = "caution"
    data["guard_applied"] = {
        "rule": "hype_guard_v103",
        "matched_flags": matched,
        "from": "ok",
        "to": "caution",
        "evidence": "In 5,491 resolved TVibe checks, OK tokens carrying these hype/new-pair flags died 94-98% of the time with median price change near -99%.",
    }
    return True


_v103_orig_install = install


def install(app, g=None):
    result = _v103_orig_install(app, g)
    try:
        from fastapi import Request
        from fastapi.responses import JSONResponse

        class _V103ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v103-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "hype-guard-live", "hard_flags": list(_V103_HARD_FLAGS)})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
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
                if not isinstance(data, dict) or not _v103_apply_guard(data):
                    for m in messages:
                        await send(m)
                    return
                new_body = json.dumps(data).encode()
                headers = [(k, v) for k, v in start.get("headers", [])
                           if k.lower() not in (b"content-length", b"content-encoding", b"etag")]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": start["status"], "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V103ASGI):
            app.inner = _V103ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V103ASGI)
            mode = "middleware"
        print("[v103] hype guard installed mode=" + mode + " on /omni")
    except Exception as exc:
        print("[v103] guard install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V104 APPEND PATCH - Restore /home landing (lean)
# Paste at the END of outcome_v92.py, AFTER the V103 patch.
# The full V97 base is still missing from outcome_v92.py, so
# /home 404s. This restores a lean landing without re-pasting
# 1000+ lines: check box -> /omni (hype guard V103 included),
# measured proof numbers, copy-summary, ref passthrough.
# ============================================================

VERSION = "V104"

_V104_HOME_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TVibe Signal - Solana token risk check</title>
<meta name="description" content="Paste a Solana mint. Get a measured risk verdict backed by 5,491 resolved outcome checks.">
<style>
body{margin:0;background:#07090d;color:#e8ecf1;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:680px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:30px;margin:6px 0 4px}
.sub{color:#9aa7b4;margin:0 0 22px;line-height:1.5}
.box{display:flex;gap:8px}
input{flex:1;background:#10151d;border:1px solid #26303d;border-radius:10px;color:#fff;padding:14px;font-size:15px;min-width:0}
button{background:#00e5a0;border:0;border-radius:10px;padding:14px 20px;font-weight:700;font-size:15px;cursor:pointer;color:#04241a}
button:disabled{opacity:.5}
#out{margin-top:20px;background:#10151d;border:1px solid #26303d;border-radius:12px;padding:18px;display:none;line-height:1.55}
.verdict{font-size:26px;font-weight:800;letter-spacing:.5px}
.ok{color:#00e5a0}.caution{color:#ffd166}.avoid{color:#ff4d8d}
.flags{color:#9aa7b4;font-size:14px;word-break:break-word}
.guard{background:#1d1710;border:1px solid #4d3a17;border-radius:10px;padding:12px;margin-top:12px;font-size:14px}
.proof{margin-top:26px;color:#9aa7b4;font-size:14px;line-height:1.65}
.proof b{color:#e8ecf1}
a{color:#00cfff}
.copy{margin-top:14px;background:#1a222e;color:#e8ecf1;border:1px solid #26303d}
.small{font-size:13px;color:#6b7885;margin-top:18px;line-height:1.6}
</style>
</head>
<body>
<div class="wrap">
<h1>TVibe Signal</h1>
<p class="sub">Paste a Solana mint. Get a risk verdict measured against real 24h+ outcomes, not vibes.</p>
<div class="box">
<input id="mint" placeholder="Paste mint address" autocomplete="off" spellcheck="false">
<button id="btn" onclick="check()">CHECK</button>
</div>
<div id="out"></div>
<div class="proof">
<b>Measured, not promised.</b> 5,491 resolved checks in the ledger.
Since Dec 5, tokens marked <b>OK</b> ended bad <b>41.5%</b> of the time vs a 60.9% base rate.
Tokens marked <b>AVOID</b> ended bad <b>71.6%</b>.
OK tokens carrying hype flags died 94-98% historically, so the hype guard now downgrades them automatically.
Raw data: <a href="/proof-pack">/proof-pack</a> - <a href="/era-split">/era-split</a> - <a href="/guard-sim">/guard-sim</a>
</div>
<p class="small">Want the full risk setup for your trading? DM <b>SETUP</b> to <a href="https://x.com/realTVibe">@realTVibe</a> on X.
This is a risk filter, not financial advice. No verdict makes a token safe.</p>
</div>
<script>
var lastSummary = "";
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
async function check(){
  var m = document.getElementById("mint").value.trim();
  var out = document.getElementById("out");
  var btn = document.getElementById("btn");
  out.style.display = "block";
  if(!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(m)){
    out.innerHTML = "That does not look like a Solana mint (32-44 base58 chars). Paste the full address.";
    return;
  }
  btn.disabled = true;
  out.innerHTML = "Checking live... first request can take a few seconds.";
  try{
    var r = await fetch("/omni?mint=" + encodeURIComponent(m), {cache:"no-store"});
    var d = await r.json().catch(function(){return {};});
    if(!r.ok){
      out.innerHTML = "<b>Error " + r.status + "</b><br>" + esc(d.detail || d.error || "No pair found or upstream unavailable. Retry in a few seconds.");
      return;
    }
    var verdict = String(d.verdict || (d.decision && d.decision.verdict) || "unknown").toLowerCase();
    var risk = (d.risk_score != null ? d.risk_score : (d.score != null ? d.score : "?"));
    var flags = Array.isArray(d.flags) ? d.flags.join(", ") : "";
    var html = '<div class="verdict ' + esc(verdict) + '">' + esc(verdict.toUpperCase()) + "</div>";
    html += "<div>Risk score: <b>" + esc(risk) + "</b></div>";
    if(d.plain_english){ html += "<p>" + esc(typeof d.plain_english === "string" ? d.plain_english : JSON.stringify(d.plain_english)) + "</p>"; }
    if(flags){ html += '<p class="flags">Flags: ' + esc(flags) + "</p>"; }
    if(d.guard_applied){
      html += '<div class="guard"><b>Hype guard applied:</b> downgraded from OK to CAUTION because of ' +
        esc((d.guard_applied.matched_flags || []).join(", ")) + ".<br>" + esc(d.guard_applied.evidence || "") + "</div>";
    }
    if(d.measured_calibration){
      html += '<p class="flags">Measured calibration: ' + esc(JSON.stringify(d.measured_calibration)) + "</p>";
    }
    lastSummary = "TVibe check: " + verdict.toUpperCase() + " (risk " + risk + ") " + m +
      (flags ? " flags: " + flags : "") + " https://signal-api-24q4.onrender.com/home";
    html += '<button class="copy" onclick="copySummary()">Copy summary</button>';
    html += ' <a href="/omni?mint=' + encodeURIComponent(m) + '" target="_blank">Open raw JSON</a>';
    out.innerHTML = html;
  }catch(e){
    out.innerHTML = "Network error. Retry in a few seconds.";
  }finally{
    btn.disabled = false;
  }
}
function copySummary(){
  if(navigator.clipboard){ navigator.clipboard.writeText(lastSummary); }
}
document.getElementById("mint").addEventListener("keydown", function(e){ if(e.key === "Enter"){ check(); } });
var q = new URLSearchParams(location.search);
if(q.get("mint")){ document.getElementById("mint").value = q.get("mint"); check(); }
</script>
</body>
</html>
"""


_v104_orig_install = install


def install(app, g=None):
    result = _v104_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V104ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/home", "/landing"):
                    resp = HTMLResponse(_V104_HOME_HTML)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v104-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "home-restored"})
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V104ASGI):
            app.inner = _V104ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V104ASGI)
            mode = "middleware"
        print("[v104] home restored mode=" + mode + " routes=/home,/landing")
    except Exception as exc:
        print("[v104] home install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V105 APPEND PATCH - Data Reliability Loop (measure+verify)
# Paste at the END of outcome_v92.py, AFTER the V104 patch.
# This is Loop #1 from the Graph+Loop design, lean version:
#   measure every /omni response (latency, status, completeness)
#   verify completeness, inject data_quality into the response
#   retry once on 429/5xx/empty, count retry success
#   persist daily counters to Upstash hash reliability:YYYYMMDD
#   read it back at /reliability
# No agents, no Celery. Nodes are functions, state is Upstash.
# ============================================================
import threading as _v105_threading

VERSION = "V105"
_V105_FIELDS = (
    "verdict", "risk_score", "flags", "liquidity_usd",
    "price_usd", "volume_24h", "age_h", "breakdown",
    "lp_lock", "onchain", "dev",
)
_V105_STATS = {
    "since_boot_at": None,
    "total": 0, "ok": 0, "partial": 0, "empty": 0,
    "error": 0, "rate_limited": 0,
    "retries": 0, "retry_success": 0,
    "latency_ms": [],
    "missing_fields": {},
    "recent": [],
}


def _v105_day_key():
    return "reliability:" + time.strftime("%Y%m%d", time.gmtime())


def _v105_persist(fields):
    def _run():
        try:
            base, tok = _v100_upstash_conf()
            if not base or not tok:
                return
            for field in fields:
                _v100_call(base, tok, "/hincrby/" + _v105_day_key() + "/" + field + "/1", timeout=5)
        except Exception:
            pass
    _v105_threading.Thread(target=_run, daemon=True).start()


def _v105_completeness(data):
    if not isinstance(data, dict):
        return 0.0, list(_V105_FIELDS)
    present = []
    missing = []
    for field in _V105_FIELDS:
        value = data.get(field)
        if value is None or value == "" or value == {} or value == []:
            # flags=[] is valid data, not missing
            if field == "flags" and isinstance(value, list):
                present.append(field)
            else:
                missing.append(field)
        else:
            present.append(field)
    score = round(len(present) / len(_V105_FIELDS), 3) if _V105_FIELDS else 0.0
    return score, missing


def _v105_record(status, latency_ms, completeness, missing, retried, retry_ok):
    if _V105_STATS["since_boot_at"] is None:
        _V105_STATS["since_boot_at"] = int(time.time())
    _V105_STATS["total"] += 1
    if status == 429:
        kind = "rate_limited"
    elif status is None or status >= 500:
        kind = "error"
    elif completeness == 0:
        kind = "empty"
    elif completeness < 0.7:
        kind = "partial"
    else:
        kind = "ok"
    _V105_STATS[kind] += 1
    if retried:
        _V105_STATS["retries"] += 1
        if retry_ok:
            _V105_STATS["retry_success"] += 1
    lat = _V105_STATS["latency_ms"]
    lat.append(round(latency_ms, 1))
    if len(lat) > 500:
        del lat[: len(lat) - 500]
    for field in missing:
        _V105_STATS["missing_fields"][field] = _V105_STATS["missing_fields"].get(field, 0) + 1
    _V105_STATS["recent"].append({
        "ts": int(time.time()), "status": status, "kind": kind,
        "latency_ms": round(latency_ms, 1), "completeness": completeness,
        "missing": missing, "retried": retried,
    })
    if len(_V105_STATS["recent"]) > 50:
        del _V105_STATS["recent"][: len(_V105_STATS["recent"]) - 50]
    persist = ["total", kind]
    if retried:
        persist.append("retries")
        if retry_ok:
            persist.append("retry_success")
    _v105_persist(persist)
    return kind


def _v105_report():
    total = _V105_STATS["total"] or 0
    lat = sorted(_V105_STATS["latency_ms"])
    def _pct(p):
        if not lat:
            return None
        idx = int(round((p / 100.0) * (len(lat) - 1)))
        return lat[max(0, min(len(lat) - 1, idx))]
    today = {}
    try:
        base, tok = _v100_upstash_conf()
        if base and tok:
            raw = _v100_call(base, tok, "/hgetall/" + _v105_day_key(), timeout=5) or []
            if isinstance(raw, list):
                for i in range(0, len(raw) - 1, 2):
                    try:
                        today[str(raw[i])] = int(raw[i + 1])
                    except Exception:
                        today[str(raw[i])] = raw[i + 1]
    except Exception:
        today = {"error": "upstash_read_failed"}
    return {
        "version": VERSION,
        "since_boot_at": _V105_STATS["since_boot_at"],
        "total": total,
        "ok": _V105_STATS["ok"],
        "partial": _V105_STATS["partial"],
        "empty": _V105_STATS["empty"],
        "error": _V105_STATS["error"],
        "rate_limited": _V105_STATS["rate_limited"],
        "ok_rate": round(_V105_STATS["ok"] / total, 4) if total else None,
        "retries": _V105_STATS["retries"],
        "retry_success": _V105_STATS["retry_success"],
        "latency_ms": {"p50": _pct(50), "p95": _pct(95), "max": lat[-1] if lat else None},
        "missing_fields_top": dict(sorted(_V105_STATS["missing_fields"].items(), key=lambda kv: -kv[1])[:10]),
        "today_upstash": today,
        "recent": list(reversed(_V105_STATS["recent"][-10:])),
        "note": "Completeness = share of expected fields present in /omni JSON. partial < 0.7. Retry fires once on 429/5xx/empty.",
    }


_v105_orig_install = install


def install(app, g=None):
    result = _v105_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V105ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def _call_inner(self, scope, receive):
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                return messages, start, body

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v105-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "data-reliability-loop"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/reliability":
                    resp = JSONResponse(_v105_report())
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                started = time.time()
                messages, start, body = await self._call_inner(scope, receive)
                status = start.get("status") if start else None
                retried = False
                retry_ok = False

                if status is None or status == 429 or status >= 500 or not body:
                    retried = True
                    try:
                        import asyncio as _asyncio
                        await _asyncio.sleep(0.8)
                    except Exception:
                        pass

                    async def _empty_receive():
                        return {"type": "http.request", "body": b"", "more_body": False}

                    messages2, start2, body2 = await self._call_inner(scope, _empty_receive)
                    status2 = start2.get("status") if start2 else None
                    if status2 == 200 and body2:
                        messages, start, body, status = messages2, start2, body2, status2
                        retry_ok = True

                latency_ms = (time.time() - started) * 1000.0
                data = None
                if body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                    except Exception:
                        data = None
                completeness, missing = _v105_completeness(data if isinstance(data, dict) else None)
                kind = _v105_record(status, latency_ms, completeness, missing, retried, retry_ok)

                if isinstance(data, dict) and status == 200:
                    data["data_quality"] = {
                        "completeness": completeness,
                        "missing_fields": missing,
                        "reliability": kind,
                        "latency_ms": round(latency_ms, 1),
                        "retried": retried,
                    }
                    new_body = json.dumps(data).encode()
                    headers = [(k, v) for k, v in (start.get("headers", []) if start else [])
                               if k.lower() not in (b"content-length", b"content-encoding", b"etag")]
                    headers.append((b"content-length", str(len(new_body)).encode()))
                    await send({"type": "http.response.start", "status": status, "headers": headers})
                    await send({"type": "http.response.body", "body": new_body})
                    return

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V105ASGI):
            app.inner = _V105ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V105ASGI)
            mode = "middleware"
        print("[v105] data reliability loop installed mode=" + mode + " routes=/reliability")
    except Exception as exc:
        print("[v105] reliability install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V106 APPEND PATCH - Omni schema normalization + guard fix
# Paste at the END of outcome_v92.py, AFTER the V105 patch.
# Live /omni shape (verified 2026-12-25):
#   decision.verdict / decision.risk_score / filter.live_verdict
#   NO top-level verdict, risk_score or flags.
# Consequences fixed here:
#   V105 completeness measured the wrong schema (0.091 false)
#   V104 /home read top-level fields and showed risk "?"
#   V103 hype guard looked for top-level flags, may never fire
# V106 sits outermost: normalizes aliases, recomputes
# data_quality on the real schema, shadows /reliability with
# corrected counters, and applies the hype guard to the real
# live verdict using exact flags if present anywhere in the
# payload, else caution/blocker phrases.
# ============================================================
import threading as _v106_threading

VERSION = "V106"
_V106_HARD_FLAGS = (
    "new_pair", "very_new_pair", "brand_new_pair",
    "high_activity", "high_turnover", "extreme_turnover",
    "dip_absorbed", "strong_momentum", "late_entry_risk",
)
_V106_PHRASES = (
    "new pair", "very new", "minutes old", "momentum",
    "volume spike", "high activity", "turnover",
    "late entry", "dip absorbed",
)
_V106_STATS = {
    "since_boot_at": None, "total": 0, "ok": 0, "partial": 0,
    "empty": 0, "error": 0, "rate_limited": 0,
    "guard_fired": 0, "latency_ms": [], "recent": [],
}


def _v106_get(data, path):
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _v106_collect_flags(obj, depth=0):
    found = []
    if depth > 4:
        return found
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in ("flags", "research_flags", "pre_rug") and isinstance(value, list):
                found.extend([x for x in value if isinstance(x, str)])
            elif isinstance(value, (dict, list)):
                found.extend(_v106_collect_flags(value, depth + 1))
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                found.extend(_v106_collect_flags(item, depth + 1))
    return found


def _v106_completeness(data):
    checks = {
        "mint": data.get("mint"),
        "token": data.get("token"),
        "decision.verdict": _v106_get(data, "decision.verdict"),
        "decision.risk_score": _v106_get(data, "decision.risk_score"),
        "filter.live_verdict": _v106_get(data, "filter.live_verdict"),
        "liquidity_usd": data.get("liquidity_usd"),
        "pair_age_minutes": data.get("pair_age_minutes"),
        "security": data.get("security"),
        "summary": data.get("summary"),
        "community": data.get("community"),
        "debate": data.get("debate"),
    }
    missing = [k for k, v in checks.items() if v is None or v == "" or v == {}]
    score = round((len(checks) - len(missing)) / len(checks), 3)
    return score, missing


def _v106_is_partial(data, completeness):
    if completeness < 0.8:
        return True
    security = data.get("security") if isinstance(data.get("security"), dict) else {}
    if security.get("available") is False:
        return True
    if "market_only" in str(data.get("summary") or ""):
        return True
    unknowns = _v106_get(data, "decision.unknowns") or []
    if any("did not answer" in str(u) for u in unknowns):
        return True
    return False


def _v106_normalize(data):
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
    filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}
    security = data.get("security") if isinstance(data.get("security"), dict) else {}

    live_verdict = str(filt.get("live_verdict") or decision.get("verdict") or "").lower() or None
    exact_flags = _v106_collect_flags(data)
    matched = [f for f in exact_flags if f in _V106_HARD_FLAGS]
    phrases = []
    for text in list(decision.get("blockers") or []) + list(decision.get("cautions") or []):
        low = str(text).lower()
        for phrase in _V106_PHRASES:
            if phrase in low:
                phrases.append(phrase)

    guard_fired = False
    if live_verdict == "ok" and (matched or phrases):
        guard_fired = True
        live_verdict = "caution"
        if filt:
            filt["original_live_verdict"] = "ok"
            filt["live_verdict"] = "caution"
            filt["pass"] = False
            reasons = filt.get("reasons") if isinstance(filt.get("reasons"), list) else []
            reasons.append("hype_guard_v106: " + ", ".join(matched or phrases))
            filt["reasons"] = reasons
        if decision:
            decision["original_verdict"] = decision.get("verdict")
            decision["verdict"] = "caution"
        data["guard_applied"] = {
            "rule": "hype_guard_v106",
            "matched_flags": matched,
            "matched_phrases": sorted(set(phrases)),
            "from": "ok",
            "to": "caution",
            "evidence": "In 5,491 resolved TVibe checks, OK tokens carrying hype/new-pair flags died 94-98% of the time with median price change near -99%.",
        }
        summary = str(data.get("summary") or "")
        if ": OK" in summary:
            data["summary"] = summary.replace(": OK", ": CAUTION (hype guard)", 1)

    if live_verdict:
        data["verdict"] = live_verdict
    if decision.get("risk_score") is not None:
        data["risk_score"] = decision.get("risk_score")
    reasons_text = list(decision.get("blockers") or []) + list(decision.get("cautions") or [])
    data["flags"] = exact_flags if exact_flags else reasons_text
    data["cautions"] = decision.get("cautions") or []
    data["blockers"] = decision.get("blockers") or []
    data["unknowns"] = decision.get("unknowns") or []
    if decision.get("measured_calibration") is not None:
        data["measured_calibration"] = decision.get("measured_calibration")
    if data.get("summary") and not data.get("plain_english"):
        data["plain_english"] = data.get("summary")
    age_min = data.get("pair_age_minutes")
    if isinstance(age_min, (int, float)):
        data["age_h"] = round(age_min / 60.0, 2)
    if security:
        data["lp_lock"] = {
            "pct_locked": security.get("lp_locked_pct"),
            "source": security.get("lp_source"),
        }
        data["onchain"] = {
            "mint_authority_revoked": security.get("mint_authority_revoked"),
            "freeze_authority_revoked": security.get("freeze_authority_revoked"),
            "top10_holders_pct": security.get("top10_holders_pct"),
        }
    return guard_fired


def _v106_persist(fields):
    def _run():
        try:
            base, tok = _v100_upstash_conf()
            if not base or not tok:
                return
            key = "reliability2:" + time.strftime("%Y%m%d", time.gmtime())
            for field in fields:
                _v100_call(base, tok, "/hincrby/" + key + "/" + field + "/1", timeout=5)
        except Exception:
            pass
    _v106_threading.Thread(target=_run, daemon=True).start()


def _v106_record(status, latency_ms, kind, completeness, guard_fired, token):
    if _V106_STATS["since_boot_at"] is None:
        _V106_STATS["since_boot_at"] = int(time.time())
    _V106_STATS["total"] += 1
    _V106_STATS[kind] += 1
    if guard_fired:
        _V106_STATS["guard_fired"] += 1
    lat = _V106_STATS["latency_ms"]
    lat.append(round(latency_ms, 1))
    if len(lat) > 500:
        del lat[: len(lat) - 500]
    _V106_STATS["recent"].append({
        "ts": int(time.time()), "token": token, "status": status,
        "kind": kind, "latency_ms": round(latency_ms, 1),
        "completeness": completeness, "guard_fired": guard_fired,
    })
    if len(_V106_STATS["recent"]) > 50:
        del _V106_STATS["recent"][: len(_V106_STATS["recent"]) - 50]
    fields = ["total", kind]
    if guard_fired:
        fields.append("guard_fired")
    _v106_persist(fields)


def _v106_report():
    total = _V106_STATS["total"]
    lat = sorted(_V106_STATS["latency_ms"])
    def _pct(p):
        if not lat:
            return None
        idx = int(round((p / 100.0) * (len(lat) - 1)))
        return lat[max(0, min(len(lat) - 1, idx))]
    today = {}
    try:
        base, tok = _v100_upstash_conf()
        if base and tok:
            key = "reliability2:" + time.strftime("%Y%m%d", time.gmtime())
            raw = _v100_call(base, tok, "/hgetall/" + key, timeout=5) or []
            if isinstance(raw, list):
                for i in range(0, len(raw) - 1, 2):
                    try:
                        today[str(raw[i])] = int(raw[i + 1])
                    except Exception:
                        today[str(raw[i])] = raw[i + 1]
    except Exception:
        today = {"error": "upstash_read_failed"}
    return {
        "version": VERSION,
        "schema": "omni-nested-decision",
        "since_boot_at": _V106_STATS["since_boot_at"],
        "total": total,
        "ok": _V106_STATS["ok"],
        "partial": _V106_STATS["partial"],
        "empty": _V106_STATS["empty"],
        "error": _V106_STATS["error"],
        "rate_limited": _V106_STATS["rate_limited"],
        "ok_rate": round(_V106_STATS["ok"] / total, 4) if total else None,
        "guard_fired": _V106_STATS["guard_fired"],
        "latency_ms": {"p50": _pct(50), "p95": _pct(95), "max": lat[-1] if lat else None},
        "today_upstash": today,
        "recent": list(reversed(_V106_STATS["recent"][-10:])),
        "note": "V106 corrected schema. partial = security unavailable, market_only, RPC did not answer, or completeness < 0.8.",
    }


_v106_orig_install = install


def install(app, g=None):
    result = _v106_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V106ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v106-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "omni-schema-normalization-guard-fix"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/reliability":
                    resp = JSONResponse(_v106_report())
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                started = time.time()
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                latency_ms = (time.time() - started) * 1000.0
                data = None
                if body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                    except Exception:
                        data = None

                if not isinstance(data, dict) or status != 200:
                    kind = "rate_limited" if status == 429 else ("error" if (status is None or status >= 500) else "empty")
                    _v106_record(status, latency_ms, kind, 0.0, False, None)
                    for m in messages:
                        await send(m)
                    return

                completeness, missing = _v106_completeness(data)
                guard_fired = _v106_normalize(data)
                kind = "partial" if _v106_is_partial(data, completeness) else "ok"
                data["data_quality"] = {
                    "completeness": completeness,
                    "missing_fields": missing,
                    "reliability": kind,
                    "latency_ms": round(latency_ms, 1),
                    "schema": "omni-nested-decision",
                    "guard_fired": guard_fired,
                }
                _v106_record(status, latency_ms, kind, completeness, guard_fired, data.get("token"))

                new_body = json.dumps(data).encode()
                headers = [(k, v) for k, v in (start.get("headers", []) if start else [])
                           if k.lower() not in (b"content-length", b"content-encoding", b"etag")]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V106ASGI):
            app.inner = _V106ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V106ASGI)
            mode = "middleware"
        print("[v106] omni normalization installed mode=" + mode)
    except Exception as exc:
        print("[v106] normalization install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V107 APPEND PATCH - Omni cache + Home v2
# Paste at the END of outcome_v92.py, AFTER the V106 patch.
# Evidence: BONK check took 12.60s then 12.08s (systematic RPC
# timeout, not cold start). WIF 1.7s. filter.valid_for_s already
# declares freshness (30s caution / 120s ok), so cache per mint
# for exactly that long. Cached replies are labelled cached.
# Home v2: one-tap example tokens, cautions/unknowns lists,
# data-quality badge, no raw calibration JSON.
# ============================================================
from urllib.parse import parse_qs as _v107_parse_qs

VERSION = "V107"
_V107_CACHE = {}
_V107_CACHE_STATS = {"hits": 0, "misses": 0, "stores": 0}

_V107_HOME_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TVibe Signal - Solana token risk check</title>
<meta name="description" content="Paste a Solana mint. Get a measured risk verdict backed by 5,491 resolved outcome checks.">
<style>
body{margin:0;background:#07090d;color:#e8ecf1;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:680px;margin:0 auto;padding:28px 18px 60px}
h1{font-size:30px;margin:6px 0 4px}
.sub{color:#9aa7b4;margin:0 0 18px;line-height:1.5}
.box{display:flex;gap:8px}
input{flex:1;background:#10151d;border:1px solid #26303d;border-radius:10px;color:#fff;padding:14px;font-size:15px;min-width:0}
button{background:#00e5a0;border:0;border-radius:10px;padding:14px 20px;font-weight:700;font-size:15px;cursor:pointer;color:#04241a}
button:disabled{opacity:.5}
.examples{margin:12px 0 0;display:flex;gap:8px;flex-wrap:wrap}
.examples button{background:#1a222e;color:#e8ecf1;border:1px solid #26303d;padding:9px 14px;font-size:14px}
#out{margin-top:20px;background:#10151d;border:1px solid #26303d;border-radius:12px;padding:18px;display:none;line-height:1.55}
.verdict{font-size:28px;font-weight:800;letter-spacing:.5px}
.ok{color:#00e5a0}.caution{color:#ffd166}.avoid{color:#ff4d8d}
.meta{color:#9aa7b4;font-size:14px}
.badge{display:inline-block;border:1px solid #26303d;border-radius:999px;padding:3px 10px;font-size:13px;color:#9aa7b4;margin:8px 6px 0 0}
ul{margin:8px 0;padding-left:20px;color:#c7d0da}
.guard{background:#1d1710;border:1px solid #4d3a17;border-radius:10px;padding:12px;margin-top:12px;font-size:14px}
.proof{margin-top:26px;color:#9aa7b4;font-size:14px;line-height:1.65}
.proof b{color:#e8ecf1}
a{color:#00cfff}
.copy{margin-top:14px;background:#1a222e;color:#e8ecf1;border:1px solid #26303d}
.small{font-size:13px;color:#6b7885;margin-top:18px;line-height:1.6}
</style>
</head>
<body>
<div class="wrap">
<h1>TVibe Signal</h1>
<p class="sub">Paste a Solana mint. Get a risk verdict measured against real 24h+ outcomes, not vibes.</p>
<div class="box">
<input id="mint" placeholder="Paste mint address" autocomplete="off" spellcheck="false">
<button id="btn" onclick="check()">CHECK</button>
</div>
<div class="examples">
<button onclick="example('DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263')">Try BONK</button>
<button onclick="example('EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm')">Try WIF</button>
<button onclick="example('7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr')">Try POPCAT</button>
</div>
<div id="out"></div>
<div class="proof">
<b>Measured, not promised.</b> 5,491 resolved checks in the ledger.
Since Dec 5, tokens marked <b>OK</b> ended bad <b>41.5%</b> of the time vs a 60.9% base rate.
Tokens marked <b>AVOID</b> ended bad <b>71.6%</b>.
OK tokens carrying hype flags died 94-98% historically, so the hype guard now downgrades them automatically.
Raw data: <a href="/proof-pack">/proof-pack</a> - <a href="/era-split">/era-split</a> - <a href="/guard-sim">/guard-sim</a> - <a href="/reliability">/reliability</a>
</div>
<p class="small">Want the full risk setup for your trading? DM <b>SETUP</b> to <a href="https://x.com/realTVibe">@realTVibe</a> on X.
This is a risk filter, not financial advice. No verdict makes a token safe.</p>
</div>
<script>
var lastSummary = "";
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
function example(m){document.getElementById("mint").value=m;check();}
function listHtml(title,items){
  if(!items||!items.length){return "";}
  var h="<p class='meta'><b>"+esc(title)+"</b></p><ul>";
  items.forEach(function(x){h+="<li>"+esc(x)+"</li>";});
  return h+"</ul>";
}
async function check(){
  var m=document.getElementById("mint").value.trim();
  var out=document.getElementById("out");
  var btn=document.getElementById("btn");
  out.style.display="block";
  if(!/^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(m)){
    out.innerHTML="That does not look like a Solana mint (32-44 base58 chars). Paste the full address.";
    return;
  }
  btn.disabled=true;
  out.innerHTML="Checking live... a partial-data token can take up to ~12 seconds.";
  try{
    var r=await fetch("/omni?mint="+encodeURIComponent(m),{cache:"no-store"});
    var d=await r.json().catch(function(){return {};});
    if(!r.ok){
      out.innerHTML="<b>Error "+r.status+"</b><br>"+esc(d.detail||d.error||"No pair found or upstream unavailable. Retry in a few seconds.");
      return;
    }
    var verdict=String(d.verdict||(d.filter&&d.filter.live_verdict)||(d.decision&&d.decision.verdict)||"unknown").toLowerCase();
    var risk=(d.risk_score!=null?d.risk_score:(d.decision?d.decision.risk_score:"?"));
    var html='<div class="verdict '+esc(verdict)+'">'+esc(verdict.toUpperCase())+"</div>";
    html+="<div>"+esc(d.token||"Token")+" - risk score <b>"+esc(risk)+"/100</b></div>";
    if(d.plain_english){html+="<p>"+esc(d.plain_english)+"</p>";}
    html+=listHtml("Blockers",d.blockers);
    html+=listHtml("Cautions",d.cautions);
    html+=listHtml("Unknowns",d.unknowns);
    if(d.guard_applied){
      html+='<div class="guard"><b>Hype guard applied:</b> downgraded from OK to CAUTION.<br>'+esc(d.guard_applied.evidence||"")+"</div>";
    }
    var dq=d.data_quality||{};
    if(dq.reliability){html+='<span class="badge">data: '+esc(dq.reliability)+"</span>";}
    if(dq.completeness!=null){html+='<span class="badge">completeness: '+esc(Math.round(dq.completeness*100))+"%</span>";}
    if(dq.latency_ms!=null){html+='<span class="badge">'+esc((dq.latency_ms/1000).toFixed(1))+"s</span>";}
    if(dq.cached){html+='<span class="badge">cached '+esc(dq.cache_age_s)+"s ago</span>";}
    lastSummary="TVibe check: "+(d.token||m)+" "+verdict.toUpperCase()+" (risk "+risk+"/100) "+
      (d.plain_english||"")+" https://signal-api-24q4.onrender.com/home?mint="+m;
    html+='<br><button class="copy" onclick="copySummary()">Copy summary</button>';
    html+=' <a href="/omni?mint='+encodeURIComponent(m)+'" target="_blank">Open raw JSON</a>';
    out.innerHTML=html;
  }catch(e){
    out.innerHTML="Network error. Retry in a few seconds.";
  }finally{
    btn.disabled=false;
  }
}
function copySummary(){if(navigator.clipboard){navigator.clipboard.writeText(lastSummary);}}
document.getElementById("mint").addEventListener("keydown",function(e){if(e.key==="Enter"){check();}});
var q=new URLSearchParams(location.search);
if(q.get("mint")){document.getElementById("mint").value=q.get("mint");check();}
</script>
</body>
</html>
"""


def _v107_mint_from_scope(scope):
    try:
        qs = (scope.get("query_string") or b"").decode(errors="ignore")
        values = _v107_parse_qs(qs).get("mint") or []
        return values[0].strip() if values else None
    except Exception:
        return None


_v107_orig_install = install


def install(app, g=None):
    result = _v107_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V107ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/home", "/landing"):
                    resp = HTMLResponse(_V107_HOME_HTML)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v107-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "omni-cache-home-v2", "cache": dict(_V107_CACHE_STATS), "cached_mints": len(_V107_CACHE)})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                mint = _v107_mint_from_scope(scope)
                now = time.time()
                if mint:
                    hit = _V107_CACHE.get(mint)
                    if hit and hit["expires_at"] > now:
                        _V107_CACHE_STATS["hits"] += 1
                        try:
                            data = json.loads(hit["body"].decode(errors="ignore"))
                            dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
                            dq["cached"] = True
                            dq["cache_age_s"] = round(now - hit["stored_at"], 1)
                            data["data_quality"] = dq
                            body = json.dumps(data).encode()
                        except Exception:
                            body = hit["body"]
                        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"x-tvibe-cache", b"hit")]})
                        await send({"type": "http.response.body", "body": body})
                        return
                    _V107_CACHE_STATS["misses"] += 1

                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None

                if mint and status == 200 and body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                        filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}
                        ttl = filt.get("valid_for_s")
                        ttl = float(ttl) if isinstance(ttl, (int, float)) else 60.0
                        ttl = max(15.0, min(120.0, ttl))
                        if data.get("verdict"):
                            _V107_CACHE[mint] = {"body": body, "stored_at": time.time(), "expires_at": time.time() + ttl, "ttl_s": ttl}
                            _V107_CACHE_STATS["stores"] += 1
                            if len(_V107_CACHE) > 200:
                                oldest = sorted(_V107_CACHE.items(), key=lambda kv: kv[1]["stored_at"])[:50]
                                for key, _ in oldest:
                                    _V107_CACHE.pop(key, None)
                    except Exception:
                        pass

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V107ASGI):
            app.inner = _V107ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V107ASGI)
            mode = "middleware"
        print("[v107] omni cache + home v2 installed mode=" + mode)
    except Exception as exc:
        print("[v107] cache/home install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V108 APPEND PATCH - Stale-labelled cache policy
# Paste at the END of outcome_v92.py, AFTER the V107 patch.
# Problem: V107 cached caution verdicts for valid_for_s=30s.
# Correct for agent gating, useless for humans: by the time a
# user screenshots and taps again, the 13s RPC timeout repeats.
# V108 outermost cache: partial 300s, caution 180s, ok 120s,
# avoid 60s. Anything older than filter.valid_for_s is served
# with cache.stale=true and age labelled. valid_for_s itself
# is never extended.
# ============================================================
from urllib.parse import parse_qs as _v108_parse_qs

VERSION = "V108"
_V108_CACHE = {}
_V108_STATS = {"hits": 0, "stale_hits": 0, "misses": 0, "stores": 0}


def _v108_mint(scope):
    try:
        qs = (scope.get("query_string") or b"").decode(errors="ignore")
        values = _v108_parse_qs(qs).get("mint") or []
        return values[0].strip() if values else None
    except Exception:
        return None


def _v108_ttl(data):
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    verdict = str(data.get("verdict") or "").lower()
    if dq.get("reliability") == "partial":
        return 300.0
    if verdict == "ok":
        return 120.0
    if verdict == "avoid":
        return 60.0
    return 180.0


_v108_orig_install = install


def install(app, g=None):
    result = _v108_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V108ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v108-health", "/cache-stats"):
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "stale-labelled-cache", "cache": dict(_V108_STATS), "cached_mints": len(_V108_CACHE)})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                mint = _v108_mint(scope)
                now = time.time()
                if mint:
                    hit = _V108_CACHE.get(mint)
                    if hit and hit["expires_at"] > now:
                        age = now - hit["stored_at"]
                        stale = age > hit["valid_for_s"]
                        _V108_STATS["hits"] += 1
                        if stale:
                            _V108_STATS["stale_hits"] += 1
                        try:
                            data = json.loads(hit["body"].decode(errors="ignore"))
                            dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
                            dq["cached"] = True
                            dq["cache_age_s"] = round(age, 1)
                            data["data_quality"] = dq
                            data["cache"] = {
                                "age_s": round(age, 1),
                                "ttl_s": hit["ttl_s"],
                                "valid_for_s": hit["valid_for_s"],
                                "stale": stale,
                                "note": "Stale means older than filter.valid_for_s. Display only, re-check before gating size." if stale else "Within filter.valid_for_s.",
                            }
                            body = json.dumps(data).encode()
                        except Exception:
                            body = hit["body"]
                        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"x-tvibe-cache", b"stale-hit" if stale else b"hit")]})
                        await send({"type": "http.response.body", "body": body})
                        return
                    _V108_STATS["misses"] += 1

                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None

                if mint and status == 200 and body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                        if data.get("verdict"):
                            filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}
                            valid_for = filt.get("valid_for_s")
                            valid_for = float(valid_for) if isinstance(valid_for, (int, float)) else 60.0
                            ttl = _v108_ttl(data)
                            _V108_CACHE[mint] = {
                                "body": body,
                                "stored_at": time.time(),
                                "expires_at": time.time() + ttl,
                                "ttl_s": ttl,
                                "valid_for_s": valid_for,
                            }
                            _V108_STATS["stores"] += 1
                            if len(_V108_CACHE) > 200:
                                oldest = sorted(_V108_CACHE.items(), key=lambda kv: kv[1]["stored_at"])[:50]
                                for key, _ in oldest:
                                    _V108_CACHE.pop(key, None)
                    except Exception:
                        pass

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V108ASGI):
            app.inner = _V108ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V108ASGI)
            mode = "middleware"
        print("[v108] stale-labelled cache installed mode=" + mode)
    except Exception as exc:
        print("[v108] cache install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V109 APPEND PATCH - Persistent omni cache in Upstash
# Paste at the END of outcome_v92.py, AFTER the V108 patch.
# Problem: in-memory cache dies on every deploy/restart, so the
# first check after each deploy always pays full upstream cost
# (BONK 5.9-13.5s partial). V109 keeps memory cache plus an
# Upstash copy with the same TTL policy and stale labelling:
# partial 300s, caution 180s, ok 120s, avoid 60s.
# ============================================================
import threading as _v109_threading
from urllib.parse import parse_qs as _v109_parse_qs

VERSION = "V109"
_V109_MEM = {}
_V109_STATS = {"mem_hits": 0, "upstash_hits": 0, "stale_hits": 0, "misses": 0, "stores": 0}


def _v109_mint(scope):
    try:
        qs = (scope.get("query_string") or b"").decode(errors="ignore")
        values = _v109_parse_qs(qs).get("mint") or []
        return values[0].strip() if values else None
    except Exception:
        return None


def _v109_ttl(data):
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    verdict = str(data.get("verdict") or "").lower()
    if dq.get("reliability") == "partial":
        return 300.0
    if verdict == "ok":
        return 120.0
    if verdict == "avoid":
        return 60.0
    return 180.0


def _v109_upstash_get(mint):
    try:
        base, tok = _v100_upstash_conf()
        if not base or not tok:
            return None
        raw = _v100_call(base, tok, "/get/omnicache:" + mint, timeout=5)
        if isinstance(raw, str) and raw:
            env = json.loads(raw)
            if isinstance(env, dict) and isinstance(env.get("data"), dict):
                return env
    except Exception:
        return None
    return None


def _v109_upstash_set(mint, envelope, ttl):
    def _run():
        try:
            base, tok = _v100_upstash_conf()
            if not base or not tok:
                return
            payload = json.dumps(["SET", "omnicache:" + mint, json.dumps(envelope), "EX", str(int(ttl))]).encode()
            req = _v100_urllib_request.Request(
                base,
                data=payload,
                headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
                method="POST",
            )
            with _v100_urllib_request.urlopen(req, timeout=5) as resp:
                resp.read()
        except Exception:
            pass
    _v109_threading.Thread(target=_run, daemon=True).start()


def _v109_serve(data, stored_at, ttl, valid_for, source):
    now = time.time()
    age = now - stored_at
    stale = age > valid_for
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    dq["cached"] = True
    dq["cache_age_s"] = round(age, 1)
    dq["cache_source"] = source
    data["data_quality"] = dq
    data["cache"] = {
        "age_s": round(age, 1),
        "ttl_s": ttl,
        "valid_for_s": valid_for,
        "stale": stale,
        "source": source,
        "note": "Stale means older than filter.valid_for_s. Display only, re-check before gating size." if stale else "Within filter.valid_for_s.",
    }
    return json.dumps(data).encode(), stale


_v109_orig_install = install


def install(app, g=None):
    result = _v109_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V109ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v109-health", "/cache-stats"):
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "persistent-omni-cache", "cache": dict(_V109_STATS), "mem_cached_mints": len(_V109_MEM)})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                mint = _v109_mint(scope)
                now = time.time()
                if mint:
                    hit = _V109_MEM.get(mint)
                    if hit and hit["expires_at"] > now:
                        _V109_STATS["mem_hits"] += 1
                        body, stale = _v109_serve(json.loads(json.dumps(hit["data"])), hit["stored_at"], hit["ttl_s"], hit["valid_for_s"], "memory")
                        if stale:
                            _V109_STATS["stale_hits"] += 1
                        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"x-tvibe-cache", b"mem-hit")]})
                        await send({"type": "http.response.body", "body": body})
                        return
                    env = None
                    try:
                        import asyncio as _asyncio
                        env = await _asyncio.get_event_loop().run_in_executor(None, _v109_upstash_get, mint)
                    except Exception:
                        env = None
                    if env:
                        stored_at = float(env.get("stored_at") or 0)
                        ttl = float(env.get("ttl_s") or 0)
                        valid_for = float(env.get("valid_for_s") or 60)
                        if stored_at and ttl and stored_at + ttl > now:
                            _V109_STATS["upstash_hits"] += 1
                            _V109_MEM[mint] = {"data": env["data"], "stored_at": stored_at, "expires_at": stored_at + ttl, "ttl_s": ttl, "valid_for_s": valid_for}
                            body, stale = _v109_serve(json.loads(json.dumps(env["data"])), stored_at, ttl, valid_for, "upstash")
                            if stale:
                                _V109_STATS["stale_hits"] += 1
                            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"x-tvibe-cache", b"upstash-hit")]})
                            await send({"type": "http.response.body", "body": body})
                            return
                    _V109_STATS["misses"] += 1

                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None

                if mint and status == 200 and body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                        if data.get("verdict"):
                            filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}
                            valid_for = filt.get("valid_for_s")
                            valid_for = float(valid_for) if isinstance(valid_for, (int, float)) else 60.0
                            ttl = _v109_ttl(data)
                            stored_at = time.time()
                            _V109_MEM[mint] = {"data": data, "stored_at": stored_at, "expires_at": stored_at + ttl, "ttl_s": ttl, "valid_for_s": valid_for}
                            _V109_STATS["stores"] += 1
                            _v109_upstash_set(mint, {"stored_at": stored_at, "ttl_s": ttl, "valid_for_s": valid_for, "data": data}, ttl)
                            if len(_V109_MEM) > 200:
                                oldest = sorted(_V109_MEM.items(), key=lambda kv: kv[1]["stored_at"])[:50]
                                for key, _ in oldest:
                                    _V109_MEM.pop(key, None)
                    except Exception:
                        pass

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V109ASGI):
            app.inner = _V109ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V109ASGI)
            mode = "middleware"
        print("[v109] persistent omni cache installed mode=" + mode)
    except Exception as exc:
        print("[v109] persistent cache install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V110 APPEND PATCH - RPC probe + cached latency honesty
# Paste at the END of outcome_v92.py, AFTER the V109 patch.
# 1) GET /rpc-probe?mint=... calls getAccountInfo,
#    getTokenSupply, getTokenLargestAccounts separately on the
#    configured private RPC and on public mainnet, reporting
#    timing/status/error per method. Never returns the RPC URL
#    or key, only the host.
# 2) Cached /omni responses keep original latency in
#    data_quality.original_latency_ms; latency_ms becomes the
#    actual serve time of the cached response.
# ============================================================
import os as _v110_os
import threading as _v110_threading
import urllib.request as _v110_urllib_request
from urllib.parse import parse_qs as _v110_parse_qs, urlparse as _v110_urlparse

VERSION = "V110"


def _v110_rpc_url():
    for name in ("SOLANA_RPC_URL", "HELIUS_RPC_URL", "HELIUS_URL", "HELIUS_RPC", "RPC_URL", "RPC_SOLANA", "RPC_SOLANA_URL", "SOLANA_RPC", "RPC-SOLANA", "rpc-solana", "rpc_solana"):
        value = (_v110_os.environ.get(name) or "").strip()
        if value.startswith("http"):
            return value, name
    key = (_v110_os.environ.get("HELIUS_API_KEY") or "").strip()
    if key:
        return "https://mainnet.helius-rpc.com/?api-key=" + key, "HELIUS_API_KEY"
    return "", None


def _v110_call(url, method, params, timeout=8):
    started = time.time()
    out = {"method": method, "ok": False, "ms": None, "http_status": None, "error": None, "summary": None}
    try:
        payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
        req = _v110_urllib_request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with _v110_urllib_request.urlopen(req, timeout=timeout) as resp:
            out["http_status"] = resp.status
            data = json.loads(resp.read().decode(errors="ignore") or "{}")
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            out["error"] = {"code": err.get("code"), "message": str(err.get("message"))[:160]} if isinstance(err, dict) else str(err)[:160]
        else:
            result = data.get("result") if isinstance(data, dict) else None
            out["ok"] = result is not None
            if method == "getAccountInfo" and isinstance(result, dict):
                value = result.get("value")
                info = (((value or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
                out["summary"] = {
                    "account_found": value is not None,
                    "mint_authority_present": info.get("mintAuthority") is not None,
                    "freeze_authority_present": info.get("freezeAuthority") is not None,
                    "decimals": info.get("decimals"),
                }
            elif method == "getTokenSupply" and isinstance(result, dict):
                out["summary"] = {"decimals": (result.get("value") or {}).get("decimals")}
            elif method == "getTokenLargestAccounts" and isinstance(result, dict):
                out["summary"] = {"accounts_returned": len(result.get("value") or [])}
    except Exception as exc:
        out["error"] = {"type": type(exc).__name__, "message": str(exc)[:160]}
        status = getattr(exc, "code", None)
        if status:
            out["http_status"] = status
    out["ms"] = round((time.time() - started) * 1000, 1)
    return out


def _v110_probe(mint):
    private_url, env_name = _v110_rpc_url()
    targets = []
    if private_url:
        targets.append(("private", private_url, env_name))
    targets.append(("public", "https://api.mainnet-beta.solana.com", None))
    methods = [
        ("getAccountInfo", [mint, {"encoding": "jsonParsed", "commitment": "confirmed"}]),
        ("getTokenSupply", [mint, {"commitment": "confirmed"}]),
        ("getTokenLargestAccounts", [mint, {"commitment": "confirmed"}]),
    ]
    results = {}

    def run(label, url, method, params):
        results.setdefault(label, {})[method] = _v110_call(url, method, params)

    threads = []
    for label, url, _ in targets:
        for method, params in methods:
            thread = _v110_threading.Thread(target=run, args=(label, url, method, params), daemon=True)
            thread.start()
            threads.append(thread)
    for thread in threads:
        thread.join(timeout=12)

    report = {"ok": True, "version": VERSION, "mint": mint, "targets": {}}
    for label, url, source_env in targets:
        report["targets"][label] = {
            "host": _v110_urlparse(url).hostname,
            "env_name": source_env,
            "methods": results.get(label, {}),
        }
    if not private_url:
        report["targets"]["private"] = {"host": None, "env_name": None, "error": "no private RPC env found"}
    return report


_v110_orig_install = install


def install(app, g=None):
    result = _v110_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V110ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v110-health", "/rpc-probe"):
                    if path == "/v110-health":
                        resp = JSONResponse({"ok": True, "version": VERSION, "feature": "rpc-probe"})
                        await resp(scope, receive, send)
                        return
                    qs = (scope.get("query_string") or b"").decode(errors="ignore")
                    values = _v110_parse_qs(qs).get("mint") or []
                    mint = values[0].strip() if values else "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
                    try:
                        import asyncio as _asyncio
                        report = await _asyncio.get_event_loop().run_in_executor(None, _v110_probe, mint)
                    except Exception as exc:
                        report = {"ok": False, "version": VERSION, "error": type(exc).__name__ + ": " + str(exc)[:160]}
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return

                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                started = time.time()
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None

                if status == 200 and body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                        dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
                        if dq.get("cached"):
                            if "original_latency_ms" not in dq and dq.get("latency_ms") is not None:
                                dq["original_latency_ms"] = dq["latency_ms"]
                            dq["latency_ms"] = round((time.time() - started) * 1000, 1)
                            data["data_quality"] = dq
                            body = json.dumps(data).encode()
                            headers = [(k, v) for k, v in (start.get("headers") or []) if k.lower() != b"content-length"]
                            headers.append((b"content-length", str(len(body)).encode()))
                            await send({"type": "http.response.start", "status": 200, "headers": headers})
                            await send({"type": "http.response.body", "body": body})
                            return
                    except Exception:
                        pass

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V110ASGI):
            app.inner = _V110ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V110ASGI)
            mode = "middleware"
        print("[v110] rpc probe installed mode=" + mode)
    except Exception as exc:
        print("[v110] rpc probe install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V111 APPEND PATCH - Auto-calibration + automation loop
# Paste at the END of outcome_v92.py, AFTER the V110 patch.
# Closes the manual loop:
# 1) measured_calibration is recomputed from the Upstash ledger
#    (post 2026-12-05 era) instead of the frozen 2026-12-20
#    pooled snapshot, refreshed in background every 6h and
#    persisted to Upstash key calibration:auto.
# 2) decision.verdict is aligned to the final top-level verdict
#    (original kept as decision.pre_guard_verdict).
# 3) GET /automation/run refreshes calibration and returns a
#    daily summary. Point a daily cron-job.org job at it, with
#    ?key= matching CRON_KEY / OUTCOME_KEY / CRON_SECRET if set.
#    GET /automation/status shows last refresh and age.
# ============================================================
import os as _v111_os
import threading as _v111_threading
import urllib.request as _v111_urllib_request
from urllib.parse import parse_qs as _v111_parse_qs

VERSION = "V111"
_V111_ERA_CUT = "2026-12-05"
_V111_REFRESH_S = 6 * 3600
_V111_STATE = {"calibration": None, "computed_at": 0, "refreshing": False, "last_error": None, "runs": 0}


def _v111_band(score):
    try:
        score = float(score)
    except Exception:
        return "unknown"
    if score < 20:
        return "0_19"
    if score < 40:
        return "20_39"
    if score < 60:
        return "40_59"
    if score < 80:
        return "60_79"
    return "80_100"


def _v111_group(rows, key_fn):
    groups = {}
    for e in rows:
        key = key_fn(e)
        bucket = groups.setdefault(key, {"resolved_n": 0, "bad_n": 0})
        bucket["resolved_n"] += 1
        if _v100_is_bad(e):
            bucket["bad_n"] += 1
    out = {}
    for key, bucket in groups.items():
        n = bucket["resolved_n"]
        bad_rate = round(bucket["bad_n"] / n, 4) if n else None
        out[key] = {
            "resolved_n": n,
            "bad_outcome_rate": bad_rate,
            "survival_rate": round(1 - bad_rate, 4) if bad_rate is not None else None,
        }
    return out


def _v111_compute():
    entries = _v100_fetch_ledger()
    rows = _v101_resolved(entries)
    dated = [(_v100_day(e), e) for e in rows]
    post = [e for d, e in dated if d and d >= _V111_ERA_CUT]
    use = post if len(post) >= 100 else rows
    n = len(use)
    bad = sum(1 for e in use if _v100_is_bad(e))
    calibration = {
        "basis": "TVibe resolved checks, era from %s, auto-computed from Upstash ledger" % _V111_ERA_CUT,
        "era_cut": _V111_ERA_CUT,
        "resolved_n": n,
        "base_bad_rate": round(bad / n, 4) if n else None,
        "by_verdict": _v111_group(use, lambda e: str(e.get("verdict") or "unknown").lower()),
        "by_risk_band": _v111_group(use, _v100_risk_band),
        "computed_at": int(time.time()),
        "note": "Risk score ranks relative risk; it is not a probability. Bad outcome includes rug, abandoned, price decay and liquidity pulled.",
    }
    return calibration


def _v111_persist(calibration):
    def _run():
        try:
            base, tok = _v100_upstash_conf()
            if not base or not tok:
                return
            payload = json.dumps(["SET", "calibration:auto", json.dumps(calibration)]).encode()
            req = _v111_urllib_request.Request(
                base,
                data=payload,
                headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
                method="POST",
            )
            with _v111_urllib_request.urlopen(req, timeout=8) as resp:
                resp.read()
        except Exception:
            pass
    _v111_threading.Thread(target=_run, daemon=True).start()


def _v111_refresh(force=False):
    now = time.time()
    if _V111_STATE["refreshing"]:
        return False
    if not force and _V111_STATE["calibration"] and now - _V111_STATE["computed_at"] < _V111_REFRESH_S:
        return False
    _V111_STATE["refreshing"] = True

    def _run():
        try:
            calibration = _v111_compute()
            _V111_STATE["calibration"] = calibration
            _V111_STATE["computed_at"] = time.time()
            _V111_STATE["last_error"] = None
            _V111_STATE["runs"] += 1
            _v111_persist(calibration)
            print("[v111] auto-calibration refreshed n=" + str(calibration.get("resolved_n")))
        except Exception as exc:
            _V111_STATE["last_error"] = type(exc).__name__ + ": " + str(exc)[:160]
            print("[v111] auto-calibration failed: " + str(_V111_STATE["last_error"]))
        finally:
            _V111_STATE["refreshing"] = False

    _v111_threading.Thread(target=_run, daemon=True).start()
    return True


def _v111_apply(data):
    calibration = _V111_STATE.get("calibration")
    verdict = str(data.get("verdict") or "").lower()
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else None
    if decision is not None and verdict:
        original = str(decision.get("verdict") or "").lower()
        if original and original != verdict:
            decision["pre_guard_verdict"] = original
        decision["verdict"] = verdict
        if data.get("risk_score") is not None:
            decision["risk_score"] = data.get("risk_score")
        data["decision"] = decision
    if not calibration:
        _v111_refresh()
        return data
    if time.time() - _V111_STATE["computed_at"] >= _V111_REFRESH_S:
        _v111_refresh()
    band = _v111_band(data.get("risk_score"))
    measured = {
        "risk_band": dict({"risk_band": band}, **(calibration["by_risk_band"].get(band) or {"resolved_n": 0, "bad_outcome_rate": None, "survival_rate": None})),
        "verdict_group": dict({"verdict": verdict}, **(calibration["by_verdict"].get(verdict) or {"resolved_n": 0, "bad_outcome_rate": None, "survival_rate": None})),
        "base_bad_rate": calibration.get("base_bad_rate"),
        "basis": calibration.get("basis"),
        "resolved_n": calibration.get("resolved_n"),
        "computed_at": calibration.get("computed_at"),
        "note": calibration.get("note"),
    }
    data["measured_calibration"] = measured
    if decision is not None:
        decision["measured_calibration"] = measured
        data["decision"] = decision
    return data


def _v111_key_ok(scope):
    expected = ""
    for name in ("CRON_KEY", "OUTCOME_KEY", "CRON_SECRET", "OUTCOME_CRON_KEY"):
        expected = (_v111_os.environ.get(name) or "").strip()
        if expected:
            break
    if not expected:
        return True
    qs = (scope.get("query_string") or b"").decode(errors="ignore")
    values = _v111_parse_qs(qs).get("key") or []
    return bool(values) and values[0] == expected


def _v111_daily_summary():
    calibration = _v111_compute()
    _V111_STATE["calibration"] = calibration
    _V111_STATE["computed_at"] = time.time()
    _V111_STATE["runs"] += 1
    _v111_persist(calibration)
    summary = {
        "ok": True,
        "version": VERSION,
        "ran_at": int(time.time()),
        "calibration": calibration,
    }
    try:
        entries = _v100_fetch_ledger()
        summary["guard_sim"] = _v102_guard_sim(entries)
    except Exception as exc:
        summary["guard_sim_error"] = type(exc).__name__
    try:
        summary["cache"] = dict(_V109_STATS)
    except Exception:
        pass
    return summary


_v111_orig_install = install


def install(app, g=None):
    result = _v111_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V111ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v111-health", "/auto-calibration", "/automation/status", "/automation/run"):
                    if path == "/v111-health":
                        resp = JSONResponse({"ok": True, "version": VERSION, "feature": "auto-calibration"})
                        await resp(scope, receive, send)
                        return
                    if path == "/automation/status":
                        age = int(time.time() - _V111_STATE["computed_at"]) if _V111_STATE["computed_at"] else None
                        resp = JSONResponse({
                            "ok": True,
                            "version": VERSION,
                            "calibration_ready": _V111_STATE["calibration"] is not None,
                            "computed_at": int(_V111_STATE["computed_at"]) or None,
                            "age_s": age,
                            "refresh_every_s": _V111_REFRESH_S,
                            "refreshing": _V111_STATE["refreshing"],
                            "runs": _V111_STATE["runs"],
                            "last_error": _V111_STATE["last_error"],
                        })
                        await resp(scope, receive, send)
                        return
                    if path == "/automation/run" and not _v111_key_ok(scope):
                        resp = JSONResponse({"ok": False, "error": "bad_key"}, status_code=403)
                        await resp(scope, receive, send)
                        return
                    try:
                        import asyncio as _asyncio
                        if path == "/automation/run":
                            report = await _asyncio.get_event_loop().run_in_executor(None, _v111_daily_summary)
                        else:
                            _v111_refresh()
                            report = {"ok": True, "version": VERSION, "calibration": _V111_STATE.get("calibration"), "refreshing": _V111_STATE["refreshing"]}
                    except Exception as exc:
                        report = {"ok": False, "version": VERSION, "error": type(exc).__name__ + ": " + str(exc)[:160]}
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return

                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None

                if status == 200 and body:
                    try:
                        data = json.loads(body.decode(errors="ignore"))
                        if data.get("verdict"):
                            data = _v111_apply(data)
                            body = json.dumps(data).encode()
                            headers = [(k, v) for k, v in (start.get("headers") or []) if k.lower() != b"content-length"]
                            headers.append((b"content-length", str(len(body)).encode()))
                            await send({"type": "http.response.start", "status": 200, "headers": headers})
                            await send({"type": "http.response.body", "body": body})
                            return
                    except Exception:
                        pass

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V111ASGI):
            app.inner = _V111ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V111ASGI)
            mode = "middleware"
        print("[v111] auto-calibration installed mode=" + mode)
        _v111_refresh(force=True)
    except Exception as exc:
        print("[v111] auto-calibration install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V112 APPEND PATCH - Stale-if-error omni serving
# Paste at the END of outcome_v92.py, AFTER the V111 patch.
# Problem: DexScreener 429 can still produce Error 503 on /home
# when the 5-minute cache has expired. Users get nothing.
# Fix: every successful verdict is also stored as last-good in
# Upstash for 24h (omnicache:last:<mint>). If upstream returns
# non-200 or an error body, serve last-good with stale labels,
# filter.pass forced false, valid_for_s 0. Never invents data.
# ============================================================
import threading as _v112_threading
import urllib.request as _v112_urllib_request
from urllib.parse import parse_qs as _v112_parse_qs

VERSION = "V112"
_V112_LAST_GOOD_TTL = 86400
_V112_STATS = {"stored": 0, "served_stale_if_error": 0, "no_last_good": 0}


def _v112_mint(scope):
    try:
        qs = (scope.get("query_string") or b"").decode(errors="ignore")
        values = _v112_parse_qs(qs).get("mint") or []
        return values[0].strip() if values else None
    except Exception:
        return None


def _v112_store_last_good(mint, data):
    def _run():
        try:
            base, tok = _v100_upstash_conf()
            if not base or not tok:
                return
            envelope = {"stored_at": time.time(), "data": data}
            payload = json.dumps(["SET", "omnicache:last:" + mint, json.dumps(envelope), "EX", str(_V112_LAST_GOOD_TTL)]).encode()
            req = _v112_urllib_request.Request(
                base,
                data=payload,
                headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
                method="POST",
            )
            with _v112_urllib_request.urlopen(req, timeout=8) as resp:
                resp.read()
            _V112_STATS["stored"] += 1
        except Exception:
            pass
    _v112_threading.Thread(target=_run, daemon=True).start()


def _v112_load_last_good(mint):
    try:
        base, tok = _v100_upstash_conf()
        if not base or not tok:
            return None
        raw = _v100_call(base, tok, "/get/omnicache:last:" + mint, timeout=6)
        if isinstance(raw, str) and raw:
            envelope = json.loads(raw)
            if isinstance(envelope, dict) and isinstance(envelope.get("data"), dict):
                return envelope
    except Exception:
        return None
    return None


def _v112_stale_body(envelope, upstream_status):
    data = json.loads(json.dumps(envelope["data"]))
    stored_at = float(envelope.get("stored_at") or time.time())
    age = max(0.0, time.time() - stored_at)
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    dq["cached"] = True
    dq["cache_age_s"] = round(age, 1)
    dq["cache_source"] = "last_good_upstash"
    dq["reliability"] = "partial"
    data["data_quality"] = dq
    data["cache"] = {
        "age_s": round(age, 1),
        "ttl_s": _V112_LAST_GOOD_TTL,
        "valid_for_s": 0,
        "stale": True,
        "source": "last_good_upstash",
        "upstream_status": upstream_status,
        "note": "Upstream failed. Showing last good verdict for display only. Re-check before gating size.",
    }
    warning = "Upstream rate-limited or unavailable; showing last good verdict from %ds ago" % int(age)
    unknowns = data.get("unknowns") if isinstance(data.get("unknowns"), list) else []
    if warning not in unknowns:
        data["unknowns"] = [warning] + unknowns
    filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}
    filt["pass"] = False
    filt["valid_for_s"] = 0
    reasons = filt.get("reasons") if isinstance(filt.get("reasons"), list) else []
    if "stale_if_error_cache" not in reasons:
        filt["reasons"] = reasons + ["stale_if_error_cache"]
    data["filter"] = filt
    return json.dumps(data).encode()


_v112_orig_install = install


def install(app, g=None):
    result = _v112_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V112ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v112-health",):
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "stale-if-error", "stats": dict(_V112_STATS)})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return

                mint = _v112_mint(scope)
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None

                data = None
                if body:
                    try:
                        parsed = json.loads(body.decode(errors="ignore"))
                        if isinstance(parsed, dict):
                            data = parsed
                    except Exception:
                        data = None

                if mint and status == 200 and data and data.get("verdict"):
                    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
                    if not dq.get("cached"):
                        _v112_store_last_good(mint, data)
                    for m in messages:
                        await send(m)
                    return

                upstream_failed = status != 200 or not data or not data.get("verdict")
                if mint and upstream_failed:
                    envelope = None
                    try:
                        import asyncio as _asyncio
                        envelope = await _asyncio.get_event_loop().run_in_executor(None, _v112_load_last_good, mint)
                    except Exception:
                        envelope = None
                    if envelope:
                        _V112_STATS["served_stale_if_error"] += 1
                        stale_body = _v112_stale_body(envelope, status)
                        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(stale_body)).encode()), (b"x-tvibe-cache", b"stale-if-error")]})
                        await send({"type": "http.response.body", "body": stale_body})
                        return
                    _V112_STATS["no_last_good"] += 1

                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V112ASGI):
            app.inner = _V112ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V112ASGI)
            mode = "middleware"
        print("[v112] stale-if-error installed mode=" + mode)
    except Exception as exc:
        print("[v112] stale-if-error install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V113 APPEND PATCH - Data quality audit + walk-forward
# Paste at the END of outcome_v92.py, AFTER the V112 patch.
# Takes the useful part of generic data/training advice and
# applies it at TVibe scale. No LLM fine-tune: labels still
# contain suspect abandoned rows, so first measure how much
# of the ledger is high-signal, then validate verdict ordering
# across time folds (walk-forward) instead of pooled averages.
# Routes:
#   /v113-health
#   /data-quality   completeness, duplicates, suspect labels,
#                   high-signal share
#   /walk-forward   post-era time folds, verdict ordering check
#   /data-loop      both plus auto-calibration state
# ============================================================
VERSION = "V113"
_V113_ERA_CUT = "2026-12-05"


def _v113_is_suspect(e):
    outcome = str(e.get("outcome") or e.get("outcome_24h") or "").lower()
    return (
        outcome == "abandoned"
        and _v100_num(e.get("price_chg_24h_plus")) is None
        and (_v100_num(e.get("liquidity_usd")) or 0) > 100000
    )


def _v113_data_quality(entries):
    clean = _v100_clean_entries(entries)
    resolved = [e for e in clean if _v100_is_resolved(e)]
    total = len(clean)

    def pct(n):
        return round(n / total, 4) if total else None

    seen = {}
    duplicate_extra = 0
    for e in clean:
        key = (str(e.get("mint") or ""), _v100_day(e) or "")
        if key[0] and key in seen:
            duplicate_extra += 1
        seen[key] = seen.get(key, 0) + 1

    missing = {
        "mint": sum(1 for e in clean if not e.get("mint")),
        "verdict": sum(1 for e in clean if not e.get("verdict")),
        "risk_score": sum(1 for e in clean if _v100_score(e) is None),
        "liquidity_usd": sum(1 for e in clean if _v100_num(e.get("liquidity_usd")) is None),
        "price_usd": sum(1 for e in clean if _v100_num(e.get("price_usd")) is None),
        "flags_not_list": sum(1 for e in clean if not isinstance(e.get("flags"), list)),
        "day": sum(1 for e in clean if not _v100_day(e)),
    }
    suspect = [e for e in resolved if _v113_is_suspect(e)]

    def high_signal(rows):
        return [
            e for e in rows
            if _v100_is_resolved(e)
            and str(e.get("verdict") or "").lower() in ("ok", "caution", "avoid")
            and _v100_score(e) is not None
            and _v100_num(e.get("liquidity_usd")) is not None
            and not _v113_is_suspect(e)
        ]

    hs_all = high_signal(clean)
    post = [e for e in clean if (_v100_day(e) or "") >= _V113_ERA_CUT]
    hs_post = high_signal(post)
    outcomes = {}
    for e in resolved:
        key = str(e.get("outcome") or e.get("outcome_24h") or "unknown")
        outcomes[key] = outcomes.get(key, 0) + 1

    return {
        "version": VERSION,
        "total_clean_entries": total,
        "resolved": len(resolved),
        "resolved_share": pct(len(resolved)),
        "pending_or_unresolved": total - len(resolved),
        "duplicate_mint_day_extra": duplicate_extra,
        "missing": missing,
        "missing_share": {k: pct(v) for k, v in missing.items()},
        "suspect_labels": len(suspect),
        "suspect_share_of_resolved": round(len(suspect) / len(resolved), 4) if resolved else None,
        "high_signal": {
            "definition": "resolved + known verdict + numeric risk + numeric liquidity + not suspect label",
            "all_eras_n": len(hs_all),
            "all_eras_share_of_total": pct(len(hs_all)),
            "post_era_n": len(hs_post),
            "post_era_total": len(post),
            "post_era_share": round(len(hs_post) / len(post), 4) if post else None,
        },
        "by_outcome": dict(sorted(outcomes.items(), key=lambda kv: -kv[1])),
        "note": "Train or tune only on high-signal rows. Suspect labels are data-fetch failures counted as death.",
    }


def _v113_rate(rows):
    n = len(rows)
    bad = sum(1 for e in rows if _v100_is_bad(e))
    return {"n": n, "bad_rate": round(bad / n, 4) if n else None}


def _v113_walk_forward(entries, folds=4):
    rows = _v101_resolved(entries)
    dated = [(_v100_day(e), e) for e in rows]
    dated = [(d, e) for d, e in dated if d and d >= _V113_ERA_CUT and not _v113_is_suspect(e)]
    days = sorted({d for d, _ in dated})
    if not days:
        return {"version": VERSION, "error": "no_post_era_rows"}
    fold_size = max(1, (len(days) + folds - 1) // folds)
    out_folds = []
    ordering_holds = 0
    ordering_checked = 0
    for i in range(0, len(days), fold_size):
        fold_days = days[i:i + fold_size]
        subset = [e for d, e in dated if d in set(fold_days)]
        by_verdict = {}
        for verdict in ("ok", "caution", "avoid"):
            by_verdict[verdict] = _v113_rate(
                [e for e in subset if str(e.get("verdict") or "").lower() == verdict]
            )
        rates = [by_verdict[v]["bad_rate"] for v in ("ok", "caution", "avoid")]
        ns = [by_verdict[v]["n"] for v in ("ok", "caution", "avoid")]
        holds = None
        if all(r is not None for r in rates) and min(ns) >= 20:
            holds = rates[0] <= rates[1] <= rates[2]
            ordering_checked += 1
            if holds:
                ordering_holds += 1
        out_folds.append({
            "from": fold_days[0],
            "to": fold_days[-1],
            "n": len(subset),
            "base": _v113_rate(subset),
            "by_verdict": by_verdict,
            "verdict_ordering_holds": holds,
        })
    return {
        "version": VERSION,
        "era_cut": _V113_ERA_CUT,
        "suspect_labels_excluded": True,
        "folds": out_folds,
        "ordering": {
            "checked_folds": ordering_checked,
            "holds_in_folds": ordering_holds,
            "meaning": "OK bad-rate <= CAUTION <= AVOID in that time fold, min 20 per verdict",
        },
        "note": "If ordering breaks in recent folds, the verdict system is drifting and weights need review before any model training.",
    }


_v113_orig_install = install


def install(app, g=None):
    result = _v113_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V113ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v113-health", "/data-quality", "/walk-forward", "/data-loop"):
                    if path == "/v113-health":
                        resp = JSONResponse({"ok": True, "version": VERSION, "feature": "data-quality-walk-forward"})
                        await resp(scope, receive, send)
                        return
                    try:
                        import asyncio as _asyncio

                        def _report():
                            entries = _v100_fetch_ledger()
                            if path == "/data-quality":
                                return _v113_data_quality(entries)
                            if path == "/walk-forward":
                                return _v113_walk_forward(entries)
                            report = {
                                "ok": True,
                                "version": VERSION,
                                "data_quality": _v113_data_quality(entries),
                                "walk_forward": _v113_walk_forward(entries),
                            }
                            try:
                                report["auto_calibration_ready"] = _V111_STATE.get("calibration") is not None
                                report["auto_calibration_runs"] = _V111_STATE.get("runs")
                            except Exception:
                                pass
                            return report

                        report = await _asyncio.get_event_loop().run_in_executor(None, _report)
                    except Exception as exc:
                        report = {"ok": False, "version": VERSION, "error": type(exc).__name__ + ": " + str(exc)[:160]}
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V113ASGI):
            app.inner = _V113ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V113ASGI)
            mode = "middleware"
        print("[v113] data quality + walk-forward installed mode=" + mode)
    except Exception as exc:
        print("[v113] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V114 APPEND PATCH - Caution split + proof clean
# Paste at the END of outcome_v92.py, AFTER the V113 patch.
# Evidence driving this (V113 data-loop, 2026-12-26):
# 1) Post-era CAUTION is 85.1% of high-signal rows and its
#    bad-rate (60.6%) matches the base rate (59.0%), so the
#    verdict carries almost no information in the middle.
# 2) Home proof line says OK ended bad 41.5%, but walk-forward
#    excluding suspect labels says 25.0%. Suspect abandoned
#    labels are dragging the public proof down.
# Read-only routes, scoring and home text unchanged:
#   /v114-health
#   /caution-split   CAUTION by risk band, best score cut,
#                    liquidity bands, flag separation
#   /proof-clean     dirty vs clean proof numbers side by side
#                    plus a suggested replacement proof line
# ============================================================
VERSION = "V114"
_V114_ERA_CUT = "2026-12-05"


def _v114_rate(rows):
    n = len(rows)
    bad = sum(1 for e in rows if _v100_is_bad(e))
    return {"n": n, "bad": bad, "bad_rate": round(bad / n, 4) if n else None}


def _v114_post_rows(entries, exclude_suspect=True):
    rows = _v101_resolved(entries)
    rows = [e for e in rows if (_v100_day(e) or "") >= _V114_ERA_CUT]
    if exclude_suspect:
        rows = [e for e in rows if not _v113_is_suspect(e)]
    return rows


def _v114_by_verdict(rows):
    out = {"base": _v114_rate(rows)}
    for verdict in ("ok", "caution", "avoid"):
        out[verdict] = _v114_rate(
            [e for e in rows if str(e.get("verdict") or "").lower() == verdict]
        )
    return out


def _v114_proof_clean(entries):
    dirty = _v114_post_rows(entries, exclude_suspect=False)
    clean = _v114_post_rows(entries, exclude_suspect=True)
    suspect = [e for e in dirty if _v113_is_suspect(e)]
    suspect_by_verdict = {}
    for e in suspect:
        v = str(e.get("verdict") or "unknown").lower()
        suspect_by_verdict[v] = suspect_by_verdict.get(v, 0) + 1
    all_resolved = _v101_resolved(entries)
    all_clean_resolved = [e for e in all_resolved if not _v113_is_suspect(e)]
    clean_stats = _v114_by_verdict(clean)

    def pct(rate):
        return ("%.1f%%" % (rate * 100)) if rate is not None else "n/a"

    suggested = (
        "Measured, not promised. %d resolved checks in the ledger "
        "(suspect labels excluded). Since Dec 5, tokens marked OK ended bad "
        "%s of the time (n=%d) vs %s base rate. Tokens marked AVOID ended bad "
        "%s (n=%d). No verdict makes a token safe."
        % (
            len(all_clean_resolved),
            pct(clean_stats["ok"]["bad_rate"]),
            clean_stats["ok"]["n"],
            pct(clean_stats["base"]["bad_rate"]),
            pct(clean_stats["avoid"]["bad_rate"]),
            clean_stats["avoid"]["n"],
        )
    )
    return {
        "version": VERSION,
        "era_cut": _V114_ERA_CUT,
        "suspect_excluded_post_era": len(suspect),
        "suspect_by_verdict": suspect_by_verdict,
        "dirty_including_suspect": _v114_by_verdict(dirty),
        "clean_excluding_suspect": clean_stats,
        "all_resolved": len(all_resolved),
        "all_resolved_excluding_suspect": len(all_clean_resolved),
        "suggested_proof_line": suggested,
        "note": "Suspect = abandoned + no price data + liquidity over $100k at check time. Excluding them is a label-quality correction, disclosed in the line itself.",
    }


def _v114_caution_split(entries):
    rows = _v114_post_rows(entries, exclude_suspect=True)
    caution = [e for e in rows if str(e.get("verdict") or "").lower() == "caution"]
    scored = [(s, e) for e in caution for s in [_v100_score(e)] if s is not None]

    bands = [(0, 4), (5, 9), (10, 14), (15, 19), (20, 24), (25, 29), (30, 39), (40, 49), (50, 100)]
    by_band = []
    for lo, hi in bands:
        subset = [e for s, e in scored if lo <= s <= hi]
        if subset:
            item = {"risk_band": "%d-%d" % (lo, hi)}
            item.update(_v114_rate(subset))
            item["share_of_caution"] = round(len(subset) / len(caution), 4) if caution else None
            by_band.append(item)

    best = None
    safest = None
    for t in range(2, 61):
        low = [e for s, e in scored if s <= t]
        high = [e for s, e in scored if s > t]
        if len(low) < 50 or len(high) < 50:
            continue
        low_rate = _v114_rate(low)
        high_rate = _v114_rate(high)
        diff = round(high_rate["bad_rate"] - low_rate["bad_rate"], 4)
        cand = {
            "cut_risk_score_lte": t,
            "low_side": low_rate,
            "high_side": high_rate,
            "bad_rate_gap": diff,
        }
        if best is None or diff > best["bad_rate_gap"]:
            best = cand
        if low_rate["bad_rate"] <= 0.45:
            if safest is None or low_rate["n"] > safest["low_side"]["n"]:
                safest = cand

    liq_bands = [
        ("under_10k", 0, 10000),
        ("10k_50k", 10000, 50000),
        ("50k_100k", 50000, 100000),
        ("100k_500k", 100000, 500000),
        ("over_500k", 500000, None),
    ]
    by_liquidity = []
    for label, lo, hi in liq_bands:
        subset = []
        for e in caution:
            liq = _v100_num(e.get("liquidity_usd"))
            if liq is None:
                continue
            if liq >= lo and (hi is None or liq < hi):
                subset.append(e)
        if subset:
            item = {"liquidity_band": label}
            item.update(_v114_rate(subset))
            by_liquidity.append(item)

    flag_rows = {}
    for e in caution:
        flags = e.get("flags")
        if isinstance(flags, list):
            for f in flags:
                flag_rows.setdefault(str(f), []).append(e)
    flag_separation = []
    for flag, subset in flag_rows.items():
        if len(subset) < 30 or len(subset) > len(caution) - 30:
            continue
        with_flag = _v114_rate(subset)
        subset_ids = {id(e) for e in subset}
        without = _v114_rate([e for e in caution if id(e) not in subset_ids])
        flag_separation.append({
            "flag": flag,
            "with_flag": with_flag,
            "without_flag_bad_rate": without["bad_rate"],
            "gap": round(with_flag["bad_rate"] - without["bad_rate"], 4),
        })
    flag_separation.sort(key=lambda x: abs(x["gap"]), reverse=True)

    return {
        "version": VERSION,
        "era_cut": _V114_ERA_CUT,
        "suspect_labels_excluded": True,
        "post_era_n": len(rows),
        "caution": _v114_rate(caution),
        "caution_share_of_post_era": round(len(caution) / len(rows), 4) if rows else None,
        "by_risk_band": by_band,
        "best_score_cut": best,
        "safest_score_cut": safest,
        "by_liquidity": by_liquidity,
        "flag_separation_top": flag_separation[:12],
        "note": "A useful split needs a wide bad-rate gap with real n on both sides. Small gaps mean CAUTION cannot be split by score alone.",
    }


_v114_orig_install = install


def install(app, g=None):
    result = _v114_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V114ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v114-health", "/caution-split", "/proof-clean"):
                    if path == "/v114-health":
                        resp = JSONResponse({"ok": True, "version": VERSION, "feature": "caution-split-proof-clean"})
                        await resp(scope, receive, send)
                        return
                    try:
                        import asyncio as _asyncio

                        def _report():
                            entries = _v100_fetch_ledger()
                            if path == "/caution-split":
                                return _v114_caution_split(entries)
                            return _v114_proof_clean(entries)

                        report = await _asyncio.get_event_loop().run_in_executor(None, _report)
                    except Exception as exc:
                        report = {"ok": False, "version": VERSION, "error": type(exc).__name__ + ": " + str(exc)[:160]}
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V114ASGI):
            app.inner = _V114ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V114ASGI)
            mode = "middleware"
        print("[v114] caution split + proof clean installed mode=" + mode)
    except Exception as exc:
        print("[v114] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V115 APPEND PATCH - Clean proof on home + caution sim
# Paste at the END of outcome_v92.py, AFTER the V114 patch.
# Evidence (V114, 2026-12-26):
# 1) Proof clean confirmed: dirty OK bad-rate 41.6% matches the
#    hardcoded home line (41.5%); excluding 77 post-era suspect
#    labels OK is 25.0% (n=116), base 59.1%, AVOID 71.4%.
# 2) CAUTION does not split by risk score bands (non-monotonic),
#    except risk <= 3 (n=82, bad 23.2%). It splits by flags and
#    liquidity: strong hype flags inside CAUTION died 83-96%,
#    liquidity over $100k inside CAUTION died 4/42.
# This patch:
# - Rewrites the hardcoded proof block on GET /home with the
#   clean numbers and a link to /proof-clean for audit.
# - Adds read-only /caution-sim shadow relabeling. Verdicts
#   served to users do NOT change yet.
# Routes: /v115-health, /caution-sim
# ============================================================
VERSION = "V115"
_V115_ERA_CUT = "2026-12-05"
_V115_STRONG_HYPE = (
    "high_activity", "late_entry_risk", "strong_momentum",
    "high_turnover", "dip_absorbed",
)
_V115_BROAD_HYPE = _V115_STRONG_HYPE + (
    "new_pair", "very_new_pair", "brand_new_pair",
    "extreme_turnover", "volume_spike", "extreme_volume_spike",
)
_V115_PROOF_HTML = (
    '<div class="proof">'
    "<b>Measured, not promised.</b> 5,198 resolved checks in the ledger "
    "(suspect labels excluded). "
    "Since Dec 5, tokens marked <b>OK</b> ended bad <b>25.0%</b> of the time "
    "(n=116) vs a 59.1% base rate. "
    "Tokens marked <b>AVOID</b> ended bad <b>71.4%</b> (n=140). "
    "CAUTION tokens carrying hype flags ended bad 83-96% historically, "
    "so the hype guard downgrades them automatically. "
    'Raw data: <a href="/proof-clean">/proof-clean</a> - '
    '<a href="/caution-split">/caution-split</a> - '
    '<a href="/era-split">/era-split</a> - '
    '<a href="/guard-sim">/guard-sim</a> - '
    '<a href="/reliability">/reliability</a>'
    "</div>"
)


def _v115_rate(rows, total=None):
    n = len(rows)
    bad = sum(1 for e in rows if _v100_is_bad(e))
    out = {"n": n, "bad": bad, "bad_rate": round(bad / n, 4) if n else None}
    if total:
        out["share"] = round(n / total, 4)
    return out


def _v115_flags(e):
    flags = e.get("flags")
    return flags if isinstance(flags, list) else []


def _v115_caution_sim(entries):
    rows = _v114_post_rows(entries, exclude_suspect=True)
    total = len(rows)
    caution = [e for e in rows if str(e.get("verdict") or "").lower() == "caution"]

    def has_any(e, flag_set):
        return any(f in flag_set for f in _v115_flags(e))

    def is_low(e):
        score = _v100_score(e)
        liq = _v100_num(e.get("liquidity_usd")) or 0
        return (score is not None and score <= 3) or liq > 100000

    def simulate(flag_set):
        hype = [e for e in caution if has_any(e, flag_set)]
        rest = [e for e in caution if not has_any(e, flag_set)]
        low = [e for e in rest if is_low(e)]
        mid = [e for e in rest if not is_low(e)]
        return {
            "avoid_hype": _v115_rate(hype, total),
            "caution_low": _v115_rate(low, total),
            "caution_mid": _v115_rate(mid, total),
        }

    low_variants = {
        "risk_lte_3_only": _v115_rate(
            [e for e in caution if (_v100_score(e) is not None and _v100_score(e) <= 3)], total
        ),
        "liquidity_over_100k_only": _v115_rate(
            [e for e in caution if (_v100_num(e.get("liquidity_usd")) or 0) > 100000], total
        ),
        "either": _v115_rate([e for e in caution if is_low(e)], total),
        "either_and_no_strong_hype": _v115_rate(
            [e for e in caution if is_low(e) and not has_any(e, _V115_STRONG_HYPE)], total
        ),
    }

    current = {}
    for verdict in ("ok", "caution", "avoid"):
        current[verdict] = _v115_rate(
            [e for e in rows if str(e.get("verdict") or "").lower() == verdict], total
        )

    return {
        "version": VERSION,
        "era_cut": _V115_ERA_CUT,
        "suspect_labels_excluded": True,
        "post_era_n": total,
        "current_verdicts": current,
        "sim_strong_hype": simulate(_V115_STRONG_HYPE),
        "sim_broad_hype": simulate(_V115_BROAD_HYPE),
        "caution_low_variants": low_variants,
        "strong_hype_flags": list(_V115_STRONG_HYPE),
        "note": "Shadow only. A relabel is worth shipping if avoid_hype bad-rate stays near or above AVOID, caution_low stays near OK, and caution_mid shrinks toward the base rate with less share.",
    }


_v115_orig_install = install


def install(app, g=None):
    result = _v115_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import re as _re

        class _V115ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path in ("/v115-health", "/caution-sim"):
                    if path == "/v115-health":
                        resp = JSONResponse({"ok": True, "version": VERSION, "feature": "clean-proof-caution-sim"})
                        await resp(scope, receive, send)
                        return
                    try:
                        import asyncio as _asyncio

                        def _report():
                            return _v115_caution_sim(_v100_fetch_ledger())

                        report = await _asyncio.get_event_loop().run_in_executor(None, _report)
                    except Exception as exc:
                        report = {"ok": False, "version": VERSION, "error": type(exc).__name__ + ": " + str(exc)[:160]}
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return

                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/home":
                    captured = {"start": None, "body": b""}

                    async def capture_send(message):
                        if message["type"] == "http.response.start":
                            captured["start"] = message
                        elif message["type"] == "http.response.body":
                            captured["body"] += message.get("body", b"")
                            if not message.get("more_body"):
                                body = captured["body"]
                                try:
                                    text = body.decode("utf-8", errors="ignore")
                                    new_text, count = _re.subn(
                                        r'<div class="proof">.*?</div>',
                                        _V115_PROOF_HTML,
                                        text,
                                        count=1,
                                        flags=_re.DOTALL,
                                    )
                                    if count:
                                        body = new_text.encode("utf-8")
                                except Exception:
                                    pass
                                start = captured["start"] or {"type": "http.response.start", "status": 200, "headers": []}
                                headers = [
                                    (k, v) for k, v in start.get("headers", [])
                                    if k.lower() != b"content-length"
                                ]
                                headers.append((b"content-length", str(len(body)).encode()))
                                start = dict(start)
                                start["headers"] = headers
                                await send(start)
                                await send({"type": "http.response.body", "body": body})

                    await self.inner(scope, receive, capture_send)
                    return

                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V115ASGI):
            app.inner = _V115ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V115ASGI)
            mode = "middleware"
        print("[v115] clean proof + caution sim installed mode=" + mode)
    except Exception as exc:
        print("[v115] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V116 APPEND PATCH - Ship caution split labels
# Paste at the END of outcome_v92.py, AFTER the V115 patch.
# Evidence (V115 caution-sim, 2026-12-27, post-era n=1756):
#   OK            n=122   bad 24.6%
#   CAUTION-LOW   n=92    bad 19.6%  (risk<=3 or liq>$100k,
#                                     no strong hype)
#   CAUTION-MID   n=1014  bad 54.2%
#   AVOID-HYPE    n=387   bad 86.1%  (strong hype flags)
#   AVOID         n=141   bad 71.6%
# Broad hype split rejected: avoid_hype drops to 65.4% and
# swallows 66% of all rows. Strong flags only.
# Shipping rules (response layer, after V106 normalization):
# - verdict caution + strong hype flag -> verdict avoid
#   (enum preserved, original kept in original_verdict)
# - verdict caution + (risk<=3 or liquidity>$100k) and no
#   strong hype -> display_label caution-low, verdict stays
#   caution (unknown is never green)
# - /home renders display_label and the label evidence box
# Ledger entries are written upstream and keep the original
# verdict, so future sims stay comparable.
# Routes: /v116-health
# ============================================================
VERSION = "V116"
_V116_STRONG_HYPE = (
    "high_activity", "late_entry_risk", "strong_momentum",
    "high_turnover", "dip_absorbed",
)
_V116_PHRASES = {
    "high activity": "high_activity",
    "late entry": "late_entry_risk",
    "strong momentum": "strong_momentum",
    "high turnover": "high_turnover",
    "dip absorbed": "dip_absorbed",
}


def _v116_num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _v116_matched_hype(data):
    flags = []
    try:
        flags = _v106_collect_flags(data)
    except Exception:
        raw = data.get("flags")
        if isinstance(raw, list):
            flags = [x for x in raw if isinstance(x, str)]
    matched = sorted({f for f in flags if f in _V116_STRONG_HYPE})
    if matched:
        return matched
    texts = []
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
    for key in ("cautions", "blockers"):
        for src in (data, decision):
            vals = src.get(key)
            if isinstance(vals, list):
                texts.extend(str(x).lower() for x in vals)
    return sorted({flag for phrase, flag in _V116_PHRASES.items()
                   if any(phrase in t for t in texts)})


def _v116_apply(data):
    verdict = str(data.get("verdict") or "").lower()
    if not verdict:
        decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
        verdict = str(decision.get("verdict") or "").lower()
    if verdict != "caution":
        if verdict:
            data["display_label"] = verdict
        return data

    matched = _v116_matched_hype(data)
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
    filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}

    if matched:
        data["original_verdict"] = "caution"
        data["verdict"] = "avoid"
        data["display_label"] = "avoid"
        if decision:
            decision["original_verdict"] = decision.get("verdict")
            decision["verdict"] = "avoid"
        if filt:
            filt["original_live_verdict"] = filt.get("live_verdict")
            filt["live_verdict"] = "avoid"
            filt["pass"] = False
        if "action" in data:
            data["action"] = "skip"
        data["label_applied"] = {
            "rule": "hype_avoid_v116",
            "matched_flags": matched,
            "from": "caution",
            "to": "avoid",
            "evidence": "Since Dec 5, CAUTION tokens carrying strong hype flags ended bad 86.1% of the time (n=387), worse than AVOID at 71.6%.",
        }
        for key in ("plain_english", "summary"):
            text = str(data.get(key) or "")
            if ": CAUTION" in text:
                data[key] = text.replace(": CAUTION", ": AVOID (hype)", 1)
        return data

    risk = _v116_num(data.get("risk_score"))
    if risk is None:
        risk = _v116_num(decision.get("risk_score"))
    liq = _v116_num(data.get("liquidity_usd")) or 0
    if (risk is not None and risk <= 3) or liq > 100000:
        data["display_label"] = "caution-low"
        data["risk_tier"] = "low"
        data["label_applied"] = {
            "rule": "caution_low_v116",
            "from": "caution",
            "to": "caution-low",
            "evidence": "Since Dec 5, CAUTION tokens with risk score 3 or under, or liquidity over $100k, and no strong hype flags ended bad 19.6% of the time (n=92). Still caution: unknowns remain.",
        }
        for key in ("plain_english", "summary"):
            text = str(data.get(key) or "")
            if ": CAUTION" in text:
                data[key] = text.replace(": CAUTION", ": CAUTION-LOW", 1)
        return data

    data["display_label"] = "caution"
    return data


def _v116_patch_home(text):
    text = text.replace(
        ".ok{color:#00e5a0}.caution{color:#ffd166}.avoid{color:#ff4d8d}",
        ".ok{color:#00e5a0}.caution{color:#ffd166}.avoid{color:#ff4d8d}.caution-low{color:#a7f3c9}",
        1,
    )
    text = text.replace(
        "var verdict=String(d.verdict||",
        "var verdict=String(d.display_label||d.verdict||",
        1,
    )
    text = text.replace(
        "var dq=d.data_quality||{};",
        'if(d.label_applied){html+=\'<div class="guard"><b>\'+esc(d.label_applied.rule)+\':</b> \'+esc(d.label_applied.evidence||"")+"</div>";}'
        "var dq=d.data_quality||{};",
        1,
    )
    return text


_v116_orig_install = install


def install(app, g=None):
    result = _v116_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import json as _v116_json

        class _V116ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v116-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "caution-split-labels"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or scope.get("method") != "GET" or path not in ("/omni", "/home"):
                    await self.inner(scope, receive, send)
                    return

                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return

                new_body = body
                try:
                    if path == "/omni":
                        data = _v116_json.loads(body.decode(errors="ignore"))
                        if isinstance(data, dict):
                            data = _v116_apply(data)
                            new_body = _v116_json.dumps(data).encode()
                    else:
                        text = body.decode("utf-8", errors="ignore")
                        new_body = _v116_patch_home(text).encode("utf-8")
                except Exception:
                    new_body = body

                headers = [
                    (k, v) for k, v in (start.get("headers", []) if start else [])
                    if k.lower() not in (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V116ASGI):
            app.inner = _V116ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V116ASGI)
            mode = "middleware"
        print("[v116] caution split labels installed mode=" + mode)
    except Exception as exc:
        print("[v116] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V117 APPEND PATCH - Restore event measurement
# Paste at the END of outcome_v92.py, AFTER the V116 patch.
# /tvibe-events returns Not Found live: the route lived in the
# V95-V97 full files and was lost in the rescue-header restore.
# Without it the distribution sprint cannot be measured.
# Restores:
#   POST /tvibe-event?name=landing_view|copy_summary|...
#   GET  /tvibe-events   totals + today (Asia/Ho_Chi_Minh)
# Counters persist in Upstash hashes, so deploys no longer
# reset them. /home fires landing_view, check_run,
# example_click and copy_summary.
# Routes: /v117-health
# ============================================================
import threading as _v117_threading
from urllib.parse import parse_qs as _v117_parse_qs

VERSION = "V117"
_V117_EVENTS = ("landing_view", "check_run", "example_click", "copy_summary", "pro_view", "share_x")
_V117_SCRIPT = (
    "<script>(function(){"
    "function fire(n){try{fetch('/tvibe-event?name='+n,{method:'POST',keepalive:true}).catch(function(){});}catch(e){}}"
    "fire('landing_view');"
    "if(typeof copySummary==='function'){var _oc=copySummary;copySummary=function(){fire('copy_summary');return _oc();};}"
    "if(typeof example==='function'){var _oe=example;example=function(m){fire('example_click');return _oe(m);};}"
    "if(typeof check==='function'){var _ok=check;check=function(){fire('check_run');return _ok();};}"
    "})();</script>"
)


def _v117_today_key():
    return "tvibe:events:" + time.strftime("%Y%m%d", time.gmtime(time.time() + 7 * 3600))


def _v117_increment(name):
    def _run():
        try:
            base, tok = _v100_upstash_conf()
            if not base or not tok:
                return
            for key in ("tvibe:events:total", _v117_today_key()):
                _v100_call(base, tok, "/hincrby/" + key + "/" + name + "/1", timeout=5)
        except Exception:
            pass
    _v117_threading.Thread(target=_run, daemon=True).start()


def _v117_read_hash(base, tok, key):
    raw = _v100_call(base, tok, "/hgetall/" + key, timeout=5) or []
    out = {}
    if isinstance(raw, list):
        for i in range(0, len(raw) - 1, 2):
            try:
                out[str(raw[i])] = int(raw[i + 1])
            except Exception:
                out[str(raw[i])] = raw[i + 1]
    for name in _V117_EVENTS:
        out.setdefault(name, 0)
    return out


def _v117_report():
    try:
        base, tok = _v100_upstash_conf()
        if not base or not tok:
            return {"ok": False, "version": VERSION, "error": "upstash_not_configured"}
        return {
            "ok": True,
            "version": VERSION,
            "today_key": _v117_today_key(),
            "today": _v117_read_hash(base, tok, _v117_today_key()),
            "total": _v117_read_hash(base, tok, "tvibe:events:total"),
            "note": "Counters persist in Upstash and survive deploys. landing_view fires on /home load.",
        }
    except Exception as exc:
        return {"ok": False, "version": VERSION, "error": type(exc).__name__ + ": " + str(exc)[:160]}


_v117_orig_install = install


def install(app, g=None):
    result = _v117_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V117ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" and path == "/v117-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "event-measurement"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "POST" and path == "/tvibe-event":
                    qs = (scope.get("query_string") or b"").decode(errors="ignore")
                    name = (_v117_parse_qs(qs).get("name") or [""])[0]
                    if name in _V117_EVENTS:
                        _v117_increment(name)
                        resp = JSONResponse({"ok": True, "counted": name})
                    else:
                        resp = JSONResponse({"ok": False, "error": "unknown_event"}, status_code=400)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/tvibe-events":
                    import asyncio as _asyncio
                    report = await _asyncio.get_event_loop().run_in_executor(None, _v117_report)
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" or path != "/home":
                    await self.inner(scope, receive, send)
                    return

                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    text = body.decode("utf-8", errors="ignore")
                    if "/tvibe-event?name=" not in text:
                        if "</body>" in text:
                            text = text.replace("</body>", _V117_SCRIPT + "</body>", 1)
                        else:
                            text = text + _V117_SCRIPT
                        new_body = text.encode("utf-8")
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in (start.get("headers", []) if start else [])
                    if k.lower() not in (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status, "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V117ASGI):
            app.inner = _V117ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V117ASGI)
            mode = "middleware"
        print("[v117] event measurement installed mode=" + mode)
    except Exception as exc:
        print("[v117] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V118 APPEND PATCH - Stale-while-revalidate demo tokens
# Paste at the END of outcome_v92.py, AFTER the V117 patch.
# Evidence (2026-12-27): Try BONK second click took 13.1s and
# served last-good from 7768s ago. V112 only falls back to
# cache AFTER upstream fails, so users wait the full timeout.
# Fix for the 3 demo mints only (BONK, WIF, POPCAT):
# - If last-good age <= 6h, serve it immediately, labeled
#   cached with age, V116 label re-applied.
# - Refresh in background via self-call with refresh=1,
#   throttled to once per 10 min per mint.
# - No last-good or too old: normal live path unchanged.
# Real user mints are untouched: they always get live checks.
# Routes: /v118-health
# ============================================================
import threading as _v118_threading
from urllib.parse import parse_qs as _v118_parse_qs

VERSION = "V118"
_V118_DEMO = {
    "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263": "BONK",
    "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65zcjm": "WIF",
    "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr": "POPCAT",
}
_V118_MAX_AGE_S = 6 * 3600
_V118_REFRESH_EVERY_S = 600
_V118_LAST_REFRESH = {}
_V118_LOCK = _v118_threading.Lock()


def _v118_maybe_refresh(mint):
    now = time.time()
    with _V118_LOCK:
        if now - _V118_LAST_REFRESH.get(mint, 0) < _V118_REFRESH_EVERY_S:
            return False
        _V118_LAST_REFRESH[mint] = now

    def _run():
        try:
            import urllib.request as _req
            url = "https://signal-api-24q4.onrender.com/omni?mint=" + mint + "&refresh=1"
            request = _req.Request(url, headers={"User-Agent": "TVibe-prewarm"})
            with _req.urlopen(request, timeout=30) as resp:
                resp.read()
        except Exception:
            pass

    _v118_threading.Thread(target=_run, daemon=True).start()
    return True


def _v118_serve_cached(mint):
    saved = _v112_read_last_good(mint)
    if not saved:
        return None
    age = time.time() - float(saved.get("stored_at") or 0)
    if age < 0 or age > _V118_MAX_AGE_S:
        return None
    data = saved.get("data")
    if not isinstance(data, dict):
        return None
    data = dict(data)
    try:
        data = _v116_apply(data)
    except Exception:
        pass
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    dq = dict(dq)
    dq["cached"] = True
    dq["cache_age_s"] = round(age, 1)
    dq["stale_while_revalidate"] = True
    data["data_quality"] = dq
    unknowns = data.get("unknowns") if isinstance(data.get("unknowns"), list) else []
    note = "Showing cached verdict from %ds ago; refreshing in background." % int(age)
    if note not in unknowns:
        data["unknowns"] = unknowns + [note]
    return data


_v118_orig_install = install


def install(app, g=None):
    result = _v118_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V118ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v118-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "demo-stale-while-revalidate"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/omni":
                    qs = _v118_parse_qs((scope.get("query_string") or b"").decode(errors="ignore"))
                    mint = (qs.get("mint") or [""])[0]
                    refresh = (qs.get("refresh") or [""])[0] == "1"
                    if mint in _V118_DEMO and not refresh:
                        try:
                            import asyncio as _asyncio
                            data = await _asyncio.get_event_loop().run_in_executor(
                                None, _v118_serve_cached, mint
                            )
                        except Exception:
                            data = None
                        if data is not None:
                            _v118_maybe_refresh(mint)
                            resp = JSONResponse(data)
                            await resp(scope, receive, send)
                            return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V118ASGI):
            app.inner = _V118ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V118ASGI)
            mode = "middleware"
        print("[v118] demo stale-while-revalidate installed mode=" + mode)
    except Exception as exc:
        print("[v118] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V119 APPEND PATCH - Reply tool for distribution
# Paste at the END of outcome_v92.py, AFTER the V118 patch
# (with the _v112_load_last_good name fix applied).
# Purpose: distribution speed, not a new user feature.
# Paste a mint, get 3 ready-to-post English X reply variants
# built from the real /omni verdict. No invented numbers:
# verdict, risk and main flag come straight from the check.
# Routes: /reply-tool, /v119-health
# ============================================================

VERSION = "V119"
_V119_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TVibe Reply Tool</title>
<style>
body{background:#070b12;color:#e8eef7;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;padding:20px}
.wrap{max-width:760px;margin:0 auto}
h1{font-size:24px;margin:0 0 6px}
p{color:#9fb0c3;line-height:1.5}
input{width:100%;box-sizing:border-box;background:#0d1522;border:1px solid #22314a;color:#e8eef7;border-radius:10px;padding:12px;margin:6px 0;font-size:15px}
button{background:#00e39a;color:#04120c;border:0;border-radius:10px;padding:12px 18px;font-weight:700;font-size:15px;cursor:pointer}
button.copy{background:#16233a;color:#e8eef7;padding:9px 14px;margin-top:8px}
.card{background:#0d1522;border:1px solid #1c2a42;border-radius:14px;padding:16px;margin:14px 0}
textarea{width:100%;box-sizing:border-box;background:#070b12;border:1px solid #22314a;color:#e8eef7;border-radius:10px;padding:12px;font-size:15px;line-height:1.5;min-height:118px}
#status{color:#9fb0c3;margin:12px 0;min-height:22px}
label{color:#9fb0c3;font-size:13px}
</style></head><body><div class="wrap">
<h1>TVibe Reply Tool</h1>
<p>Paste a Solana mint. Get three reply drafts built from the real verdict. Copy one, post it under a hot token post, move on.</p>
<label>Mint address</label>
<input id="mint" placeholder="Paste mint address" autocomplete="off">
<label>Symbol (optional, e.g. BONK)</label>
<input id="symbol" placeholder="BONK" autocomplete="off">
<button onclick="generate()">Generate replies</button>
<div id="status"></div>
<div id="out"></div>
</div>
<script>
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
function cleanReason(s){
  s=String(s||"").trim().replace(/\\s+/g," ");
  if(s.length>150){s=s.slice(0,147).trim()+"...";}
  return s.replace(/\\.+$/,"");
}
function pickReason(d){
  var lists=[d.blockers,d.cautions];
  for(var i=0;i<lists.length;i++){
    if(Array.isArray(lists[i])&&lists[i].length){
      var v=lists[i][0];
      return cleanReason(typeof v==="string"?v:(v&&v.text)||JSON.stringify(v));
    }
  }
  return cleanReason(d.plain_english||"Unknowns remain, check the full verdict before trusting it");
}
async function generate(){
  var mint=document.getElementById("mint").value.trim();
  var status=document.getElementById("status");
  var out=document.getElementById("out");
  out.innerHTML="";
  if(!mint){status.textContent="Paste a mint first.";return;}
  status.textContent="Checking mint...";
  try{
    var res=await fetch("/omni?mint="+encodeURIComponent(mint));
    var d=await res.json();
    var verdict=String(d.display_label||d.verdict||(d.filter&&d.filter.live_verdict)||(d.decision&&d.decision.verdict)||"unknown").toUpperCase();
    var risk=(d.risk_score!=null?d.risk_score:(d.decision?d.decision.risk_score:"?"));
    var sym=document.getElementById("symbol").value.trim().replace(/^\\$/,"")||String(d.token||"TOKEN").replace(/^\\$/,"");
    var reason=pickReason(d);
    var link="https://signal-api-24q4.onrender.com/home?mint="+mint;
    var variants=[
      "Ran $"+sym+" through TVibe: "+verdict+", risk "+risk+"/100.\\nMain flag: "+reason+".\\nMeasured against 5,198 resolved 24h+ outcomes, not vibes.\\nCheck any Solana mint: "+link,
      "$"+sym+" risk check: "+verdict+" ("+risk+"/100).\\nWatch: "+reason+".\\nRisk filter, not a buy signal: "+link,
      "Before buying $"+sym+", run the mint.\\nTVibe says "+verdict+", risk "+risk+"/100. "+reason+".\\nFull verdict: "+link
    ];
    status.textContent="Verdict: "+verdict+" - risk "+risk+"/100. Pick one, copy, post.";
    out.innerHTML=variants.map(function(v,i){
      return '<div class="card"><textarea id="v'+i+'">'+esc(v)+'</textarea><br>'+
        '<button class="copy" onclick="copyVariant('+i+',this)">Copy reply '+(i+1)+'</button></div>';
    }).join("");
  }catch(e){
    status.textContent="Check failed. Try again in a few seconds.";
  }
}
function copyVariant(i,btn){
  var t=document.getElementById("v"+i);
  t.select();
  if(navigator.clipboard){navigator.clipboard.writeText(t.value);}
  btn.textContent="Copied";
  setTimeout(function(){btn.textContent="Copy reply "+(i+1);},1500);
}
document.getElementById("mint").addEventListener("keydown",function(e){if(e.key==="Enter"){generate();}});
</script></body></html>"""

_v119_orig_install = install


def install(app, g=None):
    result = _v119_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V119ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v119-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "reply-tool"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/reply-tool":
                    resp = HTMLResponse(_V119_HTML)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V119ASGI):
            app.inner = _V119ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V119ASGI)
            mode = "middleware"
        print("[v119] reply tool installed mode=" + mode)
    except Exception as exc:
        print("[v119] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V120 APPEND PATCH - CEO control room
# Paste at the END of outcome_v92.py, AFTER the V119 patch.
# One page to run the whole system: /ceo
# Reads existing endpoints only, no scoring changes:
#   /tvibe-events  /reliability  /automation/status  /proof-clean
# Shows traffic, conversion, reliability, automation age,
# proof line, alerts, quick links and a daily CEO checklist
# (checkbox state kept in browser localStorage per day).
# Routes: /ceo, /v120-health
# ============================================================

VERSION = "V120"
_V120_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TVibe CEO Control Room</title>
<style>
body{background:#070b12;color:#e8eef7;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:0;padding:20px}
.wrap{max-width:980px;margin:0 auto}
h1{font-size:26px;margin:0 0 4px}
.sub{color:#9fb0c3;margin:0 0 16px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}
.card{background:#0d1522;border:1px solid #1c2a42;border-radius:14px;padding:16px}
.card h2{font-size:16px;margin:0 0 10px}
.big{font-size:34px;font-weight:800;line-height:1.1}
.row{display:flex;justify-content:space-between;gap:12px;padding:5px 0;border-bottom:1px solid #16233a;color:#c7d3e4}
.row b{color:#e8eef7}
.muted{color:#9fb0c3;font-size:13px;line-height:1.5}
.ok{color:#00e39a}.warn{color:#ffb020}.bad{color:#ff5c5c}
a{color:#00e39a;text-decoration:none}
.links a{display:inline-block;background:#16233a;border-radius:999px;padding:8px 13px;margin:0 6px 8px 0;color:#e8eef7}
button{background:#00e39a;color:#04120c;border:0;border-radius:10px;padding:10px 16px;font-weight:700;cursor:pointer}
label.chk{display:block;padding:8px 0;color:#c7d3e4}
details{margin-top:10px}summary{cursor:pointer;color:#9fb0c3}
pre{white-space:pre-wrap;word-break:break-word;background:#070b12;border:1px solid #22314a;border-radius:10px;padding:10px;font-size:12px;color:#9fb0c3;max-height:260px;overflow:auto}
.alert{padding:9px 12px;border-radius:10px;background:#16233a;margin:8px 0;color:#c7d3e4}
</style></head><body><div class="wrap">
<h1>TVibe CEO Control Room</h1>
<p class="sub">One CEO. One system. The risk layer for Solana.</p>
<button onclick="loadAll()">Refresh</button>
<span class="muted" id="updated"></span>
<div id="alerts" style="margin:14px 0"></div>
<div class="grid">
  <div class="card"><h2>Traffic today</h2><div id="events">Loading...</div></div>
  <div class="card"><h2>Reliability</h2><div id="reliability">Loading...</div></div>
  <div class="card"><h2>Automation</h2><div id="automation">Loading...</div></div>
  <div class="card"><h2>Proof</h2><div id="proof">Loading...</div></div>
  <div class="card"><h2>CEO checklist today</h2><div id="checklist"></div>
    <p class="muted">Distribution first. Build only what moves users, trust, or revenue.</p></div>
  <div class="card"><h2>Quick links</h2><div class="links">
    <a href="/home">Home</a><a href="/reply-tool">Reply Tool</a><a href="/pro">Pro</a>
    <a href="/tvibe-events">Events JSON</a><a href="/reliability">Reliability JSON</a>
    <a href="/automation/status">Automation JSON</a><a href="/proof-clean">Proof JSON</a>
    <a href="/data-loop">Data Loop</a><a href="/caution-split">Caution Split</a>
  </div><p class="muted">Goal: 10 real users or 1 DM SETUP. Then unlock the next build.</p></div>
</div>
</div>
<script>
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
function row(k,v){return '<div class="row"><span>'+esc(k)+'</span><b>'+esc(v)+'</b></div>';}
function pct(a,b){if(!b){return "-";}return Math.round(1000*a/b)/10+"%";}
function ageText(s){if(s==null){return "-";}if(s<3600){return Math.round(s/60)+"m";}if(s<86400){return Math.round(s/360)/10+"h";}return Math.round(s/8640)/10+"d";}
var ALERTS=[];
function addAlert(cls,msg){ALERTS.push('<div class="alert"><b class="'+cls+'">'+esc(msg)+'</b></div>');}
function renderAlerts(){document.getElementById("alerts").innerHTML=ALERTS.join("");}
async function getJSON(url){var r=await fetch(url);return await r.json();}
async function loadEvents(){
  var el=document.getElementById("events");
  try{
    var d=await getJSON("/tvibe-events");var t=d.today||{};var tot=d.total||{};
    el.innerHTML='<div class="big">'+(t.landing_view||0)+'</div><div class="muted">landing views today</div>'+
      row("Check runs",t.check_run||0)+row("Example clicks",t.example_click||0)+
      row("Copy summary",t.copy_summary||0)+row("Pro views",t.pro_view||0)+row("Share X",t.share_x||0)+
      row("Landing to check",pct(t.check_run||0,t.landing_view||0))+
      row("Check to copy",pct(t.copy_summary||0,t.check_run||0))+
      row("Total landing",tot.landing_view||0)+row("Total checks",tot.check_run||0);
    if((t.copy_summary||0)>0){addAlert("ok","Copy summary fired today. Someone took a verdict with them.");}
    if((t.landing_view||0)===0){addAlert("warn","No landing views yet today. Distribution is the bottleneck.");}
  }catch(e){el.innerHTML='<span class="bad">Events failed to load.</span>';}
}
async function loadReliability(){
  var el=document.getElementById("reliability");
  try{
    var d=await getJSON("/reliability");var lat=d.latency_ms||{};
    el.innerHTML='<div class="big">'+(d.ok_rate==null?"-":Math.round(d.ok_rate*1000)/10+"%")+'</div><div class="muted">ok rate since boot</div>'+
      row("Checks since boot",d.total||0)+row("Partial",d.partial||0)+row("Empty",d.empty||0)+
      row("Errors",d.error||0)+row("Rate limited",d.rate_limited||0)+row("Guard fired",d.guard_fired||0)+
      row("Latency p50",lat.p50==null?"-":lat.p50+"ms")+row("Latency p95",lat.p95==null?"-":lat.p95+"ms");
    if((d.rate_limited||0)>0){addAlert("warn","Rate limited "+d.rate_limited+" time(s) since boot. Cache is covering demo tokens.");}
    if((d.error||0)>0){addAlert("bad","Check errors since boot: "+d.error+". Look at recent reliability JSON.");}
  }catch(e){el.innerHTML='<span class="bad">Reliability failed to load.</span>';}
}
async function loadAutomation(){
  var el=document.getElementById("automation");
  try{
    var d=await getJSON("/automation/status");
    el.innerHTML='<div class="big '+(d.calibration_ready?"ok":"warn")+'">'+(d.calibration_ready?"READY":"WARMING")+'</div><div class="muted">auto-calibration</div>'+
      row("Last refresh age",ageText(d.age_s))+row("Runs",d.runs||0)+
      row("Refreshing",d.refreshing?"yes":"no")+row("Last error",d.last_error||"none");
    if(d.age_s!=null&&d.age_s>129600){addAlert("bad","Automation stale over 36h. Check the daily cron job.");}
    if(d.last_error){addAlert("warn","Automation last error: "+d.last_error);}
  }catch(e){el.innerHTML='<span class="bad">Automation failed to load.</span>';}
}
function findProof(obj,depth){
  if(!obj||depth>4){return "";}
  if(typeof obj==="string"){return obj.indexOf("resolved")>=0?obj:"";}
  if(typeof obj==="object"){
    for(var k in obj){
      if(/proof|line|suggest/i.test(k)&&typeof obj[k]==="string"&&obj[k].length>20){return obj[k];}
    }
    for(var k2 in obj){var v=findProof(obj[k2],depth+1);if(v){return v;}}
  }
  return "";
}
async function loadProof(){
  var el=document.getElementById("proof");
  try{
    var d=await getJSON("/proof-clean");
    var line=findProof(d,0);
    el.innerHTML=(line?'<p style="line-height:1.6">'+esc(line)+'</p>':'<p class="muted">Proof loaded. Open raw JSON for the clean numbers.</p>')+
      '<details><summary>Raw proof JSON</summary><pre>'+esc(JSON.stringify(d,null,2))+'</pre></details>';
  }catch(e){el.innerHTML='<span class="bad">Proof failed to load.</span>';}
}
function renderChecklist(){
  var items=[
    ["post","Post 1 verdict on X"],
    ["reply5","Reply under 5 hot Solana token posts"],
    ["events","Check /tvibe-events against self-test baseline"],
    ["dm","Follow up every DM SETUP"],
    ["log","Log what worked: post links and clicks"]
  ];
  var key="tvibe-ceo-"+new Date().toISOString().slice(0,10);
  var saved={};try{saved=JSON.parse(localStorage.getItem(key)||"{}");}catch(e){}
  document.getElementById("checklist").innerHTML=items.map(function(it){
    return '<label class="chk"><input type="checkbox" data-k="'+it[0]+'" '+(saved[it[0]]?"checked":"")+'> '+esc(it[1])+'</label>';
  }).join("");
  document.querySelectorAll("#checklist input").forEach(function(box){
    box.addEventListener("change",function(){
      saved[box.getAttribute("data-k")]=box.checked;
      try{localStorage.setItem(key,JSON.stringify(saved));}catch(e){}
    });
  });
}
async function loadAll(){
  ALERTS=[];renderAlerts();
  document.getElementById("updated").textContent=" loading...";
  await Promise.all([loadEvents(),loadReliability(),loadAutomation()]);
  renderAlerts();
  document.getElementById("updated").textContent=" updated "+new Date().toLocaleTimeString();
  loadProof();
}
renderChecklist();
loadAll();
</script></body></html>"""

_v120_orig_install = install


def install(app, g=None):
    result = _v120_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V120ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v120-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "ceo-control-room"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/ceo":
                    resp = HTMLResponse(_V120_HTML)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V120ASGI):
            app.inner = _V120ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V120ASGI)
            mode = "middleware"
        print("[v120] ceo control room installed mode=" + mode)
    except Exception as exc:
        print("[v120] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V121 APPEND PATCH - Trust fixes from QA audit
# Paste at the END of outcome_v92.py, AFTER the V120 patch.
# Fixes found by Product QA in the AI company first run:
# 1. Cached demo verdict must not keep filter.pass=true or a
#    valid_for_s window. Stale data never passes an agent gate.
# 2. If the V116 label split fails on cached data, fall back
#    to the live path instead of serving an un-split label.
# 3. Reply tool: remove hardcoded stale proof count (was
#    5,198, proof already moved to 5,289 and keeps moving).
# 4. Reply tool: never generate copy-ready replies from a
#    failed or UNKNOWN check.
# Routes: /v121-health. /reply-tool now serves corrected HTML.
# ============================================================
import json as _v121_json

VERSION = "V121"


def _v118_serve_cached(mint):
    try:
        saved = _v112_load_last_good(mint)
    except Exception as exc:
        print("[v121] load_last_good failed: " + type(exc).__name__ + ": " + str(exc)[:160])
        return None
    if not saved:
        return None
    age = time.time() - float(saved.get("stored_at") or 0)
    if age < 0 or age > _V118_MAX_AGE_S:
        return None
    data = saved.get("data")
    if not isinstance(data, dict):
        return None
    data = _v121_json.loads(_v121_json.dumps(data))
    try:
        data = _v116_apply(data)
    except Exception as exc:
        print("[v121] v116 apply failed, live fallback: " + type(exc).__name__ + ": " + str(exc)[:160])
        return None
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    dq = dict(dq)
    dq["cached"] = True
    dq["cache_age_s"] = round(age, 1)
    dq["stale_while_revalidate"] = True
    data["data_quality"] = dq
    filt = dict(data.get("filter") or {})
    filt["pass"] = False
    filt["valid_for_s"] = 0
    filt["stale"] = True
    data["filter"] = filt
    unknowns = data.get("unknowns") if isinstance(data.get("unknowns"), list) else []
    note = "Showing cached verdict from %ds ago; refreshing in background." % int(age)
    if note not in unknowns:
        data["unknowns"] = unknowns + [note]
    return data


_V121_REPLY_HTML = _V119_HTML.replace(
    "Measured against 5,198 resolved 24h+ outcomes, not vibes.",
    "Measured against resolved outcomes, not vibes.",
).replace(
    'var risk=(d.risk_score!=null?d.risk_score:(d.decision?d.decision.risk_score:"?"));',
    'var risk=(d.risk_score!=null?d.risk_score:(d.decision?d.decision.risk_score:"?"));\n'
    '    if(!res.ok||verdict==="UNKNOWN"||risk==="?"){status.textContent="Check failed, no reply generated. Try again.";return;}',
)

_v121_orig_install = install


def install(app, g=None):
    result = _v121_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V121ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v121-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "trust-fixes"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/reply-tool":
                    resp = HTMLResponse(_V121_REPLY_HTML)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V121ASGI):
            app.inner = _V121ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V121ASGI)
            mode = "middleware"
        print("[v121] trust fixes installed mode=" + mode)
    except Exception as exc:
        print("[v121] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V122 APPEND PATCH - Virtual Office MVP
# Paste at the END of outcome_v92.py, AFTER the V121 patch.
# CEO walks the office: each AI role has a room and a desk.
# Click a desk to inspect task, latest output, next action.
# Routes: /office, /v122-health
# ============================================================

VERSION = "V122"

_V122_OFFICE_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TVibe Office</title>
<style>
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:16px}
h1{font-size:22px;margin:0 0 4px}.sub{color:#94a3b8;font-size:13px;margin-bottom:12px}
.strip{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}
.chip{background:#1e293b;border:1px solid #334155;border-radius:999px;padding:6px 12px;font-size:13px}
.floor{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.room{background:#111c33;border:2px solid #334155;border-radius:14px;padding:12px;cursor:pointer;min-height:150px;position:relative}
.room:hover{border-color:#38bdf8}.room.active{border-color:#facc15}
.room h3{margin:0 0 2px;font-size:14px;letter-spacing:.04em}
.role{color:#94a3b8;font-size:12px;margin-bottom:10px}
.desk{background:#1e293b;border-radius:10px;padding:10px;text-align:center}
.avatar{width:44px;height:44px;border-radius:50%;background:#0369a1;display:flex;align-items:center;justify-content:center;font-weight:700;margin:0 auto 6px}
.monitor{background:#020617;border:1px solid #475569;border-radius:6px;font-size:11px;padding:6px;color:#7dd3fc;min-height:28px}
.dot{position:absolute;top:12px;right:12px;width:10px;height:10px;border-radius:50%}
.working{background:#22c55e}.waiting{background:#facc15}.blocked{background:#ef4444}
.panel{background:#111c33;border:1px solid #334155;border-radius:14px;padding:16px;margin-top:14px}
.panel h2{margin:0 0 8px;font-size:18px}.label{color:#94a3b8;font-size:12px;text-transform:uppercase;letter-spacing:.06em;margin-top:10px}
button{background:#0284c7;color:white;border:0;border-radius:999px;padding:9px 16px;font-weight:600;cursor:pointer;margin-top:14px}
a{color:#7dd3fc}
</style></head><body>
<h1>TVibe Office</h1>
<div class="sub">CEO view. Click a desk to inspect the work. Approve before anything goes public.</div>
<div class="strip">
<span class="chip" id="proof">Proof: loading</span>
<span class="chip" id="traffic">Traffic: loading</span>
<span class="chip">Goal: 10 real users or 1 DM SETUP</span>
<span class="chip"><a href="/ceo">CEO numbers</a></span>
<span class="chip"><a href="/reply-tool">Reply tool</a></span>
<span class="chip"><a href="/home">Home</a></span>
</div>
<div class="floor" id="floor"></div>
<div class="panel" id="panel"></div>
<script>
var TEAM=[
{id:"ceo",room:"CEO OFFICE",role:"Thang, final decision",initials:"CEO",status:"working",screen:"Approve posts, DMs, money",task:"Approve public posts and DMs, verify payments, choose direction.",output:"PCT post live. Wallet locked for $9 sessions.",next:"Post FRONTIER with link in first reply, then hunt DM targets."},
{id:"chief",room:"CHIEF OF STAFF",role:"Manager bot",initials:"CS",status:"working",screen:"Board, reports, decisions",task:"Break goals into tasks, assign specialists, review output, report to CEO.",output:"Money sprint board is live. Prediction logged for reply sprint.",next:"Read landing delta after replies and call the next move."},
{id:"distribution",room:"DISTRIBUTION",role:"Replies and DMs",initials:"DI",status:"working",screen:"5 replies, 20 DMs daily",task:"Borrow hot audiences: replies under token posts, DMs to people asking safe or rug.",output:"PCT post: 76 views, landing still 0 at baseline.",next:"Send candidate screenshots for scoring and reply drafts."},
{id:"content",room:"CONTENT",role:"Posts and hooks",initials:"CO",status:"waiting",screen:"FRONTIER draft ready",task:"Verdict posts, proof posts, reply templates. English only.",output:"PCT, SI, FRONTIER drafts delivered.",next:"Waiting on CEO to post FRONTIER."},
{id:"data",room:"DATA + PROOF",role:"Ledger and calibration",initials:"DA",status:"working",screen:"Baseline landing 6, checks 2",task:"Separate self-test from real signal. Prediction vs actual every day.",output:"Proof 5,292 resolved. OK bad 24.2% vs 58.3% base. AVOID 71.5%.",next:"Judge reply sprint by landing delta, not views."},
{id:"qa",room:"PRODUCT QA",role:"Trust and measurement",initials:"QA",status:"waiting",screen:"V121 trust fixes",task:"Audit patches. Cached verdicts never pass the agent gate.",output:"Found cached filter.pass risk and stale proof count. Fixed in V121.",next:"Confirm V121 live, then no new features until goal gate."},
{id:"partnership",room:"PARTNERSHIP",role:"Groups and KOLs",initials:"PA",status:"waiting",screen:"Admins first, KOLs second",task:"Telegram and Discord admins, micro-KOLs, agent builders.",output:"Target order and smallest-yes asks ready.",next:"10 outreaches this week."},
{id:"revenue",room:"REVENUE",role:"$9 Risk Setup Session",initials:"RE",status:"working",screen:"Script and wallet ready",task:"Qualify DM SETUP, deliver Risk Rules Card, follow up in 24h.",output:"Payment flow packaged. Free check is the lead magnet.",next:"First paid session pays the internet bill."}
];
var floor=document.getElementById("floor"),panel=document.getElementById("panel");
function show(m){
  var rooms=document.querySelectorAll(".room");
  for(var i=0;i<rooms.length;i++){rooms[i].classList.toggle("active",rooms[i].dataset.id===m.id);}
  panel.innerHTML="<h2>"+m.room+"</h2><div>"+m.role+" | Status: "+m.status+"</div>"+
  "<div class='label'>Current task</div><div>"+m.task+"</div>"+
  "<div class='label'>Latest output</div><div>"+m.output+"</div>"+
  "<div class='label'>Next action</div><div>"+m.next+"</div>"+
  "<button id='approve'>Approve</button> <span id='approved'></span>";
  document.getElementById("approve").onclick=function(){
    document.getElementById("approved").textContent="Approved by CEO. Logged in this session.";
  };
}
TEAM.forEach(function(m){
  var d=document.createElement("div");d.className="room";d.dataset.id=m.id;
  d.innerHTML="<span class='dot "+m.status+"'></span><h3>"+m.room+"</h3><div class='role'>"+m.role+"</div>"+
  "<div class='desk'><div class='avatar'>"+m.initials+"</div><div class='monitor'>"+m.screen+"</div></div>";
  d.onclick=function(){show(m);};
  floor.appendChild(d);
});
show(TEAM[1]);
fetch("/proof-clean").then(function(r){return r.json();}).then(function(d){
  var n=d.all_resolved_excluding_suspect||d.resolved||d.total_resolved;
  if(n){document.getElementById("proof").textContent="Proof: "+n+" resolved checks";}
}).catch(function(){document.getElementById("proof").textContent="Proof: 5,292 resolved checks";});
fetch("/tvibe-events").then(function(r){return r.json();}).then(function(d){
  var t=d.totals||d.total||d;
  var landing=t.landing_view||t.landing||0, checks=t.check_run||t.checks||0;
  document.getElementById("traffic").textContent="Traffic: landing "+landing+", checks "+checks;
}).catch(function(){document.getElementById("traffic").textContent="Traffic: see /ceo";});
</script></body></html>"""

_v122_orig_install = install


def install(app, g=None):
    result = _v122_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V122ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v122-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "virtual-office"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/office":
                    resp = HTMLResponse(_V122_OFFICE_HTML)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V122ASGI):
            app.inner = _V122ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V122ASGI)
            mode = "middleware"
        print("[v122] virtual office installed mode=" + mode)
    except Exception as exc:
        print("[v122] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V123 APPEND PATCH - Real Office Workers
# Paste at the END of outcome_v92.py, AFTER the V122 patch.
#
# The office stops being a picture. Background workers run on
# the server while it is awake (cron ping keeps it awake):
#   Data        events + proof + delta vs previous snapshot
#   QA          checks public endpoints, status + latency
#   Scout       DexScreener boosted Solana tokens -> liquidity
#               filter -> TVibe /omni verdict -> reply drafts
#   Content     turns the best scout find into a post draft
#   Partnership daily outreach task with ready script
#   Revenue     watches the SOL wallet for new signatures
#   Chief       reads everything, sets the one priority
# State persists in Upstash key office:state. Queue items wait
# for CEO approval in /office. Nothing posts publicly by
# itself unless X_AUTO_POST=1 and X API env keys are set.
# Optional env: TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID for
# alerts. PUBLIC_BASE_URL overrides the public site URL.
# Routes: /office /office/state /office/run /office/approve
#         /office/reject /v123-health
# ============================================================
import base64 as _v123_base64
import hashlib as _v123_hashlib
import hmac as _v123_hmac
import os as _v123_os
import threading as _v123_threading
import urllib.error as _v123_urlerror
import urllib.parse as _v123_parse
import urllib.request as _v123_request
import uuid as _v123_uuid

VERSION = "V123"
_V123_WALLET = "3iAVBvE4aU4A5DTKCqzu6jg79UfW6aEnqUD1pjfew18n"
_V123_BASE = (_v123_os.environ.get("PUBLIC_BASE_URL") or "https://signal-api-24q4.onrender.com").rstrip("/")
_V123_LOCK = _v123_threading.Lock()
_V123_STARTED = {"on": False}
_V123_ROOMS = [
    ("chief", "CHIEF OF STAFF", "Manager bot", "CS"),
    ("distribution", "DISTRIBUTION", "Scout + replies + DMs", "DI"),
    ("content", "CONTENT", "Posts and hooks", "CO"),
    ("data", "DATA + PROOF", "Ledger and calibration", "DA"),
    ("qa", "PRODUCT QA", "Trust and measurement", "QA"),
    ("partnership", "PARTNERSHIP", "Groups and KOLs", "PA"),
    ("revenue", "REVENUE", "$9 Risk Setup Session", "RE"),
]


def _v123_now():
    return int(time.time())


def _v123_default_state():
    return {
        "version": VERSION,
        "updated_at": 0,
        "metrics": {},
        "prev_metrics": {},
        "workers": {
            room_id: {"room": room, "role": role, "initials": initials,
                      "status": "waiting", "screen": "Not run yet",
                      "task": "", "output": "", "next": "",
                      "last_run": 0, "last_error": None, "runs": 0}
            for room_id, room, role, initials in _V123_ROOMS
        },
        "queue": [],
        "seen_mints": [],
        "wallet": {"balance_sol": None, "latest_signature": None, "checked_at": 0},
        "log": [],
        "config": {
            "telegram": bool(_v123_os.environ.get("TELEGRAM_BOT_TOKEN") and _v123_os.environ.get("TELEGRAM_CHAT_ID")),
            "x_auto_post": (_v123_os.environ.get("X_AUTO_POST") or "") == "1" and bool(
                _v123_os.environ.get("X_API_KEY") and _v123_os.environ.get("X_ACCESS_TOKEN")),
        },
    }


_V123_STATE = _v123_default_state()


def _v123_upstash_cmd(cmd):
    base, tok = _v100_upstash_conf()
    if not base or not tok:
        return None
    req = _v123_request.Request(
        base,
        data=json.dumps(cmd).encode(),
        headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"},
        method="POST",
    )
    with _v123_request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode()).get("result")


def _v123_load_state():
    global _V123_STATE
    try:
        raw = _v123_upstash_cmd(["GET", "office:state"])
        if raw:
            saved = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(saved, dict) and saved.get("workers"):
                merged = _v123_default_state()
                merged.update(saved)
                for room_id, room, role, initials in _V123_ROOMS:
                    merged["workers"].setdefault(room_id, _v123_default_state()["workers"][room_id])
                _V123_STATE = merged
    except Exception as exc:
        print("[v123] load state failed: " + type(exc).__name__)
    _V123_STATE["config"] = _v123_default_state()["config"]
    return _V123_STATE


def _v123_save_state():
    _V123_STATE["updated_at"] = _v123_now()
    _V123_STATE["queue"] = _V123_STATE.get("queue", [])[:60]
    _V123_STATE["log"] = _V123_STATE.get("log", [])[:80]
    _V123_STATE["seen_mints"] = _V123_STATE.get("seen_mints", [])[-300:]
    try:
        _v123_upstash_cmd(["SET", "office:state", json.dumps(_V123_STATE)])
    except Exception as exc:
        print("[v123] save state failed: " + type(exc).__name__)


def _v123_log(text):
    _V123_STATE.setdefault("log", []).insert(0, {"at": _v123_now(), "text": str(text)[:240]})


def _v123_http_json(url, timeout=15, data=None, headers=None):
    req = _v123_request.Request(
        url,
        data=json.dumps(data).encode() if data is not None else None,
        headers=dict({"User-Agent": "TVibeOffice/1.0", "Content-Type": "application/json"}, **(headers or {})),
        method="POST" if data is not None else "GET",
    )
    with _v123_request.urlopen(req, timeout=timeout) as resp:
        return resp.status, json.loads(resp.read().decode(errors="ignore") or "{}")


def _v123_worker(room_id, status, screen, task, output, next_action, error=None):
    w = _V123_STATE["workers"][room_id]
    w.update({
        "status": status, "screen": str(screen)[:120], "task": str(task)[:300],
        "output": str(output)[:500], "next": str(next_action)[:300],
        "last_run": _v123_now(), "last_error": error,
    })
    w["runs"] = int(w.get("runs") or 0) + 1


def _v123_add_queue(item):
    for old in _V123_STATE.get("queue", []):
        if old.get("id") == item.get("id"):
            return False
    item.setdefault("status", "pending_approval")
    item.setdefault("created_at", _v123_now())
    _V123_STATE.setdefault("queue", []).insert(0, item)
    _v123_log("Queue: " + str(item.get("title") or item.get("id")))
    return True


# ---------------- Workers ----------------

def _v123_data_worker():
    events = _v117_report()
    today = events.get("today") or {}
    total = events.get("total") or {}
    proof = _v114_proof_clean(_v100_fetch_ledger())
    clean = proof.get("clean_excluding_suspect") or {}
    metrics = {
        "landing_today": int(today.get("landing_view") or 0),
        "checks_today": int(today.get("check_run") or 0),
        "landing_total": int(total.get("landing_view") or 0),
        "checks_total": int(total.get("check_run") or 0),
        "copy_today": int(today.get("copy_summary") or 0),
        "resolved": int(proof.get("all_resolved_excluding_suspect") or 0),
        "ok_bad_rate": (clean.get("ok") or {}).get("bad_rate"),
        "base_bad_rate": (clean.get("base") or {}).get("bad_rate"),
        "avoid_bad_rate": (clean.get("avoid") or {}).get("bad_rate"),
    }
    prev = _V123_STATE.get("metrics") or {}
    if prev:
        _V123_STATE["prev_metrics"] = prev
    _V123_STATE["metrics"] = metrics
    d_landing = metrics["landing_total"] - int(prev.get("landing_total") or metrics["landing_total"])
    d_checks = metrics["checks_total"] - int(prev.get("checks_total") or metrics["checks_total"])
    if metrics["landing_today"] == 0 and metrics["checks_today"] == 0:
        call = "No traffic today. Distribution is the bottleneck, not the product."
    elif metrics["landing_today"] > 0 and metrics["checks_today"] == 0:
        call = "People land but do not check. Home friction or weak first screen."
    else:
        call = "Traffic is moving. Push DM SETUP while intent is warm."
    _v123_worker(
        "data", "working",
        "Landing %d today, checks %d today" % (metrics["landing_today"], metrics["checks_today"]),
        "Measure real signal, separate self-test, track proof.",
        "Total landing %d (+%d), total checks %d (+%d), resolved %d. %s" % (
            metrics["landing_total"], d_landing, metrics["checks_total"], d_checks,
            metrics["resolved"], call),
        "Report delta after every distribution push.",
    )
    return metrics


def _v123_qa_worker():
    paths = ["/home", "/office", "/reply-tool", "/tvibe-events", "/proof-clean", "/automation/status"]
    results = []
    bad = []
    for path in paths:
        started = time.time()
        try:
            req = _v123_request.Request(_V123_BASE + path, headers={"User-Agent": "TVibeOfficeQA/1.0"})
            with _v123_request.urlopen(req, timeout=20) as resp:
                status = resp.status
                resp.read(2048)
        except _v123_urlerror.HTTPError as exc:
            status = exc.code
        except Exception:
            status = 0
        ms = int((time.time() - started) * 1000)
        results.append("%s %s %dms" % (path, status, ms))
        if status != 200:
            bad.append(path)
    _v123_worker(
        "qa", "blocked" if bad else "working",
        "All endpoints 200" if not bad else "Broken: " + ", ".join(bad),
        "Audit public endpoints and trust rules.",
        "; ".join(results),
        "Fix broken endpoints first." if bad else "No action. Keep cached verdicts out of the agent gate.",
        error=("broken:" + ",".join(bad)) if bad else None,
    )
    return {"bad": bad, "results": results}


def _v123_reason(data):
    for key in ("blockers", "cautions"):
        values = data.get(key)
        if isinstance(values, list) and values:
            first = values[0]
            text = first if isinstance(first, str) else str((first or {}).get("text") or first)
            return text.strip().rstrip(".")[:150]
    return str(data.get("plain_english") or "Unknowns remain, check the full verdict").strip().rstrip(".")[:150]


def _v123_scout_worker():
    _, boosts = _v123_http_json("https://api.dexscreener.com/token-boosts/latest/v1", timeout=15)
    if isinstance(boosts, dict):
        boosts = boosts.get("boosts") or boosts.get("data") or []
    seen = set(_V123_STATE.get("seen_mints") or [])
    candidates = []
    for entry in boosts or []:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("chainId") or "").lower() != "solana":
            continue
        mint = str(entry.get("tokenAddress") or "")
        if len(mint) < 32 or mint in seen:
            continue
        candidates.append(mint)
        if len(candidates) >= 12:
            break
    scored = []
    for mint in candidates:
        try:
            _, payload = _v123_http_json("https://api.dexscreener.com/latest/dex/tokens/" + mint, timeout=15)
            pairs = [p for p in (payload.get("pairs") or []) if str(p.get("chainId") or "").lower() == "solana"]
            if not pairs:
                continue
            pair = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0))
            liquidity = float((pair.get("liquidity") or {}).get("usd") or 0)
            volume = float((pair.get("volume") or {}).get("h24") or 0)
            symbol = str((pair.get("baseToken") or {}).get("symbol") or "TOKEN").replace("$", "")[:16]
            if liquidity >= 10000 and volume >= 10000:
                scored.append({"mint": mint, "symbol": symbol, "liquidity": liquidity, "volume": volume})
        except Exception:
            continue
    scored.sort(key=lambda x: x["volume"], reverse=True)
    added = 0
    for cand in scored[:3]:
        mint = cand["mint"]
        _V123_STATE.setdefault("seen_mints", []).append(mint)
        try:
            _, data = _v123_http_json(_V123_BASE + "/omni?mint=" + _v123_parse.quote(mint), timeout=45)
        except Exception as exc:
            _v123_log("Scout omni failed for " + cand["symbol"] + ": " + type(exc).__name__)
            continue
        verdict = str(data.get("display_label") or data.get("verdict") or "UNKNOWN").upper()
        risk = data.get("risk_score")
        if risk is None:
            risk = (data.get("decision") or {}).get("risk_score")
        if verdict == "UNKNOWN" or risk is None:
            continue
        reason = _v123_reason(data)
        link = _V123_BASE + "/home?mint=" + mint
        draft = (
            "Ran $%s through TVibe: %s, risk %s/100.\n"
            "Main flag: %s.\n"
            "Risk filter, not a buy signal. Check any Solana mint: %s"
            % (cand["symbol"], verdict, risk, reason, link)
        )
        if _v123_add_queue({
            "id": "reply:" + mint,
            "type": "reply_draft",
            "title": "$%s %s risk %s" % (cand["symbol"], verdict, risk),
            "mint": mint, "symbol": cand["symbol"], "verdict": verdict, "risk": risk, "reason": reason,
            "liquidity": cand["liquidity"], "volume": cand["volume"],
            "draft": draft,
            "instruction": "Find a hot $%s post on X, paste this reply, or DM it to someone asking safe or rug." % cand["symbol"],
        }):
            added += 1
    _v123_worker(
        "distribution", "working" if added else "waiting",
        "%d new reply drafts ready" % added if added else "Scout found no qualified token",
        "Find hot Solana tokens, check them, prepare replies and DMs.",
        "Scanned %d boosted mints, %d passed liquidity and volume filters, %d drafts queued." % (
            len(candidates), len(scored), added),
        "CEO approves drafts, then posts replies under hot token posts." if added else "Scout runs again in 6 hours.",
    )
    return {"candidates": len(candidates), "qualified": len(scored), "drafts": added}


def _v123_content_worker():
    today = time.strftime("%Y%m%d", time.gmtime(time.time() + 7 * 3600))
    post_id = "post:" + today
    if any(q.get("id") == post_id for q in _V123_STATE.get("queue", [])):
        _v123_worker("content", "waiting", "Today post draft already queued",
                     "Turn scout finds into verdict posts.",
                     "One post draft per day is enough until distribution proves itself.",
                     "CEO posts the approved draft, link in first reply.")
        return {"created": 0}
    drafts = [q for q in _V123_STATE.get("queue", []) if q.get("type") == "reply_draft"]
    if not drafts:
        _v123_worker("content", "waiting", "Waiting for scout finds",
                     "Turn scout finds into verdict posts.",
                     "No qualified token yet.",
                     "Scout will feed this desk.")
        return {"created": 0}
    best = max(drafts, key=lambda q: float(q.get("volume") or 0))
    metrics = _V123_STATE.get("metrics") or {}
    resolved = metrics.get("resolved") or "thousands of"
    draft = (
        "$%s is getting attention. TVibe verdict: %s, risk %s/100.\n\n"
        "Liquidity $%s, 24h volume $%s. Main flag: %s.\n\n"
        "Measured against %s resolved checks, not vibes. Age and hype are not safety.\n"
        "Full check in the first reply."
        % (best.get("symbol"), best.get("verdict"), best.get("risk"),
           format(int(float(best.get("liquidity") or 0)), ","),
           format(int(float(best.get("volume") or 0)), ","),
           _v123_reason({"plain_english": best.get("draft", "").split("Main flag:")[-1].split("\n")[0]}),
           resolved)
    )
    _v123_add_queue({
        "id": post_id, "type": "post_draft",
        "title": "Daily post: $" + str(best.get("symbol")),
        "mint": best.get("mint"), "symbol": best.get("symbol"),
        "draft": draft,
        "instruction": "Post this. First reply: free check link " + _V123_BASE + "/home?mint=" + str(best.get("mint")) + " plus DM SETUP offer.",
    })
    _v123_worker("content", "working", "Post draft ready: $" + str(best.get("symbol")),
                 "Turn scout finds into verdict posts.",
                 draft[:300],
                 "CEO approves and posts, link in first reply.")
    return {"created": 1}


def _v123_partnership_worker():
    targets = [
        ("Telegram group admins", "Want me to run 5 free risk checks for your group this week? Plain English verdicts, no shilling, your members just drop mints."),
        ("Discord server mods", "I built a free Solana risk filter measured against resolved outcomes. Want 5 free checks for your server this week?"),
        ("Micro-KOLs posting mints", "Send me one mint you are watching, I will run a free risk check and give you the plain-English verdict."),
        ("Agent builders", "TVibe is a free Solana risk gate for agents: verdict, risk score, measured calibration. Want the MCP endpoint?"),
    ]
    day = int(time.strftime("%j", time.gmtime(time.time() + 7 * 3600)))
    label, script = targets[day % len(targets)]
    today = time.strftime("%Y%m%d", time.gmtime(time.time() + 7 * 3600))
    _v123_add_queue({
        "id": "outreach:" + today, "type": "outreach_task",
        "title": "Outreach: " + label, "draft": script,
        "instruction": "Send this to 5 " + label.lower() + " today. Log replies in chat with Chief of Staff.",
    })
    _v123_worker("partnership", "working", "Today target: " + label,
                 "Borrow audiences through groups, KOLs and agent builders.",
                 script,
                 "CEO sends 5 outreaches. Smallest yes first.")
    return {"target": label}


def _v123_rpc(method, params):
    url = (_v123_os.environ.get("SOLANA_RPC_URL") or "https://api.mainnet-beta.solana.com").strip()
    _, payload = _v123_http_json(url, timeout=20, data={
        "jsonrpc": "2.0", "id": 1, "method": method, "params": params,
    })
    return payload.get("result")


def _v123_revenue_worker():
    balance = _v123_rpc("getBalance", [_V123_WALLET])
    lamports = int((balance or {}).get("value") or 0)
    signatures = _v123_rpc("getSignaturesForAddress", [_V123_WALLET, {"limit": 5}]) or []
    latest = str(signatures[0].get("signature")) if signatures else None
    wallet = _V123_STATE.setdefault("wallet", {})
    previous = wallet.get("latest_signature")
    new_payment = bool(latest and previous and latest != previous)
    wallet.update({
        "balance_sol": round(lamports / 1000000000.0, 6),
        "latest_signature": latest,
        "checked_at": _v123_now(),
    })
    if new_payment:
        _v123_add_queue({
            "id": "payment:" + latest, "type": "payment_alert",
            "title": "New wallet activity, verify payment",
            "draft": "New signature on the $9 wallet: " + latest,
            "instruction": "Verify amount and sender, then deliver the Risk Rules Card and follow up in 24h.",
        })
    _v123_worker(
        "revenue", "working",
        "Wallet %.4f SOL" % wallet["balance_sol"],
        "Watch the $9 wallet, qualify DM SETUP, deliver sessions.",
        "Balance %.6f SOL. Latest signature %s.%s" % (
            wallet["balance_sol"], (latest or "none")[:16],
            " NEW activity since last check." if new_payment else ""),
        "Verify the new payment now." if new_payment else "First DM SETUP is still the goal.",
    )
    return {"balance_sol": wallet["balance_sol"], "new_activity": new_payment}


def _v123_chief_worker():
    metrics = _V123_STATE.get("metrics") or {}
    pending = [q for q in _V123_STATE.get("queue", []) if q.get("status") == "pending_approval"]
    payments = [q for q in pending if q.get("type") == "payment_alert"]
    qa_bad = (_V123_STATE["workers"].get("qa") or {}).get("last_error")
    if payments:
        priority = "Verify the new wallet activity first. Money before everything."
    elif qa_bad:
        priority = "Fix the broken endpoint QA found. A dead link kills every reply."
    elif pending:
        priority = "Approve and ship %d queued item(s). Drafts do not earn, posted replies do." % len(pending)
    elif int(metrics.get("landing_today") or 0) == 0:
        priority = "No landing today. Distribution sprint: replies and DMs, nothing else."
    else:
        priority = "Traffic is moving. Convert with DM SETUP."
    _v123_worker(
        "chief", "working",
        priority[:110],
        "Read every desk, set one priority, report to CEO.",
        "Landing today %s, checks today %s, pending approvals %d. Priority: %s" % (
            metrics.get("landing_today"), metrics.get("checks_today"), len(pending), priority),
        priority,
    )
    return {"priority": priority, "pending": len(pending)}


def _v123_telegram(text):
    token = (_v123_os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip()
    chat_id = (_v123_os.environ.get("TELEGRAM_CHAT_ID") or "").strip()
    if not token or not chat_id:
        return False
    try:
        _v123_http_json(
            "https://api.telegram.org/bot" + token + "/sendMessage",
            timeout=15,
            data={"chat_id": chat_id, "text": str(text)[:3500]},
        )
        return True
    except Exception:
        return False


def _v123_run_all(reason="manual", scout=True):
    if not _V123_LOCK.acquire(blocking=False):
        return {"ok": False, "error": "already_running"}
    try:
        _v123_load_state()
        before_pending = len([q for q in _V123_STATE.get("queue", []) if q.get("status") == "pending_approval"])
        results = {}
        steps = [("data", _v123_data_worker), ("qa", _v123_qa_worker)]
        if scout:
            steps.append(("scout", _v123_scout_worker))
        steps += [("content", _v123_content_worker),
                  ("partnership", _v123_partnership_worker),
                  ("revenue", _v123_revenue_worker),
                  ("chief", _v123_chief_worker)]
        for name, fn in steps:
            try:
                results[name] = fn()
            except Exception as exc:
                results[name] = {"error": type(exc).__name__ + ": " + str(exc)[:160]}
                _v123_log(name + " failed: " + results[name]["error"])
        _v123_log("Office run (" + reason + ") finished")
        _v123_save_state()
        after_pending = len([q for q in _V123_STATE.get("queue", []) if q.get("status") == "pending_approval"])
        if after_pending > before_pending or reason == "manual":
            chief = _V123_STATE["workers"].get("chief") or {}
            _v123_telegram(
                "TVibe Office report\n" + str(chief.get("output") or "")
                + "\nPending approvals: " + str(after_pending)
                + "\nOpen: " + _V123_BASE + "/office"
            )
        return {"ok": True, "version": VERSION, "reason": reason, "results": results,
                "pending": after_pending, "state": _V123_STATE}
    finally:
        _V123_LOCK.release()


def _v123_scheduler():
    time.sleep(20)
    last_scout = 0
    while True:
        try:
            scout_due = time.time() - last_scout >= 6 * 3600
            _v123_run_all(reason="scheduler", scout=scout_due)
            if scout_due:
                last_scout = time.time()
        except Exception as exc:
            print("[v123] scheduler failed: " + type(exc).__name__)
        time.sleep(1800)


# ---------------- X posting (only with env keys + X_AUTO_POST=1) ----------------

def _v123_x_post(text):
    consumer_key = (_v123_os.environ.get("X_API_KEY") or "").strip()
    consumer_secret = (_v123_os.environ.get("X_API_SECRET") or "").strip()
    token = (_v123_os.environ.get("X_ACCESS_TOKEN") or "").strip()
    token_secret = (_v123_os.environ.get("X_ACCESS_TOKEN_SECRET") or "").strip()
    if (_v123_os.environ.get("X_AUTO_POST") or "") != "1":
        return {"posted": False, "reason": "X_AUTO_POST_not_enabled"}
    if not all([consumer_key, consumer_secret, token, token_secret]):
        return {"posted": False, "reason": "missing_x_env_keys"}
    url = "https://api.twitter.com/2/tweets"
    oauth = {
        "oauth_consumer_key": consumer_key,
        "oauth_nonce": _v123_uuid.uuid4().hex,
        "oauth_signature_method": "HMAC-SHA1",
        "oauth_timestamp": str(_v123_now()),
        "oauth_token": token,
        "oauth_version": "1.0",
    }
    param_string = "&".join(
        "%s=%s" % (_v123_parse.quote(k, safe=""), _v123_parse.quote(v, safe=""))
        for k, v in sorted(oauth.items())
    )
    base_string = "&".join(["POST", _v123_parse.quote(url, safe=""), _v123_parse.quote(param_string, safe="")])
    signing_key = _v123_parse.quote(consumer_secret, safe="") + "&" + _v123_parse.quote(token_secret, safe="")
    signature = _v123_base64.b64encode(
        _v123_hmac.new(signing_key.encode(), base_string.encode(), _v123_hashlib.sha1).digest()
    ).decode()
    oauth["oauth_signature"] = signature
    auth = "OAuth " + ", ".join(
        '%s="%s"' % (k, _v123_parse.quote(v, safe="")) for k, v in sorted(oauth.items())
    )
    try:
        status, payload = _v123_http_json(url, timeout=20, data={"text": str(text)[:280]},
                                          headers={"Authorization": auth})
        return {"posted": status in (200, 201), "status": status, "payload": payload}
    except Exception as exc:
        return {"posted": False, "reason": type(exc).__name__ + ": " + str(exc)[:160]}


def _v123_decide(item_id, decision):
    _v123_load_state()
    for item in _V123_STATE.get("queue", []):
        if item.get("id") == item_id:
            item["status"] = decision
            item["decided_at"] = _v123_now()
            result = {"ok": True, "id": item_id, "status": decision}
            if decision == "approved" and item.get("type") == "post_draft":
                x_result = _v123_x_post(item.get("draft") or "")
                item["x_result"] = x_result
                if x_result.get("posted"):
                    item["status"] = "posted"
                result["x"] = x_result
            _v123_log("CEO " + decision + ": " + str(item.get("title") or item_id))
            _v123_save_state()
            return result
    return {"ok": False, "error": "item_not_found"}


# ---------------- Office UI ----------------

_V123_OFFICE_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TVibe Office</title>
<style>
body{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:16px}
h1{font-size:22px;margin:0 0 4px}.sub{color:#94a3b8;font-size:13px;margin-bottom:12px}
.strip{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px}
.chip{background:#1e293b;border:1px solid #334155;border-radius:999px;padding:6px 12px;font-size:13px}
.floor{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.room{background:#111c33;border:2px solid #334155;border-radius:14px;padding:12px;cursor:pointer;position:relative}
.room:hover{border-color:#38bdf8}.room.active{border-color:#facc15}
.room h3{margin:0 0 2px;font-size:14px}.role{color:#94a3b8;font-size:12px;margin-bottom:10px}
.desk{background:#1e293b;border-radius:10px;padding:10px;text-align:center}
.avatar{width:44px;height:44px;border-radius:50%;background:#0369a1;display:flex;align-items:center;justify-content:center;font-weight:700;margin:0 auto 6px}
.monitor{background:#020617;border:1px solid #475569;border-radius:6px;font-size:11px;padding:6px;color:#7dd3fc;min-height:30px}
.dot{position:absolute;top:12px;right:12px;width:10px;height:10px;border-radius:50%}
.working{background:#22c55e}.waiting{background:#facc15}.blocked{background:#ef4444}
.panel{background:#111c33;border:1px solid #334155;border-radius:14px;padding:16px;margin-top:14px}
.panel h2{margin:0 0 8px;font-size:18px}.label{color:#94a3b8;font-size:12px;text-transform:uppercase;letter-spacing:.06em;margin-top:10px}
button{background:#0284c7;color:white;border:0;border-radius:999px;padding:8px 14px;font-weight:600;cursor:pointer;margin:8px 6px 0 0}
button.ghost{background:#334155}button.danger{background:#991b1b}
textarea{width:100%;box-sizing:border-box;background:#020617;color:#e2e8f0;border:1px solid #334155;border-radius:10px;padding:10px;min-height:92px;margin-top:8px}
a{color:#7dd3fc}.small{color:#94a3b8;font-size:12px}
</style></head><body>
<h1>TVibe Office</h1>
<div class="sub">Workers run on the server. You approve what goes public.</div>
<div class="strip" id="strip"><span class="chip">Loading live state...</span></div>
<div class="floor" id="floor"></div>
<div class="panel" id="panel">Loading...</div>
<div class="panel"><h2>Approval queue</h2><div id="queue">Loading...</div></div>
<div class="panel"><h2>Office log</h2><div id="log" class="small"></div></div>
<script>
var STATE=null,ORDER=["chief","distribution","content","data","qa","partnership","revenue"];
function esc(s){return String(s==null?"":s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c];});}
function key(){var k=localStorage.getItem("tvibe_ceo_key")||"";if(!k){k=prompt("CEO key (same as cron key)")||"";localStorage.setItem("tvibe_ceo_key",k);}return k;}
function ago(ts){if(!ts)return "never";var s=Math.max(0,Math.floor(Date.now()/1000-ts));if(s<60)return s+"s ago";if(s<3600)return Math.floor(s/60)+"m ago";return Math.floor(s/3600)+"h ago";}
function show(id){
  var w=STATE.workers[id];if(!w)return;
  document.querySelectorAll(".room").forEach(function(r){r.classList.toggle("active",r.dataset.id===id);});
  document.getElementById("panel").innerHTML="<h2>"+esc(w.room)+"</h2><div>"+esc(w.role)+" | "+esc(w.status)+" | last run "+ago(w.last_run)+" | runs "+(w.runs||0)+"</div>"+
  "<div class='label'>Task</div><div>"+esc(w.task)+"</div>"+
  "<div class='label'>Latest output</div><div>"+esc(w.output)+"</div>"+
  "<div class='label'>Next</div><div>"+esc(w.next)+"</div>"+
  (w.last_error?"<div class='label'>Error</div><div>"+esc(w.last_error)+"</div>":"");
}
function decide(id,decision){
  fetch("/office/"+decision+"?id="+encodeURIComponent(id)+"&key="+encodeURIComponent(key()),{method:"POST"})
  .then(function(r){return r.json();}).then(function(d){
    if(!d.ok){alert("Failed: "+(d.error||"unknown"));localStorage.removeItem("tvibe_ceo_key");}
    load();
  });
}
function copyDraft(i,btn){var t=document.getElementById("draft"+i);t.select();if(navigator.clipboard)navigator.clipboard.writeText(t.value);btn.textContent="Copied";}
function runNow(){
  document.getElementById("queue").innerHTML="Workers running, scout can take a minute...";
  fetch("/office/run?key="+encodeURIComponent(key())).then(function(r){return r.json();}).then(function(d){
    if(!d.ok){alert("Run failed: "+(d.error||"unknown"));}
    load();
  });
}
function render(){
  var m=STATE.metrics||{},cfg=STATE.config||{};
  var pending=(STATE.queue||[]).filter(function(q){return q.status==="pending_approval";}).length;
  document.getElementById("strip").innerHTML=
    "<span class='chip'>Landing today "+(m.landing_today||0)+"</span>"+
    "<span class='chip'>Checks today "+(m.checks_today||0)+"</span>"+
    "<span class='chip'>Resolved "+(m.resolved||0)+"</span>"+
    "<span class='chip'>Pending approvals "+pending+"</span>"+
    "<span class='chip'>Telegram "+(cfg.telegram?"on":"off, set env")+"</span>"+
    "<span class='chip'>X auto-post "+(cfg.x_auto_post?"on":"off")+"</span>"+
    "<span class='chip'>Updated "+ago(STATE.updated_at)+"</span>"+
    "<button onclick='runNow()'>Run workers now</button>";
  document.getElementById("floor").innerHTML=ORDER.map(function(id){
    var w=STATE.workers[id];if(!w)return "";
    return "<div class='room' data-id='"+id+"' onclick=\\"show('"+id+"')\\"><span class='dot "+esc(w.status)+"'></span><h3>"+esc(w.room)+"</h3><div class='role'>"+esc(w.role)+"</div>"+
    "<div class='desk'><div class='avatar'>"+esc(w.initials)+"</div><div class='monitor'>"+esc(w.screen)+"</div></div></div>";
  }).join("");
  var q=STATE.queue||[];
  document.getElementById("queue").innerHTML=q.length?q.map(function(item,i){
    return "<div style='border-top:1px solid #334155;padding:12px 0'><b>"+esc(item.title)+"</b> <span class='small'>"+esc(item.type)+" | "+esc(item.status)+" | "+ago(item.created_at)+"</span>"+
    "<div class='small'>"+esc(item.instruction||"")+"</div>"+
    "<textarea id='draft"+i+"'>"+esc(item.draft||"")+"</textarea><br>"+
    "<button class='ghost' onclick='copyDraft("+i+",this)'>Copy</button>"+
    (item.status==="pending_approval"?"<button onclick=\\"decide('"+esc(item.id)+"','approve')\\">Approve</button><button class='danger' onclick=\\"decide('"+esc(item.id)+"','reject')\\">Reject</button>":"")+
    "</div>";
  }).join(""):"Queue empty. Run workers now.";
  document.getElementById("log").innerHTML=(STATE.log||[]).slice(0,20).map(function(l){
    return "<div>"+ago(l.at)+" - "+esc(l.text)+"</div>";
  }).join("");
  show("chief");
}
function load(){fetch("/office/state").then(function(r){return r.json();}).then(function(d){STATE=d.state||d;render();});}
load();setInterval(load,60000);
</script></body></html>"""

_v123_orig_install = install


def install(app, g=None):
    result = _v123_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V123ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" and path == "/v123-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "real-office-workers",
                                         "scheduler": _V123_STARTED["on"]})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office":
                    resp = HTMLResponse(_V123_OFFICE_HTML)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office/state":
                    import asyncio as _asyncio
                    state = await _asyncio.get_event_loop().run_in_executor(None, _v123_load_state)
                    resp = JSONResponse({"ok": True, "version": VERSION, "state": state})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and path in ("/office/run", "/office/approve", "/office/reject"):
                    if not _v111_key_ok(scope):
                        resp = JSONResponse({"ok": False, "error": "bad_key"}, status_code=403)
                        await resp(scope, receive, send)
                        return
                    import asyncio as _asyncio
                    if path == "/office/run":
                        report = await _asyncio.get_event_loop().run_in_executor(
                            None, lambda: _v123_run_all(reason="manual", scout=True))
                        report = dict(report)
                        report.pop("state", None)
                        resp = JSONResponse(report)
                    else:
                        qs = (scope.get("query_string") or b"").decode(errors="ignore")
                        item_id = (_v123_parse.parse_qs(qs).get("id") or [""])[0]
                        decision = "approved" if path.endswith("approve") else "rejected"
                        report = await _asyncio.get_event_loop().run_in_executor(
                            None, lambda: _v123_decide(item_id, decision))
                        resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V123ASGI):
            app.inner = _V123ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V123ASGI)
            mode = "middleware"
        if not _V123_STARTED["on"]:
            _V123_STARTED["on"] = True
            _v123_threading.Thread(target=_v123_scheduler, daemon=True).start()
        print("[v123] real office workers installed mode=" + mode)
    except Exception as exc:
        print("[v123] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
    # ============================================================
# TVibe V124 APPEND PATCH - X OAuth 2.0 posting
# Paste at the END of outcome_v92.py, AFTER the V123 patch.
# New X apps cannot use OAuth 1.0a. This replaces the V123
# _v123_x_post with OAuth 2.0 + PKCE + refresh token.
#
# Render env needed:
#   X_CLIENT_ID, X_CLIENT_SECRET, X_AUTO_POST=1
# X app callback URL must be exactly:
#   https://signal-api-24q4.onrender.com/x/callback
# Connect once: /x/connect?key=YOUR_CRON_KEY
# Check:        /x/status
# Tokens persist in Upstash key x:oauth.
# Routes: /x/connect /x/callback /x/status /v124-health
# ============================================================
import base64 as _v124_base64
import hashlib as _v124_hashlib
import os as _v124_os
import secrets as _v124_secrets
import urllib.parse as _v124_parse

VERSION = "V124"
_V124_REDIRECT = _V123_BASE + "/x/callback"
_V124_SCOPES = "tweet.read tweet.write users.read offline.access"
_V124_PENDING = {}


def _v124_client():
    return (
        (_v124_os.environ.get("X_CLIENT_ID") or "").strip(),
        (_v124_os.environ.get("X_CLIENT_SECRET") or "").strip(),
    )


def _v124_store_tokens(payload):
    tokens = {
        "access_token": payload.get("access_token"),
        "refresh_token": payload.get("refresh_token"),
        "expires_at": _v123_now() + int(payload.get("expires_in") or 7200),
        "scope": payload.get("scope"),
        "stored_at": _v123_now(),
    }
    try:
        _v123_upstash_cmd(["SET", "x:oauth", json.dumps(tokens)])
    except Exception as exc:
        print("[v124] store tokens failed: " + type(exc).__name__)
    return tokens


def _v124_load_tokens():
    try:
        raw = _v123_upstash_cmd(["GET", "x:oauth"])
        if raw:
            return json.loads(raw) if isinstance(raw, str) else raw
    except Exception:
        pass
    return None


def _v124_token_request(form):
    client_id, client_secret = _v124_client()
    if not client_id or not client_secret:
        raise RuntimeError("missing_x_client_env")
    basic = _v124_base64.b64encode((client_id + ":" + client_secret).encode()).decode()
    req = _v123_request.Request(
        "https://api.twitter.com/2/oauth2/token",
        data=_v124_parse.urlencode(form).encode(),
        headers={
            "Authorization": "Basic " + basic,
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "TVibeOffice/1.0",
        },
        method="POST",
    )
    with _v123_request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode(errors="ignore") or "{}")


def _v124_access_token():
    tokens = _v124_load_tokens()
    if not tokens or not tokens.get("access_token"):
        return None, "x_not_connected_open_/x/connect"
    if int(tokens.get("expires_at") or 0) > _v123_now() + 120:
        return tokens["access_token"], None
    refresh = tokens.get("refresh_token")
    if not refresh:
        return None, "x_token_expired_no_refresh_reconnect"
    try:
        payload = _v124_token_request({
            "grant_type": "refresh_token",
            "refresh_token": refresh,
            "client_id": _v124_client()[0],
        })
    except Exception as exc:
        return None, "x_refresh_failed:" + type(exc).__name__
    if not payload.get("access_token"):
        return None, "x_refresh_failed:" + str(payload)[:160]
    if not payload.get("refresh_token"):
        payload["refresh_token"] = refresh
    return _v124_store_tokens(payload)["access_token"], None


def _v123_x_post(text):
    if (_v124_os.environ.get("X_AUTO_POST") or "") != "1":
        return {"posted": False, "reason": "X_AUTO_POST_not_enabled"}
    access_token, error = _v124_access_token()
    if error:
        return {"posted": False, "reason": error}
    try:
        status, payload = _v123_http_json(
            "https://api.twitter.com/2/tweets",
            timeout=20,
            data={"text": str(text)[:280]},
            headers={"Authorization": "Bearer " + access_token},
        )
        return {"posted": status in (200, 201), "status": status, "payload": payload}
    except Exception as exc:
        return {"posted": False, "reason": type(exc).__name__ + ": " + str(exc)[:160]}


def _v124_connect_url():
    client_id, _ = _v124_client()
    if not client_id:
        return None, "missing_X_CLIENT_ID_env"
    state = _v124_secrets.token_urlsafe(24)
    verifier = _v124_secrets.token_urlsafe(64)
    challenge = _v124_base64.urlsafe_b64encode(
        _v124_hashlib.sha256(verifier.encode()).digest()
    ).decode().rstrip("=")
    pending = {"state": state, "verifier": verifier, "expires_at": _v123_now() + 600}
    _V124_PENDING.clear()
    _V124_PENDING.update(pending)
    try:
        _v123_upstash_cmd(["SET", "x:oauth_pending", json.dumps(pending)])
    except Exception:
        pass
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": _V124_REDIRECT,
        "scope": _V124_SCOPES,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return "https://twitter.com/i/oauth2/authorize?" + _v124_parse.urlencode(params), None


def _v124_callback(query):
    params = _v124_parse.parse_qs(query)
    code = (params.get("code") or [""])[0]
    state = (params.get("state") or [""])[0]
    pending = dict(_V124_PENDING)
    if not pending:
        try:
            raw = _v123_upstash_cmd(["GET", "x:oauth_pending"])
            if raw:
                pending = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            pending = {}
    if not code:
        return {"ok": False, "error": "missing_code", "detail": str(params)[:200]}
    if not pending or state != pending.get("state"):
        return {"ok": False, "error": "bad_state_open_/x/connect_again"}
    if int(pending.get("expires_at") or 0) < _v123_now():
        return {"ok": False, "error": "connect_expired_open_/x/connect_again"}
    try:
        payload = _v124_token_request({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": _V124_REDIRECT,
            "code_verifier": pending.get("verifier"),
            "client_id": _v124_client()[0],
        })
    except Exception as exc:
        return {"ok": False, "error": "token_exchange_failed:" + type(exc).__name__}
    if not payload.get("access_token"):
        return {"ok": False, "error": "token_exchange_failed", "detail": str(payload)[:200]}
    _v124_store_tokens(payload)
    _V124_PENDING.clear()
    return {"ok": True, "connected": True, "scope": payload.get("scope"),
            "has_refresh_token": bool(payload.get("refresh_token"))}


def _v124_status():
    client_id, client_secret = _v124_client()
    tokens = _v124_load_tokens() or {}
    return {
        "ok": True,
        "version": VERSION,
        "client_id_set": bool(client_id),
        "client_secret_set": bool(client_secret),
        "auto_post_enabled": (_v124_os.environ.get("X_AUTO_POST") or "") == "1",
        "connected": bool(tokens.get("access_token")),
        "has_refresh_token": bool(tokens.get("refresh_token")),
        "token_expires_at": tokens.get("expires_at"),
        "redirect_uri": _V124_REDIRECT,
        "scopes": _V124_SCOPES,
    }


_v124_orig_install = install


def install(app, g=None):
    result = _v124_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

        class _V124ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" and path == "/v124-health":
                    resp = JSONResponse({"ok": True, "version": VERSION, "feature": "x-oauth2-posting"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/x/status":
                    import asyncio as _asyncio
                    report = await _asyncio.get_event_loop().run_in_executor(None, _v124_status)
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/x/connect":
                    if not _v111_key_ok(scope):
                        resp = JSONResponse({"ok": False, "error": "bad_key"}, status_code=403)
                        await resp(scope, receive, send)
                        return
                    import asyncio as _asyncio
                    url, error = await _asyncio.get_event_loop().run_in_executor(None, _v124_connect_url)
                    if error:
                        resp = JSONResponse({"ok": False, "error": error}, status_code=400)
                    else:
                        resp = RedirectResponse(url, status_code=302)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/x/callback":
                    import asyncio as _asyncio
                    query = (scope.get("query_string") or b"").decode(errors="ignore")
                    report = await _asyncio.get_event_loop().run_in_executor(
                        None, lambda: _v124_callback(query))
                    if report.get("ok"):
                        resp = HTMLResponse(
                            "<h1>X connected</h1><p>TVibe can now post after CEO approval.</p>"
                            "<p><a href='/office'>Open TVibe Office</a></p>"
                        )
                    else:
                        resp = JSONResponse(report, status_code=400)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V124ASGI):
            app.inner = _V124ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V124ASGI)
            mode = "middleware"
        print("[v124] x oauth2 posting installed mode=" + mode)
    except Exception as exc:
        print("[v124] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V125 APPEND PATCH - Office X status + Connect button
# Paste at the END of outcome_v92.py, AFTER the V124 patch.
# Fixes:
# 1. Office chip said "X auto-post off" because V123 checked
#    old OAuth 1.0a env names. Now it reads OAuth 2.0 env and
#    the stored X connection.
# 2. Adds a Connect X button in /office. It asks for the CEO
#    key once, remembers it in the browser, and opens the
#    OAuth flow. No manual URL building.
# Routes: /office (updated HTML), /v125-health
# ============================================================
import os as _v125_os

VERSION = "V125"

_v125_orig_load_state = _v123_load_state


def _v123_load_state():
    state = _v125_orig_load_state()
    try:
        client_id, client_secret = _v124_client()
        tokens = _v124_load_tokens() or {}
        connected = bool(tokens.get("access_token"))
        config = state.setdefault("config", {})
        config["x_client_set"] = bool(client_id and client_secret)
        config["x_connected"] = connected
        config["x_auto_post"] = (
            (_v125_os.environ.get("X_AUTO_POST") or "") == "1"
            and bool(client_id and client_secret)
            and connected
        )
    except Exception as exc:
        print("[v125] x config failed: " + type(exc).__name__)
    return state


_V125_OFFICE_HTML = _V123_OFFICE_HTML.replace(
    "function runNow(){",
    "function connectX(){location.href=\"/x/connect?key=\"+encodeURIComponent(key());}\n"
    "function runNow(){",
    1,
).replace(
    '"<span class=\'chip\'>X auto-post "+(cfg.x_auto_post?"on":"off")+"</span>"+',
    '"<span class=\'chip\'>"+(cfg.x_connected?"X connected":(cfg.x_client_set?"X ready, not connected":"X env missing"))+"</span>"+',
    1,
).replace(
    '"<button onclick=\'runNow()\'>Run workers now</button>";',
    '"<button onclick=\'runNow()\'>Run workers now</button>"+'
    '(cfg.x_connected?"":"<button onclick=\'connectX()\'>Connect X</button>");',
    1,
)

_v125_orig_install = install


def install(app, g=None):
    result = _v125_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V125ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" and path == "/v125-health":
                    resp = JSONResponse({"ok": True, "version": VERSION,
                                         "feature": "office-x-connect"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office":
                    resp = HTMLResponse(_V125_OFFICE_HTML)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V125ASGI):
            app.inner = _V125ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V125ASGI)
            mode = "middleware"
        print("[v125] office x connect installed mode=" + mode)
    except Exception as exc:
        print("[v125] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V126 APPEND PATCH - Scout 429 fallback + X test post
# Paste at the END of outcome_v92.py, AFTER the V125 patch.
# Fixes:
# 1. Scout died on DexScreener token-boosts HTTP 429.
#    Now falls back to token-profiles, then token-boosts/top.
# 2. Office gets a "Seed test post" button that queues one
#    no-link post_draft. Approving it tests X auto-post.
# Routes: /office (updated HTML), /office/seed-test, /v126-health
# ============================================================
import time as _v126_time

VERSION = "V126"

_v126_orig_http_json = _v123_http_json

_V126_SCOUT_FALLBACKS = [
    "https://api.dexscreener.com/token-profiles/latest/v1",
    "https://api.dexscreener.com/token-boosts/top/v1",
]


def _v123_http_json(url, timeout=15, data=None, headers=None):
    try:
        return _v126_orig_http_json(url, timeout=timeout, data=data, headers=headers)
    except Exception as exc:
        code = getattr(exc, "code", None)
        if "token-boosts/latest" not in str(url) or code not in (429, 500, 502, 503):
            raise
        last_exc = exc
        for fallback in _V126_SCOUT_FALLBACKS:
            _v126_time.sleep(2)
            try:
                result = _v126_orig_http_json(fallback, timeout=timeout)
                _v123_log("Scout fallback source OK: " + fallback.rsplit("/", 2)[-2])
                return result
            except Exception as fallback_exc:
                last_exc = fallback_exc
                continue
        raise last_exc


def _v126_seed_test_post():
    _v123_load_state()
    today = _v126_time.strftime("%Y%m%d%H", _v126_time.gmtime(_v126_time.time() + 7 * 3600))
    post_id = "post:test:" + today
    if any(q.get("id") == post_id for q in _V123_STATE.get("queue", [])):
        return {"ok": True, "seeded": False, "reason": "already_queued_this_hour", "id": post_id}
    resolved = (_V123_STATE.get("metrics") or {}).get("resolved")
    resolved_text = format(int(resolved), ",") if resolved else "Thousands of"
    draft = (
        "TVibe office is live.\n\n"
        + resolved_text + " Solana token checks resolved so far. "
        "Every verdict gets scored against what happened next.\n\n"
        "Risk filter, not a buy signal."
    )
    added = _v123_add_queue({
        "id": post_id,
        "type": "post_draft",
        "title": "X auto-post test",
        "draft": draft,
        "instruction": "Approve to test X auto-post. No link in this test on purpose.",
    })
    _v123_save_state()
    return {"ok": True, "seeded": bool(added), "id": post_id}


_V126_OFFICE_HTML = _V125_OFFICE_HTML.replace(
    "function runNow(){",
    "function seedTest(){fetch(\"/office/seed-test?key=\"+encodeURIComponent(key()))"
    ".then(function(r){return r.json();}).then(function(d){"
    "if(!d.ok){alert(\"Seed failed: \"+(d.error||\"unknown\"));localStorage.removeItem(\"tvibe_ceo_key\");}"
    "load();});}\n"
    "function runNow(){",
    1,
).replace(
    '"<button onclick=\'runNow()\'>Run workers now</button>"+',
    '"<button onclick=\'runNow()\'>Run workers now</button>"+"<button onclick=\'seedTest()\'>Seed test post</button>"+',
    1,
)

_v126_orig_install = install


def install(app, g=None):
    result = _v126_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V126ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" and path == "/v126-health":
                    resp = JSONResponse({"ok": True, "version": VERSION,
                                         "feature": "scout-fallback+x-test-post"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office":
                    resp = HTMLResponse(_V126_OFFICE_HTML)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office/seed-test":
                    if not _v111_key_ok(scope):
                        resp = JSONResponse({"ok": False, "error": "bad_key"}, status_code=403)
                        await resp(scope, receive, send)
                        return
                    import asyncio as _asyncio
                    result_seed = await _asyncio.to_thread(_v126_seed_test_post)
                    resp = JSONResponse(result_seed)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V126ASGI):
            app.inner = _V126ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V126ASGI)
            mode = "middleware"
        print("[v126] scout fallback + seed test installed mode=" + mode)
    except Exception as exc:
        print("[v126] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V127 APPEND PATCH - Scout multi-source (no DexScreener
# dependency). Paste at END of outcome_v92.py, AFTER V126.
# DexScreener 429s the Render IP on every endpoint, so scout
# now tries, in order:
#   1. Birdeye token_trending (uses BIRDEYE_API_KEY env)
#   2. GeckoTerminal trending_pools (free, no key)
#   3. DexScreener token-boosts (old path, last resort)
# Liquidity/volume come from the source itself, so the old
# per-token DexScreener call is gone too.
# Route: /v127-health
# ============================================================
import os as _v127_os

VERSION = "V127"

_V127_EXCLUDE_MINTS = {
    "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
    "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",  # USDT
    "So11111111111111111111111111111111111111112",   # wSOL
}


def _v127_num(value):
    try:
        return float(value or 0)
    except Exception:
        return 0.0


def _v127_from_birdeye():
    key = (_v127_os.environ.get("BIRDEYE_API_KEY") or "").split(",")[0].strip()
    if not key:
        raise RuntimeError("no BIRDEYE_API_KEY")
    url = ("https://public-api.birdeye.so/defi/token_trending"
           "?sort_by=rank&sort_type=asc&offset=0&limit=20")
    _, payload = _v123_http_json(
        url, timeout=15,
        headers={"X-API-KEY": key, "x-chain": "solana", "accept": "application/json"},
    )
    data = payload.get("data") if isinstance(payload, dict) else payload
    tokens = []
    if isinstance(data, dict):
        tokens = data.get("tokens") or data.get("items") or []
    elif isinstance(data, list):
        tokens = data
    out = []
    for t in tokens:
        if not isinstance(t, dict):
            continue
        mint = str(t.get("address") or "")
        if len(mint) < 32:
            continue
        out.append({
            "mint": mint,
            "symbol": str(t.get("symbol") or "TOKEN").replace("$", "")[:16],
            "liquidity": _v127_num(t.get("liquidity")),
            "volume": _v127_num(t.get("volume24hUSD") or t.get("volume24h") or t.get("volume")),
            "source": "birdeye",
        })
    return out


def _v127_from_geckoterminal():
    url = "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?page=1"
    _, payload = _v123_http_json(url, timeout=15, headers={"accept": "application/json"})
    pools = payload.get("data") if isinstance(payload, dict) else []
    out = []
    for pool in pools or []:
        if not isinstance(pool, dict):
            continue
        attrs = pool.get("attributes") or {}
        rel = ((pool.get("relationships") or {}).get("base_token") or {}).get("data") or {}
        mint = str(rel.get("id") or "").split("_", 1)[-1]
        if len(mint) < 32:
            continue
        name = str(attrs.get("name") or "TOKEN")
        symbol = name.split("/")[0].strip().replace("$", "")[:16] or "TOKEN"
        volume = attrs.get("volume_usd") or {}
        out.append({
            "mint": mint,
            "symbol": symbol,
            "liquidity": _v127_num(attrs.get("reserve_in_usd")),
            "volume": _v127_num(volume.get("h24") if isinstance(volume, dict) else volume),
            "source": "geckoterminal",
        })
    return out


def _v127_from_dexscreener():
    _, boosts = _v123_http_json("https://api.dexscreener.com/token-boosts/latest/v1", timeout=15)
    if isinstance(boosts, dict):
        boosts = boosts.get("boosts") or boosts.get("data") or []
    out = []
    for entry in boosts or []:
        if not isinstance(entry, dict):
            continue
        if str(entry.get("chainId") or "").lower() != "solana":
            continue
        mint = str(entry.get("tokenAddress") or "")
        if len(mint) < 32:
            continue
        # No liquidity/volume in boost feed; mark unknown so the
        # filter below only uses it if nothing better exists.
        out.append({"mint": mint, "symbol": "TOKEN", "liquidity": 0.0,
                    "volume": 0.0, "source": "dexscreener"})
    return out


def _v123_scout_worker():
    seen = set(_V123_STATE.get("seen_mints") or [])
    merged = {}
    errors = []
    for name, fetch in (("birdeye", _v127_from_birdeye),
                        ("geckoterminal", _v127_from_geckoterminal),
                        ("dexscreener", _v127_from_dexscreener)):
        try:
            rows = fetch()
            _v123_log("Scout source %s: %d tokens" % (name, len(rows)))
            for row in rows:
                old = merged.get(row["mint"])
                if old is None or row["volume"] > old["volume"]:
                    merged[row["mint"]] = row
            if merged:
                break
        except Exception as exc:
            code = getattr(exc, "code", None)
            errors.append("%s:%s" % (name, code or type(exc).__name__))
            continue
    candidates = [
        row for mint, row in merged.items()
        if mint not in seen and mint not in _V127_EXCLUDE_MINTS
    ]
    scored = [c for c in candidates if c["liquidity"] >= 10000 and c["volume"] >= 10000]
    scored.sort(key=lambda x: x["volume"], reverse=True)
    added = 0
    for cand in scored[:3]:
        mint = cand["mint"]
        _V123_STATE.setdefault("seen_mints", []).append(mint)
        try:
            _, data = _v123_http_json(_V123_BASE + "/omni?mint=" + _v123_parse.quote(mint), timeout=45)
        except Exception as exc:
            _v123_log("Scout omni failed for " + cand["symbol"] + ": " + type(exc).__name__)
            continue
        verdict = str(data.get("display_label") or data.get("verdict") or "UNKNOWN").upper()
        risk = data.get("risk_score")
        if risk is None:
            risk = (data.get("decision") or {}).get("risk_score")
        if verdict == "UNKNOWN" or risk is None:
            continue
        reason = _v123_reason(data)
        link = _V123_BASE + "/home?mint=" + mint
        draft = (
            "Ran $%s through TVibe: %s, risk %s/100.\n"
            "Main flag: %s.\n"
            "Risk filter, not a buy signal. Check any Solana mint: %s"
            % (cand["symbol"], verdict, risk, reason, link)
        )
        if _v123_add_queue({
            "id": "reply:" + mint,
            "type": "reply_draft",
            "title": "$%s %s risk %s" % (cand["symbol"], verdict, risk),
            "mint": mint, "symbol": cand["symbol"], "verdict": verdict, "risk": risk, "reason": reason,
            "liquidity": cand["liquidity"], "volume": cand["volume"],
            "draft": draft,
            "instruction": "Find a hot $%s post on X, paste this reply, or DM it to someone asking safe or rug." % cand["symbol"],
        }):
            added += 1
    if not merged:
        _v123_worker(
            "distribution", "waiting",
            "All scout sources failed",
            "Find hot Solana tokens, check them, prepare replies and DMs.",
            "Sources failed: " + (", ".join(errors) or "none returned tokens"),
            "Scout retries next run. Check BIRDEYE_API_KEY if birdeye keeps failing.",
            error=", ".join(errors) or None,
        )
        return {"candidates": 0, "qualified": 0, "drafts": 0, "errors": errors}
    _v123_worker(
        "distribution", "working" if added else "waiting",
        "%d new reply drafts ready" % added if added else "Scout found no qualified token",
        "Find hot Solana tokens, check them, prepare replies and DMs.",
        "Scanned %d trending mints, %d passed liquidity and volume filters, %d drafts queued." % (
            len(candidates), len(scored), added),
        "CEO approves drafts, then posts replies under hot token posts." if added else "Scout runs again in 6 hours.",
    )
    return {"candidates": len(candidates), "qualified": len(scored), "drafts": added, "errors": errors}


_v127_orig_install = install


def install(app, g=None):
    result = _v127_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V127ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" and scope.get("method") == "GET" and path == "/v127-health":
                    resp = JSONResponse({"ok": True, "version": VERSION,
                                         "feature": "scout-multi-source"})
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V127ASGI):
            app.inner = _V127ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V127ASGI)
            mode = "middleware"
        print("[v127] scout multi-source installed mode=" + mode)
    except Exception as exc:
        print("[v127] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V129 APPEND PATCH - Clean draft reasons + scout reset
# Paste at END of outcome_v92.py, AFTER V127.
# (Includes everything V128 had; skip V128 if not pasted yet.)
# Problems seen in live drafts:
# 1. "Main flag" embedded the whole plain_english summary, so
#    drafts showed two different risk numbers and two
#    liquidity numbers.
# 2. $JUP draft said OK while its own text said the verdict
#    was capped to caution for unresolved unknowns.
# Fixes:
# - _v123_reason returns one clean flag sentence.
# - Capped-to-caution verdicts display CAUTION, never OK.
# - Risk shown as one integer everywhere.
# - Office gets "Reset scout drafts": clears seen mints and
#   pending scout drafts so clean ones regenerate.
# Routes: /office, /office/reset-scout, /v129-health
# ============================================================
import re as _v129_re
import time as _v129_time

VERSION = "V129"

_V129_SKIP_SYMBOLS = {
    "SOL", "NEAR", "KMNO", "PUMP", "JUP", "RAY", "PYTH", "BONK",
    "WIF", "POPCAT", "MEW", "JTO", "ORCA", "DRIFT", "ETH", "BTC",
    "XRP", "DOGE", "ADA", "LINK", "AVAX", "SUI", "HNT", "RENDER",
    "RNDR", "IO", "GRASS", "USDC", "USDT", "WSOL",
}


def _v123_reason(data):
    for key in ("blockers", "cautions"):
        values = data.get(key)
        if isinstance(values, list) and values:
            first = values[0]
            text = first if isinstance(first, str) else str((first or {}).get("text") or first)
            text = text.strip().rstrip(".")
            if text:
                return text[:150]
    text = str(data.get("plain_english") or "").strip()
    if not text:
        return "Unknowns remain, check the full verdict"
    capped = "capped" in text.lower() and "caution" in text.lower()
    # Drop the embedded liquidity/risk segment and parentheticals.
    text = _v129_re.sub(r"Liquidity \$[\d,]+, risk [\d.]+/100\.?", "", text)
    text = _v129_re.sub(r"\([^)]*\)", "", text)
    # Drop leading "SYMBOL: VERDICT ." prefix.
    text = _v129_re.sub(r"^[^:]{1,20}:\s*[A-Za-z\- ]+\.\s*", "", text)
    sentences = [s.strip() for s in text.split(".") if s.strip()]
    reason = sentences[0] if sentences else "Unknowns remain, check the full verdict"
    if "no major red flags" in reason.lower():
        reason = "no major red flags in the data we could verify"
    if capped:
        reason = reason + "; verdict capped to caution, some data unverified"
    return reason[:170]


def _v129_verdict(data):
    verdict = str(data.get("display_label") or data.get("verdict") or "UNKNOWN").upper()
    plain = str(data.get("plain_english") or "").lower()
    if verdict == "OK" and "capped" in plain and "caution" in plain:
        verdict = "CAUTION"
    return verdict


def _v129_omni(mint):
    url = _V123_BASE + "/omni?mint=" + _v123_parse.quote(mint)
    last_exc = None
    for attempt in range(2):
        try:
            _, data = _v123_http_json(url, timeout=45)
            return data
        except Exception as exc:
            last_exc = exc
            code = getattr(exc, "code", None)
            if code is not None and code < 500:
                break
            if attempt == 0:
                _v129_time.sleep(3)
    raise last_exc


def _v129_omni_error_text(exc):
    code = getattr(exc, "code", None)
    body = ""
    try:
        body = exc.read().decode(errors="ignore")[:160]
    except Exception:
        body = ""
    return "HTTP %s %s" % (code, body) if code else type(exc).__name__


def _v123_scout_worker():
    seen = set(_V123_STATE.get("seen_mints") or [])
    merged = {}
    errors = []
    for name, fetch in (("birdeye", _v127_from_birdeye),
                        ("geckoterminal", _v127_from_geckoterminal),
                        ("dexscreener", _v127_from_dexscreener)):
        try:
            rows = fetch()
            _v123_log("Scout source %s: %d tokens" % (name, len(rows)))
            for row in rows:
                old = merged.get(row["mint"])
                if old is None or row["volume"] > old["volume"]:
                    merged[row["mint"]] = row
            if merged:
                break
        except Exception as exc:
            code = getattr(exc, "code", None)
            errors.append("%s:%s" % (name, code or type(exc).__name__))
            continue
    candidates = [
        row for mint, row in merged.items()
        if mint not in seen and mint not in _V127_EXCLUDE_MINTS
        and str(row.get("symbol") or "").upper() not in _V129_SKIP_SYMBOLS
    ]
    scored = [c for c in candidates if c["liquidity"] >= 10000 and c["volume"] >= 10000]
    scored.sort(key=lambda x: x["volume"], reverse=True)
    added = 0
    tried = 0
    for cand in scored[:8]:
        if added >= 3:
            break
        tried += 1
        mint = cand["mint"]
        try:
            data = _v129_omni(mint)
        except Exception as exc:
            _v123_log("Scout omni failed for " + cand["symbol"] + ": " + _v129_omni_error_text(exc))
            continue
        verdict = _v129_verdict(data)
        risk = data.get("risk_score")
        if risk is None:
            risk = (data.get("decision") or {}).get("risk_score")
        if verdict == "UNKNOWN" or risk is None:
            _v123_log("Scout omni no verdict for " + cand["symbol"])
            continue
        risk = int(round(float(risk)))
        _V123_STATE.setdefault("seen_mints", []).append(mint)
        reason = _v123_reason(data)
        link = _V123_BASE + "/home?mint=" + mint
        draft = (
            "Ran $%s through TVibe: %s, risk %d/100.\n"
            "Main flag: %s.\n"
            "Risk filter, not a buy signal. Check any Solana mint: %s"
            % (cand["symbol"], verdict, risk, reason, link)
        )
        if _v123_add_queue({
            "id": "reply:" + mint,
            "type": "reply_draft",
            "title": "$%s %s risk %d" % (cand["symbol"], verdict, risk),
            "mint": mint, "symbol": cand["symbol"], "verdict": verdict, "risk": risk, "reason": reason,
            "liquidity": cand["liquidity"], "volume": cand["volume"],
            "draft": draft,
            "instruction": "Find a hot $%s post on X, paste this reply, or DM it to someone asking safe or rug." % cand["symbol"],
        }):
            added += 1
    if not merged:
        _v123_worker(
            "distribution", "waiting",
            "All scout sources failed",
            "Find hot Solana tokens, check them, prepare replies and DMs.",
            "Sources failed: " + (", ".join(errors) or "none returned tokens"),
            "Scout retries next run. Check BIRDEYE_API_KEY if birdeye keeps failing.",
            error=", ".join(errors) or None,
        )
        return {"candidates": 0, "qualified": 0, "drafts": 0, "errors": errors}
    _v123_worker(
        "distribution", "working" if added else "waiting",
        "%d new reply drafts ready" % added if added else "Scout found no qualified token",
        "Find hot Solana tokens, check them, prepare replies and DMs.",
        "Scanned %d trending mints, %d passed filters, tried %d omni checks, %d drafts queued." % (
            len(candidates), len(scored), tried, added),
        "CEO approves drafts, then posts replies under hot token posts." if added else "Check omni errors in office log.",
    )
    return {"candidates": len(candidates), "qualified": len(scored), "drafts": added, "errors": errors}


def _v129_reset_scout():
    _v123_load_state()
    queue = _V123_STATE.get("queue", [])
    kept = []
    removed = 0
    for item in queue:
        item_id = str(item.get("id") or "")
        is_scout = item.get("type") == "reply_draft" or (
            item.get("type") == "post_draft" and item_id.startswith("post:")
            and not item_id.startswith("post:test"))
        if is_scout and item.get("status") == "pending_approval":
            removed += 1
            continue
        kept.append(item)
    _V123_STATE["queue"] = kept
    _V123_STATE["seen_mints"] = []
    _v123_log("Scout reset: removed %d drafts, cleared seen mints" % removed)
    _v123_save_state()
    return {"ok": True, "removed": removed}


_V129_OFFICE_HTML = _V126_OFFICE_HTML.replace(
    "function runNow(){",
    "function resetScout(){if(!confirm('Clear scout drafts and seen mints?'))return;"
    "fetch(\"/office/reset-scout?key=\"+encodeURIComponent(key()))"
    ".then(function(r){return r.json();}).then(function(d){"
    "if(!d.ok){alert(\"Reset failed: \"+(d.error||\"unknown\"));localStorage.removeItem(\"tvibe_ceo_key\");}"
    "load();});}\n"
    "function runNow(){",
    1,
).replace(
    '"<button onclick=\'seedTest()\'>Seed test post</button>"+',
    '"<button onclick=\'seedTest()\'>Seed test post</button>"+"<button onclick=\'resetScout()\'>Reset scout drafts</button>"+',
    1,
)

_v129_orig_install = install


def install(app, g=None):
    result = _v129_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V129ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" and path == "/v129-health":
                    resp = JSONResponse({"ok": True, "version": VERSION,
                                         "feature": "clean-drafts+scout-reset"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office":
                    resp = HTMLResponse(_V129_OFFICE_HTML)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" and path == "/office/reset-scout":
                    if not _v111_key_ok(scope):
                        resp = JSONResponse({"ok": False, "error": "bad_key"}, status_code=403)
                        await resp(scope, receive, send)
                        return
                    import asyncio as _asyncio
                    result_reset = await _asyncio.to_thread(_v129_reset_scout)
                    resp = JSONResponse(result_reset)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V129ASGI):
            app.inner = _V129ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V129ASGI)
            mode = "middleware"
        print("[v129] clean drafts + scout reset installed mode=" + mode)
    except Exception as exc:
        print("[v129] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V133 APPEND PATCH - Filter strength: caution-mid deep
# Paste at END of outcome_v92.py, AFTER V129.
# Skip V130/V131/V132 (distribution channels, abandoned).
#
# Evidence (V115/V116, post-era n=1756):
#   OK 24.6% bad | CAUTION-LOW 19.6% | CAUTION-MID 54.2%
#   (n=1014, 58% of rows) | AVOID 71.6% | AVOID-HYPE 86.1%
# The middle carries almost no information. Two fixes:
# 1) /caution-mid-deep: split CAUTION-MID by risk, liquidity,
#    flags, flag count, price; rank candidate splits by
#    information gain; walk-forward check the best split.
#    /filter-strength: verdict table + risk-score AUC overall
#    and inside CAUTION-MID (does the score rank the middle?).
# 2) Feature snapshot logging on every /omni response: age,
#    volume, holders, concentration, authorities, LP, rugcheck,
#    txns, price changes, mcap. Ledger only stored flags/liq/
#    price/risk, so the loop could never learn from the rest.
#    Stored in Upstash list features:v133 (cap 20000, dedupe
#    per mint 10 min). /feature-log/status shows coverage.
# Scoring and verdicts unchanged. V134 ships a rule only if
# the deep split shows separation that survives walk-forward.
# Routes: /v133-health /filter-strength /caution-mid-deep
#         /feature-log/status
# ============================================================
import math as _v133_math
import threading as _v133_threading
import time as _v133_time

VERSION = "V133"
_V133_ERA_CUT = "2026-12-05"
_V133_FEATURE_KEY = "features:v133"
_V133_SEEN = {}


# ---------------- shared row helpers ----------------

def _v133_rows(entries):
    rows = _v101_resolved(entries)
    rows = [e for e in rows if (_v100_day(e) or "") >= _V133_ERA_CUT]
    rows = [e for e in rows if not _v113_is_suspect(e)]
    return rows


def _v133_flags(e):
    flags = e.get("flags")
    return [f for f in flags if isinstance(f, str)] if isinstance(flags, list) else []


def _v133_segment(e):
    verdict = str(e.get("verdict") or "").lower()
    if verdict != "caution":
        return verdict or "unknown"
    if any(f in _V116_STRONG_HYPE for f in _v133_flags(e)):
        return "avoid-hype"
    risk = _v100_score(e)
    liq = _v100_num(e.get("liquidity_usd")) or 0
    if (risk is not None and risk <= 3) or liq > 100000:
        return "caution-low"
    return "caution-mid"


def _v133_rate(rows):
    n = len(rows)
    bad = sum(1 for e in rows if _v100_is_bad(e))
    return {"n": n, "bad": bad,
            "bad_rate": round(bad / n, 4) if n else None}


def _v133_auc(rows):
    """Rank AUC of risk_score vs bad outcome. 0.5 = no ranking."""
    scored = []
    for e in rows:
        score = _v100_score(e)
        if score is not None:
            scored.append((score, 1 if _v100_is_bad(e) else 0))
    pos = sum(y for _, y in scored)
    neg = len(scored) - pos
    if pos == 0 or neg == 0:
        return None
    scored.sort(key=lambda x: x[0])
    rank_sum_pos = 0.0
    i = 0
    while i < len(scored):
        j = i
        while j < len(scored) and scored[j][0] == scored[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        rank_sum_pos += avg_rank * sum(y for _, y in scored[i:j])
        i = j
    auc = (rank_sum_pos - pos * (pos + 1) / 2.0) / (pos * neg)
    return round(auc, 4)


def _v133_entropy(rows):
    n = len(rows)
    if not n:
        return 0.0
    p = sum(1 for e in rows if _v100_is_bad(e)) / n
    if p in (0.0, 1.0):
        return 0.0
    return -(p * _v133_math.log2(p) + (1 - p) * _v133_math.log2(1 - p))


def _v133_split_gain(rows, left, right):
    n = len(rows)
    if not n or not left or not right:
        return 0.0
    return round(
        _v133_entropy(rows)
        - (len(left) / n) * _v133_entropy(left)
        - (len(right) / n) * _v133_entropy(right),
        5,
    )


# ---------------- filter strength report ----------------

def _v133_filter_strength(entries):
    rows = _v133_rows(entries)
    segments = {}
    for name in ("ok", "caution-low", "caution-mid", "avoid", "avoid-hype"):
        segments[name] = _v133_rate([e for e in rows if _v133_segment(e) == name])
    mid = [e for e in rows if _v133_segment(e) == "caution-mid"]
    base = _v133_rate(rows)
    mid_share = round(len(mid) / len(rows), 4) if rows else None
    return {
        "version": VERSION,
        "era_cut": _V133_ERA_CUT,
        "resolved_clean": len(rows),
        "base": base,
        "segments": segments,
        "caution_mid_share": mid_share,
        "risk_score_auc_overall": _v133_auc(rows),
        "risk_score_auc_caution_mid": _v133_auc(mid),
        "reading": (
            "AUC 0.5 means the score does not rank outcomes at all; "
            "0.7+ is a working ranker. Caution-mid share is the slice "
            "of checks where the verdict says almost nothing. "
            "Strength work = shrink that share with splits that "
            "separate bad rates and survive walk-forward."
        ),
    }


# ---------------- caution-mid deep split ----------------

def _v133_band_table(rows, key_fn):
    table = {}
    for e in rows:
        table.setdefault(str(key_fn(e)), []).append(e)
    return {k: _v133_rate(v) for k, v in sorted(table.items())}


def _v133_risk_band(e):
    s = _v100_score(e)
    if s is None:
        return "unknown"
    if s <= 3:
        return "0_3"
    if s <= 10:
        return "4_10"
    if s <= 20:
        return "11_20"
    if s <= 35:
        return "21_35"
    if s <= 50:
        return "36_50"
    return "51_plus"


def _v133_candidate_splits(mid):
    candidates = []

    def add(name, left):
        left_ids = {id(e) for e in left}
        right = [e for e in mid if id(e) not in left_ids]
        if len(left) >= 80 and len(right) >= 80:
            candidates.append({
                "split": name,
                "left": _v133_rate(left),
                "right": _v133_rate(right),
                "info_gain": _v133_split_gain(mid, left, right),
            })

    for t in (5, 10, 15, 20, 25, 30, 40):
        add("risk<=%d" % t,
            [e for e in mid if (_v100_score(e) or 999) <= t])
    for t in (5000, 10000, 15000, 25000, 50000, 75000):
        add("liquidity>=%d" % t,
            [e for e in mid if (_v100_num(e.get("liquidity_usd")) or 0) >= t])
    for k in (1, 2, 3, 4):
        add("flag_count>=%d" % k,
            [e for e in mid if len(_v133_flags(e)) >= k])
    flag_counts = {}
    for e in mid:
        for f in set(_v133_flags(e)):
            flag_counts[f] = flag_counts.get(f, 0) + 1
    for flag, count in sorted(flag_counts.items()):
        if count >= 80:
            add("has_flag:" + flag,
                [e for e in mid if flag in _v133_flags(e)])
    candidates.sort(key=lambda c: c["info_gain"], reverse=True)
    return candidates


def _v133_walk_forward(mid, split_name):
    """Re-apply the winning split on first/second time halves."""
    def apply(rows):
        if split_name.startswith("risk<="):
            t = float(split_name.split("=")[1])
            left = [e for e in rows if (_v100_score(e) or 999) <= t]
        elif split_name.startswith("liquidity>="):
            t = float(split_name.split("=")[1])
            left = [e for e in rows if (_v100_num(e.get("liquidity_usd")) or 0) >= t]
        elif split_name.startswith("flag_count>="):
            k = int(split_name.split("=")[1])
            left = [e for e in rows if len(_v133_flags(e)) >= k]
        elif split_name.startswith("has_flag:"):
            flag = split_name.split(":", 1)[1]
            left = [e for e in rows if flag in _v133_flags(e)]
        else:
            return None
        left_ids = {id(e) for e in left}
        right = [e for e in rows if id(e) not in left_ids]
        return {"left": _v133_rate(left), "right": _v133_rate(right)}

    dated = sorted(mid, key=lambda e: _v100_num(e.get("ts")) or 0)
    half = len(dated) // 2
    return {
        "split": split_name,
        "first_half": apply(dated[:half]),
        "second_half": apply(dated[half:]),
        "reading": "Separation must point the same way in both halves "
                   "before any rule ships.",
    }


def _v133_caution_mid_deep(entries):
    rows = _v133_rows(entries)
    mid = [e for e in rows if _v133_segment(e) == "caution-mid"]
    candidates = _v133_candidate_splits(mid)
    flag_rows = []
    flag_counts = {}
    for e in mid:
        for f in set(_v133_flags(e)):
            flag_counts[f] = flag_counts.get(f, 0) + 1
    base_rate = _v133_rate(mid)["bad_rate"]
    for flag, count in flag_counts.items():
        if count >= 30:
            with_flag = [e for e in mid if flag in _v133_flags(e)]
            rate = _v133_rate(with_flag)
            rate["flag"] = flag
            if base_rate:
                rate["lift_vs_mid"] = round(rate["bad_rate"] / base_rate, 2)
            flag_rows.append(rate)
    flag_rows.sort(key=lambda r: (r["bad_rate"] or 0), reverse=True)
    best = candidates[0] if candidates else None
    return {
        "version": VERSION,
        "era_cut": _V133_ERA_CUT,
        "caution_mid": _v133_rate(mid),
        "risk_score_auc_inside_mid": _v133_auc(mid),
        "by_risk_band": _v133_band_table(mid, _v133_risk_band),
        "by_liquidity_band": _v133_band_table(mid, _v100_liq_band),
        "by_flag_count": _v133_band_table(
            mid, lambda e: str(min(len(_v133_flags(e)), 6))),
        "by_price_band": _v133_band_table(mid, _v100_price_band),
        "flags_inside_mid_min30": flag_rows[:20],
        "top_candidate_splits": candidates[:10],
        "best_split_walk_forward": (
            _v133_walk_forward(mid, best["split"]) if best else None),
        "ship_rule": (
            "Ship in V134 only if best split separates bad rates by "
            "15+ points, both sides n>=80, same direction in both "
            "walk-forward halves. Otherwise the middle needs the new "
            "feature log (age/volume/holders) before it can split."
        ),
    }


# ---------------- feature snapshot logging ----------------

_V133_FEATURE_ALIASES = {
    "age_hours": ("age_hours", "age_h", "token_age_hours", "pair_age_hours"),
    "volume_24h": ("volume_24h", "volume24h", "vol_24h", "volume_usd_24h"),
    "holders": ("holders", "holder_count", "holders_count", "total_holders"),
    "top10_pct": ("top10_pct", "top_10_pct", "top_holders_pct",
                  "top10_holders_pct", "concentration_pct"),
    "mint_authority": ("mint_authority", "mintAuthority"),
    "freeze_authority": ("freeze_authority", "freezeAuthority"),
    "lp_burned_pct": ("lp_burned_pct", "lp_burned", "burned_pct"),
    "lp_locked": ("lp_locked", "liquidity_locked"),
    "rugcheck_score": ("rugcheck_score", "score_normalised", "rug_score"),
    "buys_24h": ("buys_24h", "buys", "buy_count_24h"),
    "sells_24h": ("sells_24h", "sells", "sell_count_24h"),
    "price_change_1h": ("price_change_1h", "change_1h", "h1_change"),
    "price_change_24h": ("price_change_24h", "change_24h", "h24_change"),
    "market_cap": ("market_cap", "marketcap", "mcap"),
    "fdv": ("fdv", "fully_diluted_valuation"),
    "pair_count": ("pair_count", "pairs_count", "pool_count"),
}


def _v133_collect(obj, wanted, found, depth=0):
    if depth > 5 or len(found) >= len(wanted):
        return
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in wanted and wanted[key] not in found \
                    and (value is None or isinstance(value, (int, float, bool, str))):
                found[wanted[key]] = value
            _v133_collect(value, wanted, found, depth + 1)
    elif isinstance(obj, list):
        for item in obj[:20]:
            _v133_collect(item, wanted, found, depth + 1)


def _v133_snapshot(data):
    if not isinstance(data, dict):
        return None
    mint = data.get("mint")
    if not mint:
        return None
    wanted = {}
    for field, aliases in _V133_FEATURE_ALIASES.items():
        for alias in aliases:
            wanted[alias] = field
    found = {}
    _v133_collect(data, wanted, found)
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    try:
        flags = _v106_collect_flags(data)
    except Exception:
        flags = data.get("flags") if isinstance(data.get("flags"), list) else []
    snap = {
        "ts": int(_v133_time.time()),
        "mint": mint,
        "token": data.get("token") or data.get("symbol"),
        "verdict": data.get("verdict") or decision.get("verdict"),
        "display_label": data.get("display_label"),
        "risk_score": data.get("risk_score", decision.get("risk_score")),
        "liquidity_usd": data.get("liquidity_usd"),
        "price_usd": data.get("price_usd"),
        "flags": [f for f in flags if isinstance(f, str)][:30],
        "completeness": dq.get("completeness"),
        "reliability": dq.get("reliability"),
        "label_rule": (data.get("label_applied") or {}).get("rule")
        if isinstance(data.get("label_applied"), dict) else None,
        "features": found,
        "feature_coverage": round(len(found) / len(_V133_FEATURE_ALIASES), 3),
        "version": VERSION,
    }
    return snap


def _v133_persist_snapshot(data):
    try:
        snap = _v133_snapshot(data)
        if not snap:
            return
        now = _v133_time.time()
        last = _V133_SEEN.get(snap["mint"], 0)
        if now - last < 600:
            return
        _V133_SEEN[snap["mint"]] = now
        if len(_V133_SEEN) > 5000:
            _V133_SEEN.clear()

        def _run():
            try:
                _v123_upstash_cmd(["LPUSH", _V133_FEATURE_KEY, json.dumps(snap)])
                _v123_upstash_cmd(["LTRIM", _V133_FEATURE_KEY, 0, 19999])
            except Exception as exc:
                print("[v133] feature persist failed: " + type(exc).__name__)

        _v133_threading.Thread(target=_run, daemon=True).start()
    except Exception as exc:
        print("[v133] snapshot failed: " + type(exc).__name__)


def _v133_feature_status():
    raw = _v123_upstash_cmd(["LRANGE", _V133_FEATURE_KEY, 0, 199]) or []
    snaps = []
    for item in raw:
        try:
            snaps.append(json.loads(item) if isinstance(item, str) else item)
        except Exception:
            continue
    total = _v123_upstash_cmd(["LLEN", _V133_FEATURE_KEY])
    coverage = {}
    for field in _V133_FEATURE_ALIASES:
        hit = sum(1 for s in snaps
                  if isinstance(s, dict) and field in (s.get("features") or {}))
        coverage[field] = round(hit / len(snaps), 3) if snaps else None
    return {
        "version": VERSION,
        "stored_snapshots": total,
        "sampled": len(snaps),
        "field_coverage_in_sample": coverage,
        "latest": snaps[0] if snaps else None,
        "reading": "Fields near 0 coverage are not in the omni payload "
                   "under known names; tell Chief which ones and the "
                   "alias map gets extended.",
    }


# ---------------- routes + omni intercept ----------------

_v133_orig_install = install


def install(app, g=None):
    result = _v133_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import json as _v133_json

        class _V133ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path in ("/v133-health", "/filter-strength",
                                     "/caution-mid-deep", "/feature-log/status"):
                    import asyncio as _asyncio
                    try:
                        if path == "/v133-health":
                            payload = {"ok": True, "version": VERSION,
                                       "feature": "caution-mid-deep+feature-log"}
                        elif path == "/filter-strength":
                            payload = await _asyncio.to_thread(
                                lambda: _v133_filter_strength(_v100_fetch_ledger()))
                        elif path == "/caution-mid-deep":
                            payload = await _asyncio.to_thread(
                                lambda: _v133_caution_mid_deep(_v100_fetch_ledger()))
                        else:
                            payload = await _asyncio.to_thread(_v133_feature_status)
                        resp = JSONResponse(payload)
                    except Exception as exc:
                        resp = JSONResponse(
                            {"ok": False, "error": type(exc).__name__,
                             "detail": str(exc)[:200], "version": VERSION},
                            status_code=503)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status == 200 and body:
                    try:
                        data = _v133_json.loads(body.decode(errors="ignore"))
                        if isinstance(data, dict):
                            _v133_persist_snapshot(data)
                    except Exception:
                        pass
                for m in messages:
                    await send(m)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V133ASGI):
            app.inner = _V133ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V133ASGI)
            mode = "middleware"
        print("[v133] filter strength installed mode=" + mode)
    except Exception as exc:
        print("[v133] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V134 APPEND PATCH - Methodology + canonical verdict
# Paste at END of outcome_v92.py, AFTER V133.
#
# Takes the correct parts of the Grok University review and
# ships them safely at the response layer. Scoring unchanged.
# 1) GET /methodology: public rules, verdict mapping, guards,
#    measured segment evidence, data sources, unknowns policy.
# 2) /omni gains canonical_verdict (one vocabulary), legacy
#    aliases for the old PASS/HOLD-BUY/SELL layer, and
#    verdict_capped_by (always present, empty list if uncapped).
# 3) data_quality always carries completeness + missing fields.
# 4) Token-2022 / authority risk flags detected in shadow:
#    mint_still_on, freeze_on, permanent_delegate, transfer_hook.
#    Reported in risk_flags_shadow, verdict NOT changed until
#    the feature log + outcomes measure their lift.
# 5) Creator fields normalized into creator_shadow when present
#    in the payload. Same rule: measure first, score later.
# Routes: /v134-health /methodology
# ============================================================
VERSION = "V134"

_V134_CANONICAL = {
    "ok": ("ok", "PASS"),
    "caution-low": ("caution-low", "HOLD"),
    "caution": ("caution", "HOLD"),
    "avoid": ("avoid", "SELL"),
    "avoid-hype": ("avoid", "SELL"),
    "unverified": ("unverified", "HOLD"),
    "unknown": ("unverified", "HOLD"),
}

_V134_METHODOLOGY = {
    "version": VERSION,
    "name": "TVibe Solana risk filter",
    "principle": "Measured, not promised. Unknown is never green. "
                 "A verdict ranks relative risk; it is not a buy signal "
                 "and PASS does not mean safe.",
    "canonical_verdicts": {
        "ok": "No major red flags in the data we could verify.",
        "caution-low": "Caution, but in the measured low-risk slice: "
                       "risk score <= 3 or liquidity > $100k, no strong hype flags.",
        "caution": "Mixed or incomplete evidence. The middle segment; "
                   "treat as unproven, not as safe.",
        "avoid": "Red flags dominate, or caution carrying strong hype flags.",
        "unverified": "Core data missing. No verdict is claimed.",
    },
    "legacy_aliases": {
        "PASS": "ok",
        "HOLD-BUY": "caution / caution-low (legacy label; TVibe does not "
                    "issue buy recommendations)",
        "SELL": "avoid",
    },
    "measured_evidence": {
        "basis": "Resolved TVibe checks since 2026-12-05, suspect labels excluded",
        "segments_bad_rate": {
            "ok": {"n": 122, "bad_rate": 0.246},
            "caution-low": {"n": 92, "bad_rate": 0.196},
            "caution-mid": {"n": 1014, "bad_rate": 0.542},
            "avoid": {"n": 141, "bad_rate": 0.716},
            "avoid-hype": {"n": 387, "bad_rate": 0.861},
        },
        "note": "Bad outcome = rug, abandoned, liquidity pulled, or severe "
                "price decay at outcome check. Live numbers: /filter-strength "
                "and /caution-mid-deep.",
    },
    "public_rules": [
        {"rule": "hype_guard_v106",
         "when": "verdict ok + hype/new-pair flags",
         "then": "capped to caution",
         "evidence": "OK tokens carrying hype/new-pair flags died 94-98% "
                     "of the time in resolved checks."},
        {"rule": "hype_avoid_v116",
         "when": "verdict caution + strong hype flag "
                 "(high_activity, late_entry_risk, strong_momentum, "
                 "high_turnover, dip_absorbed)",
         "then": "avoid",
         "evidence": "86.1% bad (n=387), worse than plain avoid at 71.6%."},
        {"rule": "caution_low_v116",
         "when": "verdict caution + (risk<=3 or liquidity>$100k) + no strong hype",
         "then": "display caution-low, verdict stays caution",
         "evidence": "19.6% bad (n=92). Still caution: unknowns remain."},
        {"rule": "unknown_never_green",
         "when": "core data missing or sources disagree",
         "then": "unverified or capped verdict, listed in verdict_capped_by",
         "evidence": "Missing data is treated as risk, never as safety."},
    ],
    "shadow_signals": {
        "risk_flags_shadow": "Token-2022 and authority flags "
                             "(mint_still_on, freeze_on, permanent_delegate, "
                             "transfer_hook) are reported but do not change "
                             "the verdict until outcome data measures them.",
        "creator_shadow": "Creator history fields are normalized when "
                          "present, same measure-first rule.",
    },
    "data_sources": [
        "DexScreener / GeckoTerminal / Birdeye market data with fallbacks",
        "RugCheck security data",
        "Solana RPC on-chain checks (holders, authorities, LP)",
        "TVibe resolved-outcome ledger for calibration",
    ],
    "calibration": "measured_calibration is recomputed from the resolved "
                   "ledger on a rolling basis. Risk score ranks relative "
                   "risk; it is not a probability.",
    "agent_endpoints": ["/omni", "/check", "/batch", "/compare",
                        "/pro_json", "/mcp", "/methodology",
                        "/filter-strength", "/caution-mid-deep"],
}


def _v134_scan_keys(obj, wanted, found, depth=0):
    if depth > 5:
        return
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key in wanted and wanted[key] not in found:
                found[wanted[key]] = value
            if isinstance(value, (dict, list)):
                _v134_scan_keys(value, wanted, found, depth + 1)
    elif isinstance(obj, list):
        for item in obj[:20]:
            _v134_scan_keys(item, wanted, found, depth + 1)


def _v134_shadow_flags(data):
    wanted = {
        "mint_authority_revoked": "mint_authority_revoked",
        "freeze_authority_revoked": "freeze_authority_revoked",
        "permanent_delegate": "permanent_delegate",
        "permanentDelegate": "permanent_delegate",
        "transfer_hook": "transfer_hook",
        "transferHook": "transfer_hook",
        "transfer_hook_program_id": "transfer_hook",
    }
    found = {}
    _v134_scan_keys(data, wanted, found)
    flags = []
    if found.get("mint_authority_revoked") is False:
        flags.append("mint_still_on")
    if found.get("freeze_authority_revoked") is False:
        flags.append("freeze_on")
    for key in ("permanent_delegate", "transfer_hook"):
        value = found.get(key)
        if value not in (None, False, "", "11111111111111111111111111111111"):
            flags.append(key)
    return flags


def _v134_creator_shadow(data):
    wanted = {
        "creator": "creator",
        "creator_wallet": "creator",
        "deployer": "creator",
        "creator_launches": "launches",
        "launch_count": "launches",
        "creator_rug_rate": "prior_rug_rate",
        "prior_rugs": "prior_rugs",
        "wallet_age_days": "wallet_age_days",
        "creator_age_days": "wallet_age_days",
    }
    found = {}
    _v134_scan_keys(data, wanted, found)
    return found or None


def _v134_apply(data):
    if not isinstance(data, dict):
        return data
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
    raw_label = str(data.get("display_label") or data.get("verdict")
                    or decision.get("verdict") or "unknown").lower()
    canonical, legacy = _V134_CANONICAL.get(raw_label, ("unverified", "HOLD"))
    data["canonical_verdict"] = canonical
    data["verdict_aliases"] = {
        "canonical": canonical,
        "display_label": raw_label,
        "legacy_pro": legacy,
    }

    capped_by = []
    for key in ("guard_applied", "label_applied"):
        applied = data.get(key)
        if isinstance(applied, dict) and applied.get("rule"):
            capped_by.append(applied["rule"])
    dq = data.get("data_quality") if isinstance(data.get("data_quality"), dict) else {}
    if dq.get("completeness") is None:
        try:
            completeness, missing = _v106_completeness(data)
            dq["completeness"] = completeness
            dq.setdefault("missing", missing)
        except Exception:
            pass
    if isinstance(dq.get("completeness"), (int, float)) and dq["completeness"] < 0.8:
        capped_by.append("data_quality_partial")
    unknowns = data.get("unknowns") or decision.get("unknowns") or []
    if unknowns:
        capped_by.append("unresolved_unknowns")
    security = data.get("security") if isinstance(data.get("security"), dict) else {}
    if security.get("available") is False:
        capped_by.append("security_unavailable")
    data["data_quality"] = dq
    data["verdict_capped_by"] = capped_by

    shadow = _v134_shadow_flags(data)
    if shadow:
        data["risk_flags_shadow"] = shadow
    creator = _v134_creator_shadow(data)
    if creator:
        data["creator_shadow"] = creator
    data["methodology"] = "/methodology"
    return data


_v134_orig_install = install


def install(app, g=None):
    result = _v134_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import json as _v134_json

        class _V134ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path in ("/v134-health", "/methodology"):
                    payload = ({"ok": True, "version": VERSION,
                                "feature": "methodology+canonical-verdict"}
                               if path == "/v134-health" else _V134_METHODOLOGY)
                    resp = JSONResponse(payload)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    data = _v134_json.loads(body.decode(errors="ignore"))
                    if isinstance(data, dict):
                        new_body = _v134_json.dumps(_v134_apply(data)).encode()
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in (start.get("headers", []) if start else [])
                    if k.lower() not in (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status,
                            "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V134ASGI):
            app.inner = _V134ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V134ASGI)
            mode = "middleware"
        print("[v134] methodology + canonical verdict installed mode=" + mode)
    except Exception as exc:
        print("[v134] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V135 APPEND PATCH - Caution-high label + combo splits
# Paste at END of outcome_v92.py, AFTER V134.
#
# Evidence (V133 caution-mid-deep, live 2026-12-29, n=1866):
#   ok 25.0% | caution-low 21.2% | caution-mid 54.0% (57.4%)
#   avoid 71.6% | avoid-hype 85.6%
#   risk-score AUC inside caution-mid = 0.5029 (no ranking)
#   Best split: liquidity>=5000 bad 64.2% (n=357) vs
#   liquidity<5000 bad 48.9% (n=714). Separation 15.3 pts,
#   same direction both walk-forward halves
#   (54.2/41.1 and 73.0/57.1). Meets ship criteria.
#   Reading: inside caution-mid, tokens still carrying
#   liquidity are still alive enough to rug/decay; dead pools
#   already collapsed (dead_pool / no_recent_trades = 45.5%).
# Ships: caution + liquidity>=5000 -> display caution-high,
# verdict stays caution (64% is not avoid territory, 71.6%).
# Also: /caution-combo tests two-factor cuts incl. the price
# band signal (price>=1e-5: 66.2% n=343 vs 46.7% n=653)
# with walk-forward, for the next cut. Methodology numbers
# refreshed to the n=1866 measurement.
# Routes: /v135-health /caution-combo
# ============================================================
VERSION = "V135"

try:
    _V134_METHODOLOGY["canonical_verdicts"]["caution-high"] = (
        "Caution with liquidity >= $5k and no strong hype flags. "
        "Measured 64.2% bad (n=357) vs 48.9% for caution under $5k. "
        "Still caution, not avoid."
    )
    _V134_METHODOLOGY["measured_evidence"]["segments_bad_rate"] = {
        "ok": {"n": 140, "bad_rate": 0.25},
        "caution-low": {"n": 104, "bad_rate": 0.2115},
        "caution-mid": {"n": 1071, "bad_rate": 0.5397},
        "caution-high": {"n": 357, "bad_rate": 0.6415,
                         "note": "subset of caution-mid, liquidity>=5000"},
        "avoid": {"n": 148, "bad_rate": 0.7162},
        "avoid-hype": {"n": 403, "bad_rate": 0.8561},
    }
    _V134_METHODOLOGY["public_rules"].append({
        "rule": "caution_high_v135",
        "when": "verdict caution + liquidity>=$5k + no strong hype",
        "then": "display caution-high, verdict stays caution",
        "evidence": "64.2% bad (n=357) vs 48.9% (n=714) under $5k; "
                    "same direction in both walk-forward halves. "
                    "Risk score does not rank inside caution-mid "
                    "(AUC 0.5029), liquidity does.",
    })
except Exception:
    pass


def _v135_apply(data):
    if not isinstance(data, dict):
        return data
    if str(data.get("verdict") or "").lower() != "caution":
        return data
    if str(data.get("display_label") or "").lower() != "caution":
        return data
    liq = data.get("liquidity_usd")
    if not isinstance(liq, (int, float)) or isinstance(liq, bool) or liq < 5000:
        return data
    data["display_label"] = "caution-high"
    data["canonical_verdict"] = "caution-high"
    data["risk_tier"] = "high"
    aliases = data.get("verdict_aliases")
    if isinstance(aliases, dict):
        aliases["canonical"] = "caution-high"
        aliases["display_label"] = "caution-high"
    data["label_applied"] = {
        "rule": "caution_high_v135",
        "from": "caution",
        "to": "caution-high",
        "evidence": "Since Dec 5, CAUTION tokens still carrying $5k+ "
                    "liquidity ended bad 64.2% of the time (n=357) vs "
                    "48.9% under $5k (n=714). Still caution, not avoid.",
    }
    for key in ("plain_english", "summary"):
        text = str(data.get(key) or "")
        if ": CAUTION" in text and "CAUTION-" not in text:
            data[key] = text.replace(": CAUTION", ": CAUTION-HIGH", 1)
    return data


# ---------------- combo split analysis ----------------

def _v135_liq(e):
    return _v100_num(e.get("liquidity_usd")) or 0


def _v135_price(e):
    return _v100_num(e.get("price_usd")) or 0


def _v135_has(e, *flags):
    have = _v133_flags(e)
    return any(f in have for f in flags)


_V135_PREDICATES = [
    ("liquidity>=5000", lambda e: _v135_liq(e) >= 5000),
    ("liquidity_5k_15k", lambda e: 5000 <= _v135_liq(e) < 15000),
    ("price>=1e-5", lambda e: _v135_price(e) >= 0.00001),
    ("price>=1e-5_and_liq>=5000",
     lambda e: _v135_price(e) >= 0.00001 and _v135_liq(e) >= 5000),
    ("liq>=5000_and_active",
     lambda e: _v135_liq(e) >= 5000
     and not _v135_has(e, "dead_pool", "no_recent_trades")),
    ("price>=1e-5_and_active",
     lambda e: _v135_price(e) >= 0.00001
     and not _v135_has(e, "dead_pool", "no_recent_trades")),
    ("dead_or_no_recent_trades",
     lambda e: _v135_has(e, "dead_pool", "no_recent_trades")),
    ("new_or_extreme_turnover",
     lambda e: _v135_has(e, "new_pair", "brand_new_pair", "extreme_turnover")),
    ("holder_or_lp_flag",
     lambda e: _v135_has(e, "dominant_holder", "lp_unverified",
                         "high_holder_concentration")),
    ("risk>30_and_liq>=5000",
     lambda e: (_v100_score(e) or 0) > 30 and _v135_liq(e) >= 5000),
    ("liq>=5000_and_price>=1e-6",
     lambda e: _v135_liq(e) >= 5000 and _v135_price(e) >= 0.000001),
]


def _v135_combo(entries):
    rows = _v133_rows(entries)
    mid = [e for e in rows if _v133_segment(e) == "caution-mid"]
    dated = sorted(mid, key=lambda e: _v100_num(e.get("ts")) or 0)
    half = len(dated) // 2
    halves = (dated[:half], dated[half:])
    results = []
    for name, pred in _V135_PREDICATES:
        left = [e for e in mid if pred(e)]
        left_ids = {id(e) for e in left}
        right = [e for e in mid if id(e) not in left_ids]
        if len(left) < 50 or len(right) < 50:
            continue
        wf = []
        for part in halves:
            part_left = [e for e in part if pred(e)]
            part_ids = {id(e) for e in part_left}
            part_right = [e for e in part if id(e) not in part_ids]
            wf.append({"left": _v133_rate(part_left),
                       "right": _v133_rate(part_right)})
        left_rate = _v133_rate(left)
        right_rate = _v133_rate(right)
        results.append({
            "split": name,
            "left": left_rate,
            "right": right_rate,
            "separation_pts": round(
                abs((left_rate["bad_rate"] or 0) - (right_rate["bad_rate"] or 0)) * 100, 1),
            "info_gain": _v133_split_gain(mid, left, right),
            "walk_forward": wf,
        })
    results.sort(key=lambda r: r["info_gain"], reverse=True)
    return {
        "version": VERSION,
        "caution_mid": _v133_rate(mid),
        "combo_splits": results,
        "ship_rule": "Next label ships only if separation >=15 pts, "
                     "both sides n>=80, same direction both halves, "
                     "and it beats the shipped liquidity>=5000 cut "
                     "(info_gain 0.0152) instead of relabeling it.",
    }


_v135_orig_install = install


def install(app, g=None):
    result = _v135_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import json as _v135_json

        class _V135ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path in ("/v135-health", "/caution-combo"):
                    import asyncio as _asyncio
                    try:
                        if path == "/v135-health":
                            payload = {"ok": True, "version": VERSION,
                                       "feature": "caution-high+combo-splits"}
                        else:
                            payload = await _asyncio.to_thread(
                                lambda: _v135_combo(_v100_fetch_ledger()))
                        resp = JSONResponse(payload)
                    except Exception as exc:
                        resp = JSONResponse(
                            {"ok": False, "error": type(exc).__name__,
                             "detail": str(exc)[:200], "version": VERSION},
                            status_code=503)
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    data = _v135_json.loads(body.decode(errors="ignore"))
                    if isinstance(data, dict):
                        new_body = _v135_json.dumps(_v135_apply(data)).encode()
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in (start.get("headers", []) if start else [])
                    if k.lower() not in (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status,
                            "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V135ASGI):
            app.inner = _V135ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V135ASGI)
            mode = "middleware"
        print("[v135] caution-high installed mode=" + mode)
    except Exception as exc:
        print("[v135] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V136 APPEND PATCH - Caution-high v2 + avoid-severe
# Paste at END of outcome_v92.py, AFTER V135.
#
# Evidence (V135 caution-combo, live 2026-12-29, caution-mid
# n=1071, bad 54.0%):
#   price>=1e-5 AND active (no dead_pool/no_recent_trades):
#     70.3% bad (n=327) vs 46.8% (n=744), separation 23.6 pts,
#     info_gain 0.0351, walk-forward 62.9/38.3 and 76.7/55.8.
#     Beats shipped liquidity>=5000 cut (gain 0.0152).
#   risk>30 AND liquidity>=5000:
#     83.8% bad (n=80) vs 51.6%, separation 32.2 pts,
#     walk-forward 86.1% and 81.8%. Avoid territory
#     (avoid 71.6%, avoid-hype 85.6%).
# Ships:
# 1) caution + risk>30 + liquidity>=$5k -> verdict avoid
#    (rule avoid_severe_v136).
# 2) caution-high redefined: price>=$0.00001 AND active.
#    V135 liquidity-only caution-high reverts to caution when
#    price is known and below threshold; kept as fallback
#    when price is unknown.
# 3) Feature-log aliases extended to real payload names
#    (priceUsd, volume_24h_usd, market_cap_usd, fdv_usd...).
#    First 6 snapshots had price/volume/holders coverage 0.
# Routes: /v136-health
# ============================================================
VERSION = "V136"

try:
    _V133_FEATURE_ALIASES["price_usd"] = (
        "price_usd", "priceUsd", "price", "token_price_usd")
    _V133_FEATURE_ALIASES["volume_24h"] = (
        "volume_24h", "volume_24h_usd", "volume24h", "vol_24h",
        "volume_usd_24h")
    _V133_FEATURE_ALIASES["market_cap"] = (
        "market_cap", "market_cap_usd", "marketCap", "mcap")
    _V133_FEATURE_ALIASES["fdv"] = (
        "fdv", "fdv_usd", "fully_diluted_valuation")
    _V133_FEATURE_ALIASES["holders"] = (
        "holders", "holder_count", "holders_count", "total_holders",
        "holderCount")
    _V133_FEATURE_ALIASES["top10_pct"] = (
        "top10_pct", "top10_holders_pct", "top_10_pct",
        "top_holders_pct", "concentration_pct")
    _V133_FEATURE_ALIASES["mint_authority"] = (
        "mint_authority", "mintAuthority", "mint_authority_revoked")
    _V133_FEATURE_ALIASES["freeze_authority"] = (
        "freeze_authority", "freezeAuthority", "freeze_authority_revoked")
    _V133_FEATURE_ALIASES["lp_locked"] = (
        "lp_locked", "liquidity_locked", "lp_locked_pct")
except Exception:
    pass

try:
    _V134_METHODOLOGY["canonical_verdicts"]["caution-high"] = (
        "Caution, price >= $0.00001 and pool still active "
        "(no dead_pool / no_recent_trades flags). Measured 70.3% bad "
        "(n=327) vs 46.8% for the rest of caution-mid. Still caution, "
        "not avoid."
    )
    _V134_METHODOLOGY["measured_evidence"]["segments_bad_rate"]["caution-high"] = {
        "n": 327, "bad_rate": 0.7034,
        "note": "subset of caution-mid, price>=1e-5 and active",
    }
    _V134_METHODOLOGY["public_rules"] = [
        r for r in _V134_METHODOLOGY["public_rules"]
        if r.get("rule") != "caution_high_v135"
    ]
    _V134_METHODOLOGY["public_rules"].append({
        "rule": "caution_high_v136",
        "when": "verdict caution + price>=$0.00001 + active pool",
        "then": "display caution-high, verdict stays caution",
        "evidence": "70.3% bad (n=327) vs 46.8% (n=744); walk-forward "
                    "62.9/38.3 and 76.7/55.8.",
    })
    _V134_METHODOLOGY["public_rules"].append({
        "rule": "avoid_severe_v136",
        "when": "verdict caution + risk>30 + liquidity>=$5k",
        "then": "avoid",
        "evidence": "83.8% bad (n=80); walk-forward 86.1% and 81.8%, "
                    "in avoid-hype territory (85.6%).",
    })
except Exception:
    pass


def _v136_num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v)
        except Exception:
            return None
    return None


def _v136_find_price(obj, depth=0):
    if depth > 5:
        return None
    if isinstance(obj, dict):
        for key in ("price_usd", "priceUsd", "token_price_usd", "price"):
            value = _v136_num(obj.get(key))
            if value is not None and value > 0:
                return value
        for value in obj.values():
            if isinstance(value, (dict, list)):
                found = _v136_find_price(value, depth + 1)
                if found is not None:
                    return found
    elif isinstance(obj, list):
        for item in obj[:20]:
            found = _v136_find_price(item, depth + 1)
            if found is not None:
                return found
    return None


def _v136_apply(data):
    if not isinstance(data, dict):
        return data
    price = _v136_find_price(data)
    if price is not None and data.get("price_usd") is None:
        data["price_usd"] = price
    if str(data.get("verdict") or "").lower() != "caution":
        return data
    label = str(data.get("display_label") or "").lower()
    if label not in ("caution", "caution-high"):
        return data
    decision = data.get("decision") if isinstance(data.get("decision"), dict) else {}
    filt = data.get("filter") if isinstance(data.get("filter"), dict) else {}
    risk = _v136_num(data.get("risk_score"))
    if risk is None:
        risk = _v136_num(decision.get("risk_score"))
    liq = _v136_num(data.get("liquidity_usd")) or 0
    flags = data.get("flags") if isinstance(data.get("flags"), list) else []
    active = not any(f in flags for f in ("dead_pool", "no_recent_trades"))

    if risk is not None and risk > 30 and liq >= 5000:
        data["original_verdict"] = "caution"
        data["verdict"] = "avoid"
        data["display_label"] = "avoid"
        data["canonical_verdict"] = "avoid"
        data["risk_tier"] = "severe"
        if decision:
            decision["original_verdict"] = decision.get("verdict")
            decision["verdict"] = "avoid"
        if filt:
            filt["original_live_verdict"] = filt.get("live_verdict")
            filt["live_verdict"] = "avoid"
            filt["pass"] = False
        if "action" in data:
            data["action"] = "skip"
        aliases = data.get("verdict_aliases")
        if isinstance(aliases, dict):
            aliases["canonical"] = "avoid"
            aliases["display_label"] = "avoid"
            aliases["legacy_pro"] = "SELL"
        data["label_applied"] = {
            "rule": "avoid_severe_v136",
            "from": "caution",
            "to": "avoid",
            "evidence": "Since Dec 5, CAUTION tokens with risk over 30 and "
                        "$5k+ liquidity ended bad 83.8% of the time (n=80), "
                        "in avoid-hype territory. This is an avoid.",
        }
        for key in ("plain_english", "summary"):
            text = str(data.get(key) or "")
            if ": CAUTION" in text:
                data[key] = text.replace(": CAUTION", ": AVOID (severe)", 1)
        return data

    if price is not None and price >= 0.00001 and active:
        data["display_label"] = "caution-high"
        data["canonical_verdict"] = "caution-high"
        data["risk_tier"] = "high"
        aliases = data.get("verdict_aliases")
        if isinstance(aliases, dict):
            aliases["canonical"] = "caution-high"
            aliases["display_label"] = "caution-high"
        data["label_applied"] = {
            "rule": "caution_high_v136",
            "from": "caution",
            "to": "caution-high",
            "evidence": "Since Dec 5, CAUTION tokens priced at $0.00001+ "
                        "with an active pool ended bad 70.3% of the time "
                        "(n=327) vs 46.8% for the rest of caution. "
                        "Still caution, not avoid.",
        }
        for key in ("plain_english", "summary"):
            text = str(data.get(key) or "")
            if ": CAUTION" in text and "CAUTION-" not in text:
                data[key] = text.replace(": CAUTION", ": CAUTION-HIGH", 1)
        return data

    if label == "caution-high" and price is not None:
        data["display_label"] = "caution"
        data["canonical_verdict"] = "caution"
        data.pop("risk_tier", None)
        aliases = data.get("verdict_aliases")
        if isinstance(aliases, dict):
            aliases["canonical"] = "caution"
            aliases["display_label"] = "caution"
        data["label_applied"] = {
            "rule": "caution_high_v136",
            "from": "caution-high",
            "to": "caution",
            "evidence": "Liquidity-only caution-high was replaced by the "
                        "stronger price-and-active cut (70.3% vs 46.8%). "
                        "This token does not meet it.",
        }
    return data


_v136_orig_install = install


def install(app, g=None):
    result = _v136_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import json as _v136_json

        class _V136ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v136-health":
                    resp = JSONResponse({"ok": True, "version": VERSION,
                                         "feature": "caution-high-v2+avoid-severe"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    data = _v136_json.loads(body.decode(errors="ignore"))
                    if isinstance(data, dict):
                        new_body = _v136_json.dumps(_v136_apply(data)).encode()
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in (start.get("headers", []) if start else [])
                    if k.lower() not in (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status,
                            "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V136ASGI):
            app.inner = _V136ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V136ASGI)
            mode = "middleware"
        print("[v136] caution-high v2 installed mode=" + mode)
    except Exception as exc:
        print("[v136] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V137 APPEND PATCH - Market enrich for omni
# Paste at END of outcome_v92.py, AFTER V136.
#
# Problem found live 2026-12-29: omni payload contains no
# price at all (price_usd null, feature coverage price /
# volume / market_cap / fdv / txns = 0 across 10 snapshots).
# V136 caution-high price rule therefore never fired; CLANK
# kept the V135 liquidity label via fallback.
# Fix: outermost layer fetches DexScreener best pair (cache
# 5 min, timeout 3s, only when price missing), enriches
# price_usd / volume_24h / market_cap / fdv / buys_24h /
# sells_24h / price_change_1h / price_change_24h / pair_count,
# re-applies V136 rules with real price, and re-persists a
# rich feature snapshot. Active check also reads phrases
# ("dead pool", "no recent trades"), not only flag codes.
# Routes: /v137-health
# ============================================================
import threading as _v137_threading
import urllib.request as _v137_urllib_request
import urllib.parse as _v137_urllib_parse

VERSION = "V137"
_V137_CACHE = {}
_V137_LOCK = _v137_threading.Lock()


def _v137_fetch_market(mint):
    if not mint:
        return None
    now = time.time()
    with _V137_LOCK:
        entry = _V137_CACHE.get(mint)
        if entry is not None and entry[0] > now:
            return dict(entry[1]) if entry[1] else None
    url = ("https://api.dexscreener.com/latest/dex/tokens/"
           + _v137_urllib_parse.quote(str(mint)))
    try:
        req = _v137_urllib_request.Request(
            url, headers={"User-Agent": "TVibe/1.0", "accept": "application/json"})
        with _v137_urllib_request.urlopen(req, timeout=3) as resp:
            payload = json.loads(resp.read().decode(errors="ignore"))
    except Exception:
        payload = None
    pairs = payload.get("pairs") if isinstance(payload, dict) else None
    out = None
    if isinstance(pairs, list) and pairs:
        best = None
        best_liq = None
        for pair in pairs:
            if not isinstance(pair, dict):
                continue
            liq = _v136_num((pair.get("liquidity") or {}).get("usd")) \
                if isinstance(pair.get("liquidity"), dict) else None
            if best is None or (liq or 0) > (best_liq or 0):
                best = pair
                best_liq = liq
        if best is not None:
            volume = best.get("volume") if isinstance(best.get("volume"), dict) else {}
            txns = best.get("txns") if isinstance(best.get("txns"), dict) else {}
            txns24 = txns.get("h24") if isinstance(txns.get("h24"), dict) else {}
            change = best.get("priceChange") \
                if isinstance(best.get("priceChange"), dict) else {}
            out = {
                "price_usd": _v136_num(best.get("priceUsd")),
                "volume_24h": _v136_num(volume.get("h24")),
                "market_cap": _v136_num(best.get("marketCap")),
                "fdv": _v136_num(best.get("fdv")),
                "buys_24h": _v136_num(txns24.get("buys")),
                "sells_24h": _v136_num(txns24.get("sells")),
                "price_change_1h": _v136_num(change.get("h1")),
                "price_change_24h": _v136_num(change.get("h24")),
                "pair_count": len(pairs),
                "dex": best.get("dexId"),
                "source": "dexscreener_v137",
            }
    with _V137_LOCK:
        _V137_CACHE[mint] = (now + 300, dict(out) if out else None)
        while len(_V137_CACHE) > 300:
            _V137_CACHE.pop(next(iter(_V137_CACHE)), None)
    return out


def _v137_enrich(data):
    if not isinstance(data, dict):
        return data
    if _v136_find_price(data) is not None:
        return data
    market = _v137_fetch_market(data.get("mint"))
    if not market:
        data["market_enrich"] = {"status": "unavailable", "source": "dexscreener_v137"}
        return data
    for key, value in market.items():
        if value is not None and data.get(key) is None:
            data[key] = value
    data["market_enrich"] = {"status": "ok", "source": "dexscreener_v137",
                             "dex": market.get("dex")}
    return data


def _v137_active(data):
    texts = []
    for key in ("flags", "cautions", "blockers"):
        vals = data.get(key)
        if isinstance(vals, list):
            texts.extend(str(x).lower() for x in vals)
    joined = " | ".join(texts)
    return not any(p in joined for p in
                   ("dead_pool", "dead pool", "no_recent_trades",
                    "no recent trades"))


def _v137_apply(data):
    if not isinstance(data, dict):
        return data
    enriched = _v137_enrich(data)
    # Re-run V136 with real price. Its active check reads flag
    # codes only, so pre-mark phrase-level dead pools.
    if not _v137_active(enriched):
        flags = enriched.get("flags")
        if isinstance(flags, list) and "dead_pool" not in flags:
            enriched["flags"] = flags + ["dead_pool"]
    result = _v136_apply(enriched)
    # Persist a rich snapshot: inner V133 snapshot was taken
    # before enrichment, so clear dedupe and store again.
    try:
        mint = result.get("mint")
        if mint and result.get("market_enrich", {}).get("status") == "ok":
            _V133_SEEN.pop(mint, None)
            _v133_persist_snapshot(result)
    except Exception:
        pass
    return result


_v137_orig_install = install


def install(app, g=None):
    result = _v137_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse
        import json as _v137_json

        class _V137ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v137-health":
                    resp = JSONResponse({"ok": True, "version": VERSION,
                                         "feature": "market-enrich"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    import asyncio as _asyncio
                    data = _v137_json.loads(body.decode(errors="ignore"))
                    if isinstance(data, dict):
                        data = await _asyncio.to_thread(_v137_apply, data)
                        new_body = _v137_json.dumps(data).encode()
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in (start.get("headers", []) if start else [])
                    if k.lower() not in (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append((b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start", "status": status,
                            "headers": headers})
                await send({"type": "http.response.body", "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V137ASGI):
            app.inner = _V137ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V137ASGI)
            mode = "middleware"
        print("[v137] market enrich installed mode=" + mode)
    except Exception as exc:
        print("[v137] install failed: " + type(exc).__name__ + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V138 APPEND PATCH - Feature-log semantics clean
# Paste at END of outcome_v92.py, AFTER V137.
# No verdict change. Data-quality only.
#
# Found live 2026-12-29 (V137 CLANK snapshot):
# - features.mint_authority=true actually captured
#   mint_authority_revoked (V136 alias merged opposite
#   meanings: authority address vs revoked boolean).
#   Same for freeze. Training on that name inverts risk.
# - lp_locked captured a pct (99.42) under a boolean-sounding
#   name; lp_burned_pct alias included burned_pct, which is
#   token supply burned, not LP burned.
# - rugcheck_score alias included score_normalised (0-100),
#   a different scale from raw rugcheck_score.
# - buys_24h/sells_24h aliases included generic buys/sells,
#   which can capture 1h txns from nested payloads.
# - holders alias missed RugCheck totalHolders.
# Fix: rename to mint_authority_revoked /
# freeze_authority_revoked / lp_locked_pct, tighten aliases,
# add totalHolders + lpBurnedPct + lpLockedPct.
# /feature-log/status now dedupes per mint (keeps richest
# snapshot) so inner poor + outer rich double-logging no
# longer dilutes coverage reading. Raw stored count kept.
# Routes: /v138-health
# ============================================================
VERSION = "V138"

try:
    _V133_FEATURE_ALIASES.pop("mint_authority", None)
    _V133_FEATURE_ALIASES.pop("freeze_authority", None)
    _V133_FEATURE_ALIASES.pop("lp_locked", None)
    _V133_FEATURE_ALIASES["mint_authority_revoked"] = (
        "mint_authority_revoked",)
    _V133_FEATURE_ALIASES["freeze_authority_revoked"] = (
        "freeze_authority_revoked",)
    _V133_FEATURE_ALIASES["lp_locked_pct"] = (
        "lp_locked_pct", "lpLockedPct", "pct_locked")
    _V133_FEATURE_ALIASES["holders"] = (
        "totalHolders", "holder_count", "holders_count",
        "total_holders", "holderCount")
    _V133_FEATURE_ALIASES["lp_burned_pct"] = (
        "lp_burned_pct", "lp_burned", "lpBurnedPct")
    _V133_FEATURE_ALIASES["rugcheck_score"] = (
        "rugcheck_score", "rug_score")
    _V133_FEATURE_ALIASES["buys_24h"] = ("buys_24h", "buy_count_24h")
    _V133_FEATURE_ALIASES["sells_24h"] = ("sells_24h", "sell_count_24h")
    _V133_FEATURE_ALIASES["top10_pct"] = (
        "top10_pct", "top10_holders_pct", "top_10_pct",
        "top_holders_pct")
    _V133_FEATURE_ALIASES["market_cap"] = (
        "market_cap", "market_cap_usd", "marketCap")
except Exception:
    pass


def _v138_feature_status():
    raw = _v123_upstash_cmd(["LRANGE", _V133_FEATURE_KEY, 0, 499]) or []
    snaps = []
    for item in raw:
        try:
            snaps.append(json.loads(item) if isinstance(item, str) else item)
        except Exception:
            continue
    snaps = [s for s in snaps if isinstance(s, dict)]
    best_by_mint = {}
    for snap in snaps:
        mint = snap.get("mint")
        if not mint:
            continue
        rank = (snap.get("feature_coverage") or 0, snap.get("ts") or 0)
        current = best_by_mint.get(mint)
        if current is None or rank > current[0]:
            best_by_mint[mint] = (rank, snap)
    deduped = [entry[1] for entry in best_by_mint.values()]
    coverage = {}
    for field in _V133_FEATURE_ALIASES:
        hit = sum(
            1 for s in deduped
            if (s.get("features") or {}).get(field) is not None)
        coverage[field] = round(hit / len(deduped), 3) if deduped else None
    total = _v123_upstash_cmd(["LLEN", _V133_FEATURE_KEY])
    return {
        "version": VERSION,
        "stored_snapshots": total,
        "sampled_raw": len(snaps),
        "deduped_mints": len(deduped),
        "field_coverage_in_deduped": coverage,
        "latest": snaps[0] if snaps else None,
        "reading": "Coverage is per mint on the richest snapshot. "
                   "Old snapshots use pre-V138 field names and do not "
                   "count toward renamed fields.",
    }


try:
    _v133_feature_status = _v138_feature_status
except Exception:
    pass

_v138_orig_install = install


def install(app, g=None):
    result = _v138_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V138ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                if scope.get("type") == "http" \
                        and scope.get("method") == "GET" \
                        and path == "/v138-health":
                    resp = JSONResponse(
                        {"ok": True, "version": VERSION,
                         "feature": "feature-log-semantics"})
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V138ASGI):
            app.inner = _V138ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V138ASGI)
            mode = "middleware"
        print("[v138] semantics clean installed mode=" + mode)
    except Exception as exc:
        print("[v138] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V139 APPEND PATCH - One canonical human verdict
# Paste at END of outcome_v92.py, AFTER V138.
#
# Found live 2026-12-29 on CLANK:
#   /home + /omni : CAUTION-HIGH, risk 21, LP 99.41% locked
#                   or burned (RugCheck), mint/freeze revoked.
#   /pro (legacy) : Grade D SELL, DON'T BUY, risk 54,
#                   "LP lock NOT verified, dev could pull".
# Two engines, two scores, opposite LP claims on one token.
# The measured outcome ladder (ok / caution / caution-high /
# avoid) lives on omni. Legacy Pro grade is unmeasured.
# Fix: human pages /pro and /simple redirect to
# /home?mint=... so every user sees the canonical verdict.
# Agent surfaces unchanged: /omni, /pro_json, /check, MCP.
# Root landing form posts to /pro, so it now lands on the
# canonical card too.
# Routes: /v139-health
# ============================================================
import urllib.parse as _v139_parse

VERSION = "V139"

_v139_orig_install = install


def install(app, g=None):
    result = _v139_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse, RedirectResponse

        class _V139ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v139-health":
                    resp = JSONResponse(
                        {"ok": True, "version": VERSION,
                         "feature": "canonical-human-verdict"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") == "http" and method == "GET" \
                        and path in ("/pro", "/simple"):
                    query = _v139_parse.parse_qs(
                        (scope.get("query_string") or b"").decode(
                            errors="ignore"))
                    mint = (query.get("mint") or [""])[0].strip()
                    target = "/home"
                    if mint:
                        target += "?mint=" + _v139_parse.quote(mint)
                    resp = RedirectResponse(target, status_code=302)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") if hasattr(app, "__dict__") else None
        if outer_inner is not None and not isinstance(outer_inner, _V139ASGI):
            app.inner = _V139ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V139ASGI)
            mode = "middleware"
        print("[v139] canonical redirect installed mode=" + mode)
    except Exception as exc:
        print("[v139] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V140 APPEND PATCH - Omni consistency + Gecko price
# Paste at END of outcome_v92.py, AFTER V139.
#
# Found live 2026-12-29 22:32 on CLANK, right after the
# V139 redirect landed on /home:
# - Header risk 23/100, summary line risk 21/100. One card,
#   two scores. plain_english was generated before the final
#   risk_score settled and never re-synced.
# - DexScreener rate-limited, core fell back to GeckoTerminal,
#   V137 enrich also calls DexScreener and got nothing, so
#   price stayed missing and evidence fell back from
#   caution_high_v136 (70.3%, price rule) to
#   caution_high_v135 (64.2%, liquidity rule).
# Fix, outermost omni layer, no scoring change:
# 1) Price still missing -> fetch GeckoTerminal token endpoint
#    (cache 5m, timeout 3s), fill price_usd / volume_24h /
#    market_cap / fdv only where missing. Liquidity is NOT
#    overwritten: total_reserve_in_usd can double-count pools.
# 2) Re-apply V137/V136 so the strongest measured label rule
#    fires with the real price, and the rich snapshot persists.
# 3) Sync plain_english / summary risk + liquidity + label to
#    the final fields, and decision.risk_score to top-level.
# Routes: /v140-health
# ============================================================
import json as _v140_json
import re as _v140_re
import threading as _v140_threading
import time as _v140_time
import urllib.parse as _v140_parse
import urllib.request as _v140_request

VERSION = "V140"
_V140_CACHE = {}
_V140_LOCK = _v140_threading.Lock()


def _v140_fetch_gecko(mint):
    if not mint:
        return None
    now = _v140_time.time()
    with _V140_LOCK:
        entry = _V140_CACHE.get(mint)
        if entry is not None and entry[0] > now:
            return dict(entry[1]) if entry[1] else None
    url = ("https://api.geckoterminal.com/api/v2/networks/solana/tokens/"
           + _v140_parse.quote(str(mint)))
    payload = None
    try:
        req = _v140_request.Request(
            url, headers={"User-Agent": "TVibe/1.0",
                          "accept": "application/json"})
        with _v140_request.urlopen(req, timeout=3) as resp:
            payload = _v140_json.loads(resp.read().decode(errors="ignore"))
    except Exception:
        payload = None
    out = None
    attrs = None
    if isinstance(payload, dict) and isinstance(payload.get("data"), dict):
        attrs = payload["data"].get("attributes")
    if isinstance(attrs, dict):
        volume = attrs.get("volume_usd") \
            if isinstance(attrs.get("volume_usd"), dict) else {}
        out = {
            "price_usd": _v136_num(attrs.get("price_usd")),
            "volume_24h": _v136_num(volume.get("h24")),
            "market_cap": _v136_num(attrs.get("market_cap_usd")),
            "fdv": _v136_num(attrs.get("fdv_usd")),
            "source": "geckoterminal_v140",
        }
        if out["price_usd"] is None:
            out = None
    with _V140_LOCK:
        ttl = 300 if out else 60
        _V140_CACHE[mint] = (now + ttl, dict(out) if out else None)
        while len(_V140_CACHE) > 300:
            _V140_CACHE.pop(next(iter(_V140_CACHE)), None)
    return out


def _v140_sync_text(data):
    risk = _v136_num(data.get("risk_score"))
    liq = _v136_num(data.get("liquidity_usd"))
    label = str(data.get("display_label")
                or data.get("canonical_verdict")
                or data.get("verdict") or "").upper()
    changed = False
    for key in ("plain_english", "summary"):
        text = data.get(key)
        if not isinstance(text, str) or not text:
            continue
        new = text
        if risk is not None:
            new = _v140_re.sub(
                r"risk\s+\d+(?:\.\d+)?/100",
                "risk " + str(int(round(risk))) + "/100",
                new, flags=_v140_re.IGNORECASE)
        if liq is not None:
            new = _v140_re.sub(
                r"Liquidity\s+\$[\d,]+(?:\.\d+)?",
                "Liquidity $" + format(int(round(liq)), ","),
                new, count=1)
        if label:
            new = _v140_re.sub(
                r"^([^:]{1,40}:)\s*(?:CAUTION-HIGH|CAUTION|AVOID|OK|"
                r"UNVERIFIED|UNKNOWN)\b",
                r"\1 " + label, new, count=1)
        if new != text:
            data[key] = new
            changed = True
    decision = data.get("decision")
    if isinstance(decision, dict) and risk is not None \
            and _v136_num(decision.get("risk_score")) != risk:
        decision["risk_score"] = data.get("risk_score")
        changed = True
    return changed


def _v140_apply(data):
    if not isinstance(data, dict):
        return data
    price_source = None
    label_before = (data.get("label_applied") or {}).get("rule") \
        if isinstance(data.get("label_applied"), dict) else None
    if _v136_find_price(data) is None:
        market = _v140_fetch_gecko(data.get("mint"))
        if market:
            for key, value in market.items():
                if value is not None and data.get(key) is None:
                    data[key] = value
            data["market_enrich"] = {
                "status": "ok", "source": "geckoterminal_v140"}
            price_source = "geckoterminal_v140"
    # Re-run the V137/V136 chain with whatever price we now
    # have. With price present its DexScreener fetch is
    # skipped; the label rule and rich snapshot still run.
    try:
        data = _v137_apply(data)
    except Exception:
        pass
    label_after = (data.get("label_applied") or {}).get("rule") \
        if isinstance(data.get("label_applied"), dict) else None
    if price_source is None and _v136_find_price(data) is not None:
        price_source = "payload"
    synced = _v140_sync_text(data)
    data["consistency_v140"] = {
        "risk_synced": synced,
        "price_source": price_source,
        "label_rule_before": label_before,
        "label_rule_after": label_after,
    }
    return data


_v140_orig_install = install


def install(app, g=None):
    result = _v140_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V140ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v140-health":
                    resp = JSONResponse(
                        {"ok": True, "version": VERSION,
                         "feature": "omni-consistency+gecko-price"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" \
                        or path != "/omni":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    import asyncio as _asyncio
                    data = _v140_json.loads(body.decode(errors="ignore"))
                    if isinstance(data, dict):
                        data = await _asyncio.to_thread(_v140_apply, data)
                        new_body = _v140_json.dumps(data).encode()
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in
                    (start.get("headers", []) if start else [])
                    if k.lower() not in
                    (b"content-length", b"content-encoding", b"etag")
                ]
                headers.append(
                    (b"content-length", str(len(new_body)).encode()))
                await send({"type": "http.response.start",
                            "status": status, "headers": headers})
                await send({"type": "http.response.body",
                            "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") \
            if hasattr(app, "__dict__") else None
        if outer_inner is not None \
                and not isinstance(outer_inner, _V140ASGI):
            app.inner = _V140ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V140ASGI)
            mode = "middleware"
        print("[v140] consistency installed mode=" + mode)
    except Exception as exc:
        print("[v140] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V141 APPEND PATCH - Hunger conduit
# Paste at END of outcome_v92.py, AFTER V140.
#
# Founder rule, translated into the app:
#   Feel it -> write it down immediately -> keep the conduit
#   between raw perception and the measured system clear.
# Two ends of the pipe:
#   A) raw perception: X feed, chart, DM, gut feeling.
#   B) measured system: ledger, calibration, shipped rules.
# The pipe clogs when a feeling stays in the head, gets
# edited before capture, or sits unreviewed past 24h.
# This patch is the pipe, nothing else:
# - GET  /hunger          private capture page (key required)
# - POST /hunger/capture  raw note, optional mint/feeling,
#                         mint auto-extracted from text,
#                         stored in Upstash tvibe:hunger,
#                         review_due = +24h, status=open
# - GET  /hunger/log      latest captures + conduit status:
#                         clear / clogged (stale open) / dry
#                         (nothing captured today, VN time)
# - POST /hunger/review   mark confirmed / killed /
#                         converted / open with a note
# Auth: ?key= or x-tvibe-key header matching CRON_KEY /
# OUTCOME_KEY / CRON_SECRET / OUTCOME_CRON_KEY. Fail closed:
# no key configured means no access. Notes are private.
# No verdict, scoring, or public surface change.
# A capture becomes a rule only through the normal path:
# repeat -> shadow/sim -> walk-forward -> ship.
# Routes: /v141-health
# ============================================================
import hmac as _v141_hmac
import json as _v141_json
import os as _v141_os
import re as _v141_re
import secrets as _v141_secrets
import time as _v141_time
import urllib.parse as _v141_parse

VERSION = "V141"
_V141_KEY = "tvibe:hunger"
_V141_MINT_RE = _v141_re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
_V141_STATUSES = ("open", "confirmed", "killed", "converted")


def _v141_expected_key():
    for name in ("CRON_KEY", "OUTCOME_KEY", "CRON_SECRET",
                 "OUTCOME_CRON_KEY"):
        value = (_v141_os.environ.get(name) or "").strip()
        if value:
            return value
    return ""


def _v141_key_ok(scope):
    expected = _v141_expected_key()
    if not expected:
        return False
    qs = (scope.get("query_string") or b"").decode(errors="ignore")
    provided = (_v141_parse.parse_qs(qs).get("key") or [""])[0]
    if not provided:
        for name, value in scope.get("headers") or []:
            if name.lower() == b"x-tvibe-key":
                provided = value.decode(errors="ignore")
                break
    return bool(provided) and _v141_hmac.compare_digest(
        provided.strip(), expected)


def _v141_vn_day(ts):
    return _v141_time.strftime(
        "%Y-%m-%d", _v141_time.gmtime(ts + 7 * 3600))


def _v141_capture(payload):
    text = str((payload or {}).get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "empty_text"}
    if len(text) > 2000:
        text = text[:2000]
    mint = str((payload or {}).get("mint") or "").strip()
    if not _V141_MINT_RE.fullmatch(mint or ""):
        found = _V141_MINT_RE.search(text)
        mint = found.group(0) if found else None
    feeling = (payload or {}).get("feeling")
    try:
        feeling = max(1, min(5, int(feeling))) \
            if feeling is not None else None
    except Exception:
        feeling = None
    now = int(_v141_time.time())
    entry = {
        "id": str(now) + "-" + _v141_secrets.token_hex(3),
        "ts": now,
        "day_vn": _v141_vn_day(now),
        "text": text,
        "mint": mint,
        "feeling": feeling,
        "source": str((payload or {}).get("source")
                      or "hunger_page")[:40],
        "status": "open",
        "review_due": now + 24 * 3600,
        "review_note": None,
        "reviewed_at": None,
    }
    stored = _v123_upstash_cmd(
        ["LPUSH", _V141_KEY, _v141_json.dumps(entry)])
    if stored is None:
        return {"ok": False, "error": "upstash_unavailable"}
    _v123_upstash_cmd(["LTRIM", _V141_KEY, 0, 4999])
    return {"ok": True, "entry": entry}


def _v141_entries(limit=100):
    raw = _v123_upstash_cmd(
        ["LRANGE", _V141_KEY, 0, max(0, limit - 1)]) or []
    entries = []
    for item in raw:
        try:
            entry = _v141_json.loads(item) \
                if isinstance(item, str) else item
        except Exception:
            continue
        if isinstance(entry, dict):
            entries.append(entry)
    return entries


def _v141_log():
    entries = _v141_entries(200)
    now = int(_v141_time.time())
    today = _v141_vn_day(now)
    open_entries = [e for e in entries
                    if e.get("status") == "open"]
    stale = [e for e in open_entries
             if (e.get("review_due") or 0) < now]
    captured_today = [e for e in entries
                      if e.get("day_vn") == today]
    if stale:
        conduit = "clogged"
    elif captured_today:
        conduit = "clear"
    else:
        conduit = "dry"
    return {
        "ok": True,
        "version": VERSION,
        "conduit": conduit,
        "reading": {
            "clear": "Captured today, nothing stale. "
                     "Energy is moving.",
            "clogged": "Open captures past 24h. Review them "
                       "before capturing more.",
            "dry": "Nothing captured today. The hunger is "
                   "there, the pipe is idle.",
        }[conduit],
        "counts": {
            "sampled": len(entries),
            "today": len(captured_today),
            "open": len(open_entries),
            "stale_open": len(stale),
            "with_mint": sum(1 for e in entries if e.get("mint")),
            "confirmed": sum(1 for e in entries
                             if e.get("status") == "confirmed"),
            "killed": sum(1 for e in entries
                          if e.get("status") == "killed"),
            "converted": sum(1 for e in entries
                             if e.get("status") == "converted"),
        },
        "stale": stale[:20],
        "latest": entries[:50],
    }


def _v141_review(payload):
    entry_id = str((payload or {}).get("id") or "").strip()
    status = str((payload or {}).get("status") or "").strip()
    if status not in _V141_STATUSES:
        return {"ok": False, "error": "bad_status"}
    raw = _v123_upstash_cmd(["LRANGE", _V141_KEY, 0, 499]) or []
    for index, item in enumerate(raw):
        try:
            entry = _v141_json.loads(item) \
                if isinstance(item, str) else item
        except Exception:
            continue
        if isinstance(entry, dict) and entry.get("id") == entry_id:
            entry["status"] = status
            entry["review_note"] = str(
                (payload or {}).get("note") or "")[:500] or None
            entry["reviewed_at"] = int(_v141_time.time())
            _v123_upstash_cmd(
                ["LSET", _V141_KEY, index,
                 _v141_json.dumps(entry)])
            return {"ok": True, "entry": entry}
    return {"ok": False, "error": "not_found"}


_V141_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>TVibe Hunger</title>
<style>
body{background:#0b0f14;color:#e6edf3;font-family:system-ui,sans-serif;
margin:0;padding:20px;max-width:640px;margin:auto}
h1{font-size:22px;margin:8px 0 4px}
.sub{color:#8b949e;font-size:14px;margin-bottom:16px}
textarea,input{width:100%;box-sizing:border-box;background:#161b22;
color:#e6edf3;border:1px solid #30363d;border-radius:10px;
padding:12px;font-size:16px;margin-bottom:10px}
textarea{min-height:110px}
button{background:#2ea043;color:#fff;border:0;border-radius:10px;
padding:12px 18px;font-size:16px;width:100%}
.feel{display:flex;gap:8px;margin-bottom:10px}
.feel button{background:#21262d;padding:10px 0}
.feel button.on{background:#2ea043}
.card{background:#161b22;border:1px solid #30363d;border-radius:10px;
padding:12px;margin-top:10px;font-size:14px}
.meta{color:#8b949e;font-size:12px;margin-top:6px}
.row{display:flex;gap:6px;margin-top:8px}
.row button{background:#21262d;font-size:13px;padding:8px 0}
#status{font-weight:700;margin:14px 0 4px}
</style></head><body>
<h1>Feel it. Write it down.</h1>
<div class="sub">Raw first, judgment later. Keep the conduit clear.</div>
<input id="key" type="password" placeholder="Key (saved on this device)">
<textarea id="text" placeholder="What did you just feel or notice?"></textarea>
<input id="mint" placeholder="Mint (optional, auto-detected from text)">
<div class="feel" id="feel"></div>
<button onclick="capture()">Capture now</button>
<div id="status"></div>
<div id="list"></div>
<script>
var feeling=null;
var keyEl=document.getElementById('key');
keyEl.value=localStorage.getItem('tvibe_hunger_key')||'';
var feelEl=document.getElementById('feel');
[1,2,3,4,5].forEach(function(n){
  var b=document.createElement('button');b.textContent=n;
  b.onclick=function(){feeling=n;
    Array.from(feelEl.children).forEach(function(x){x.className='';});
    b.className='on';};
  feelEl.appendChild(b);
});
function headers(){var k=keyEl.value.trim();
  localStorage.setItem('tvibe_hunger_key',k);
  return {'Content-Type':'application/json','x-tvibe-key':k};}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,
  function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
async function capture(){
  var text=document.getElementById('text').value.trim();
  if(!text){return;}
  var r=await fetch('/hunger/capture',{method:'POST',headers:headers(),
    body:JSON.stringify({text:text,
      mint:document.getElementById('mint').value.trim()||null,
      feeling:feeling,source:'hunger_page'})});
  var d=await r.json().catch(function(){return {};});
  if(d.ok){document.getElementById('text').value='';
    document.getElementById('mint').value='';feeling=null;
    Array.from(feelEl.children).forEach(function(x){x.className='';});
    load();}
  else{document.getElementById('status').textContent=
    'Error: '+(d.error||r.status);}
}
async function review(id,status){
  await fetch('/hunger/review',{method:'POST',headers:headers(),
    body:JSON.stringify({id:id,status:status})});
  load();
}
async function load(){
  var r=await fetch('/hunger/log',{headers:headers()});
  var d=await r.json().catch(function(){return {};});
  var st=document.getElementById('status');
  if(!d.ok){st.textContent='Enter key, then capture or reload.';
    return;}
  st.textContent='Conduit: '+d.conduit.toUpperCase()+' | today '+
    d.counts.today+' | open '+d.counts.open+
    ' | stale '+d.counts.stale_open;
  document.getElementById('list').innerHTML=(d.latest||[]).map(
    function(e){
      var when=new Date(e.ts*1000).toLocaleString();
      var btns=e.status==='open'?
        '<div class="row">'+
        ['confirmed','killed','converted'].map(function(s){
          return '<button onclick="review(\\''+e.id+'\\',\\''+s+
            '\\')">'+s+'</button>';}).join('')+'</div>':'';
      return '<div class="card">'+esc(e.text)+
        '<div class="meta">'+esc(e.status)+' | '+when+
        (e.feeling?' | feeling '+e.feeling:'')+
        (e.mint?' | '+esc(e.mint.slice(0,8))+'...':'')+
        '</div>'+btns+'</div>';
    }).join('');
}
load();
keyEl.addEventListener('change',load);
</script></body></html>"""


_v141_orig_install = install


def install(app, g=None):
    result = _v141_orig_install(app, g)
    try:
        from fastapi.responses import HTMLResponse, JSONResponse

        class _V141ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def _body_json(self, receive):
                body = b""
                while True:
                    message = await receive()
                    if message.get("type") == "http.request":
                        body += message.get("body") or b""
                        if not message.get("more_body"):
                            break
                    elif message.get("type") == "http.disconnect":
                        break
                if not body:
                    return {}
                try:
                    data = _v141_json.loads(
                        body.decode(errors="ignore"))
                    return data if isinstance(data, dict) else {}
                except Exception:
                    form = _v141_parse.parse_qs(
                        body.decode(errors="ignore"))
                    return {k: v[0] for k, v in form.items() if v}

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v141-health":
                    resp = JSONResponse(
                        {"ok": True, "version": VERSION,
                         "feature": "hunger-conduit"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" \
                        or path not in ("/hunger", "/hunger/capture",
                                        "/hunger/log",
                                        "/hunger/review"):
                    await self.inner(scope, receive, send)
                    return
                import asyncio as _asyncio
                if path == "/hunger" and method == "GET":
                    resp = HTMLResponse(_V141_PAGE)
                    await resp(scope, receive, send)
                    return
                if not _v141_key_ok(scope):
                    resp = JSONResponse(
                        {"ok": False, "error": "unauthorized"},
                        status_code=401)
                    await resp(scope, receive, send)
                    return
                if path == "/hunger/log" and method == "GET":
                    report = await _asyncio.to_thread(_v141_log)
                    resp = JSONResponse(report)
                    await resp(scope, receive, send)
                    return
                if method == "POST" and path in (
                        "/hunger/capture", "/hunger/review"):
                    payload = await self._body_json(receive)
                    fn = _v141_capture \
                        if path == "/hunger/capture" \
                        else _v141_review
                    report = await _asyncio.to_thread(fn, payload)
                    resp = JSONResponse(
                        report,
                        status_code=200 if report.get("ok") else 400)
                    await resp(scope, receive, send)
                    return
                await self.inner(scope, receive, send)

        mode = "none"
        outer_inner = vars(app).get("inner") \
            if hasattr(app, "__dict__") else None
        if outer_inner is not None \
                and not isinstance(outer_inner, _V141ASGI):
            app.inner = _V141ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V141ASGI)
            mode = "middleware"
        print("[v141] hunger conduit installed mode=" + mode)
    except Exception as exc:
        print("[v141] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V142 APPEND PATCH - Card clarity
# Paste at END of outcome_v92.py, AFTER V141.
#
# Hunger capture #1 (2026-12-30 12:34, feeling 4):
# "CAUTION-HIGH with risk 8 reads as safe to strangers.
#  Score and segment need separate labels."
# Evidence, QUANT omni 2026-12-30:
# - display_label caution-high via caution_high_v136,
#   segment ended bad 70.3% (n=327), but risk_score 8 and
#   plain_english says "risk 8/100" with no segment number.
# - unknowns has 5 entries: LP burn/lock unverified twice
#   in two wordings, plus an internal attention-residual
#   alpha line that reads "suggests ok" under CAUTION-HIGH.
# - summary says "(full data)" and completeness is 1.0
#   while 5 unknowns remain.
# Fix, presentation only, no verdict or scoring change:
# 1) display block: flag_score vs segment_bad_rate_pct /
#    segment_n, verdict_driver = segment | flags, reading.
# 2) plain_english / summary: "risk X/100" becomes
#    "flag score X/100; segment bad rate Y% (n=Z)" when a
#    label rule fired; "(full data)" becomes
#    "(data fields complete; unknowns remain)".
# 3) unknowns deduped semantically (LP variants collapse
#    to one canonical line); internal residual/alpha lines
#    move to internal_unknowns, still in raw JSON for
#    agents, off the public card. filter.unknowns_n and
#    data_quality.unknowns_remaining stay consistent.
# 4) /home gets a small script applying the same reading
#    to the rendered card: risk -> flag score wording,
#    residual lines hidden, duplicate LP lines hidden.
# Routes: /v142-health
# ============================================================
import json as _v142_json
import re as _v142_re

VERSION = "V142"

_V142_SCRIPT = """<script>/*v142-card-clarity*/(function(){
var applying=false;
function leafEls(){
  return Array.from(document.querySelectorAll('li,p,span,div'))
    .filter(function(el){return el.children.length===0;});
}
function clean(){
  if(applying)return; applying=true;
  try{
    var walker=document.createTreeWalker(
      document.body,NodeFilter.SHOW_TEXT);
    var nodes=[];
    while(walker.nextNode())nodes.push(walker.currentNode);
    nodes.forEach(function(node){
      var parent=node.parentElement;
      if(!parent)return;
      var tag=parent.tagName;
      if(tag==='SCRIPT'||tag==='STYLE'||tag==='TEXTAREA'
         ||tag==='INPUT')return;
      var text=node.nodeValue;
      var next=text
        .replace(/\\brisk score\\b/gi,'flag score')
        .replace(/\\brisk\\s+(\\d+(?:\\.\\d+)?)\\/100/gi,
                 'flag score $1/100')
        .replace(/\\(full data\\)/gi,
                 '(data fields complete; unknowns remain)');
      if(next!==text)node.nodeValue=next;
    });
    var lpSeen=false;
    leafEls().forEach(function(el){
      var text=el.textContent||'';
      if(/attention residual/i.test(text)
         ||text.indexOf('\\u03b1=')!==-1){
        el.style.display='none'; return;
      }
      if(/LP burn\\/lock/i.test(text)){
        if(lpSeen){el.style.display='none';}
        else{lpSeen=true;}
      }
    });
  }catch(e){}
  applying=false;
}
if(document.readyState==='loading'){
  document.addEventListener('DOMContentLoaded',clean);
}else{clean();}
var timer=null;
new MutationObserver(function(){
  if(timer)clearTimeout(timer);
  timer=setTimeout(clean,150);
}).observe(document.documentElement,
  {childList:true,subtree:true,characterData:true});
})();</script>"""


def _v142_segment(data):
    label = data.get("label_applied")
    if not isinstance(label, dict):
        return None
    evidence = str(label.get("evidence") or "")
    rate = _v142_re.search(
        r"ended bad\s+(\d+(?:\.\d+)?)%", evidence)
    n = _v142_re.search(r"\(n=(\d+)\)", evidence)
    if not rate:
        return None
    return {
        "rule": label.get("rule"),
        "bad_rate_pct": float(rate.group(1)),
        "n": int(n.group(1)) if n else None,
        "evidence": evidence,
    }


def _v142_clean_unknowns(unknowns):
    public = []
    internal = []
    seen = set()
    lp_canonical = None
    for raw in unknowns or []:
        text = str(raw).strip()
        if not text:
            continue
        lower = text.lower()
        if ("residual" in lower or "\u03b1" in text
                or "alpha=" in lower or "base=" in lower):
            internal.append(text)
            continue
        if ("lp burn/lock" in lower
                or "liquidity lock/burn" in lower):
            if "lp_unverified" in seen:
                continue
            seen.add("lp_unverified")
            if "pumpswap" in lower:
                lp_canonical = (
                    "LP burn/lock unverified for this PumpSwap "
                    "pool; unverified is not the same as bad.")
            else:
                lp_canonical = (
                    "LP burn/lock unverified for this pool; "
                    "unverified is not the same as bad.")
            public.append(lp_canonical)
            continue
        key = _v142_re.sub(r"[^a-z0-9]+", " ", lower).strip()
        if key in seen:
            continue
        seen.add(key)
        public.append(text)
    return public, internal


def _v142_apply(data):
    if not isinstance(data, dict):
        return data
    segment = _v142_segment(data)
    flag_score = data.get("risk_score")
    label = str(data.get("display_label")
                or data.get("canonical_verdict")
                or data.get("verdict") or "")
    if segment:
        reading = (
            "Flag score counts heuristic flags only. Verdict "
            "follows the measured segment: "
            + str(segment["bad_rate_pct"])
            + "% ended bad"
            + (" (n=" + str(segment["n"]) + ")"
               if segment["n"] else "")
            + ".")
    else:
        reading = (
            "Flag score counts heuristic flags only. "
            "It is not a probability and never means safe.")
    data["display"] = {
        "verdict_label": label,
        "flag_score": flag_score,
        "flag_score_label": "Flag score",
        "segment_rule": segment["rule"] if segment else None,
        "segment_bad_rate_pct":
            segment["bad_rate_pct"] if segment else None,
        "segment_n": segment["n"] if segment else None,
        "verdict_driver": "segment" if segment else "flags",
        "reading": reading,
    }
    before = len(data.get("unknowns") or [])
    public, internal = _v142_clean_unknowns(data.get("unknowns"))
    data["unknowns"] = public
    if internal:
        data["internal_unknowns"] = internal
    decision = data.get("decision")
    if isinstance(decision, dict):
        d_public, d_internal = _v142_clean_unknowns(
            decision.get("unknowns"))
        decision["unknowns"] = d_public
        if d_internal:
            decision["internal_unknowns"] = d_internal
    filt = data.get("filter")
    if isinstance(filt, dict):
        filt["unknowns_n"] = len(public)
    quality = data.get("data_quality")
    if isinstance(quality, dict):
        quality["unknowns_remaining"] = len(public)
        quality["completeness_note"] = (
            "Completeness counts data fields present. "
            "Unknowns can still remain.")
    for key in ("plain_english", "summary"):
        text = data.get(key)
        if not isinstance(text, str) or not text:
            continue
        new = text.replace(
            "(full data)",
            "(data fields complete; unknowns remain)")
        if flag_score is not None:
            replacement = (
                "flag score "
                + str(int(round(float(flag_score)))) + "/100")
            if segment:
                replacement += (
                    "; segment bad rate "
                    + str(segment["bad_rate_pct"]) + "%"
                    + (" (n=" + str(segment["n"]) + ")"
                       if segment["n"] else ""))
            new = _v142_re.sub(
                r"risk\s+\d+(?:\.\d+)?/100", replacement,
                new, flags=_v142_re.IGNORECASE)
        data[key] = new
    data["card_v142"] = {
        "unknowns_before": before,
        "unknowns_after": len(public),
        "internal_moved": len(internal),
        "verdict_driver": data["display"]["verdict_driver"],
    }
    return data


_v142_orig_install = install


def install(app, g=None):
    result = _v142_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V142ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v142-health":
                    resp = JSONResponse(
                        {"ok": True, "version": VERSION,
                         "feature": "card-clarity"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" \
                        or path not in ("/omni", "/home"):
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    if path == "/omni":
                        data = _v142_json.loads(
                            body.decode(errors="ignore"))
                        if isinstance(data, dict):
                            data = _v142_apply(data)
                            new_body = _v142_json.dumps(
                                data).encode()
                    else:
                        text = body.decode(
                            "utf-8", errors="ignore")
                        if "v142-card-clarity" not in text:
                            if "</body>" in text:
                                text = text.replace(
                                    "</body>",
                                    _V142_SCRIPT + "</body>", 1)
                            else:
                                text = text + _V142_SCRIPT
                            new_body = text.encode("utf-8")
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in
                    (start.get("headers", []) if start else [])
                    if k.lower() not in
                    (b"content-length", b"content-encoding",
                     b"etag")
                ]
                headers.append(
                    (b"content-length",
                     str(len(new_body)).encode()))
                await send({"type": "http.response.start",
                            "status": status,
                            "headers": headers})
                await send({"type": "http.response.body",
                            "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") \
            if hasattr(app, "__dict__") else None
        if outer_inner is not None \
                and not isinstance(outer_inner, _V142ASGI):
            app.inner = _V142ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V142ASGI)
            mode = "middleware"
        print("[v142] card clarity installed mode=" + mode)
    except Exception as exc:
        print("[v142] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V143 APPEND PATCH - Readability
# Paste at END of outcome_v92.py, AFTER V142.
#
# Evidence, GEN card screenshot 2026-12-30 17:44 and flow
# clarified 17:49: light landing page promises
# PASS / HOLD-BUY / SELL, pressing CHECK jumps to the dark
# /home?mint=... card speaking CAUTION-HIGH. Two surfaces,
# two vocabularies, no back link, and the auto-check runs
# before the V117 wrapper installs so check_run stayed 0
# today despite real checks.
# - CAUTION-HIGH renders white: home CSS has .caution but
#   no .caution-high / .caution-low color, so the most
#   important word on the card carries no severity color.
# - Flag score, segment bad rate and liquidity are buried
#   inside one repeated plain_english paragraph.
# - Cautions / Unknowns headings are tiny grey text, list
#   items have no separation, proof block is a dense wall.
# Fix, presentation only, no verdict or scoring change:
# 1) Severity colors for every display label, larger
#    verdict, brighter body text, more line spacing.
# 2) Three metric tiles parsed from the rendered card:
#    Flag score / Segment bad rate / Liquidity.
# 3) Section headings, list cards, evidence box label
#    renamed from rule id to "Why this verdict:".
# 4) Mobile: mint input and CHECK stack full width,
#    example buttons share the row evenly.
# 5) Plain action line under the verdict bridging the
#    landing vocabulary without false certainty, a Back
#    button when arriving from the landing page, and
#    check_run counted once for mint-param auto-checks.
# Routes: /v143-health
# ============================================================
VERSION = "V143"

_V143_STYLE = r"""<style>/*v143-readability*/
body{font-size:16px}
input,button{box-sizing:border-box}
.wrap{max-width:720px;padding:30px 18px 64px}
h1{font-size:34px;letter-spacing:-.5px}
.sub{color:#b7c2cf;font-size:16px;line-height:1.65;margin-bottom:20px}
.box{gap:10px}
input{min-height:52px;font-size:16px;border-radius:12px;padding:0 16px}
button{min-height:52px;border-radius:12px;font-size:16px}
.examples{gap:10px;margin-top:12px}
.examples button{flex:1;min-height:44px;font-size:15px}
#out{margin-top:22px;border-radius:16px;padding:22px;line-height:1.65}
#out .verdict{font-size:38px;line-height:1.1;letter-spacing:.2px}
#out .verdict.ok{color:#00e5a0}
#out .verdict.caution-low{color:#b8e986}
#out .verdict.caution{color:#ffd166}
#out .verdict.caution-high{color:#ffb020}
#out .verdict.avoid{color:#ff4d8d}
.v143-token{color:#c7d0da;font-size:16px;margin-top:6px}
.v143-token b{color:#fff;font-size:18px}
.v143-action{background:#0b1017;border:1px solid #26303d;border-left:5px solid #9aa7b4;border-radius:12px;color:#fff;font-size:18px;font-weight:750;line-height:1.45;margin-top:16px;padding:13px 15px}
.v143-back{background:transparent;border:1px solid #26303d;color:#c7d0da;min-height:42px;margin:0 0 18px;padding:0 15px;font-size:15px}
.v143-metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:18px 0 4px}
.v143-tile{background:#0b1017;border:1px solid #26303d;border-radius:12px;padding:12px}
.v143-tile-label{color:#9aa7b4;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;line-height:1.35}
.v143-tile-value{color:#fff;font-size:24px;font-weight:800;line-height:1.2;margin-top:4px}
.v143-tile-note{color:#9aa7b4;font-size:12px;line-height:1.4;margin-top:3px}
.v143-summary{background:#0b1017;border:1px solid #1f2937;border-radius:12px;color:#dbe4ee;font-size:16px;line-height:1.7;margin:16px 0 4px;padding:14px 16px}
#out p.meta.v143-heading{color:#e8ecf1;font-size:13px;font-weight:800;letter-spacing:.09em;margin:22px 0 8px;text-transform:uppercase}
#out ul{list-style:none;margin:0;padding:0}
#out ul li{background:#0b1017;border:1px solid #1f2937;border-radius:10px;color:#dbe4ee;line-height:1.55;margin:8px 0;padding:11px 14px}
#out .guard{border-radius:12px;font-size:15px;line-height:1.65;margin-top:20px;padding:14px 16px}
#out .badge{font-size:13px;margin:16px 8px 0 0;padding:5px 11px}
#out .copy{margin-top:18px;padding:0 18px}
.proof{color:#b7c2cf;font-size:15px;line-height:1.8;margin-top:30px}
.proof a{text-underline-offset:3px}
.small{background:#10151d;border:1px solid #26303d;border-radius:12px;color:#b7c2cf;font-size:14px;line-height:1.7;margin-top:22px;padding:14px 16px}
@media (max-width:560px){
  .wrap{padding:24px 14px 52px}
  h1{font-size:32px}
  .box{flex-direction:column}
  .box input,.box button{width:100%}
  #out{padding:18px}
  #out .verdict{font-size:34px}
  .v143-metrics{gap:8px}
  .v143-tile{padding:10px}
  .v143-tile-value{font-size:20px}
}
</style>"""

_V143_SCRIPT = r"""<script>/*v143-readability*/(function(){
if(window.__v143Readability)return;
window.__v143Readability=true;
try{
  var params=new URLSearchParams(location.search);
  if(params.get('mint')){
    fetch('/tvibe-event?name=check_run',
      {method:'POST',keepalive:true}).catch(function(){});
  }
}catch(e){}
function ensureBack(){
  if(document.querySelector('.v143-back'))return;
  try{
    if(!document.referrer)return;
    if(new URL(document.referrer).origin!==location.origin)return;
  }catch(e){return;}
  var wrap=document.querySelector('.wrap');
  var heading=wrap?wrap.querySelector('h1'):null;
  if(!wrap||!heading)return;
  var back=document.createElement('button');
  back.type='button';
  back.className='v143-back';
  back.textContent='\u2190 Back';
  back.onclick=function(){history.back();};
  wrap.insertBefore(back,heading);
}
function tile(label,value,note){
  var box=document.createElement('div');
  box.className='v143-tile';
  var l=document.createElement('div');
  l.className='v143-tile-label'; l.textContent=label;
  var v=document.createElement('div');
  v.className='v143-tile-value'; v.textContent=value;
  var n=document.createElement('div');
  n.className='v143-tile-note'; n.textContent=note;
  box.appendChild(l); box.appendChild(v); box.appendChild(n);
  return box;
}
function enhance(){
  var out=document.getElementById('out');
  if(!out)return;
  var verdict=out.querySelector('.verdict');
  if(!verdict)return;
  var tokenLine=verdict.nextElementSibling;
  if(tokenLine
     &&!tokenLine.classList.contains('v143-metrics')
     &&!tokenLine.classList.contains('v143-action')){
    tokenLine.classList.add('v143-token');
  }else{
    tokenLine=out.querySelector('.v143-token');
  }
  if(!out.querySelector('.v143-action')){
    var label=(verdict.textContent||'').trim().toLowerCase();
    var actions={
      'ok':['Lower measured risk. Still not safe.','#00e5a0'],
      'caution-low':['Lower caution. Unknowns remain.','#b8e986'],
      'caution':['Mixed risk. Wait for a cleaner setup.','#ffd166'],
      'caution-high':['High caution. Do not rush in.','#ffb020'],
      'avoid':['Avoid. Do not buy.','#ff4d8d']
    };
    var chosen=actions[label];
    if(chosen){
      var action=document.createElement('div');
      action.className='v143-action';
      action.textContent=chosen[0];
      action.style.borderLeftColor=chosen[1];
      if(tokenLine&&tokenLine.parentNode===out){
        out.insertBefore(action,tokenLine.nextSibling);
      }else{
        out.insertBefore(action,verdict.nextSibling);
      }
    }
  }
  var paragraphs=out.querySelectorAll('p');
  for(var i=0;i<paragraphs.length;i++){
    if(!paragraphs[i].classList.contains('meta')){
      paragraphs[i].classList.add('v143-summary');
      break;
    }
  }
  out.querySelectorAll('p.meta').forEach(function(p){
    p.classList.add('v143-heading');
  });
  out.querySelectorAll('.guard b').forEach(function(b){
    if(/_v1\d\d/.test(b.textContent)){
      b.textContent='Why this verdict:';
    }
  });
  if(out.querySelector('.v143-metrics'))return;
  var text=out.innerText||'';
  var flag=text.match(/flag score\s+(\d+(?:\.\d+)?)\/100/i);
  var segment=text.match(
    /segment bad rate\s+(\d+(?:\.\d+)?)%\s*\(n=(\d+)\)/i);
  var liquidity=text.match(/Liquidity\s+\$([\d,]+)/i);
  if(!flag&&!segment&&!liquidity)return;
  var grid=document.createElement('div');
  grid.className='v143-metrics';
  if(flag){
    grid.appendChild(tile(
      'Flag score',flag[1]+'/100','Flags only, not safety'));
  }
  if(segment){
    grid.appendChild(tile(
      'Segment bad rate',segment[1]+'%',
      'Ended bad (n='+segment[2]+')'));
  }
  if(liquidity){
    var amount=parseInt(liquidity[1].replace(/,/g,''),10);
    grid.appendChild(tile(
      'Liquidity','$'+liquidity[1],
      amount<20000?'Thin pool':'Pool size'));
  }
  var anchor=out.querySelector('.v143-action')||tokenLine;
  if(anchor&&anchor.parentNode===out){
    out.insertBefore(grid,anchor.nextSibling);
  }else{
    out.insertBefore(grid,verdict.nextSibling);
  }
}
var timer=null;
function schedule(){
  if(timer)clearTimeout(timer);
  timer=setTimeout(function(){ensureBack();enhance();},60);
}
if(document.readyState==='loading'){
  document.addEventListener('DOMContentLoaded',schedule);
}else{schedule();}
new MutationObserver(schedule).observe(
  document.documentElement,
  {childList:true,subtree:true,characterData:true});
})();</script>"""


def _v143_patch_home(text):
    if "v143-readability" in text:
        return text
    if "</head>" in text:
        text = text.replace(
            "</head>", _V143_STYLE + "</head>", 1)
    else:
        text = _V143_STYLE + text
    if "</body>" in text:
        text = text.replace(
            "</body>", _V143_SCRIPT + "</body>", 1)
    else:
        text = text + _V143_SCRIPT
    return text


_v143_orig_install = install


def install(app, g=None):
    result = _v143_orig_install(app, g)
    try:
        from fastapi.responses import JSONResponse

        class _V143ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") == "http" and method == "GET" \
                        and path == "/v143-health":
                    resp = JSONResponse(
                        {"ok": True, "version": VERSION,
                         "feature": "readability"})
                    await resp(scope, receive, send)
                    return
                if scope.get("type") != "http" or method != "GET" \
                        or path != "/home":
                    await self.inner(scope, receive, send)
                    return
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                status = start.get("status") if start else None
                if status != 200 or not body:
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    text = body.decode("utf-8", errors="ignore")
                    new_body = _v143_patch_home(text).encode("utf-8")
                except Exception:
                    new_body = body
                headers = [
                    (k, v) for k, v in
                    (start.get("headers", []) if start else [])
                    if k.lower() not in
                    (b"content-length", b"content-encoding",
                     b"etag")
                ]
                headers.append(
                    (b"content-length",
                     str(len(new_body)).encode()))
                await send({"type": "http.response.start",
                            "status": status,
                            "headers": headers})
                await send({"type": "http.response.body",
                            "body": new_body})

        mode = "none"
        outer_inner = vars(app).get("inner") \
            if hasattr(app, "__dict__") else None
        if outer_inner is not None \
                and not isinstance(outer_inner, _V143ASGI):
            app.inner = _V143ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V143ASGI)
            mode = "middleware"
        print("[v143] readability installed mode=" + mode)
    except Exception as exc:
        print("[v143] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ============================================================
# TVibe V146 APPEND PATCH - Share link + source tracking
# Paste at END of outcome_v92.py, AFTER V143.
# Requires safety_gate.py V145 as the outer wrapper.
#
# Evidence, AINN card 2026-12-31 20:30:
# - /home?mint= share link and Copy summary already exist
#   (V107), events already count (V117), but no event knows
#   which tweet/reply sent the visitor. Distribution cannot
#   be measured by source.
# - Summary reads "AINN: CAUTION-LOW-LOW": two label layers
#   rewrote ": CAUTION" in the same sentence.
# - Root /?mint=... does not land on the canonical card.
# - Shared links carry no verdict meta, so X/FB previews are
#   generic.
# Fix, presentation + measurement only, no scoring change:
# 1) /s/{mint}?src=... share page with verdict meta from the
#    latest snapshot, then redirect humans to
#    /home?mint=...&src=... which auto-runs the check.
# 2) Source tracking: /tvibe-event reads src from query or
#    Referer, increments tvibe:events:src:* hashes, and
#    /tvibe-events returns a sources breakdown. Base counters
#    stay untouched, no double counting.
# 3) Copy summary link becomes the /s/ share link with src;
#    Copy share link + Share on X buttons on the card.
# 4) Duplicate label text cleaned recursively on /omni and
#    in the rendered card. Share snapshot label is capped
#    through safety_gate.reason_for so meta never shows a
#    better verdict than the gated card.
# 5) /?mint=... and /pro|/simple preserve mint + src into
#    /home.
# Routes: /v146-health /v146-selftest /s/{mint}
#         POST /tvibe-share-snapshot
# ============================================================
import html as _v146_html
import json as _v146_json
import re as _v146_re
import threading as _v146_threading
import time as _v146_time
import urllib.parse as _v146_parse

VERSION = "V146"
_V146_BASE = "https://signal-api-24q4.onrender.com"
_V146_EVENTS = ("landing_view", "check_run", "example_click",
                "copy_summary", "pro_view", "share_x",
                "share_copy")
_V146_MINT_RE = _v146_re.compile(r"[1-9A-HJ-NP-Za-km-z]{32,44}")
_V146_RANK = {
    "ok": 0, "pass": 0, "caution-low": 1, "caution": 2,
    "review": 2, "unverified": 2, "unknown": 2,
    "caution-high": 3, "avoid": 4, "sell": 4,
    "avoid-hype": 5, "avoid-severe": 5,
}
_V146_SNAPSHOTS = {}
_V146_TEXT_KEYS = (
    "plain_english", "summary", "summary_text", "share_text",
    "copy_text", "copy_summary", "tweet_text", "post_text",
    "headline", "action_line", "verdict_line", "message",
    "conclusion", "recommendation", "why", "reason",
    "explanation",
)

_V146_STYLE = """<style>/*v146-share*/
.v146-share{margin-top:18px;margin-left:8px;padding:0 16px}
@media (max-width:560px){.v146-share{margin-left:0;margin-right:8px}}
</style>"""

_V146_SCRIPT = r"""<script>/*v146-share*/(function(){
if(window.__v146Share)return;
window.__v146Share=true;
var params=new URLSearchParams(location.search);
function cleanSrc(v){
  v=String(v||'').toLowerCase().replace(/[^a-z0-9_.-]+/g,'_')
    .replace(/^[._-]+|[._-]+$/g,'').slice(0,40);
  return v||'';
}
var src=cleanSrc(params.get('src'));
if(!src){
  try{src=cleanSrc(sessionStorage.getItem('tvibe_src'));}catch(e){}
}
if(!src)src='direct';
try{sessionStorage.setItem('tvibe_src',src);}catch(e){}
function fire(name){
  try{
    fetch('/tvibe-event?name='+encodeURIComponent(name)
      +'&src='+encodeURIComponent(src),
      {method:'POST',keepalive:true}).catch(function(){});
  }catch(e){}
}
function currentMint(){
  var input=document.getElementById('mint');
  var m=input?String(input.value||'').trim():'';
  if(!m)m=String(params.get('mint')||'').trim();
  return /^[1-9A-HJ-NP-Za-km-z]{32,44}$/.test(m)?m:'';
}
function shareSrc(kind){
  if(src&&src!=='direct')return cleanSrc(src+'_'+kind)||kind;
  return kind;
}
function shareUrl(kind){
  var m=currentMint();
  if(m)return location.origin+'/s/'+encodeURIComponent(m)
    +'?src='+encodeURIComponent(shareSrc(kind));
  return location.origin+'/home?src='
    +encodeURIComponent(shareSrc(kind));
}
function cleanText(s){
  return String(s||'')
    .replace(/\b(CAUTION|AVOID|OK)(-(?:LOW|HIGH|HYPE|SEVERE))(?:\2)+\b/gi,'$1$2')
    .replace(/\b(CAUTION|AVOID|OK)(-(?:LOW|HIGH|HYPE|SEVERE))-\1\2\b/gi,'$1$2');
}
function summaryWithLink(kind){
  var text='';
  try{text=String(lastSummary||'');}catch(e){}
  text=cleanText(text);
  var url=shareUrl(kind);
  if(/https?:\/\/\S+\/(?:home|s\/)\S*/.test(text)){
    text=text.replace(/https?:\/\/\S+\/(?:home|s\/)\S*/,url);
  }else if(text){
    text=text.replace(/\s+$/,'')+' '+url;
  }else{
    text='TVibe Solana token risk check. Measured, not promised. '+url;
  }
  return text;
}
if(typeof copySummary==='function'&&!copySummary.__v146){
  var origCopy=copySummary;
  var wrapped=function(){
    try{lastSummary=summaryWithLink('share_copy');}catch(e){}
    return origCopy();
  };
  wrapped.__v146=true;
  copySummary=wrapped;
}
var snapshotSent={};
function sendSnapshot(out,verdictEl){
  var mint=currentMint();
  if(!mint||!verdictEl)return;
  var label=cleanText(verdictEl.textContent||'').trim().toUpperCase();
  if(!label)return;
  var key=mint+':'+label;
  if(snapshotSent[key])return;
  snapshotSent[key]=true;
  var text=out.innerText||'';
  var tokenLine=verdictEl.nextElementSibling;
  var symbol='';
  if(tokenLine){
    symbol=String(tokenLine.textContent||'').split(' - ')[0].trim();
  }
  var flag=text.match(/flag score\s+(\d+(?:\.\d+)?)\/100/i);
  var segment=text.match(/segment bad rate[\s\S]{0,60}?(\d+(?:\.\d+)?)%[\s\S]{0,40}?\(n=(\d+)\)/i);
  var liq=text.match(/Liquidity\s+\$([\d,]+)/i);
  try{
    fetch('/tvibe-share-snapshot',{
      method:'POST',keepalive:true,
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({
        mint:mint,symbol:symbol,label:label,
        flag_score:flag?Number(flag[1]):null,
        segment_bad_rate_pct:segment?Number(segment[1]):null,
        segment_n:segment?Number(segment[2]):null,
        liquidity_usd:liq?Number(liq[1].replace(/,/g,'')):null
      })
    }).catch(function(){});
  }catch(e){}
}
function updateMeta(out,verdictEl){
  if(!verdictEl)return;
  var label=cleanText(verdictEl.textContent||'').trim().toUpperCase();
  var tokenLine=verdictEl.nextElementSibling;
  var symbol=tokenLine
    ?String(tokenLine.textContent||'').split(' - ')[0].trim():'';
  if(label){
    var nextTitle=(symbol?symbol+' ':'')+label+' | TVibe Signal';
    if(document.title!==nextTitle)document.title=nextTitle;
  }
}
function addButtons(out){
  var copyBtn=out.querySelector('button.copy');
  if(!copyBtn||out.querySelector('.v146-share'))return;
  var linkBtn=document.createElement('button');
  linkBtn.type='button';
  linkBtn.className='copy v146-share';
  linkBtn.textContent='Copy share link';
  linkBtn.onclick=function(){
    var url=shareUrl('share_copy');
    if(navigator.clipboard)navigator.clipboard.writeText(url);
    fire('share_copy');
    linkBtn.textContent='Link copied';
    setTimeout(function(){linkBtn.textContent='Copy share link';},1500);
  };
  var xBtn=document.createElement('button');
  xBtn.type='button';
  xBtn.className='copy v146-share';
  xBtn.textContent='Share on X';
  xBtn.onclick=function(){
    fire('share_x');
    var text=summaryWithLink('share_x');
    window.open('https://x.com/intent/tweet?text='
      +encodeURIComponent(text),'_blank');
  };
  copyBtn.parentNode.insertBefore(linkBtn,copyBtn.nextSibling);
  copyBtn.parentNode.insertBefore(xBtn,linkBtn.nextSibling);
}
function enhance(){
  var out=document.getElementById('out');
  if(!out)return;
  try{
    var walker=document.createTreeWalker(out,NodeFilter.SHOW_TEXT);
    var nodes=[];
    while(walker.nextNode())nodes.push(walker.currentNode);
    nodes.forEach(function(node){
      var next=cleanText(node.nodeValue);
      if(next!==node.nodeValue)node.nodeValue=next;
    });
  }catch(e){}
  var verdictEl=out.querySelector('.verdict');
  if(verdictEl){
    addButtons(out);
    updateMeta(out,verdictEl);
    sendSnapshot(out,verdictEl);
  }
}
var timer=null;
function schedule(){
  if(timer)clearTimeout(timer);
  timer=setTimeout(enhance,80);
}
if(document.readyState==='loading'){
  document.addEventListener('DOMContentLoaded',schedule);
}else{schedule();}
new MutationObserver(schedule).observe(
  document.documentElement,
  {childList:true,subtree:true,characterData:true});
})();</script>"""


def _v146_clean_src(value):
    src = _v146_re.sub(r"[^a-z0-9_.-]+", "_",
                       str(value or "").strip().lower())
    src = src.strip("._-")[:40].strip("._-")
    return src or "direct"


def _v146_valid_mint(value):
    mint = str(value or "").strip()
    return mint if _V146_MINT_RE.fullmatch(mint) else ""


def _v146_clean_label_text(text):
    if not isinstance(text, str):
        return text
    new = _v146_re.sub(
        r"\b(CAUTION|AVOID|OK)(-(?:LOW|HIGH|HYPE|SEVERE))"
        r"(?:\2)+\b", r"\1\2", text, flags=_v146_re.IGNORECASE)
    new = _v146_re.sub(
        r"\b(CAUTION|AVOID|OK)(-(?:LOW|HIGH|HYPE|SEVERE))"
        r"-\1\2\b", r"\1\2", new, flags=_v146_re.IGNORECASE)
    return new


def _v146_sync_label_prefix(text, label):
    if not isinstance(text, str) or not label:
        return text
    return _v146_re.sub(
        r"^([^:]{1,40}:)\s*(?:CAUTION-HIGH|CAUTION-LOW|CAUTION|"
        r"AVOID-HYPE|AVOID-SEVERE|AVOID|OK|UNVERIFIED|UNKNOWN)"
        r"(?:-(?:LOW|HIGH|HYPE|SEVERE))*\b",
        r"\1 " + str(label).upper(), text, count=1,
        flags=_v146_re.IGNORECASE)


def _v146_clean_recursive(obj, label=None, depth=0):
    if depth > 6:
        return False
    changed = False
    if isinstance(obj, dict):
        for key, value in list(obj.items()):
            if isinstance(value, str) and key in _V146_TEXT_KEYS:
                new = _v146_clean_label_text(value)
                if key in ("plain_english", "summary"):
                    new = _v146_sync_label_prefix(new, label)
                if new != value:
                    obj[key] = new
                    changed = True
            elif isinstance(value, (dict, list)):
                if _v146_clean_recursive(value, label, depth + 1):
                    changed = True
    elif isinstance(obj, list):
        for item in obj:
            if isinstance(item, (dict, list)):
                if _v146_clean_recursive(item, label, depth + 1):
                    changed = True
    return changed


def _v146_label_of(data):
    if not isinstance(data, dict):
        return ""
    label = (data.get("display_label")
             or data.get("canonical_verdict")
             or data.get("verdict") or "")
    return str(label).strip().lower().replace("_", "-")


def _v146_cap_label(label, reason):
    label = str(label or "").strip().lower().replace("_", "-")
    if not reason:
        return label
    try:
        target = int(reason[1])
    except Exception:
        return label
    rank = _V146_RANK.get(label)
    if rank is None or rank >= target:
        return label
    return "avoid" if target >= 4 else "caution"


def _v146_gated_label(mint, label):
    # Only ok / caution-low can be capped upward; skip the
    # authority lookup for labels already at caution or worse.
    if _V146_RANK.get(label, 2) >= 2 or not mint:
        return label
    try:
        import safety_gate
        return _v146_cap_label(label, safety_gate.reason_for(mint))
    except Exception:
        return label


def _v146_num(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "").replace("$", ""))
        except Exception:
            return None
    return None


def _v146_segment_of(data):
    display = data.get("display") \
        if isinstance(data.get("display"), dict) else {}
    rate = _v146_num(display.get("segment_bad_rate_pct"))
    n = display.get("segment_n")
    if rate is not None:
        return rate, int(n) if _v146_num(n) is not None else None
    label = data.get("label_applied") \
        if isinstance(data.get("label_applied"), dict) else {}
    evidence = str(label.get("evidence") or "")
    found = _v146_re.search(r"ended bad\s+(\d+(?:\.\d+)?)%", evidence)
    found_n = _v146_re.search(r"\(n=(\d+)\)", evidence)
    if found:
        return (float(found.group(1)),
                int(found_n.group(1)) if found_n else None)
    return None, None


def _v146_snapshot_from_omni(data, mint):
    label = _v146_gated_label(mint, _v146_label_of(data))
    rate, n = _v146_segment_of(data)
    symbol = str(data.get("token") or data.get("symbol")
                 or data.get("name") or "").strip()[:24]
    return {
        "mint": mint,
        "symbol": symbol,
        "label": label.upper(),
        "flag_score": _v146_num(data.get("risk_score")),
        "segment_bad_rate_pct": rate,
        "segment_n": n,
        "liquidity_usd": _v146_num(data.get("liquidity_usd")),
        "ts": int(_v146_time.time()),
        "source": "omni_v146",
    }
# ===== V146 PART 1/3 END - paste PART 2 right below =====
# ===== V146 PART 2/3 START - paste below PART 1 =====
def _v146_clean_snapshot(payload, cap=True):
    if not isinstance(payload, dict):
        return None
    mint = _v146_valid_mint(payload.get("mint"))
    label = str(payload.get("label") or "").strip().lower() \
        .replace("_", "-")
    label = _v146_clean_label_text(label.upper()).lower()
    if not mint or label not in _V146_RANK:
        return None
    if cap:
        # Unauthenticated endpoint: never store a label better
        # than the safety gate allows for this mint.
        label = _v146_gated_label(mint, label)
    symbol = _v146_re.sub(r"[^A-Za-z0-9 $._-]", "",
                          str(payload.get("symbol") or ""))[:24].strip()
    flag = _v146_num(payload.get("flag_score"))
    rate = _v146_num(payload.get("segment_bad_rate_pct"))
    n = _v146_num(payload.get("segment_n"))
    liq = _v146_num(payload.get("liquidity_usd"))
    return {
        "mint": mint,
        "symbol": symbol,
        "label": label.upper(),
        "flag_score": max(0.0, min(100.0, flag))
        if flag is not None else None,
        "segment_bad_rate_pct": max(0.0, min(100.0, rate))
        if rate is not None else None,
        "segment_n": int(n) if n is not None and n >= 0 else None,
        "liquidity_usd": liq if liq is not None and liq >= 0 else None,
        "ts": int(_v146_time.time()),
        "source": "card_v146",
    }


def _v146_upstash_cmd(cmd):
    fn = globals().get("_v123_upstash_cmd")
    if callable(fn):
        try:
            return fn(cmd)
        except Exception:
            return None
    return None


def _v146_store_snapshot(snapshot):
    if not snapshot or not snapshot.get("mint"):
        return
    merged = dict(_V146_SNAPSHOTS.get(snapshot["mint"]) or {})
    for key, value in snapshot.items():
        if value is not None and value != "":
            merged[key] = value
    snapshot = merged
    _V146_SNAPSHOTS[snapshot["mint"]] = dict(snapshot)
    while len(_V146_SNAPSHOTS) > 500:
        _V146_SNAPSHOTS.pop(next(iter(_V146_SNAPSHOTS)), None)

    def _run():
        _v146_upstash_cmd([
            "SET", "tvibe:share:" + snapshot["mint"],
            _v146_json.dumps(snapshot), "EX", 7 * 86400])

    _v146_threading.Thread(target=_run, daemon=True).start()


def _v146_load_snapshot(mint):
    hit = _V146_SNAPSHOTS.get(mint)
    if hit:
        return dict(hit)
    raw = _v146_upstash_cmd(["GET", "tvibe:share:" + mint])
    if isinstance(raw, str) and raw:
        try:
            data = _v146_json.loads(raw)
        except Exception:
            data = None
        if isinstance(data, dict):
            _V146_SNAPSHOTS[mint] = data
            return dict(data)
    return None


def _v146_share_url(mint, src, base=_V146_BASE):
    return (base.rstrip("/") + "/s/"
            + _v146_parse.quote(mint)
            + "?src=" + _v146_parse.quote(_v146_clean_src(src)))


def _v146_home_url(mint, src, base=_V146_BASE):
    return (base.rstrip("/") + "/home?mint="
            + _v146_parse.quote(mint)
            + "&src=" + _v146_parse.quote(_v146_clean_src(src)))


def _v146_copy_text(snapshot, share_url):
    symbol = snapshot.get("symbol") or "Token"
    label = snapshot.get("label") or "CHECK"
    parts = [symbol + ": " + label + "."]
    flag = snapshot.get("flag_score")
    if flag is not None:
        parts.append("Flag score "
                     + str(int(round(flag))) + "/100.")
    rate = snapshot.get("segment_bad_rate_pct")
    if rate is not None:
        seg = "Segment bad rate " + str(rate) + "%"
        if snapshot.get("segment_n"):
            seg += " (n=" + str(snapshot["segment_n"]) + ")"
        parts.append(seg + ".")
    parts.append("Measured, not promised.")
    parts.append(share_url)
    return " ".join(parts)


def _v146_today_key():
    return _v146_time.strftime(
        "%Y%m%d", _v146_time.gmtime(_v146_time.time() + 7 * 3600))


def _v146_source_field(src, event):
    return _v146_clean_src(src) + ":" + event


def _v146_increment_source(src, event):
    def _run():
        field = _v146_source_field(src, event)
        for key in ("tvibe:events:src:total",
                    "tvibe:events:src:" + _v146_today_key()):
            _v146_upstash_cmd(["HINCRBY", key, field, 1])

    _v146_threading.Thread(target=_run, daemon=True).start()


def _v146_read_hash(key):
    raw = _v146_upstash_cmd(["HGETALL", key])
    out = {}
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        items = [(raw[i], raw[i + 1])
                 for i in range(0, len(raw) - 1, 2)]
    else:
        items = []
    for name, value in items:
        try:
            out[str(name)] = int(value)
        except Exception:
            out[str(name)] = value
    return out


def _v146_sources_report():
    today = _v146_read_hash(
        "tvibe:events:src:" + _v146_today_key())
    total = _v146_read_hash("tvibe:events:src:total")

    def _by_source(flat):
        grouped = {}
        for field, count in flat.items():
            if ":" not in field or not isinstance(count, int):
                continue
            src, event = field.rsplit(":", 1)
            grouped.setdefault(src, {})[event] = count
        return grouped

    return {
        "today": today,
        "total": total,
        "by_source_today": _by_source(today),
        "by_source_total": _by_source(total),
        "note": "Source counts start at V146 deploy. "
                "src comes from ?src= or the page Referer.",
    }


def _v146_base_from_scope(scope):
    headers = {}
    for name, value in scope.get("headers") or []:
        headers[name.lower()] = value.decode(errors="ignore")
    host = (headers.get(b"host") or "").strip()
    if not host:
        return _V146_BASE
    proto = (headers.get(b"x-forwarded-proto") or "https") \
        .split(",")[0].strip() or "https"
    return proto + "://" + host


def _v146_is_encoded(start):
    for name, value in (start.get("headers", []) if start else []):
        if name.lower() == b"content-encoding":
            enc = value.decode(errors="ignore").strip().lower()
            return bool(enc) and enc != "identity"
    return False


def _v146_query(scope):
    qs = (scope.get("query_string") or b"").decode(errors="ignore")
    return _v146_parse.parse_qs(qs)


def _v146_src_from_scope(scope, query=None):
    query = query if query is not None else _v146_query(scope)
    src = (query.get("src") or [""])[0]
    if src:
        return _v146_clean_src(src)
    for name, value in scope.get("headers") or []:
        if name.lower() == b"referer":
            try:
                ref = _v146_parse.urlparse(
                    value.decode(errors="ignore"))
                ref_q = _v146_parse.parse_qs(ref.query)
                return _v146_clean_src(
                    (ref_q.get("src") or [""])[0])
            except Exception:
                break
    return "direct"


def _v146_meta_tags(title, description, url):
    t = _v146_html.escape(title, quote=True)
    d = _v146_html.escape(description, quote=True)
    u = _v146_html.escape(url, quote=True)
    return (
        '<meta property="og:type" content="website">'
        '<meta property="og:site_name" content="TVibe Signal">'
        '<meta property="og:title" content="' + t + '">'
        '<meta property="og:description" content="' + d + '">'
        '<meta property="og:url" content="' + u + '">'
        '<meta name="twitter:card" content="summary">'
        '<meta name="twitter:title" content="' + t + '">'
        '<meta name="twitter:description" content="' + d + '">'
        '<link rel="canonical" href="' + u + '">'
    )


def _v146_patch_home(text, scope):
    if "v146-share" in text:
        return text
    query = _v146_query(scope)
    mint = _v146_valid_mint((query.get("mint") or [""])[0])
    src = _v146_src_from_scope(scope, query)
    base = _v146_base_from_scope(scope)
    if mint:
        title = "Solana token risk check | TVibe Signal"
        desc = ("Measured risk verdict for mint "
                + mint[:6] + "..." + mint[-4:]
                + ". Flag score, segment bad rate and unknowns, "
                "backed by resolved 24h+ outcomes. "
                "No verdict makes a token safe.")
        url = _v146_share_url(mint, src, base)
    else:
        title = "TVibe Signal - Solana token risk check"
        desc = ("Paste a Solana mint. Get a measured risk "
                "verdict backed by resolved 24h+ outcomes, "
                "not vibes.")
        url = base.rstrip("/") + "/home?src=" \
            + _v146_parse.quote(src)
    if "</head>" in text:
        text = text.replace(
            "</head>",
            _v146_meta_tags(title, desc, url)
            + _V146_STYLE + "</head>", 1)
    else:
        text = _V146_STYLE + text
    if "</body>" in text:
        text = text.replace(
            "</body>", _V146_SCRIPT + "</body>", 1)
    else:
        text = text + _V146_SCRIPT
    return text


def _v146_share_page(mint, src, base):
    snapshot = _v146_load_snapshot(mint)
    home = _v146_home_url(mint, src, base)
    share = _v146_share_url(mint, src, base)
    if snapshot and snapshot.get("label"):
        symbol = snapshot.get("symbol") or "Token"
        label = _v146_clean_label_text(
            str(snapshot["label"]).upper())
        # Re-cap at read: stored meta must never beat the gate.
        label = _v146_gated_label(mint, label.lower()).upper()
        title = symbol + " " + label + " | TVibe Signal"
        desc = _v146_copy_text(
            dict(snapshot, label=label), share)
        desc = desc.replace(" " + share, "")
        desc += " No verdict makes a token safe."
    else:
        title = "Solana token risk check | TVibe Signal"
        desc = ("Measured risk verdict for mint "
                + mint[:6] + "..." + mint[-4:]
                + ". Flag score, segment bad rate and unknowns. "
                "No verdict makes a token safe.")
    t = _v146_html.escape(title)
    d = _v146_html.escape(desc)
    h = _v146_html.escape(home, quote=True)
    return (
        "<!doctype html><html lang=\"en\"><head>"
        "<meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width,"
        "initial-scale=1\">"
        "<title>" + t + "</title>"
        "<meta name=\"description\" content=\""
        + _v146_html.escape(desc, quote=True) + "\">"
        + _v146_meta_tags(title, desc, share)
        + "<meta http-equiv=\"refresh\" content=\"0;url="
        + h + "\">"
        "<style>body{background:#07090d;color:#e8ecf1;"
        "font-family:system-ui,sans-serif;padding:32px}"
        "a{color:#00cfff}</style></head><body>"
        "<h1>" + t + "</h1><p>" + d + "</p>"
        "<p><a href=\"" + h + "\">Open the full verdict</a></p>"
        "<script>location.replace("
        + _v146_json.dumps(home) + ");</script>"
        "</body></html>"
    )

# ===== V146 PART 2/3 END - paste PART 3 right below =====
# ===== V146 PART 3/3 START - paste below PART 2 =====
def _v146_apply_omni(data, scope):
    if not isinstance(data, dict):
        return data
    query = _v146_query(scope)
    mint = _v146_valid_mint(
        (query.get("mint") or [""])[0] or data.get("mint"))
    label = _v146_label_of(data)
    _v146_clean_recursive(data, label)
    if mint and label:
        src = _v146_src_from_scope(scope, query)
        if src == "direct":
            src = "api"
        base = _v146_base_from_scope(scope)
        snapshot = _v146_snapshot_from_omni(data, mint)
        _v146_store_snapshot(snapshot)
        share = _v146_share_url(mint, src, base)
        data["share"] = {
            "url": share,
            "home_url": _v146_home_url(mint, src, base),
            "src": src,
            "label": snapshot["label"],
            "copy_text": _v146_copy_text(snapshot, share),
        }
    data["share_v146"] = {
        "duplicate_label_cleaned": True,
        "source_tracking": True,
    }
    return data


def _v146_selftest():
    cases = []

    ok = _v146_clean_src("X AINN!!") == "x_ainn"
    cases.append({"case": "src_sanitize", "pass": bool(ok)})

    body = {"plain_english":
            "AINN: CAUTION-LOW-LOW (data fields complete; "
            "unknowns remain)."}
    _v146_clean_recursive(body, "caution-low")
    ok = body["plain_english"].startswith("AINN: CAUTION-LOW (")
    ok = ok and "LOW-LOW" not in body["plain_english"]
    cases.append({"case": "duplicate_label_cleaned",
                  "pass": bool(ok)})

    ok = _v146_cap_label(
        "ok", ("mint_authority_active", 2, "x")) == "caution"
    ok = ok and _v146_cap_label(
        "caution-low",
        ("permanent_delegate", 4, "x")) == "avoid"
    ok = ok and _v146_cap_label("caution-high", None) \
        == "caution-high"
    cases.append({"case": "share_label_capped", "pass": bool(ok)})

    mint = "kYviW4zcJdkZ4ChbCurxr1aZPKCtSgWwLgqceqjpump"
    ok = _v146_share_url(mint, "x_ainn") == (
        _V146_BASE + "/s/" + mint + "?src=x_ainn")
    ok = ok and _v146_home_url(mint, "x_ainn") == (
        _V146_BASE + "/home?mint=" + mint + "&src=x_ainn")
    cases.append({"case": "share_and_home_urls",
                  "pass": bool(ok)})

    ok = _v146_source_field("X AINN", "check_run") \
        == "x_ainn:check_run"
    cases.append({"case": "source_field", "pass": bool(ok)})

    snap = _v146_clean_snapshot({
        "mint": mint, "symbol": "AINN",
        "label": "CAUTION-LOW-LOW", "flag_score": 5,
        "segment_bad_rate_pct": 19.6, "segment_n": 92,
        "liquidity_usd": 103313}, cap=False)
    ok = bool(snap) and snap["label"] == "CAUTION-LOW"
    ok = ok and "CAUTION-LOW-LOW" not in _v146_copy_text(
        snap, _v146_share_url(mint, "x_ainn"))
    cases.append({"case": "snapshot_and_copy_text",
                  "pass": bool(ok)})

    return {"ok": all(c["pass"] for c in cases),
            "version": VERSION, "selftest": True,
            "pass": all(c["pass"] for c in cases),
            "cases": cases}


_v146_orig_install = install


def install(app, g=None):
    result = _v146_orig_install(app, g)
    try:
        from fastapi.responses import (
            HTMLResponse, JSONResponse, RedirectResponse)

        class _V146ASGI:
            def __init__(self, inner_app):
                self.inner = inner_app
                self.app = inner_app

            async def _capture(self, scope, receive):
                messages = []

                async def capture(message):
                    messages.append(message)

                await self.inner(scope, receive, capture)
                start = None
                body = b""
                for m in messages:
                    if m.get("type") == "http.response.start":
                        start = m
                    elif m.get("type") == "http.response.body":
                        body += m.get("body") or b""
                return messages, start, body

            async def _send_body(self, send, start, body):
                status = start.get("status") if start else 200
                headers = [
                    (k, v) for k, v in
                    (start.get("headers", []) if start else [])
                    if k.lower() not in
                    (b"content-length", b"content-encoding",
                     b"etag")
                ]
                headers.append(
                    (b"content-length",
                     str(len(body)).encode()))
                await send({"type": "http.response.start",
                            "status": status,
                            "headers": headers})
                await send({"type": "http.response.body",
                            "body": body})

            async def _body_json(self, receive):
                body = b""
                while True:
                    message = await receive()
                    if message.get("type") == "http.request":
                        body += message.get("body") or b""
                        if not message.get("more_body"):
                            break
                    elif message.get("type") == "http.disconnect":
                        break
                try:
                    data = _v146_json.loads(
                        body.decode(errors="ignore"))
                    return data if isinstance(data, dict) else {}
                except Exception:
                    return {}

            async def __call__(self, scope, receive, send):
                path = (scope.get("path") or "").rstrip("/") or "/"
                method = scope.get("method")
                if scope.get("type") != "http":
                    await self.inner(scope, receive, send)
                    return

                if method == "GET" and path == "/v146-health":
                    try:
                        import safety_gate
                        gate = getattr(
                            safety_gate, "VERSION", "unknown")
                    except Exception:
                        gate = None
                    resp = JSONResponse({
                        "ok": True, "version": VERSION,
                        "feature": "share-link+source-tracking",
                        "safety_gate": gate,
                        "routes": ["/s/{mint}", "/v146-selftest",
                                   "/tvibe-events sources"]})
                    await resp(scope, receive, send)
                    return

                if method == "GET" and path == "/v146-selftest":
                    resp = JSONResponse(_v146_selftest())
                    await resp(scope, receive, send)
                    return

                if method == "GET" and path.startswith("/s/"):
                    mint = _v146_valid_mint(
                        _v146_parse.unquote(path[3:]))
                    if not mint:
                        resp = JSONResponse(
                            {"ok": False, "error": "invalid_mint"},
                            status_code=400)
                        await resp(scope, receive, send)
                        return
                    import asyncio as _asyncio
                    src = _v146_src_from_scope(scope)
                    base = _v146_base_from_scope(scope)
                    page = await _asyncio.to_thread(
                        _v146_share_page, mint, src, base)
                    resp = HTMLResponse(
                        page,
                        headers={"cache-control": "no-store"})
                    await resp(scope, receive, send)
                    return

                if method == "POST" \
                        and path == "/tvibe-share-snapshot":
                    payload = await self._body_json(receive)
                    import asyncio as _asyncio
                    snapshot = await _asyncio.to_thread(
                        _v146_clean_snapshot, payload)
                    if not snapshot:
                        resp = JSONResponse(
                            {"ok": False,
                             "error": "invalid_snapshot"},
                            status_code=400)
                        await resp(scope, receive, send)
                        return
                    _v146_store_snapshot(snapshot)
                    resp = JSONResponse({"ok": True})
                    await resp(scope, receive, send)
                    return

                if method == "GET" and path in ("/", "/pro",
                                                "/simple"):
                    query = _v146_query(scope)
                    mint = _v146_valid_mint(
                        (query.get("mint") or [""])[0])
                    if mint or path in ("/pro", "/simple"):
                        src = _v146_src_from_scope(scope, query)
                        target = "/home"
                        params = []
                        if mint:
                            params.append(
                                "mint=" + _v146_parse.quote(mint))
                        if src != "direct":
                            params.append(
                                "src=" + _v146_parse.quote(src))
                        if params:
                            target += "?" + "&".join(params)
                        resp = RedirectResponse(
                            target, status_code=302)
                        await resp(scope, receive, send)
                        return

                if method == "POST" and path == "/tvibe-event":
                    query = _v146_query(scope)
                    name = (query.get("name") or [""])[0]
                    if name in ("share_copy", "share_x"):
                        src = _v146_src_from_scope(scope, query)
                        _v146_increment_source(src, name)
                        fn = globals().get("_v117_increment")
                        if callable(fn):
                            try:
                                fn(name)
                            except Exception:
                                pass
                        resp = JSONResponse({
                            "ok": True, "counted": name,
                            "src": src})
                        await resp(scope, receive, send)
                        return
                    if name in _V146_EVENTS:
                        src = _v146_src_from_scope(scope, query)
                        messages, start, body = \
                            await self._capture(scope, receive)
                        status = start.get("status") \
                            if start else None
                        if status == 200:
                            _v146_increment_source(src, name)
                        for m in messages:
                            await send(m)
                        return
                    await self.inner(scope, receive, send)
                    return

                if method == "GET" and path == "/tvibe-events":
                    messages, start, body = await self._capture(
                        scope, receive)
                    status = start.get("status") if start else None
                    if status != 200 or not body \
                            or _v146_is_encoded(start):
                        for m in messages:
                            await send(m)
                        return
                    try:
                        import asyncio as _asyncio
                        data = _v146_json.loads(
                            body.decode(errors="ignore"))
                        if isinstance(data, dict):
                            data["version"] = VERSION
                            data["sources"] = \
                                await _asyncio.to_thread(
                                    _v146_sources_report)
                            body = _v146_json.dumps(data).encode()
                    except Exception:
                        pass
                    await self._send_body(send, start, body)
                    return

                if method != "GET" \
                        or path not in ("/home", "/omni"):
                    await self.inner(scope, receive, send)
                    return

                messages, start, body = await self._capture(
                    scope, receive)
                status = start.get("status") if start else None
                if status != 200 or not body \
                        or _v146_is_encoded(start):
                    for m in messages:
                        await send(m)
                    return
                new_body = body
                try:
                    if path == "/home":
                        text = body.decode(
                            "utf-8", errors="ignore")
                        new_body = _v146_patch_home(
                            text, scope).encode("utf-8")
                    else:
                        import asyncio as _asyncio
                        data = _v146_json.loads(
                            body.decode(errors="ignore"))
                        if isinstance(data, dict):
                            data = await _asyncio.to_thread(
                                _v146_apply_omni, data, scope)
                            new_body = _v146_json.dumps(
                                data).encode()
                except Exception:
                    new_body = body
                await self._send_body(send, start, new_body)

        mode = "none"
        outer_inner = vars(app).get("inner") \
            if hasattr(app, "__dict__") else None
        if outer_inner is not None \
                and not isinstance(outer_inner, _V146ASGI):
            app.inner = _V146ASGI(outer_inner)
            mode = "wrapper-inner"
        elif hasattr(app, "add_middleware"):
            app.add_middleware(_V146ASGI)
            mode = "middleware"
        print("[v146] share link + source tracking installed "
              "mode=" + mode)
    except Exception as exc:
        print("[v146] install failed: " + type(exc).__name__
              + ": " + str(exc)[:160])
    return result
# ===== V146 PART 3/3 END =====

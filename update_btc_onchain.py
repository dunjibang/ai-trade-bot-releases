# -*- coding: utf-8 -*-
"""
GitHub Actions에서 하루 1회 실행해 btc_onchain.json을 갱신하는 스크립트 (무료 플랜 한도 준수).

필수 환경변수(GitHub Secrets):
  - BGEOMETRICS_API_KEY: BGeometrics(api.bgeometrics.com) API 토큰 (?token= 방식)

무료 플랜 한도:
  - 시간당 10회 / 하루 15회 (최근 4년, 7일 지연)
  - 본 스크립트는 하루 총 10회(핵심 7개 + 요일별 로테이션 3개)만 호출해
    한도 내에서 전체 28개 지표를 btc_onchain.json["metrics"]에 누적 병합합니다.

기존 호환 필드 유지:
  - updated_date, fetched_at_utc, realized_price, delta_price, source, note, disclaimer
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple


BASE_URL = os.environ.get("BGEOMETRICS_BASE_URL", "https://api.bgeometrics.com").rstrip("/")
OUTPUT_PATH = os.environ.get("OUTPUT_JSON_PATH", "btc_onchain.json")
API_KEY = os.environ.get("BGEOMETRICS_API_KEY", "").strip()

# (metrics key, endpoint path, candidate value keys)
MetricSpec = Tuple[str, str, Tuple[str, ...]]

# 매일 갱신하는 핵심 7개 지표 (기존 RP/DP 호환 유지 + 주요 국면 지표)
CORE_METRICS: List[MetricSpec] = [
    ("realized_price", "/v1/realized-price", ("realizedPrice", "realized_price", "value", "v")),
    ("delta_cap", "/v1/delta-cap", ("deltaCap", "delta_cap", "value", "v")),
    ("balanced_price", "/v1/balanced-price/last", ("balancedPrice", "balanced_price", "value", "v")),
    ("supply_current", "/v1/supply-current", ("supplyCurrent", "supply_current", "supply", "value", "v")),
    ("true_market_mean", "/v1/true-market-mean/last", ("trueMarketMean", "true_market_mean", "value", "v")),
    ("mvrv_zscore", "/v1/mvrv-zscore/last", ("mvrvZscore", "mvrv_zscore", "value", "v")),
    ("fear_greed", "/v1/fear-greed/last", ("fearGreed", "fear_greed", "value", "v")),
]

# 요일별(0=월 ~ 6=일) 하루 3개씩 로테이션 수집 (총 21개 보조 지표, 주 1회 전체 갱신)
ROTATION_BY_WEEKDAY: Dict[int, List[MetricSpec]] = {
    0: [  # 월
        ("lth_mvrv", "/v1/lth-mvrv/last", ("lthMvrv", "lth_mvrv", "value", "v")),
        ("sopr", "/v1/sopr/last", ("sopr", "value", "v")),
        ("sth_sopr", "/v1/sth-sopr/last", ("sthSopr", "sth_sopr", "value", "v")),
    ],
    1: [  # 화
        ("lth_sopr", "/v1/lth-sopr/last", ("lthSopr", "lth_sopr", "value", "v")),
        ("asopr", "/v1/asopr/last", ("asopr", "value", "v")),
        ("aviv", "/v1/aviv/last", ("aviv", "value", "v")),
    ],
    2: [  # 수
        ("puell_multiple", "/v1/puell-multiple/last", ("puellMultiple", "puell_multiple", "value", "v")),
        ("investor_price", "/v1/investor-price/last", ("investorPrice", "investor_price", "value", "v")),
        ("terminal_price", "/v1/terminal-price/last", ("terminalPrice", "terminal_price", "value", "v")),
    ],
    3: [  # 목
        ("thermo_price", "/v1/thermo-price/last", ("thermoPrice", "thermo_price", "value", "v")),
        ("cdd_90dma", "/v1/cdd-90dma/last", ("cdd90dma", "cdd_90dma", "value", "v")),
        ("vdd_multiple", "/v1/vdd-multiple/last", ("vddMultiple", "vdd_multiple", "value", "v")),
    ],
    4: [  # 금
        ("hashrate", "/v1/hashrate/last", ("hashrate", "value", "v")),
        ("hashprice", "/v1/hashprice/last", ("hashprice", "value", "v")),
        ("hashribbons", "/v1/hashribbons/last", ("hashribbons", "value", "v")),
    ],
    5: [  # 토
        ("difficulty_btc", "/v1/difficulty-BTC/last", ("difficulty", "difficultyBTC", "value", "v")),
        ("nvts", "/v1/nvts/last", ("nvts", "value", "v")),
        ("supply_adjusted_cdd", "/v1/supply-adjusted-cdd/last", ("supplyAdjustedCdd", "supply_adjusted_cdd", "value", "v")),
    ],
    6: [  # 일
        ("funding_rate", "/v1/funding-rate/last", ("fundingRate", "funding_rate", "value", "v")),
        ("open_interest_futures", "/v1/open-interest-futures/last", ("openInterest", "open_interest_futures", "value", "v")),
        ("btc_liquidations_1d", "/v1/btc-liquidations-1d/last", ("liquidations", "value", "v")),
    ],
}


def _to_float(val: Any, allow_negative: bool = False) -> Optional[float]:
    try:
        if val is None or val == "":
            return None
        f = float(val)
        if allow_negative:
            return f
        return f if f > 0 else None
    except (TypeError, ValueError):
        return None


def _build_url(path: str) -> str:
    url = BASE_URL + path
    if API_KEY:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}token={urllib.parse.quote(API_KEY, safe='')}"
    return url


def _fetch_json(path: str) -> Any:
    try:
        req = urllib.request.Request(
            _build_url(path),
            headers={"User-Agent": "ai-trade-bot-onchain-updater/2.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:250]
        except Exception:
            pass
        print(f"[WARN] {path} -> HTTP {exc.code}: {body}")
        return None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        print(f"[WARN] {path} -> 요청 실패: {exc}")
        return None


def _extract_last(
    payload: Any,
    val_keys: Tuple[str, ...],
    allow_negative: bool = False,
) -> Tuple[str, Optional[float]]:
    if payload is None:
        return "", None
    row: Any = payload
    if isinstance(payload, dict) and isinstance(payload.get("data"), list) and payload["data"]:
        row = payload["data"][-1]
    elif isinstance(payload, list) and payload:
        row = payload[-1]

    d = ""
    v: Optional[float] = None
    if isinstance(row, dict):
        for dk in ("d", "date", "t", "timestamp"):
            if row.get(dk):
                d = str(row[dk])[:10]
                break
        for vk in val_keys:
            if vk in row:
                v = _to_float(row[vk], allow_negative=allow_negative)
                if v is not None:
                    break
        if v is None:
            for k, raw_v in row.items():
                if k in ("d", "date", "t", "timestamp", "unixTs"):
                    continue
                cand = _to_float(raw_v, allow_negative=allow_negative)
                if cand is not None:
                    v = cand
                    break
    elif isinstance(row, (list, tuple)) and len(row) >= 2:
        d = str(row[0])[:10]
        v = _to_float(row[1], allow_negative=allow_negative)
    return d, v


def _load_existing(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def main() -> int:
    existing = _load_existing(OUTPUT_PATH)
    now_utc = datetime.now(timezone.utc)
    weekday = now_utc.weekday()

    metrics_store: Dict[str, dict] = {}
    prev_metrics = existing.get("metrics")
    if isinstance(prev_metrics, dict):
        for k, v in prev_metrics.items():
            if isinstance(v, dict):
                metrics_store[k] = dict(v)

    rotation_specs = ROTATION_BY_WEEKDAY.get(weekday, [])
    all_specs = CORE_METRICS + rotation_specs
    allow_neg_keys = {"mvrv_zscore", "funding_rate"}

    fetched_map: Dict[str, Tuple[str, Optional[float]]] = {}
    for key, path, val_keys in all_specs:
        raw = _fetch_json(path)
        d, val = _extract_last(raw, val_keys, allow_negative=(key in allow_neg_keys))
        fetched_map[key] = (d, val)
        if val is not None:
            metrics_store[key] = {
                "date": d or now_utc.strftime("%Y-%m-%d"),
                "value": round(val, 6),
            }
            print(f"[INFO] {key}: date={d} value={val}")
        else:
            prev_entry = metrics_store.get(key)
            print(f"[INFO] {key}: 수신 실패 (기존 값 유지: {prev_entry})")

    rp_date, rp_val = fetched_map.get("realized_price", ("", None))
    dc_date, dc_val = fetched_map.get("delta_cap", ("", None))
    _, sp_val = fetched_map.get("supply_current", ("", None))

    if rp_val is None:
        rp_val = _to_float(existing.get("realized_price"))
        if rp_val is None:
            print("[WARN] realized_price를 받지 못했습니다.")
            return 1

    if dc_val is not None and sp_val is not None and sp_val > 0:
        delta_price = round(dc_val / sp_val, 2)
        note = "delta_cap / supply_current"
        metrics_store["delta_price"] = {
            "date": dc_date or rp_date or now_utc.strftime("%Y-%m-%d"),
            "value": delta_price,
        }
    else:
        delta_price = _to_float(existing.get("delta_price"))
        note = "kept previous delta_price (missing delta_cap or supply)"

    result = {
        "schema_version": 2,
        "updated_date": rp_date or dc_date or existing.get("updated_date") or now_utc.strftime("%Y-%m-%d"),
        "fetched_at_utc": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_rotation_weekday": weekday,
        "realized_price": round(rp_val, 2),
        "delta_price": delta_price,
        "source": "bgeometrics",
        "note": note,
        "disclaimer": "장기 참고 지표이며 단기 타점·수익을 보장하지 않습니다.",
        "metrics": metrics_store,
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(
        f"[OK] {OUTPUT_PATH} 저장 완료: "
        f"date={result['updated_date']}, RP=${result['realized_price']}, "
        f"DP=${result['delta_price']}, metrics={len(metrics_store)}종 (weekday={weekday})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

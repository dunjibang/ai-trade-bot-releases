# -*- coding: utf-8 -*-
"""
GitHub Actions에서 하루 1회 실행해 btc_onchain.json을 갱신하는 스크립트.

필수 환경변수(GitHub Secrets):
  - BGEOMETRICS_API_KEY: BGeometrics(api.bgeometrics.com) API 토큰 (?token= 방식)

조회 엔드포인트 (무료 플랜 지원, 하루 총 3회 호출 / 일 15회 제한 내):
  1. /v1/realized-price/last  → Realized Price (실현가)
  2. /v1/delta-cap/last       → Delta Cap (실현 시총 - 전체 역사 평균 시총)
  3. /v1/supply-current/last  → 현재 유통량 (BTC)
  → Delta Price = Delta Cap / Supply Current
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, Optional, Tuple


BASE_URL = os.environ.get("BGEOMETRICS_BASE_URL", "https://api.bgeometrics.com").rstrip("/")
OUTPUT_PATH = os.environ.get("OUTPUT_JSON_PATH", "btc_onchain.json")
API_KEY = os.environ.get("BGEOMETRICS_API_KEY", "").strip()


def _to_float(val: Any) -> Optional[float]:
    try:
        if val is None or val == "":
            return None
        f = float(val)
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
    req = urllib.request.Request(
        _build_url(path),
        headers={"User-Agent": "ai-trade-bot-onchain-updater/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_last(payload: Any, val_keys: Tuple[str, ...]) -> Tuple[str, Optional[float]]:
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
                v = _to_float(row[vk])
                if v is not None:
                    break
        # 키 이름이 다를 경우 첫 번째 양수 숫자 필드를 보조로 사용
        if v is None:
            for k, raw_v in row.items():
                if k in ("d", "date", "t", "timestamp", "unixTs"):
                    continue
                cand = _to_float(raw_v)
                if cand is not None:
                    v = cand
                    break
    elif isinstance(row, (list, tuple)) and len(row) >= 2:
        d = str(row[0])[:10]
        v = _to_float(row[1])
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

    try:
        rp_raw = _fetch_json("/v1/realized-price/last")
        dc_raw = _fetch_json("/v1/delta-cap/last")
        sp_raw = _fetch_json("/v1/supply-current/last")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:300]
        except Exception:
            pass
        print(f"[WARN] HTTP {exc.code} 오류: {body}")
        return 0 if existing else 1
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        print(f"[WARN] API 조회 실패: {exc}")
        return 0 if existing else 1

    rp_date, rp_val = _extract_last(rp_raw, ("realizedPrice", "realized_price", "value", "v"))
    dc_date, dc_val = _extract_last(dc_raw, ("deltaCap", "delta_cap", "value", "v"))
    _, sp_val = _extract_last(sp_raw, ("supplyCurrent", "supply_current", "supply", "value", "v"))

    if not rp_val:
        print(f"[WARN] realized_price 파싱 실패: {str(rp_raw)[:250]}")
        return 0 if existing else 1

    delta_price: Optional[float] = None
    note = "delta_cap / supply_current"
    if dc_val and sp_val:
        delta_price = round(dc_val / sp_val, 2)
    else:
        print(f"[WARN] delta_cap={dc_val}, supply={sp_val} -> 이전 delta_price 유지")
        delta_price = _to_float(existing.get("delta_price"))
        note = "kept previous delta_price"

    result = {
        "updated_date": rp_date or dc_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "realized_price": round(rp_val, 2),
        "delta_price": delta_price,
        "source": "bgeometrics",
        "note": note,
        "disclaimer": "장기 참고 지표이며 단기 타점·수익을 보장하지 않습니다.",
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(
        f"[OK] {OUTPUT_PATH} 저장 완료: "
        f"date={result['updated_date']}, RP=${result['realized_price']}, "
        f"DP=${result['delta_price']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

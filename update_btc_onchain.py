# -*- coding: utf-8 -*-
"""
GitHub Actions에서 하루 1회 실행해 btc_onchain.json을 갱신하는 스크립트.

필수 환경변수(GitHub Secrets):
  - BGEOMETRICS_API_KEY: BGeometrics(api.bgeometrics.com) API 토큰 (?token= 방식)

선택 환경변수:
  - BGEOMETRICS_BASE_URL: 기본 "https://api.bgeometrics.com"
  - REALIZED_PRICE_PATH:  기본 "/v1/realized-price"
  - OUTPUT_JSON_PATH:     기본 "btc_onchain.json"

동작:
  1. Realized Price 일간 히스토리/최신값 조회 (?token= 인증)
  2. Delta Realized Price 계산:
       - 응답에 일간 시계열(100일 이상)이 있으면: Realized Price - AVG(Realized Price)
       - 단일 최신값만 오면: 기존 btc_onchain.json의 delta_price를 보존
  3. 실패 시 기존 JSON을 덮어쓰지 않고 원인 로그만 출력
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any, List, Optional, Tuple


BASE_URL = os.environ.get("BGEOMETRICS_BASE_URL", "https://api.bgeometrics.com").rstrip("/")
REALIZED_PATH = os.environ.get("REALIZED_PRICE_PATH", "/v1/realized-price")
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


def _extract_series(payload: Any) -> List[Tuple[str, float]]:
    items: Any = payload
    if isinstance(payload, dict):
        if isinstance(payload.get("data"), list):
            items = payload["data"]
        else:
            items = [payload]

    if not isinstance(items, list):
        return []

    out: List[Tuple[str, float]] = []
    date_keys = ("d", "date", "t", "timestamp")
    val_keys = ("realizedPrice", "realized_price", "value", "v", "price")

    for row in items:
        d = ""
        v: Optional[float] = None
        if isinstance(row, dict):
            for dk in date_keys:
                if row.get(dk):
                    d = str(row[dk])[:10]
                    break
            for vk in val_keys:
                if vk in row:
                    v = _to_float(row[vk])
                    if v is not None:
                        break
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            d = str(row[0])[:10]
            v = _to_float(row[1])
        if v is not None:
            out.append((d, v))
    return out


def _load_existing(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _build_url(base_url: str, path: str, token: str) -> str:
    url = base_url + path
    if token:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}token={urllib.parse.quote(token, safe='')}"
    return url


def main() -> int:
    existing = _load_existing(OUTPUT_PATH)
    safe_url = BASE_URL + REALIZED_PATH
    full_url = _build_url(BASE_URL, REALIZED_PATH, API_KEY)
    headers = {"User-Agent": "ai-trade-bot-onchain-updater/1.0"}

    try:
        req = urllib.request.Request(full_url, headers=headers)
        with urllib.request.urlopen(req, timeout=20) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="ignore")[:300]
        except Exception:
            pass
        print(f"[WARN] HTTP {exc.code} 오류 ({safe_url}): {body}")
        if existing:
            print("[INFO] 기존 btc_onchain.json을 그대로 유지합니다.")
            return 0
        return 1
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as exc:
        print(f"[WARN] API 조회 실패 ({safe_url}): {exc}")
        if existing:
            print("[INFO] 기존 btc_onchain.json을 그대로 유지합니다.")
            return 0
        return 1

    series = _extract_series(payload)
    if not series:
        print(f"[WARN] 응답에서 realized_price를 파싱하지 못했습니다: {str(payload)[:250]}")
        return 0 if existing else 1

    last_date, last_rp = series[-1]
    if len(series) >= 100:
        avg_rp = sum(v for _, v in series) / len(series)
        delta_price = round(max(last_rp - avg_rp, 0.0), 2)
        note = "realized_price - avg(realized_price)"
    else:
        delta_price = _to_float(existing.get("delta_price"))
        note = "single-point response; kept previous delta_price"

    result = {
        "updated_date": last_date or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "realized_price": round(last_rp, 2),
        "delta_price": delta_price,
        "source": "bgeometrics",
        "note": note,
        "disclaimer": "장기 참고 지표이며 단기 타점·수익을 보장하지 않습니다.",
    }

    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"[OK] {OUTPUT_PATH} 저장 완료: RP=${result['realized_price']}, DP={result['delta_price']}, points={len(series)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

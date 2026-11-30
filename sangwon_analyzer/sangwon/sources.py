"""데이터 수집: 상가업소, 지하철역, 승하차 인원, 카드 매출, 유동인구.

모든 입력은 API 또는 CSV 중 하나로 받는다. CSV 열 이름은 기관마다 달라서
별칭(ALIASES)으로 표준 열 이름에 맞춘다.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd
import requests

from .geo import Location, haversine_m

TIMEOUT = 20

# 표준 열 이름 → 원본에서 쓰이는 별칭(소문자 비교)
ALIASES: dict[str, list[str]] = {
    # 상가업소
    "상호명": ["상호명", "bizesnm", "가맹점명", "store_name"],
    "대분류": ["상권업종대분류명", "indslclsnm", "대분류", "업종대분류"],
    "중분류": ["상권업종중분류명", "indsmclsnm", "중분류", "업종중분류"],
    "소분류": ["상권업종소분류명", "indssclsnm", "소분류", "업종소분류"],
    "행정동": ["행정동명", "adongnm", "행정동", "dong", "adm_dong"],
    "도로명주소": ["도로명주소", "rdnmadr", "주소"],
    "층": ["층정보", "flrno", "층"],
    "위도": ["위도", "lat", "latitude", "y", "cy"],
    "경도": ["경도", "lon", "lng", "longitude", "x", "cx"],
    # 카드 매출 / 유동인구 공통 차원
    "업종": ["업종", "업종명", "업종대분류", "category", "mct_cat", "카드업종"],
    "기준년월": ["기준년월", "년월", "yyyymm", "ym", "기준월", "month"],
    "시간대": ["시간대", "time", "hour", "tm", "시간"],
    "요일": ["요일", "weekday", "day_of_week", "dow"],
    "성별": ["성별", "sex", "gender"],
    "연령대": ["연령대", "연령", "age", "age_group", "agrde"],
    "거주지": ["거주지", "고객거주지", "home", "거주시군구"],
    "매출액": ["매출액", "매출금액", "이용금액", "sale_amt", "amt", "amount", "결제금액"],
    "건수": ["건수", "매출건수", "이용건수", "sale_cnt", "cnt", "count", "결제건수"],
    "인구수": ["인구수", "유동인구", "population", "pop", "생활인구"],
    # 승하차
    "역명": ["역명", "역사명", "station", "station_name", "역"],
    "승차": ["승차", "승차인원", "승차인원수", "geton", "boarding"],
    "하차": ["하차", "하차인원", "하차인원수", "getoff", "alighting"],
}


def read_csv_any(path: str | Path) -> pd.DataFrame:
    """UTF-8/CP949 어느 쪽이든 읽는다."""
    for enc in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return pd.read_csv(path, encoding=enc, low_memory=False)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: 인코딩을 판별하지 못했습니다 (UTF-8, CP949 모두 실패)")


def standardize(df: pd.DataFrame, keys: list[str] | None = None) -> pd.DataFrame:
    """알려진 별칭 열을 표준 이름으로 바꾼다. 이미 표준 이름이면 그대로 둔다."""
    keys = keys or list(ALIASES)
    lower = {str(c).strip().lower(): c for c in df.columns}
    rename = {}
    for std in keys:
        if std in df.columns:
            continue
        for alias in ALIASES[std]:
            col = lower.get(alias.lower())
            if col is not None and col not in rename:
                rename[col] = std
                break
    return df.rename(columns=rename)


def within_radius(df: pd.DataFrame, center: Location, radius_m: float) -> pd.DataFrame:
    """위도/경도 열이 있는 표에서 반경 안의 행만 남기고 거리(m) 열을 붙인다."""
    df = df.copy()
    df["위도"] = pd.to_numeric(df["위도"], errors="coerce")
    df["경도"] = pd.to_numeric(df["경도"], errors="coerce")
    df = df.dropna(subset=["위도", "경도"])
    df["거리_m"] = haversine_m(center.lat, center.lon, df["위도"], df["경도"])
    return df[df["거리_m"] <= radius_m].sort_values("거리_m").reset_index(drop=True)


# ---------------------------------------------------------------- 상가업소
STORE_API = "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInRadius"


def fetch_stores_api(center: Location, radius_m: int, service_key: str | None = None) -> pd.DataFrame:
    """소상공인시장진흥공단 상가(상권)정보 API: 반경 내 상가업소 조회."""
    service_key = service_key or os.getenv("DATA_GO_KR_KEY")
    if not service_key:
        raise RuntimeError("공공데이터포털 인증키가 없습니다. DATA_GO_KR_KEY 환경변수 또는 --data-key 를 지정하세요.")
    rows, page = [], 1
    while True:
        r = requests.get(
            STORE_API,
            params={
                "serviceKey": service_key,
                "pageNo": page,
                "numOfRows": 1000,
                "radius": int(radius_m),
                "cx": center.lon,
                "cy": center.lat,
                "type": "json",
            },
            timeout=TIMEOUT,
        )
        r.raise_for_status()
        try:
            data = r.json()
        except ValueError as e:
            raise RuntimeError(f"상가정보 API 응답이 JSON이 아닙니다: {r.text[:200]}") from e
        header = data.get("header", {})
        if header.get("resultCode") not in (None, "00"):
            if header.get("resultCode") == "03":  # 데이터 없음
                break
            raise RuntimeError(f"상가정보 API 오류: {header}")
        body = data.get("body", {})
        items = body.get("items", [])
        if isinstance(items, dict):
            items = items.get("item", [])
        rows.extend(items)
        total = int(body.get("totalCount", 0) or 0)
        if not items or len(rows) >= total:
            break
        page += 1
    df = standardize(pd.DataFrame(rows))
    if df.empty:
        return df
    return within_radius(df, center, radius_m)


def load_stores_csv(path: str | Path, center: Location, radius_m: float) -> pd.DataFrame:
    """상가(상권)정보 파일(시도별 CSV 등)에서 반경 내 업소를 추린다."""
    df = standardize(read_csv_any(path))
    missing = {"위도", "경도", "대분류"} - set(df.columns)
    if missing:
        raise ValueError(f"{path}: 필요한 열이 없습니다 {sorted(missing)}")
    return within_radius(df, center, radius_m)


# ---------------------------------------------------------------- 지하철역
def fetch_stations_kakao(center: Location, radius_m: int, kakao_key: str | None = None) -> pd.DataFrame:
    """카카오 카테고리 검색(SW8: 지하철역)으로 반경 내 역을 찾는다."""
    kakao_key = kakao_key or os.getenv("KAKAO_REST_KEY")
    if not kakao_key:
        return pd.DataFrame(columns=["역명", "노선", "위도", "경도", "거리_m"])
    r = requests.get(
        "https://dapi.kakao.com/v2/local/search/category.json",
        params={
            "category_group_code": "SW8",
            "x": center.lon,
            "y": center.lat,
            "radius": int(radius_m),
            "sort": "distance",
        },
        headers={"Authorization": f"KakaoAK {kakao_key}"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    rows = []
    for d in r.json().get("documents", []):
        name = d.get("place_name", "")
        parts = name.split(" ", 1)
        rows.append(
            {
                "역명": parts[0],
                "노선": parts[1] if len(parts) > 1 else "",
                "위도": float(d["y"]),
                "경도": float(d["x"]),
                "거리_m": float(d.get("distance") or 0),
            }
        )
    return pd.DataFrame(rows)


def load_stations_csv(path: str | Path, center: Location, radius_m: float) -> pd.DataFrame:
    df = standardize(read_csv_any(path), ["역명", "위도", "경도"])
    if "노선" not in df.columns:
        line = next((c for c in df.columns if "노선" in str(c) or "호선" in str(c)), None)
        df["노선"] = df[line] if line else ""
    return within_radius(df, center, radius_m)


def _norm_station(name: str) -> str:
    name = re.sub(r"\(.*?\)", "", str(name)).strip()
    return name[:-1] if name.endswith("역") and len(name) > 1 else name


def load_ridership_csv(path: str | Path, station_names: list[str]) -> pd.DataFrame:
    """역별 승하차 CSV(부산교통공사·서울교통공사 등)를 표준 형태로 읽는다.

    두 가지 형태를 받는다.
      1) 긴 형태: 역명, (기준년월|일자), 승차, 하차
      2) 넓은 형태: 역명, 구분(승차/하차), 시간대별 열(05~06, 06~07 ...)
    반환: 역명, 기간, 시간대(있으면), 승차, 하차
    """
    df = standardize(read_csv_any(path), ["역명", "승차", "하차", "기준년월", "시간대"])
    if "역명" not in df.columns:
        raise ValueError(f"{path}: 역명 열을 찾지 못했습니다")
    targets = {_norm_station(s) for s in station_names}
    df["역명"] = df["역명"].map(_norm_station)
    if targets:
        df = df[df["역명"].isin(targets)]

    period_col = next(
        (c for c in df.columns if c == "기준년월" or any(k in str(c) for k in ("일자", "날짜", "년월", "date"))),
        None,
    )
    df["기간"] = df[period_col].astype(str) if period_col else "전체"

    if {"승차", "하차"} <= set(df.columns):
        for c in ("승차", "하차"):
            df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce").fillna(0)
        keep = ["역명", "기간"] + (["시간대"] if "시간대" in df.columns else []) + ["승차", "하차"]
        return df[keep].reset_index(drop=True)

    # 넓은 형태: 구분 열 + 시간대 열들
    kind_col = next((c for c in df.columns if str(c) in ("구분", "승하차", "승하차구분")), None)
    hour_cols = [c for c in df.columns if re.search(r"\d{1,2}\s*[~\-시]", str(c))]
    if not kind_col or not hour_cols:
        raise ValueError(f"{path}: 승차/하차 열 또는 (구분 + 시간대 열) 형태를 찾지 못했습니다")
    long = df.melt(id_vars=["역명", "기간", kind_col], value_vars=hour_cols, var_name="시간대", value_name="인원")
    long["인원"] = pd.to_numeric(long["인원"].astype(str).str.replace(",", ""), errors="coerce").fillna(0)
    long["구분"] = long[kind_col].astype(str).map(lambda s: "승차" if "승" in s else "하차")
    out = long.pivot_table(index=["역명", "기간", "시간대"], columns="구분", values="인원", aggfunc="sum").reset_index()
    for c in ("승차", "하차"):
        if c not in out.columns:
            out[c] = 0
    return out[["역명", "기간", "시간대", "승차", "하차"]]


# ---------------------------------------------------------------- 카드 매출 / 유동인구
def load_measure_csv(
    path: str | Path,
    measure_cols: list[str],
    center: Location | None = None,
    radius_m: float | None = None,
    dongs: list[str] | None = None,
) -> tuple[pd.DataFrame, str]:
    """카드 매출(신한카드 등) 또는 유동인구 CSV를 읽어 분석 범위로 자른다.

    범위 판정 순서: 위도/경도 열이 있으면 반경으로 자르고, 없고 행정동 열이 있으면
    반경 안 상가의 행정동으로 자르며, 둘 다 없으면 파일 전체를 해당 상권으로 본다.
    반환: (표, 범위 설명)
    """
    df = standardize(read_csv_any(path))
    if not any(m in df.columns for m in measure_cols):
        raise ValueError(f"{path}: 측정값 열({', '.join(measure_cols)})을 찾지 못했습니다")
    for m in measure_cols:
        if m in df.columns:
            df[m] = pd.to_numeric(df[m].astype(str).str.replace(",", ""), errors="coerce").fillna(0)

    if center is not None and {"위도", "경도"} <= set(df.columns):
        df = within_radius(df, center, radius_m)
        scope = f"좌표 기준 반경 {int(radius_m)}m 이내 행만 사용"
    elif dongs and "행정동" in df.columns:
        df = df[df["행정동"].astype(str).isin(dongs)]
        scope = f"반경 내 행정동({', '.join(dongs)}) 합계 — 반경보다 넓은 범위"
    else:
        scope = "파일 전체를 분석 범위로 간주 (범위 정보 없음)"
    return df.reset_index(drop=True), scope

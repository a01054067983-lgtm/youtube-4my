"""좌표 계산과 지명 → 좌표 변환(지오코딩)."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass

import requests

EARTH_RADIUS_M = 6_371_000
TIMEOUT = 15


@dataclass
class Location:
    name: str
    lat: float
    lon: float
    address: str = ""
    source: str = ""


def haversine_m(lat1: float, lon1: float, lat2, lon2):
    """두 지점 사이 거리(m). lat2/lon2 는 숫자 또는 pandas Series."""
    import numpy as np

    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = p2 - p1
    dl = np.radians(lon2) - np.radians(lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def circle_area_km2(radius_m: float) -> float:
    return math.pi * (radius_m / 1000) ** 2


def geocode(place: str, kakao_key: str | None = None) -> Location:
    """지명/주소를 좌표로 바꾼다. 카카오 키가 있으면 카카오, 없으면 OpenStreetMap."""
    kakao_key = kakao_key or os.getenv("KAKAO_REST_KEY")
    if kakao_key:
        loc = _geocode_kakao(place, kakao_key)
        if loc:
            return loc
    loc = _geocode_nominatim(place)
    if loc:
        return loc
    raise LookupError(
        f"'{place}' 의 좌표를 찾지 못했습니다. --lat/--lon 으로 직접 입력하세요."
    )


def _geocode_kakao(place: str, key: str) -> Location | None:
    headers = {"Authorization": f"KakaoAK {key}"}
    r = requests.get(
        "https://dapi.kakao.com/v2/local/search/keyword.json",
        params={"query": place, "size": 1},
        headers=headers,
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    docs = r.json().get("documents", [])
    if not docs:
        return None
    d = docs[0]
    return Location(
        name=d.get("place_name", place),
        lat=float(d["y"]),
        lon=float(d["x"]),
        address=d.get("road_address_name") or d.get("address_name", ""),
        source="카카오 로컬 API",
    )


def _geocode_nominatim(place: str) -> Location | None:
    r = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": place, "format": "json", "limit": 1, "countrycodes": "kr"},
        headers={"User-Agent": "sangwon-analyzer/1.0"},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    rows = r.json()
    if not rows:
        return None
    d = rows[0]
    return Location(
        name=place,
        lat=float(d["lat"]),
        lon=float(d["lon"]),
        address=d.get("display_name", ""),
        source="OpenStreetMap Nominatim",
    )

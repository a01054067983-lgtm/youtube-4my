"""명령행 실행: python -m sangwon --place "부전역" --radius 300 ..."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from . import sources
from .analysis import Result, analyze
from .geo import Location, geocode
from .report import build_report


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="sangwon",
        description="지역(지명·주소·좌표)을 입력하면 반경 내 유동인구와 상권을 분석해 보고서를 만듭니다.",
    )
    loc = p.add_argument_group("위치")
    loc.add_argument("--place", required=True, help="지명 또는 주소 (예: 부전역, 부산진구 중앙대로 783)")
    loc.add_argument("--lat", type=float, help="위도 (지정하면 지오코딩 생략)")
    loc.add_argument("--lon", type=float, help="경도")
    loc.add_argument("--radius", type=int, default=300, help="반경(m), 기본 300")

    src = p.add_argument_group("데이터")
    src.add_argument("--stores-csv", help="상가(상권)정보 CSV. 없으면 공공데이터 API 사용")
    src.add_argument("--stations-csv", help="지하철역 좌표 CSV(역명, 위도, 경도). 없으면 카카오 API 사용")
    src.add_argument("--ridership-csv", help="역별 승하차 인원 CSV (부산교통공사 등)")
    src.add_argument("--floating-csv", help="유동인구 CSV (시간대/요일/성별/연령대, 인구수)")
    src.add_argument("--card-csv", help="카드 매출 CSV (신한카드 등: 업종, 시간대, 요일, 성별, 연령대, 매출액, 건수)")
    src.add_argument("--issues", help="상권 변화·이슈 텍스트 파일 (한 줄에 하나)")

    key = p.add_argument_group("API 키 (환경변수로도 지정 가능)")
    key.add_argument("--data-key", help="공공데이터포털 인증키 (DATA_GO_KR_KEY)")
    key.add_argument("--kakao-key", help="카카오 REST API 키 (KAKAO_REST_KEY)")

    p.add_argument("--out", default="output", help="결과 폴더 (기본 output)")
    return p.parse_args(argv)


def run(args: argparse.Namespace) -> dict[str, Path]:
    cites: list[str] = []

    # 1) 위치
    if args.lat is not None and args.lon is not None:
        center = Location(args.place, args.lat, args.lon, source="직접 입력")
    else:
        print(f"[1/5] '{args.place}' 좌표 찾는 중...")
        center = geocode(args.place, args.kakao_key)
    print(f"      → {center.name} ({center.lat:.6f}, {center.lon:.6f}) · {center.source}")

    # 2) 상가업소
    print(f"[2/5] 반경 {args.radius}m 상가업소 수집...")
    if args.stores_csv:
        stores = sources.load_stores_csv(args.stores_csv, center, args.radius)
        cites.append(f"상가업소: {Path(args.stores_csv).name} (소상공인시장진흥공단 상가(상권)정보 형식)")
    else:
        stores = sources.fetch_stores_api(center, args.radius, args.data_key)
        cites.append("상가업소: 소상공인시장진흥공단 상가(상권)정보 API (data.go.kr)")
    print(f"      → {len(stores):,}개")

    # 3) 지하철역 + 승하차
    print("[3/5] 지하철역·유동인구...")
    if args.stations_csv:
        stations = sources.load_stations_csv(args.stations_csv, center, args.radius)
        cites.append(f"지하철역 좌표: {Path(args.stations_csv).name}")
    else:
        stations = sources.fetch_stations_kakao(center, args.radius, args.kakao_key)
        if not stations.empty:
            cites.append("지하철역: 카카오 로컬 API (카테고리 SW8)")
    ridership = None
    if args.ridership_csv:
        ridership = sources.load_ridership_csv(args.ridership_csv, stations["역명"].tolist() if not stations.empty else [])
        cites.append(f"승하차 인원: {Path(args.ridership_csv).name}")
        if ridership.empty:
            print("      ! 승하차 파일에 반경 내 역 이름과 일치하는 행이 없습니다")
    dongs = stores["행정동"].dropna().astype(str).unique().tolist() if "행정동" in stores.columns else []
    floating, f_scope = None, ""
    if args.floating_csv:
        floating, f_scope = sources.load_measure_csv(args.floating_csv, ["인구수"], center, args.radius, dongs)
        cites.append(f"유동인구: {Path(args.floating_csv).name}")
    print(f"      → 역 {len(stations)}곳")

    # 4) 카드 매출
    card, c_scope = None, ""
    if args.card_csv:
        print("[4/5] 카드 매출 집계...")
        card, c_scope = sources.load_measure_csv(args.card_csv, ["매출액", "건수"], center, args.radius, dongs)
        cites.append(f"카드 매출: {Path(args.card_csv).name} — {c_scope}")
    else:
        print("[4/5] 카드 매출 파일 없음 — 해당 항목은 비워 둡니다")

    issues = []
    if args.issues:
        issues = [ln.strip() for ln in Path(args.issues).read_text(encoding="utf-8").splitlines() if ln.strip()]

    # 5) 분석 + 보고서
    print("[5/5] 분석 및 보고서 작성...")
    res = Result(center, args.radius, stores, stations, ridership, card, c_scope, floating, f_scope, issues)
    analyze(res)
    cites.append(f"좌표: {center.source or '직접 입력'}")
    res.overview["출처"] = cites
    paths = build_report(res, args.out)
    for k, v in paths.items():
        print(f"      {k}: {v}")
    return paths


def use_utf8_output() -> None:
    """Windows 에서 출력이 파일·파이프로 갈 때 기본 인코딩(cp1252 등)이 한글을 못 쓰는 문제를 막는다."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None) -> int:
    use_utf8_output()
    args = parse_args(argv)
    try:
        run(args)
    except Exception as e:  # 사용자에게 한 줄로 알려준다
        print(f"오류: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

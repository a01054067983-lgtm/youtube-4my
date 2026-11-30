from pathlib import Path

import pandas as pd
import pytest

from sangwon import sources
from sangwon.cli import main
from sangwon.geo import Location, haversine_m

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"
CENTER = Location("부전역", 35.16275, 129.05920)


@pytest.fixture(scope="session", autouse=True)
def samples():
    if not (SAMPLES / "card_sample.csv").exists():
        import runpy

        runpy.run_path(str(SAMPLES / "make_samples.py"))


def test_haversine_one_degree_lat():
    assert abs(haversine_m(35.0, 129.0, 36.0, 129.0) - 111_195) < 50


def test_stores_csv_radius_filter():
    st = sources.load_stores_csv(SAMPLES / "stores_sample.csv", CENTER, 300)
    assert len(st) > 0
    assert st["거리_m"].max() <= 300
    assert {"대분류", "위도", "경도"} <= set(st.columns)


def test_full_report(tmp_path):
    code = main([
        "--place", "부전역", "--lat", "35.16275", "--lon", "129.05920", "--radius", "300",
        "--stores-csv", str(SAMPLES / "stores_sample.csv"),
        "--stations-csv", str(SAMPLES / "stations_sample.csv"),
        "--ridership-csv", str(SAMPLES / "ridership_sample.csv"),
        "--card-csv", str(SAMPLES / "card_sample.csv"),
        "--issues", str(SAMPLES / "issues_sample.txt"),
        "--out", str(tmp_path),
    ])
    assert code == 0
    md = (tmp_path / "report.md").read_text(encoding="utf-8")
    for heading in ["## 요약", "## 분석 개요", "## 입지 및 유동인구 특성", "## 업종 구성",
                    "## 카드 매출 분석", "## 상권 변화 및 이슈", "## SWOT", "## 데이터 출처"]:
        assert heading in md
    assert "일평균" in md and "객단가" in md
    assert (tmp_path / "report.html").stat().st_size > 10_000
    assert len(list((tmp_path / "images").glob("*.png"))) >= 5


def test_report_without_card_data(tmp_path):
    code = main([
        "--place", "부전역", "--lat", "35.16275", "--lon", "129.05920",
        "--stores-csv", str(SAMPLES / "stores_sample.csv"), "--stations-csv", str(SAMPLES / "stations_sample.csv"),
        "--out", str(tmp_path),
    ])
    assert code == 0
    assert "카드 매출 데이터(--card-csv)가 입력되지 않았습니다" in (tmp_path / "report.md").read_text(encoding="utf-8")


def test_store_api_parsing(monkeypatch):
    payload = {
        "header": {"resultCode": "00"},
        "body": {"totalCount": 2, "items": [
            {"bizesNm": "가", "indsLclsNm": "음식", "indsMclsNm": "한식", "adongNm": "부전1동", "lat": 35.1630, "lon": 129.0593},
            {"bizesNm": "나", "indsLclsNm": "소매", "indsMclsNm": "식료품", "adongNm": "부전1동", "lat": 35.1700, "lon": 129.0700},
        ]},
    }

    class Resp:
        text = ""

        def raise_for_status(self):
            pass

        def json(self):
            return payload

    monkeypatch.setattr(sources.requests, "get", lambda *a, **k: Resp())
    df = sources.fetch_stores_api(CENTER, 300, service_key="dummy")
    assert df["상호명"].tolist() == ["가"]  # 두 번째는 반경 밖
    assert df.loc[0, "대분류"] == "음식"


def test_ridership_wide_format(tmp_path):
    wide = pd.DataFrame({
        "역명": ["부전", "부전", "서면"], "년월": ["202501"] * 3, "구분": ["승차", "하차", "승차"],
        "07시~08시": ["1,000", "900", "5,000"], "08시~09시": [2000, 1800, 7000],
    })
    path = tmp_path / "wide.csv"
    wide.to_csv(path, index=False, encoding="cp949")
    rd = sources.load_ridership_csv(path, ["부전역"])
    assert set(rd["역명"]) == {"부전"}
    assert rd["승차"].sum() == 3000 and rd["하차"].sum() == 2700


def test_card_filtered_by_dong(tmp_path):
    df = pd.DataFrame({"행정동": ["부전1동", "서면동"], "업종": ["한식", "한식"], "매출금액": [100, 999]})
    path = tmp_path / "card.csv"
    df.to_csv(path, index=False)
    out, scope = sources.load_measure_csv(path, ["매출액", "건수"], CENTER, 300, ["부전1동"])
    assert out["매출액"].sum() == 100
    assert "행정동" in scope

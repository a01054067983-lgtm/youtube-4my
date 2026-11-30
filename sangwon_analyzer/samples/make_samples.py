"""테스트용 '가상' 샘플 데이터를 만든다.

주의: 이 파일들의 수치는 무작위로 만든 가상 값이며 실제 부전역 상권 데이터가 아닙니다.
프로그램 동작 확인용으로만 쓰세요. 좌표는 부전역 부근의 근사값입니다.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
rng = np.random.default_rng(42)
LAT, LON = 35.16275, 129.05920  # 부산 1호선 부전역 근사 좌표

# 상가업소 (소상공인 상가(상권)정보 열 이름 형식)
cats = {
    "소매": (["음/식료품 소매", "섬유·의복·신발 소매", "의약·화장품 소매", "생활용품 소매"], 0.42),
    "음식": (["한식", "분식", "커피·음료", "주점", "중식"], 0.30),
    "수리·개인": (["이용·미용", "세탁", "수리"], 0.10),
    "보건의료": (["의원", "한의원"], 0.07),
    "부동산": (["부동산 중개"], 0.05),
    "교육": (["학원"], 0.03),
    "숙박": (["여관·모텔"], 0.03),
}
n = 650
majors = rng.choice(list(cats), size=n, p=[v[1] for v in cats.values()])
r = 400 * np.sqrt(rng.random(n))
th = rng.random(n) * 2 * np.pi
stores = pd.DataFrame(
    {
        "상호명": [f"가상상점{i:04d}" for i in range(n)],
        "상권업종대분류명": majors,
        "상권업종중분류명": [rng.choice(cats[m][0]) for m in majors],
        "행정동명": np.where(r * np.sin(th) > 0, "부전1동", "부전2동"),
        "층정보": rng.choice(["1", "2", "3", "지하1", ""], size=n, p=[0.6, 0.2, 0.08, 0.04, 0.08]),
        "위도": LAT + r * np.sin(th) / 110_540,
        "경도": LON + r * np.cos(th) / (111_320 * np.cos(np.radians(LAT))),
    }
)
stores.to_csv(HERE / "stores_sample.csv", index=False, encoding="utf-8-sig")

pd.DataFrame(
    {"역명": ["부전", "부전", "서면"], "노선": ["1호선", "동해선", "1·2호선"],
     "위도": [35.16275, 35.16490, 35.15780], "경도": [129.05920, 129.06160, 129.05970]}
).to_csv(HERE / "stations_sample.csv", index=False, encoding="utf-8-sig")

# 역별 승하차 (긴 형태)
hours = [f"{h:02d}~{h + 1:02d}" for h in range(5, 24)]
shape = np.array([0.2, 0.9, 1.6, 1.1, 0.8, 0.9, 1.0, 1.0, 1.0, 1.0, 1.1, 1.2, 1.4, 1.3, 1.0, 0.8, 0.6, 0.4, 0.2])
rows = []
for ym in [f"2025{m:02d}" for m in range(1, 13)]:
    for st, base in (("부전", 900), ("서면", 2500)):
        for h, s in zip(hours, shape):
            on = int(base * s * 30 * rng.uniform(0.9, 1.1))
            rows.append({"역명": st, "기준년월": ym, "시간대": h, "승차": on, "하차": int(on * rng.uniform(0.9, 1.1))})
pd.DataFrame(rows).to_csv(HERE / "ridership_sample.csv", index=False, encoding="utf-8-sig")

# 카드 매출 (신한카드 데이터 형태를 가정한 긴 형태, 가상 값)
ind = ["식료품", "음식점", "의류잡화", "보건의료", "생활서비스", "카페"]
ind_w = np.array([0.38, 0.24, 0.12, 0.12, 0.08, 0.06])
times = ["06~11시", "11~14시", "14~17시", "17~21시", "21~24시", "00~06시"]
time_w = np.array([0.22, 0.30, 0.26, 0.17, 0.04, 0.01])
days = ["월", "화", "수", "목", "금", "토", "일"]
day_w = np.array([0.13, 0.13, 0.13, 0.13, 0.15, 0.18, 0.15])
ages = ["20대", "30대", "40대", "50대", "60대 이상"]
age_w = np.array([0.08, 0.12, 0.18, 0.27, 0.35])
rows = []
months = [f"{y}{m:02d}" for y in (2024, 2025) for m in range(1, 13)]
for ym in months:
    for _ in range(250):
        i = rng.choice(len(ind), p=ind_w)
        cnt = int(rng.integers(20, 200))
        rows.append({
            "기준년월": ym, "업종": ind[i], "시간대": rng.choice(times, p=time_w), "요일": rng.choice(days, p=day_w),
            "성별": rng.choice(["여", "남"], p=[0.6, 0.4]), "연령대": rng.choice(ages, p=age_w),
            "매출액": int(cnt * rng.uniform(15_000, 35_000)), "건수": cnt,
        })
pd.DataFrame(rows).to_csv(HERE / "card_sample.csv", index=False, encoding="utf-8-sig")

(HERE / "issues_sample.txt").write_text(
    "부전~마산 복선전철 부분개통 계획(2027년 4월, 부전~사상 구간)\n"
    "부전역 복합환승센터 건립 용역 발주 계획(2027년 1월)\n"
    "부산형 급행철도(BuTX) 부전역 경유 계획(2030년)\n",
    encoding="utf-8",
)
print("샘플(가상) 데이터 생성 완료:", HERE)

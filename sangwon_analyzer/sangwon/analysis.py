"""수집한 데이터를 보고서 항목별 지표로 집계한다."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field

import pandas as pd

from .geo import Location, circle_area_km2

DIMENSIONS = ["업종", "시간대", "요일", "성별", "연령대", "거주지"]
WEEKDAY_ORDER = ["월", "화", "수", "목", "금", "토", "일"]


@dataclass
class Result:
    center: Location
    radius_m: int
    stores: pd.DataFrame
    stations: pd.DataFrame
    ridership: pd.DataFrame | None = None
    card: pd.DataFrame | None = None
    card_scope: str = ""
    floating: pd.DataFrame | None = None
    floating_scope: str = ""
    issues: list[str] = field(default_factory=list)
    # 계산 결과
    overview: dict = field(default_factory=dict)
    industry: dict = field(default_factory=dict)
    traffic: dict = field(default_factory=dict)
    sales: dict = field(default_factory=dict)
    swot: dict = field(default_factory=dict)
    summary: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- helpers
def _share(s: pd.Series) -> pd.DataFrame:
    s = s.sort_values(ascending=False)
    total = s.sum()
    return pd.DataFrame({"값": s, "비중(%)": (s / total * 100).round(1) if total else 0})


def _days_in_period(p: str) -> int:
    digits = re.sub(r"\D", "", str(p))
    if len(digits) >= 8:  # 일자
        return 1
    if len(digits) == 6:  # 년월
        y, m = int(digits[:4]), int(digits[4:])
        if 1 <= m <= 12:
            return calendar.monthrange(y, m)[1]
    return 0


def _ordered(index: pd.Index, dim: str) -> list:
    if dim == "요일":
        known = [d for d in WEEKDAY_ORDER if d in index]
        rest = [d for d in index if d not in known]
        return known + rest
    if dim in ("시간대", "연령대"):
        return sorted(index, key=lambda v: (int(m.group()) if (m := re.search(r"\d+", str(v))) else 999, str(v)))
    return list(index)


def dim_table(df: pd.DataFrame, dim: str, value: str) -> pd.DataFrame | None:
    if df is None or dim not in df.columns or value not in df.columns:
        return None
    g = df.groupby(df[dim].astype(str))[value].sum()
    if dim != "업종" and dim != "거주지":
        g = g.reindex(_ordered(g.index, dim))
        total = g.sum()
        return pd.DataFrame({"값": g, "비중(%)": (g / total * 100).round(1) if total else 0})
    return _share(g)


# ---------------------------------------------------------------- 섹션별 계산
def analyze(res: Result) -> Result:
    _overview(res)
    _industry(res)
    _traffic(res)
    _sales(res)
    _swot(res)
    _summary(res)
    return res


def _overview(res: Result) -> None:
    area = circle_area_km2(res.radius_m)
    st = res.stores
    dongs = []
    if "행정동" in st.columns:
        dongs = st["행정동"].dropna().astype(str).value_counts().index.tolist()
    res.overview = {
        "중심지": res.center.name,
        "주소": res.center.address,
        "좌표": f"{res.center.lat:.6f}, {res.center.lon:.6f}",
        "반경": f"{res.radius_m}m",
        "면적": f"{area:.2f}㎢",
        "점포 수": len(st),
        "점포 밀도": f"{len(st) / area:,.0f}개/㎢" if area else "-",
        "행정동": dongs,
        "지하철역": res.stations["역명"].tolist() if not res.stations.empty else [],
    }


def _industry(res: Result) -> None:
    st = res.stores
    if st.empty or "대분류" not in st.columns:
        res.industry = {}
        return
    major = _share(st["대분류"].fillna("미분류").value_counts())
    middle = None
    if "중분류" in st.columns:
        middle = _share(st["중분류"].fillna("미분류").value_counts()).head(15)
    shares = st["대분류"].value_counts(normalize=True)
    hhi = float((shares**2).sum())
    bands = pd.cut(
        st["거리_m"],
        bins=[0, res.radius_m / 3, res.radius_m * 2 / 3, res.radius_m + 0.01],
        labels=[
            f"0~{res.radius_m // 3}m",
            f"{res.radius_m // 3}~{res.radius_m * 2 // 3}m",
            f"{res.radius_m * 2 // 3}~{res.radius_m}m",
        ],
        include_lowest=True,
    ).value_counts().sort_index()
    ground = None
    if "층" in st.columns:
        fl = st["층"].astype(str).str.strip()
        known = fl[~fl.isin(["", "nan", "None"])]
        if len(known):
            first = known.str.extract(r"^(\d+)", expand=False)
            is_ground = first.fillna("").astype(str).str.lstrip("0").eq("1") & ~known.str.contains("지하|B", regex=True)
            ground = round(float(is_ground.mean() * 100), 1)
    res.industry = {
        "대분류": major,
        "중분류_top15": middle,
        "거리대별": bands,
        "HHI": round(hhi, 3),
        "다양성": "높음" if hhi < 0.2 else ("보통" if hhi < 0.35 else "낮음(특정 업종 집중)"),
        "1층비중": ground,
    }


def _traffic(res: Result) -> None:
    out: dict = {}
    rd = res.ridership
    if rd is not None and not rd.empty:
        rd = rd.copy()
        rd["승하차"] = rd["승차"] + rd["하차"]
        per = rd.groupby(["역명", "기간"])["승하차"].sum().reset_index()
        per["일수"] = per["기간"].map(_days_in_period)
        rows = []
        for name, g in per.groupby("역명"):
            g = g.sort_values("기간")
            days = g["일수"].sum()
            latest = g.iloc[-1]
            rows.append(
                {
                    "역명": name,
                    "기간": f"{g['기간'].iloc[0]} ~ {g['기간'].iloc[-1]}",
                    "총 승하차": int(g["승하차"].sum()),
                    "일평균 승하차": int(g["승하차"].sum() / days) if days else None,
                    "최근 기간": latest["기간"],
                    "최근 기간 일평균": int(latest["승하차"] / latest["일수"]) if latest["일수"] else None,
                }
            )
        out["역별"] = pd.DataFrame(rows).sort_values("총 승하차", ascending=False)
        if "시간대" in rd.columns:
            h = rd.groupby(rd["시간대"].astype(str))[["승차", "하차"]].sum()
            out["시간대별"] = h.reindex(_ordered(h.index, "시간대"))
        monthly = rd.groupby("기간")["승하차"].sum()
        if len(monthly) >= 2:
            out["추이"] = monthly.sort_index()
    fl = res.floating
    if fl is not None and not fl.empty:
        out["유동인구_범위"] = res.floating_scope
        out["유동인구"] = {d: t for d in ["시간대", "요일", "성별", "연령대"] if (t := dim_table(fl, d, "인구수")) is not None}
    res.traffic = out


def _sales(res: Result) -> None:
    cd = res.card
    if cd is None or cd.empty:
        res.sales = {}
        return
    out: dict = {"범위": res.card_scope}
    total = float(cd["매출액"].sum()) if "매출액" in cd.columns else None
    cnt = float(cd["건수"].sum()) if "건수" in cd.columns else None
    months = cd["기준년월"].nunique() if "기준년월" in cd.columns else None
    out["총매출"] = total
    out["총건수"] = cnt
    out["개월수"] = months
    out["월평균매출"] = total / months if total and months else None
    out["객단가"] = total / cnt if total and cnt else None
    value = "매출액" if "매출액" in cd.columns else "건수"
    out["기준값"] = value
    out["차원"] = {d: t for d in DIMENSIONS if (t := dim_table(cd, d, value)) is not None}
    if "업종" in cd.columns and "매출액" in cd.columns and "건수" in cd.columns:
        g = cd.groupby("업종")[["매출액", "건수"]].sum()
        g["객단가"] = (g["매출액"] / g["건수"].replace(0, pd.NA)).round(0)
        out["업종별_객단가"] = g.sort_values("매출액", ascending=False)
    if "기준년월" in cd.columns:
        trend = cd.groupby(cd["기준년월"].astype(str))[value].sum().sort_index()
        out["추이"] = trend
        if len(trend) >= 13:
            last = trend.index[-1]
            prev = str(int(re.sub(r"\D", "", last)[:4]) - 1) + re.sub(r"\D", "", last)[4:6]
            match = [i for i in trend.index if re.sub(r"\D", "", i)[:6] == prev]
            if match and trend[match[0]]:
                out["전년동월대비(%)"] = round((trend[last] / trend[match[0]] - 1) * 100, 1)
    res.sales = out


def _top(table: pd.DataFrame | None, n: int = 1) -> list[tuple[str, float]]:
    if table is None or table.empty:
        return []
    t = table.sort_values("값", ascending=False).head(n)
    return list(zip(t.index.astype(str), t["비중(%)"]))


def _swot(res: Result) -> None:
    """데이터에서 뽑을 수 있는 규칙 기반 SWOT 초안. 사람이 검토해야 한다."""
    s, w, o, t = [], [], [], []
    ov, ind, tr, sa = res.overview, res.industry, res.traffic, res.sales
    n_st = len(ov.get("지하철역", []))
    if n_st >= 2:
        s.append(f"반경 내 지하철역 {n_st}곳({', '.join(ov['지하철역'])}) — 환승·통과 수요")
    elif n_st == 1:
        s.append(f"역세권({ov['지하철역'][0]}) 입지")
    else:
        w.append("반경 내 지하철역 없음 — 대중교통 접근성 확인 필요")
    if ind:
        top = _top(ind["대분류"])
        if top:
            name, pct = top[0]
            if pct >= 40:
                s.append(f"{name} 업종 집적({pct}%) — 목적형 방문 수요")
                t.append(f"{name} 업종 과밀 — 신규 진입 시 경쟁 심함")
        if ind["HHI"] >= 0.35:
            w.append(f"업종 다양성 낮음(HHI {ind['HHI']}) — 특정 업종 의존")
        elif ind["HHI"] < 0.2:
            s.append(f"업종 구성이 고름(HHI {ind['HHI']}) — 복합 소비")
        dens = ov["점포 수"] / circle_area_km2(res.radius_m)
        if dens >= 3000:
            s.append(f"점포 밀도 높음({dens:,.0f}개/㎢) — 상권 활성")
            t.append("점포 밀도가 높아 임대료·경쟁 부담")
        elif dens < 800:
            w.append(f"점포 밀도 낮음({dens:,.0f}개/㎢)")
    hourly = sa.get("차원", {}).get("시간대") if sa else None
    if hourly is not None and not hourly.empty:
        peak = hourly["값"].idxmax()
        night = hourly[[bool(re.search(r"(^|\D)(1[89]|2[0-4]|0[0-5]?)(\D|$)", str(i))) for i in hourly.index]]
        night_share = float(night["비중(%)"].sum()) if not night.empty else 0
        s.append(f"매출 피크 시간대: {peak}")
        if night_share < 20:
            w.append(f"저녁·야간 매출 비중 낮음({night_share:.0f}%)")
            o.append("저녁 시간대 업종(외식·주점) 보강 여지")
    age = sa.get("차원", {}).get("연령대") if sa else None
    if age is not None and not age.empty:
        a, pct = _top(age)[0]
        s.append(f"주 고객층 {a}({pct}%)")
    yoy = sa.get("전년동월대비(%)") if sa else None
    if yoy is not None:
        (o if yoy >= 0 else t).append(f"카드 매출 전년 동월 대비 {yoy:+.1f}%")
    for issue in res.issues:
        o.append(issue)
    t.append("온라인 쇼핑·배달 확대에 따른 오프라인 수요 감소 (일반 위협)")
    res.swot = {"강점 (S)": s, "약점 (W)": w, "기회 (O)": o, "위협 (T)": t}


def _summary(res: Result) -> None:
    ov, ind, tr, sa = res.overview, res.industry, res.traffic, res.sales
    lines = [f"{ov['중심지']} 반경 {ov['반경']} 안에 점포 {ov['점포 수']:,}개가 있습니다(밀도 {ov['점포 밀도']})."]
    if ind:
        tops = ", ".join(f"{n} {p}%" for n, p in _top(ind["대분류"], 3))
        lines.append(f"업종 상위 3개는 {tops}이며, 업종 다양성은 '{ind['다양성']}'입니다.")
    if "역별" in tr:
        r0 = tr["역별"].iloc[0]
        if r0["일평균 승하차"]:
            name = r0["역명"] if str(r0["역명"]).endswith("역") else f"{r0['역명']}역"
            lines.append(f"승하차가 가장 많은 역은 {name}이며 일평균 {r0['일평균 승하차']:,}명입니다({r0['기간']}).")
    if sa:
        if sa.get("월평균매출"):
            lines.append(f"카드 매출은 월평균 {sa['월평균매출'] / 1e8:,.1f}억 원입니다({sa['범위']}).")
        top = _top(sa["차원"].get("업종"))
        if top:
            lines.append(f"매출 1위 업종은 {top[0][0]}({top[0][1]}%)입니다.")
    else:
        lines.append("카드 매출 데이터가 입력되지 않아 매출 항목은 비어 있습니다.")
    res.summary = lines

"""분석 결과를 차트와 함께 HTML·Markdown 보고서로 만든다.

보고서 목차는 '부산 부전역 반경 300m 상권분석 보고서' 양식을 따른다.
"""
from __future__ import annotations

import base64
import html
import io
import math
from datetime import date
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

_THOUSANDS = FuncFormatter(lambda v, _: f"{v:,.0f}" if abs(v) >= 10 else f"{v:,.1f}")


def _unit_label(ax, unit: str, axis: str = "y") -> None:
    if axis == "y":
        ax.set_ylabel(unit, rotation=0, ha="right", va="center")
        ax.yaxis.set_major_formatter(_THOUSANDS)
    else:
        ax.set_xlabel(unit)
        ax.xaxis.set_major_formatter(_THOUSANDS)

from .analysis import Result  # noqa: E402

GREY = "#9aa3ad"
ACCENT = "#2f6fdb"
INK = "#1f2933"
KOREAN_FONTS = ["NanumGothic", "Malgun Gothic", "AppleGothic", "Noto Sans CJK KR", "Noto Sans KR", "WenQuanYi Zen Hei"]


def _setup_font() -> None:
    names = {f.name for f in font_manager.fontManager.ttflist}
    for f in KOREAN_FONTS:
        if f in names:
            plt.rcParams["font.family"] = f
            break
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GREY,
                         "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK})


# ---------------------------------------------------------------- charts
def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def chart_map(res: Result) -> bytes:
    """반경 원 + 업종별 점포 + 지하철역 위치도 (중심 기준 m 좌표)."""
    c = res.center
    kx = 111_320 * math.cos(math.radians(c.lat))
    ky = 110_540
    fig, ax = plt.subplots(figsize=(7, 7))
    st = res.stores
    if not st.empty:
        x = (st["경도"] - c.lon) * kx
        y = (st["위도"] - c.lat) * ky
        cats = st["대분류"].fillna("미분류") if "대분류" in st.columns else pd.Series(["점포"] * len(st))
        palette = plt.get_cmap("tab10")
        for i, cat in enumerate(cats.value_counts().index):
            m = cats == cat
            ax.scatter(x[m], y[m], s=10, alpha=0.75, color=palette(i % 10), label=f"{cat} ({m.sum()})")
    circle = plt.Circle((0, 0), res.radius_m, fill=False, ls="--", color=INK, lw=1)
    ax.add_patch(circle)
    ax.scatter([0], [0], marker="*", s=260, color="#d64545", zorder=5, label=f"중심: {c.name}")
    for _, s in res.stations.iterrows():
        sx, sy = (s["경도"] - c.lon) * kx, (s["위도"] - c.lat) * ky
        ax.scatter([sx], [sy], marker="s", s=140, facecolors="none", edgecolors=INK, linewidths=1.5, zorder=6)
        label = f"{s['역명']} {s.get('노선', '')}".strip()
        ax.annotate(label, (sx, sy), xytext=(9, -14), textcoords="offset points", fontsize=9,
                    bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "none", "alpha": 0.8})
    lim = res.radius_m * 1.12
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_aspect("equal")
    ax.set_xlabel("동서 거리 (m)")
    ax.set_ylabel("남북 거리 (m)")
    ax.set_title(f"{c.name} 반경 {res.radius_m}m 점포 분포", loc="left", fontsize=13)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
    return _png(fig)


def chart_bar(table: pd.DataFrame, title: str, unit: str, horizontal: bool = True, top: int = 12) -> bytes:
    t = table.head(top) if horizontal else table
    vals = t["값"].astype(float)
    if unit == "원" and vals.max() >= 1e8:
        vals, unit = vals / 1e8, "억 원"
    labels = t.index.astype(str)
    colors = [ACCENT if v == vals.max() else GREY for v in vals]
    if horizontal:
        fig, ax = plt.subplots(figsize=(7, 0.42 * len(t) + 1.2))
        ax.barh(labels[::-1], vals[::-1], color=colors[::-1])
        for i, (v, p) in enumerate(zip(vals[::-1], t["비중(%)"][::-1])):
            ax.text(v, i, f" {_fmt(v)} ({p}%)", va="center", fontsize=8, color=INK)
        _unit_label(ax, unit, "x")
        ax.margins(x=0.25)
    else:
        fig, ax = plt.subplots(figsize=(7, 3.6))
        ax.bar(labels, vals, color=colors)
        for i, (v, p) in enumerate(zip(vals, t["비중(%)"])):
            ax.text(i, v, f"{p}%", ha="center", va="bottom", fontsize=8, color=INK)
        _unit_label(ax, unit)
        plt.setp(ax.get_xticklabels(), rotation=45 if len(t) > 8 else 0, ha="right" if len(t) > 8 else "center")
    ax.set_title(title, loc="left", fontsize=12)
    return _png(fig)


def chart_lines(df: pd.DataFrame, title: str, unit: str) -> bytes:
    fig, ax = plt.subplots(figsize=(7, 3.4))
    if unit == "원" and df.max().max() >= 1e8:
        df, unit = df / 1e8, "억 원"
    shades = [ACCENT, GREY, "#5c6670"]
    for i, col in enumerate(df.columns):
        ax.plot(df.index.astype(str), df[col].astype(float), marker="o", ms=3, color=shades[i % 3], label=str(col))
    _unit_label(ax, unit)
    ax.set_title(title, loc="left", fontsize=12)
    if len(df.columns) > 1:
        ax.legend(frameon=False, fontsize=8)
    plt.setp(ax.get_xticklabels(), rotation=45 if len(df) > 8 else 0, ha="right" if len(df) > 8 else "center")
    ax.grid(axis="y", color="#e4e7eb")
    return _png(fig)


# ---------------------------------------------------------------- formatting
def _fmt(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "-"
    if isinstance(v, (int, float)):
        if abs(v) >= 1e8:
            return f"{v / 1e8:,.1f}억"
        if abs(v) >= 1e4 and float(v).is_integer():
            return f"{int(v):,}"
        return f"{v:,.0f}" if abs(v) >= 100 else f"{v:,.1f}".rstrip("0").rstrip(".")
    return str(v)


def _md_table(df: pd.DataFrame, index_name: str | None = None) -> str:
    d = df.reset_index() if index_name else df
    if index_name:
        d = d.rename(columns={d.columns[0]: index_name})
    head = "| " + " | ".join(map(str, d.columns)) + " |"
    sep = "| " + " | ".join("---" for _ in d.columns) + " |"
    rows = ["| " + " | ".join(_fmt(v) for v in r) + " |" for r in d.itertuples(index=False)]
    return "\n".join([head, sep, *rows])


def _html_table(df: pd.DataFrame, index_name: str | None = None) -> str:
    d = df.reset_index() if index_name else df
    if index_name:
        d = d.rename(columns={d.columns[0]: index_name})
    th = "".join(f"<th>{html.escape(str(c))}</th>" for c in d.columns)
    trs = "".join(
        "<tr>" + "".join(f"<td>{html.escape(_fmt(v))}</td>" for v in r) + "</tr>" for r in d.itertuples(index=False)
    )
    return f"<table><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>"


class Doc:
    """Markdown 과 HTML 을 동시에 쌓는 작은 빌더."""

    def __init__(self, img_dir: Path):
        self.md: list[str] = []
        self.html: list[str] = []
        self.img_dir = img_dir
        self.n_img = 0

    def h(self, text: str, level: int = 2):
        self.md.append(f"{'#' * level} {text}\n")
        self.html.append(f"<h{level}>{html.escape(text)}</h{level}>")

    def p(self, text: str):
        self.md.append(text + "\n")
        self.html.append(f"<p>{html.escape(text)}</p>")

    def note(self, text: str):
        self.md.append(f"> {text}\n")
        self.html.append(f"<p class='note'>{html.escape(text)}</p>")

    def bullets(self, items: list[str]):
        if not items:
            return
        self.md.append("\n".join(f"- {i}" for i in items) + "\n")
        self.html.append("<ul>" + "".join(f"<li>{html.escape(i)}</li>" for i in items) + "</ul>")

    def table(self, df: pd.DataFrame, index_name: str | None = None):
        self.md.append(_md_table(df, index_name) + "\n")
        self.html.append(_html_table(df, index_name))

    def image(self, png: bytes, alt: str):
        self.n_img += 1
        name = f"chart_{self.n_img:02d}.png"
        (self.img_dir / name).write_bytes(png)
        self.md.append(f"![{alt}](images/{name})\n")
        b64 = base64.b64encode(png).decode()
        self.html.append(f"<figure><img alt='{html.escape(alt)}' src='data:image/png;base64,{b64}'></figure>")


# ---------------------------------------------------------------- report
def build_report(res: Result, out_dir: str | Path) -> dict[str, Path]:
    _setup_font()
    out = Path(out_dir)
    img_dir = out / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    ov, ind, tr, sa = res.overview, res.industry, res.traffic, res.sales
    title = f"{ov['중심지']} 반경 {res.radius_m}m 상권분석 보고서"
    d = Doc(img_dir)

    # 요약
    d.h("요약")
    d.bullets(res.summary)

    # 1. 분석 개요
    d.h("분석 개요")
    meta = pd.DataFrame(
        {
            "항목": ["중심지", "주소", "좌표(위도, 경도)", "반경", "면적", "행정동", "반경 내 지하철역", "좌표 출처"],
            "내용": [
                ov["중심지"], ov["주소"] or "-", ov["좌표"], ov["반경"], ov["면적"],
                ", ".join(ov["행정동"]) or "-", ", ".join(ov["지하철역"]) or "없음", res.center.source or "직접 입력",
            ],
        }
    )
    d.table(meta)
    if not res.stores.empty:
        d.image(chart_map(res), "점포 분포 위치도")

    # 2. 입지 및 유동인구 특성
    d.h("입지 및 유동인구 특성")
    if not res.stations.empty:
        d.p(f"반경 {res.radius_m}m 안의 지하철역은 {len(res.stations)}곳입니다.")
        d.table(res.stations[["역명", "노선", "거리_m"]].assign(거리_m=lambda x: x["거리_m"].round(0)))
    else:
        d.p("반경 안에서 확인된 지하철역이 없습니다(카카오 키 또는 --stations-csv 필요).")
    if "역별" in tr:
        d.p("역별 승하차 인원(승차 + 하차)입니다. 환승 인원은 포함되지 않을 수 있습니다.")
        d.table(tr["역별"])
    if "시간대별" in tr:
        d.image(chart_lines(tr["시간대별"], "시간대별 승하차 인원 (반경 내 역 합계)", "명"), "시간대별 승하차")
    if "추이" in tr:
        d.image(chart_lines(tr["추이"].to_frame("승하차"), "기간별 승하차 추이", "명"), "승하차 추이")
    if "유동인구" in tr:
        d.note(f"유동인구 데이터 범위: {tr['유동인구_범위']}")
        for dim, t in tr["유동인구"].items():
            label = dim if dim.endswith("별") else f"{dim}별"
            d.image(chart_bar(t, f"{label} 유동인구", "명", horizontal=False), f"{label} 유동인구")
    if not tr:
        d.note("승하차·유동인구 데이터가 입력되지 않았습니다. --ridership-csv / --floating-csv 로 추가하세요.")

    # 3. 업종 구성
    d.h("업종 구성")
    if ind:
        extra = f", 1층 점포 비중 {ind['1층비중']}%" if ind.get("1층비중") is not None else ""
        d.p(f"점포 {ov['점포 수']:,}개, 업종 집중도(HHI) {ind['HHI']} — 다양성 {ind['다양성']}{extra}.")
        d.image(chart_bar(ind["대분류"], "업종 대분류별 점포 수", "점포 수"), "업종 대분류")
        d.table(ind["대분류"].rename(columns={"값": "점포 수"}), "대분류")
        if ind["중분류_top15"] is not None:
            d.image(chart_bar(ind["중분류_top15"], "업종 중분류 상위 15", "점포 수", top=15), "업종 중분류")
        bands = ind["거리대별"].to_frame("점포 수")
        d.p("중심에서의 거리대별 점포 수입니다.")
        d.table(bands, "거리대")
    else:
        d.note("상가업소 데이터가 없습니다.")

    # 4. 카드 매출 분석
    d.h("카드 매출 분석 (신한카드 빅데이터 기준)")
    if sa:
        d.note(f"분석 범위: {sa['범위']}")
        kpi = pd.DataFrame(
            {
                "지표": ["총 매출액(원)", "총 결제건수", "분석 개월 수", "월평균 매출액(원)", "객단가(원)", "전년 동월 대비(%)"],
                "값": [sa["총매출"], sa["총건수"], sa["개월수"], sa["월평균매출"], sa["객단가"],
                      f"{sa['전년동월대비(%)']:+.1f}" if sa.get("전년동월대비(%)") is not None else None],
            }
        ).dropna()
        d.table(kpi)
        unit = "원" if sa["기준값"] == "매출액" else "건"
        for dim, t in sa["차원"].items():
            horizontal = dim in ("업종", "거주지")
            label = dim if dim.endswith("별") else f"{dim}별"
            d.image(chart_bar(t, f"{label} {sa['기준값']}", unit, horizontal=horizontal), f"{label} 매출")
        if "업종별_객단가" in sa:
            d.table(sa["업종별_객단가"].head(15), "업종")
        if "추이" in sa:
            d.image(chart_lines(sa["추이"].to_frame(sa["기준값"]), f"월별 {sa['기준값']} 추이", unit), "매출 추이")
        d.note("전통시장 등 현금·상품권 결제 비중이 높은 업종은 카드 매출이 실제보다 작게 잡힙니다. "
               "단일 카드사 데이터는 해당 카드사 점유율 보정 여부를 확인하세요.")
    else:
        d.note("카드 매출 데이터(--card-csv)가 입력되지 않았습니다. 신한카드 등에서 받은 파일을 넣으면 "
               "업종·시간대·요일·성별·연령대별 매출이 자동으로 채워집니다.")
        d.table(pd.DataFrame({
            "분석 항목": ["업종별 매출", "객단가", "시간대", "요일", "성·연령", "거주지", "추이"],
            "필요한 열": ["업종, 매출액", "매출액, 건수", "시간대", "요일", "성별, 연령대", "거주지", "기준년월"],
        }))

    # 5. 상권 변화 및 이슈
    d.h("상권 변화 및 이슈")
    if res.issues:
        d.bullets(res.issues)
    else:
        d.note("개발 계획·교통 개통 등 이슈는 --issues 파일(한 줄에 하나)로 입력하세요.")

    # 6. SWOT
    d.h("SWOT 및 창업·투자 시사점")
    d.note("데이터 규칙으로 만든 초안입니다. 현장 조사로 검토하세요.")
    for k, items in res.swot.items():
        d.h(k, 3)
        d.bullets(items or ["(데이터로 판단할 항목 없음)"])

    # 7. 데이터 출처
    d.h("데이터 출처 및 한계")
    d.bullets(res.overview.get("출처", []))

    md = f"# {title}\n\n작성일 {date.today():%Y-%m-%d}\n\n" + "\n".join(d.md)
    md_path = out / "report.md"
    md_path.write_text(md, encoding="utf-8")
    html_path = out / "report.html"
    html_path.write_text(_html_page(title, "\n".join(d.html)), encoding="utf-8")
    stores_path = out / "stores_in_radius.csv"
    res.stores.to_csv(stores_path, index=False, encoding="utf-8-sig")
    return {"html": html_path, "markdown": md_path, "stores_csv": stores_path}


def _html_page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
:root {{ --ink:#1f2933; --muted:#5c6670; --line:#e4e7eb; --accent:#2f6fdb; --bg:#ffffff; --note:#f4f6f8; }}
@media (prefers-color-scheme: dark) {{ :root {{ --ink:#e4e7eb; --muted:#9aa3ad; --line:#3a424b; --bg:#14181c; --note:#1f252b; }} }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.65 -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", "Noto Sans KR", sans-serif; }}
main {{ max-width:860px; margin:0 auto; padding:32px 16px 64px; }}
h1 {{ font-size:26px; margin:0 0 4px; }} h2 {{ font-size:20px; margin:40px 0 12px; padding-bottom:6px; border-bottom:1px solid var(--line); }}
h3 {{ font-size:16px; margin:20px 0 6px; }} .meta {{ color:var(--muted); font-size:13px; }}
table {{ border-collapse:collapse; width:100%; margin:12px 0; font-size:14px; display:block; overflow-x:auto; }}
th, td {{ border-bottom:1px solid var(--line); padding:6px 10px; text-align:left; white-space:nowrap; }}
th {{ color:var(--muted); font-weight:600; }}
figure {{ margin:16px 0; }} img {{ max-width:100%; background:#fff; border-radius:6px; }}
.note {{ background:var(--note); border-left:3px solid var(--accent); padding:8px 12px; color:var(--muted); font-size:14px; }}
</style></head>
<body><main><h1>{html.escape(title)}</h1><p class="meta">작성일 {date.today():%Y-%m-%d}</p>
{body}
</main></body></html>"""

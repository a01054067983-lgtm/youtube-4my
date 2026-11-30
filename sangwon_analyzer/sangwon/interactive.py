"""더블클릭 실행용 대화형 모드: 질문에 답하면 보고서를 만들고 브라우저로 연다."""
from __future__ import annotations

import os
import re
import sys
import webbrowser
from pathlib import Path

from .cli import parse_args, run

KEY_FILE = "sangwon_keys.txt"
KEY_NAMES = {"DATA_GO_KR_KEY": "공공데이터포털 인증키", "KAKAO_REST_KEY": "카카오 REST API 키"}


def app_dir() -> Path:
    """실행 파일(.exe)이 있는 폴더. 파이썬으로 실행하면 현재 폴더."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path.cwd()


def load_keys(base: Path) -> None:
    """sangwon_keys.txt (KEY=값) 를 읽어 환경변수에 넣는다. 이미 있는 값은 그대로 둔다."""
    path = base / KEY_FILE
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            if v.strip() and not os.getenv(k.strip()):
                os.environ[k.strip()] = v.strip()


def save_keys(base: Path) -> None:
    lines = ["# 상권분석 프로그램 API 키 (이 파일은 다른 사람과 공유하지 마세요)"]
    lines += [f"{k}={os.getenv(k, '')}" for k in KEY_NAMES]
    (base / KEY_FILE).write_text("\n".join(lines) + "\n", encoding="utf-8")


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{prompt}{suffix}: ").strip()
    return value or default


def ask_file(prompt: str) -> str | None:
    """파일 경로를 받는다. 탐색기에서 끌어다 놓으면 붙는 따옴표를 지운다."""
    while True:
        value = ask(f"{prompt} (없으면 Enter)").strip().strip('"').strip("'")
        if not value:
            return None
        if Path(value).is_file():
            return value
        print(f"  ! 파일을 찾을 수 없습니다: {value}")


def ask_float(prompt: str) -> float | None:
    while True:
        value = ask(prompt)
        if not value:
            return None
        try:
            return float(value)
        except ValueError:
            print("  ! 숫자로 입력하세요 (예: 35.16275)")


def main() -> int:
    base = app_dir()
    load_keys(base)
    print("=" * 60)
    print(" 반경 상권·유동인구 분석기")
    print(" 질문에 답하면 보고서를 만들어 브라우저로 엽니다.")
    print(" 파일 경로는 탐색기에서 이 창으로 끌어다 놓아도 됩니다.")
    print("=" * 60)

    # API 키
    missing = [k for k in KEY_NAMES if not os.getenv(k)]
    if missing:
        print("\n[API 키] 없으면 Enter 로 건너뜁니다. 키가 없으면 아래에서 CSV 파일과 좌표를 넣어야 합니다.")
        changed = False
        for k in missing:
            v = ask(f"  {KEY_NAMES[k]}")
            if v:
                os.environ[k] = v
                changed = True
        if changed and ask("  입력한 키를 저장해 다음에도 쓸까요? (y/n)", "y").lower().startswith("y"):
            save_keys(base)
            print(f"  → {base / KEY_FILE} 에 저장했습니다")

    print("\n[지역]")
    place = ""
    while not place:
        place = ask("  분석할 지역 (지명 또는 주소, 예: 부전역)")
    radius = ask("  반경(m)", "300")
    while not radius.isdigit():
        radius = ask("  반경은 숫자로 입력하세요(m)", "300")
    lat = lon = None
    if not os.getenv("KAKAO_REST_KEY"):
        print("  카카오 키가 없으면 좌표를 직접 넣는 것이 정확합니다(지도에서 우클릭 → 좌표 복사).")
        lat = ask_float("  위도 (없으면 Enter → 인터넷 지도에서 검색)")
        if lat is not None:
            lon = ask_float("  경도")

    print("\n[데이터 파일]")
    stores = None if os.getenv("DATA_GO_KR_KEY") else ask_file("  상가(상권)정보 CSV (공공데이터 키가 없으면 필수)")
    stations = None if os.getenv("KAKAO_REST_KEY") else ask_file("  지하철역 좌표 CSV")
    ridership = ask_file("  역별 승하차 CSV")
    floating = ask_file("  유동인구 CSV")
    card = ask_file("  카드 매출 CSV (신한카드 등)")
    issues = ask_file("  상권 이슈 텍스트 파일")

    safe = re.sub(r'[\\/:*?"<>|\s]+', "_", place).strip("_") or "지역"
    out = base / "결과" / f"{safe}_{radius}m"
    argv = ["--place", place, "--radius", radius, "--out", str(out)]
    if lat is not None and lon is not None:
        argv += ["--lat", str(lat), "--lon", str(lon)]
    for flag, val in [("--stores-csv", stores), ("--stations-csv", stations), ("--ridership-csv", ridership),
                      ("--floating-csv", floating), ("--card-csv", card), ("--issues", issues)]:
        if val:
            argv += [flag, val]

    print()
    try:
        paths = run(parse_args(argv))
    except Exception as e:
        print(f"\n오류: {e}")
        return 1
    print(f"\n완료! 결과 폴더: {out}")
    try:
        webbrowser.open(paths["html"].resolve().as_uri())
    except Exception:
        pass
    return 0


def pause_and_exit(code: int) -> None:
    try:
        input("\nEnter 키를 누르면 창이 닫힙니다...")
    except EOFError:
        pass
    sys.exit(code)

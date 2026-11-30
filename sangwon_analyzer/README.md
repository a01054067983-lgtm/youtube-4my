# 반경 상권·유동인구 분석기 (sangwon)

지명이나 주소를 입력하면 반경(기본 300m) 안의 **상가업소, 지하철역 유동인구, 카드 매출**을 모아
보고서(HTML·Markdown)로 만들어 줍니다. 보고서 목차는 「부산 부전역 반경 300m 상권분석 보고서」와 같습니다.

1. 요약
2. 분석 개요 (좌표, 면적, 행정동, 역, 점포 분포 지도)
3. 입지 및 유동인구 특성 (반경 내 역, 일평균 승하차, 시간대별 승하차)
4. 업종 구성 (대·중분류 점포 수, 업종 집중도, 거리대별 분포)
5. 카드 매출 분석 (업종·시간대·요일·성별·연령대·거주지별 매출, 객단가, 추이)
6. 상권 변화 및 이슈
7. SWOT (데이터 규칙 기반 초안)
8. 데이터 출처 및 한계

## Windows 실행 파일 (sangwon.exe)

파이썬 없이 쓰려면 `sangwon.exe` 를 더블클릭하세요. 질문(지역, 반경, 파일)에 답하면 보고서를 만들어 브라우저로 엽니다.
결과는 exe 옆 `결과\지역이름_반경m` 폴더에 저장됩니다. 자세한 내용은 `사용법.txt` 를 보세요.

exe 는 GitHub Actions(`.github/workflows/build-sangwon-exe.yml`)가 Windows 에서 빌드합니다.
저장소의 Actions 탭 → 「Build sangwon Windows exe」 → 최근 실행 → Artifacts 의 `sangwon-windows` 를 내려받으세요.

## 설치 (파이썬으로 실행할 때)

```bash
pip install -r requirements.txt
```

## 빠른 실행 (가상 샘플 데이터)

`samples/` 의 데이터는 **무작위로 만든 가상 값**입니다. 동작 확인용으로만 쓰세요.

```bash
python samples/make_samples.py
```

```bash
python -m sangwon --place "부전역" --lat 35.16275 --lon 129.05920 --radius 300 --stores-csv samples/stores_sample.csv --stations-csv samples/stations_sample.csv --ridership-csv samples/ridership_sample.csv --card-csv samples/card_sample.csv --issues samples/issues_sample.txt --out output/부전역
```

결과: `output/부전역/report.html`(차트 포함 단일 파일), `report.md` + `images/`, `stores_in_radius.csv`.

## 실제 데이터로 실행

### 1) API 키 (무료)

| 키 | 용도 | 발급처 |
| --- | --- | --- |
| `DATA_GO_KR_KEY` | 반경 내 상가업소 조회 | 공공데이터포털 → 「소상공인시장진흥공단_상가(상권)정보」 활용신청 |
| `KAKAO_REST_KEY` | 지명 → 좌표, 반경 내 지하철역 | Kakao Developers → 앱 생성 → REST API 키 |

```bash
export DATA_GO_KR_KEY="발급받은_인증키(Decoding)"
```

```bash
export KAKAO_REST_KEY="카카오_REST_API_키"
```

```bash
python -m sangwon --place "부전역" --radius 300 --ridership-csv data/부산교통공사_승하차.csv --card-csv data/신한카드_부전동.csv --issues data/이슈.txt --out output/부전역
```

키가 없으면 대신 파일을 넣을 수 있습니다.

- 좌표: `--lat --lon` 직접 입력 (카카오 키가 없으면 OpenStreetMap 으로 검색)
- 상가업소: `--stores-csv` (공공데이터포털에서 받은 시도별 상가(상권)정보 CSV)
- 지하철역: `--stations-csv` (역명, 노선, 위도, 경도)

### 2) 입력 파일 형식

열 이름은 흔히 쓰는 별칭을 자동으로 인식합니다(`sangwon/sources.py` 의 `ALIASES`). CP949·UTF-8 모두 읽습니다.

| 옵션 | 필수 열 | 선택 열 | 받는 곳 |
| --- | --- | --- | --- |
| `--stores-csv` | 위도, 경도, 상권업종대분류명 | 상호명, 상권업종중분류명, 행정동명, 층정보 | 공공데이터포털 상가(상권)정보 |
| `--ridership-csv` | 역명 + (승차, 하차) 또는 (구분 + 시간대별 열) | 기준년월/일자, 시간대 | 부산교통공사 월별·시간대별 승하차 |
| `--card-csv` | 매출액 또는 건수 | 기준년월, 업종, 시간대, 요일, 성별, 연령대, 거주지, 행정동, 위도/경도 | 신한카드 데이터바다, 금융데이터거래소, 지자체 카드소비 통계 |
| `--floating-csv` | 인구수 | 시간대, 요일, 성별, 연령대, 행정동, 위도/경도 | 통신사·지자체 유동인구 데이터 |
| `--issues` | 텍스트 한 줄에 이슈 하나 | | 직접 작성 |

카드 매출·유동인구 파일의 분석 범위는 다음 순서로 정합니다.

1. 위도/경도 열이 있으면 → 반경 안의 행만 사용 (격자·가맹점 단위 데이터)
2. 행정동 열이 있으면 → 반경 안 상가가 속한 행정동만 사용 (반경보다 넓으므로 보고서에 표시)
3. 둘 다 없으면 → 파일 전체를 해당 상권 데이터로 간주

예시 (신한카드 데이터를 긴 형태로 정리한 경우):

```csv
기준년월,업종,시간대,요일,성별,연령대,매출액,건수
202501,식료품,11~14시,토,여,60대 이상,1250000,48
202501,음식점,17~21시,금,남,40대,830000,31
```

## 한계

- 신한카드 원천 데이터는 유료·승인제라 프로그램이 직접 내려받지 않습니다. 받은 파일을 `--card-csv` 로 넣어야 합니다.
- 카드 매출은 현금·상품권 결제를 포함하지 않아 전통시장 매출은 작게 잡힙니다.
- 승하차 인원은 역 단위라 반경 내 실제 보행 유동인구와 다릅니다.
- SWOT 은 규칙 기반 초안이며 현장 조사로 검토해야 합니다.

## 테스트

```bash
python -m pytest -q
```

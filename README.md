# Day 1 종합실습 — 데이터 수집 미니 파이프라인

공개 API 3종을 비동기로 동시 수집하고, Pydantic v2로 스키마를 검증한 뒤
CSV·Parquet 두 형식으로 저장하며 입출력 성능을 비교하는 파이프라인입니다.

## 사용 API

| API | 용도 |
|---|---|
| Open-Meteo | 서울 3일치 시간대별 기온·강수확률 (72건) |
| Countries.dev | 한국 국가 정보 (인구·면적·수도) |
| ip-api | IP 기반 지역 정보 |

## 개발 환경 설정

```bash
git clone https://github.com/siamin20/SKALA_W2D1.git
cd SKALA_W2D1
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 실행 방법

```bash
python pipeline.py      # 수집 → 검증 → 결합 → 저장 → 성능 비교
pytest tests/ -v        # 스키마 검증 테스트 12건
ruff check .            # 코드 스타일 검사
```

## 처리 흐름

```
3개 API 비동기 수집 (asyncio.gather)
  → Pydantic v2 스키마 검증 (valid / errors 분리)
  → DataFrame 결합 (시간별 날씨 + 국가·IP 메타데이터)
  → CSV / Parquet 저장 및 timeit 성능 비교
```

## 프로젝트 구조

```
SKALA_W2D1/
├── pipeline.py           # 수집·검증·저장 파이프라인 본체
├── conftest.py           # pytest 경로 설정
├── tests/
│   └── test_models.py    # Pydantic 스키마 검증 테스트
├── data/                 # 파이프라인 실행 산출물
│   ├── collected.csv
│   └── collected.parquet
├── requirements.txt
└── .gitignore
```
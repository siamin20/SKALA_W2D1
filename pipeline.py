"""
[Day 1 종합실습] 데이터 수집 미니 파이프라인
작성자 : 신민서
소속 : 광주 4반
파일명 : pipeline.py
작성목적 : 수집·검증·품질 파이프라인 구축
작성일 : 2026-07-20
파일 구성
  1) 사용 API - Open-Meteo(서울 3일 시간대별 기온·강수확률),
                Countries.dev(한국 국가 정보), ip-api(IP 기반 지역 정보)
  2) 생성 파일 - data/collected.csv, data/collected.parquet
  3) 사용 모듈 - asyncio, httpx, pydantic, pandas, pyarrow(parquet 의존성),
                logging, pathlib, timeit
내용
  [2026-07-20 신민서 실습 작성]
  1) 비동기 수집 : asyncio + httpx로 3개 API를 asyncio.gather()로 동시 수집
     (HTTP 오류 시 logger.error, 응답 정상 여부 확인)
  2) 스키마 검증 : 수집 JSON에서 필요 필드만 추출해 Pydantic v2 모델로
     타입·범위 검증 (WeatherHour / CountryInfo / IpInfo)
  3) 데이터 결합 : 시간대별 날씨 72건에 국가·IP 메타데이터를 컬럼으로 결합
  4) 저장 및 성능 비교 : CSV·Parquet 두 형식으로 저장 후
     읽기/쓰기 시간과 파일 크기 비교
  5) 품질 관리 : pytest로 스키마 검증 테스트, ruff로 코드 스타일 검사
  
  +) curl로 각각의 api에 대한 응답 형식을 확인하고 작업하였습니다.
  +) Open-Meteo 응답은 시간·기온·강수확률이 각각 별도 배열로 오기 때문에,
   zip으로 같은 인덱스끼리 묶어 시간별 레코드로 재조립하였습니다.

  [2026-07-20 신민서 예외 처리 보강]
  1) validate_weather : 응답 구조가 예상과 다를 때 KeyError로 중단되지 않도록
     dict.get() 기반 방어 코드 추가 (수집 0건으로 처리 후 errors 반환)
  2) main : assert 대신 조건 분기 + logger.error로 변경
"""

import asyncio
import httpx
from pydantic import BaseModel, Field, ValidationError
import pandas as pd
import logging
from pathlib import Path
import timeit

# logger 초기설정 
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger('pipeline')

# 수집할 API 목록 (Open-Meteo, Countries, ip-api)
URLS = {
    'weather': 'https://api.open-meteo.com/v1/forecast?latitude=37.5665&longitude=126.9780&hourly=temperature_2m,precipitation_probability&forecast_days=3&timezone=Asia/Seoul',
    'Countries': 'https://countries.dev/alpha/KOR',
    'ip-api': 'http://ip-api.com/json/8.8.8.8'
}

# 출력 경로
DATA_DIR = Path('data')
CSV_PATH = DATA_DIR / 'collected.csv'
PARQUET_PATH = DATA_DIR / 'collected.parquet'

# -----------------------------
# 1) 비동기 수집(asyncio + httpx) 
#   fetch : 단일 API 호출 + HTTP 오류 처리
#   fetch_all : asyncio.gather()로 3개 API 동시 수집
# -----------------------------
async def fetch(client, name, url):
    try:
        r = await client.get(url, timeout=10)
        r.raise_for_status() # 400번대, 500번대 오류 발생 예외 처리 (https://aieasy.tistory.com/44 참고함)
        logger.info(f'Fetch success: {name} ({r.status_code})')
        return r.json()
    except httpx.HTTPError as e:
        logger.error(f'Fetch failed: {name} - {e}')
        return None
    
async def fetch_all(urls):
    async with httpx.AsyncClient() as client:
        tasks = [fetch(client, name, url) for name, url in urls.items()]
        results = await asyncio.gather(*tasks, return_exceptions=True)
    return dict(zip(urls.keys(), results))

# -----------------------------
# 2) Pydantic v2 모델 정의 (타입, 범위 검증)
#   WeatherHour : 시간별 기온/강수확률
#   CountryInfo : 국가 기본 정보
#   IpInfo : ip 주소 기반 지역 정보
# ------------------------------
class WeatherHour(BaseModel):
    """
    Open-Meteo 응답 구조
    {"hourly": {"time": ["2026-07-20T00:00", ...72개],
                "temperature_2m": [23.2, ...72개],
                "precipitation_probability": [6, ...72개]}}
    """
    time: str = Field(min_length=1)
    temperature: float = Field(ge=-90, le=60)   # 온도 -90도 ~ 60도 
    precip_prob: int = Field(ge=0, le=100)      # 강수 확률 : 0% ~ 100%

class CountryInfo(BaseModel):
    """
    Countries.dev 응답 구조
    {"name": "Korea (Republic of)", "capital": "Seoul", "region": "Asia",
     "population": 51780579, "area": 100210, "populationDensity": 516.72, ...}
    """
    name: str = Field(min_length=1)
    capital: str = Field(min_length=1)
    region: str = Field(min_length=1)
    population: int = Field(gt=0)   # 인구 0, 면적 0인 나라를 이상치로 제약
    area: float = Field(gt=0)

class IpInfo(BaseModel):
    """
    ip-api 응답 구조
    {"query": "8.8.8.8", "country": "United States", "city": "Ashburn",
     "lat": 39.03, "lon": -77.5, "isp": "Google LLC", ...}
    """
    query: str = Field(min_length=1)
    country: str = Field(min_length=1)
    city: str = Field(min_length=1)
    lat: float = Field(ge=-90, le=90)   # 위도
    lon: float = Field(ge=-180, le=180) # 경도
    isp: str = Field(min_length=1)

# -----------------------------
# 3) 스키마 검증
#   validate_weather : 배열을 시간별 레코드 형태로 조작하기 위해, zip으로 재조립 후 검증 (valid/errors)
#   validate_single : 단일 레코드에 대한 응답 검증 (Countries, ip-api)
# -----------------------------
def validate_weather(response):
    """
    입력 형식 : response (api 응답 dict)
    반환 형식 : (valid, errors)
    """ 
    h = response.get('hourly')
    # h 유효성 검증
    if not h:
        logger.error('Weather response missing hourly field')
        return [], [{'row': -1, 'error': 'missing hourly field'}]

    # 배열 중 일부가 누락되어도 중단되지 않도록 기본값을 빈 리스트로 지정
    rows = zip(h.get('time', []), h.get('temperature_2m', []), h.get('precipitation_probability', []))
    valid, errors = [], []
    for i, (t, temp, p) in enumerate(rows):
        try:
            valid.append(WeatherHour(time=t, temperature=temp, precip_prob=p))
        except ValidationError as e:
            logger.warning(f'Weather validation failed at row {i}: {e}')
            errors.append({'row': i, 'error': str(e)})
    return valid, errors
            
def validate_single(model, response, name):
    """
    입력 형식 : model(Pydantic 모델 클래스), response(api 응답 dict), name(api 이름)
    반환 형식 : 성공 시 모델 객체, 실패 시 None
    """
    try:
        record = model(**response)
        logger.info(f'Validation success: {name}')
        return record
    except ValidationError as e:
        logger.error(f'Validation failed: {name} - {e}')
        return None

# -----------------------------
# 4) 데이터 결합
#   Open-Meteo + Countries.dev + ip-api를 결합하여 하나의 데이터로 저장 (CSV, Parquet)
# -----------------------------
def build_dataframe(weather, country, ip):
    """
    입력 형식 : weather(WeatherHour), country(CountryInfo), ip(IpInfo)
    반환 형식 : 시간별 날씨에 국가/IP 정보를 결합한 DataFrame
    """
    df = pd.DataFrame([w.model_dump() for w in weather])
    df['country'] = country.name
    df['capital'] = country.capital
    df['region'] = country.region
    df['population'] = country.population
    df['area'] = country.area
    df['ip_city'] = ip.city
    df['isp'] = ip.isp
    return df

# -----------------------------
# 5) CSV/Parquet 저장 및 성능 비교
#   timeit 반복 횟수(number)를 통일해 비교
# -----------------------------
def compare_formats(df, n=10):
    """
    입력 형식 : df(저장할 DataFrame), n(timeit 반복 횟수)
    반환 형식 : 없음 (측정 결과 로그 출력)
    """
    DATA_DIR.mkdir(exist_ok=True)

    csv_write = timeit.timeit(lambda: df.to_csv(CSV_PATH, index=False), number=n) / n
    pq_write = timeit.timeit(lambda: df.to_parquet(PARQUET_PATH, index=False), number=n) / n
    csv_read = timeit.timeit(lambda: pd.read_csv(CSV_PATH), number=n) / n
    pq_read = timeit.timeit(lambda: pd.read_parquet(PARQUET_PATH), number=n) / n

    logger.info(f'Format comparison (rows={len(df)}, repeat={n})')
    logger.info(f'CSV     | write {csv_write * 1000:.2f}ms | read {csv_read * 1000:.2f}ms '
                f'| size {CSV_PATH.stat().st_size:,} bytes')
    logger.info(f'Parquet | write {pq_write * 1000:.2f}ms | read {pq_read * 1000:.2f}ms '
                f'| size {PARQUET_PATH.stat().st_size:,} bytes')


# -----------------------------
# 메인 실행
# -----------------------------
def main():
    # 1) 3개 API 비동기 수집
    results = asyncio.run(fetch_all(URLS))
    for name, res in results.items():
        if res is None or isinstance(res, Exception):
            logger.error(f'Pipeline aborted: {name} fetch failed')
            return
 
    # 2) 스키마 검증
    weather, w_errors = validate_weather(results['weather'])
    country = validate_single(CountryInfo, results['Countries'], 'Countries')
    ip = validate_single(IpInfo, results['ip-api'], 'ip-api')
    logger.info(f'Weather validated: {len(weather)} / errors: {len(w_errors)}')
    if country is None or ip is None:
        logger.error('Pipeline aborted: metadata validation failed')
        return
 
    # 3) 데이터 결합
    df = build_dataframe(weather, country, ip)
    logger.info(f'DataFrame built: {df.shape[0]} rows x {df.shape[1]} cols')
    print(df.head()) # 터미널에서 데이터프레임 확인
 
    # 4) CSV/Parquet 저장 및 성능 비교
    compare_formats(df)

if __name__ == '__main__':
    main()

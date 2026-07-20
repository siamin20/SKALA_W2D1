"""
[Day 1 종합실습] 데이터 수집 미니 파이프라인
작성자 : 신민서
소속 : 광주 4반
파일명 : pipeline.py
작성목적 : 실무형 수집·검증·품질 파이프라인 구축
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
     타입·범위 검증 (WeatherRecord / CountryInfo / IpInfo)
  3) 데이터 결합 : 시간대별 날씨 72건에 국가·IP 메타데이터를 컬럼으로 결합
  4) 저장 및 성능 비교 : CSV·Parquet 두 형식으로 저장 후
     읽기/쓰기 시간과 파일 크기 비교
  5) 품질 관리 : pytest로 스키마 검증 테스트, ruff로 코드 스타일 검사
  
  +) Open-Meteo 응답은 시간·기온·강수확률이 각각 별도 배열로 오기 때문에,
   zip으로 같은 인덱스끼리 묶어 시간별 레코드로 재조립하였습니다.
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




# 임시 main
def main():
    results = asyncio.run(fetch_all(URLS))
    for name, res in results.items():
        print(name, type(res))


if __name__ == '__main__':
    main()
"""
[Day 1 종합실습] Pydantic 스키마 검증 테스트
작성자 : 신민서
소속 : 광주 4반
파일명 : tests/test_models.py
작성일 : 2026-07-20
내용
  1) 정상 데이터 검증 통과 확인
  2) 범위를 벗어난 값에서 ValidationError 발생 확인
  3) 필수 문자열이 비었을 때 ValidationError 발생 확인
  4) 응답에 없는 필드가 섞여 있어도 필요 필드만 추출되는지 확인
  5) validate_weather 응답 구조 방어 동작 확인 (hourly 누락·배열 누락·부분 실패)
"""

import pytest
from pydantic import ValidationError

from pipeline import CountryInfo, IpInfo, WeatherHour, validate_weather


# -----------------------------
# 1) 정상 데이터 검증
# -----------------------------
def test_valid_weather_hour():
    """정상 범위 데이터는 검증을 통과하고 타입이 변환됨"""
    r = WeatherHour(time='2026-07-20T00:00', temperature=23.2, precip_prob=6)
    assert r.temperature == 23.2
    assert isinstance(r.temperature, float)


def test_boundary_precip_prob():
    """강수확률 경계값(0, 100)은 정상값으로 허용"""
    assert WeatherHour(time='t', temperature=20, precip_prob=0).precip_prob == 0
    assert WeatherHour(time='t', temperature=20, precip_prob=100).precip_prob == 100


# -----------------------------
# 2) 범위 초과 검증
# -----------------------------
@pytest.mark.parametrize('precip_prob', [-1, 101, 150])
def test_invalid_precip_prob(precip_prob):
    """강수확률이 0~100을 벗어나면 ValidationError"""
    with pytest.raises(ValidationError):
        WeatherHour(time='t', temperature=20, precip_prob=precip_prob)


@pytest.mark.parametrize(('lat', 'lon'), [(91, 0), (-91, 0), (0, 181), (0, -181)])
def test_invalid_coordinates(lat, lon):
    """위경도가 물리적 범위를 벗어나면 ValidationError"""
    with pytest.raises(ValidationError):
        IpInfo(query='8.8.8.8', country='US', city='Ashburn',
               lat=lat, lon=lon, isp='Google LLC')


def test_invalid_population():
    """인구가 0 이하이면 ValidationError"""
    with pytest.raises(ValidationError):
        CountryInfo(name='Test', capital='Seoul', region='Asia',
                    population=0, area=100)


# -----------------------------
# 3) 빈 문자열 검증
# -----------------------------
def test_empty_string_rejected():
    """필수 문자열 필드가 비어 있으면 ValidationError"""
    with pytest.raises(ValidationError):
        CountryInfo(name='', capital='Seoul', region='Asia',
                    population=100, area=100)


# -----------------------------
# 4) 필요 필드만 추출
# -----------------------------
def test_extra_fields_ignored():
    """모델에 정의되지 않은 응답 필드는 무시됨"""
    raw = {'query': '8.8.8.8', 'country': 'United States', 'city': 'Ashburn',
           'lat': 39.03, 'lon': -77.5, 'isp': 'Google LLC',
           'status': 'success', 'zip': '20149', 'as': 'AS15169'}
    r = IpInfo(**raw)
    assert set(r.model_dump().keys()) == {'query', 'country', 'city', 'lat', 'lon', 'isp'}


# -----------------------------
# 5) validate_weather 응답 구조 방어
# -----------------------------
@pytest.mark.parametrize('response', [
    {},                    # 응답 자체가 빈 dict
    {'hourly': {}},        # hourly는 있으나 내용이 빔
    {'hourly': None},      # hourly가 null
    {'error': True, 'reason': 'invalid latitude'},  # API 에러 응답
])
def test_validate_weather_missing_hourly(response):
    """hourly가 없거나 비어 있으면 예외 없이 (빈 valid, errors 1건)을 반환"""
    valid, errors = validate_weather(response)
    assert valid == []
    assert len(errors) == 1
    assert errors[0]['row'] == -1


def test_validate_weather_missing_array():
    """hourly 하위 배열이 누락되면 zip이 0건에서 멈춰 수집 결과가 비어야 함"""
    valid, errors = validate_weather({'hourly': {'time': ['2026-07-20T00:00']}})
    assert valid == []
    assert errors == []


def test_validate_weather_splits_valid_and_errors():
    """정상 행과 범위 초과 행이 섞이면 valid / errors로 분리된다"""
    response = {'hourly': {
        'time': ['t0', 't1', 't2'],
        'temperature_2m': [23.2, 21.0, 20.0],
        'precipitation_probability': [6, 200, 50],  # 두 번째 행이 범위 초과
    }}
    valid, errors = validate_weather(response)

    assert len(valid) == 2
    assert len(errors) == 1
    assert errors[0]['row'] == 1
    # 전체 행 수 = 통과 + 실패 (데이터가 유실되지 않았음을 보장)
    assert len(valid) + len(errors) == len(response['hourly']['time'])
# 작성 목적 : pytest 실행 파일
# 실행 명령어 : pytest tests/

"""
- 작성 전 오류 내용
    루트 디렉토리에서 실행했으나, tests/에 대한 test 실행 시 pipeline.py를 잡지 못하는 현상

=============================================== test session starts ===============================================
platform darwin -- Python 3.11.15, pytest-9.1.1, pluggy-1.6.0
rootdir: /Users/sia/workspace/data-project/Test1
plugins: anyio-4.14.2
collected 0 items / 1 error                                                                                       

===================================================== ERRORS ======================================================
______________________________________ ERROR collecting tests/test_models.py ______________________________________
ImportError while importing test module '/Users/sia/workspace/data-project/Test1/tests/test_models.py'.
Hint: make sure your test modules/packages have valid Python names.
Traceback:
/opt/homebrew/Cellar/python@3.11/3.11.15_4/Frameworks/Python.framework/Versions/3.11/lib/python3.11/importlib/__init__.py:126: in import_module
    return _bootstrap._gcd_import(name[level:], package, level)
           ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
tests/test_models.py:17: in <module>
    from pipeline import CountryInfo, IpInfo, WeatherHour
E   ModuleNotFoundError: No module named 'pipeline'
============================================= short test summary info =============================================
ERROR tests/test_models.py
!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
================================================ 1 error in 0.06s =================================================

- 해결 방법
    conftest.py를 생성하여 해결

"""
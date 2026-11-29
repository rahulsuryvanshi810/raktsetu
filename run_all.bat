@echo off
REM Rebuild everything: data, analysis, SQL warehouse, Power BI + Tableau files, tests
cd /d %~dp0
python scripts\generate_data.py || goto :err
python scripts\analyze.py || goto :err
python scripts\build_sql.py || goto :err
python scripts\build_bi_files.py || goto :err
python -m pytest -q || goto :err
echo.
echo Done. Open docs\index.html for the dashboard, powerbi\RaktSetu\RaktSetu.pbip for Power BI.
pause
exit /b 0
:err
echo Something failed - see the message above.
pause
exit /b 1

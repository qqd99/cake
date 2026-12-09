@echo off
setlocal
if not exist out mkdir out
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set TS=%%i
if "%~1"=="" (
    python procedural_symphony_v2.py preset\agent_reel_template.timeline.json --fresh --strict --out out\take_%TS%.wav
) else (
    python procedural_symphony_v2.py %* --out out\take_%TS%.wav
)
endlocal

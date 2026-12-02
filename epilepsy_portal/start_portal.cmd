@echo off
REM ============================================================
REM  Epilepsy Dataset Portal - Windows launcher (waitress WSGI)
REM  Port 80. Edit the LLM_* values below to change the backend.
REM ============================================================
setlocal
cd /d "%~dp0"

REM ---- Python ----
set "PY=C:\Program Files\Python311\python.exe"
if not exist "%PY%" (
  echo [portal] ERROR: python not found at %PY%
  exit /b 1
)

REM ---- Django ----
set "ENVIRONMENT=local"
set "DJANGO_SETTINGS_MODULE=epilepsy_portal.settings.base"
set "DJANGO_DEBUG=0"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"

REM ---- Internal LLM (OpenAI compatible) ----
set "LLM_ENABLED=1"
set "LLM_API_URL=http://10.30.50.38:11021/v1/chat/completions"
set "LLM_MODEL=Qwen3.6-35b-a3b1"
set "LLM_API_KEY="
set "LLM_TIMEOUT=120"
set "LLM_CONNECT_TIMEOUT=5"

if not exist "large_files" mkdir "large_files"

echo [portal] working dir : %CD%
echo [portal] listening   : 0.0.0.0:80
echo [portal] LLM url     : %LLM_API_URL%
echo [portal] LLM model   : %LLM_MODEL%

"%PY%" -m waitress --listen=0.0.0.0:80 --threads=8 --channel-timeout=300 --url-scheme=http epilepsy_portal.wsgi:application
endlocal

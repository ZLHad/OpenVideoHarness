@echo off
setlocal DisableDelayedExpansion
set "ERRORLEVEL="
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "OVH_CLI=%~dp0..\tools\cli.py"
set "OVH_PY="
set "OVH_PY_ARGS="
if defined OVH_PYTHON (
  set "OVH_PY=%OVH_PYTHON%"
  goto :run
)
set "OVH_SAFE_PATH="
set "OVH_REM=%PATH:"=%"
:next_path
if not defined OVH_REM goto :path_done
set "OVH_DIR="
set "OVH_REST="
for /f "tokens=1* delims=;" %%A in ("%OVH_REM%") do (
  set "OVH_DIR=%%A"
  set "OVH_REST=%%B"
)
set "OVH_REM=%OVH_REST%"
if not defined OVH_DIR goto :next_path
if "%OVH_DIR:~1,2%"==":\" goto :keep_dir
if "%OVH_DIR:~1,2%"==":/" goto :keep_dir
if "%OVH_DIR:~0,2%"=="\\" goto :keep_dir
goto :next_path
:keep_dir
if defined OVH_SAFE_PATH goto :append_dir
set "OVH_SAFE_PATH=%OVH_DIR%"
goto :next_path
:append_dir
set "OVH_SAFE_PATH=%OVH_SAFE_PATH%;%OVH_DIR%"
goto :next_path
:path_done
if not defined OVH_SAFE_PATH goto :no_python
set "OVH_WIN=%SystemRoot%"
if not defined OVH_WIN set "OVH_WIN=C:\Windows"
set "OVH_WHERE=%OVH_WIN%\System32\where.exe"
set "OVH_CMD=%OVH_WIN%\System32\cmd.exe"
set "OVH_PROBE=import sys; raise SystemExit(0 if sys.version_info[0] == 3 and sys.version_info[1] not in range(9) else 1)"
for /f "delims=" %%P in ('"%OVH_WHERE%" $OVH_SAFE_PATH:python 2^>nul') do (
  set "OVH_CAND=%%~P"
  set "OVH_EXT=%%~xP"
  call :try_python
  if defined OVH_PY goto :run
)
for /f "delims=" %%P in ('"%OVH_WHERE%" $OVH_SAFE_PATH:py 2^>nul') do (
  set "OVH_CAND=%%~P"
  set "OVH_EXT=%%~xP"
  call :try_py_launcher
  if defined OVH_PY goto :run
)
for /f "delims=" %%P in ('"%OVH_WHERE%" $OVH_SAFE_PATH:python3 2^>nul') do (
  set "OVH_CAND=%%~P"
  set "OVH_EXT=%%~xP"
  call :try_python
  if defined OVH_PY goto :run
)
:no_python
echo ovh: python 3 not found on PATH (set OVH_PYTHON or install Python 3) >&2
exit /b 127

:try_python
if not defined OVH_CAND exit /b 0
if /I "%OVH_EXT%"==".cmd" goto :try_python_batch
if /I "%OVH_EXT%"==".bat" goto :try_python_batch
"%OVH_CAND%" -c "%OVH_PROBE%" >nul 2>nul
if not "%ERRORLEVEL%"=="0" exit /b 0
set "OVH_PY=%OVH_CAND%"
exit /b 0

:try_python_batch
"%OVH_CMD%" /d /s /c ""%%OVH_CAND%%" -c "%%OVH_PROBE%%"" >nul 2>nul
if not "%ERRORLEVEL%"=="0" exit /b 0
set "OVH_PY=%OVH_CAND%"
exit /b 0

:try_py_launcher
if not defined OVH_CAND exit /b 0
if /I "%OVH_EXT%"==".cmd" goto :try_py_launcher_batch
if /I "%OVH_EXT%"==".bat" goto :try_py_launcher_batch
"%OVH_CAND%" -3 -c "%OVH_PROBE%" >nul 2>nul
if not "%ERRORLEVEL%"=="0" exit /b 0
set "OVH_PY=%OVH_CAND%"
set "OVH_PY_ARGS=-3"
exit /b 0

:try_py_launcher_batch
"%OVH_CMD%" /d /s /c ""%%OVH_CAND%%" -3 -c "%%OVH_PROBE%%"" >nul 2>nul
if not "%ERRORLEVEL%"=="0" exit /b 0
set "OVH_PY=%OVH_CAND%"
set "OVH_PY_ARGS=-3"
exit /b 0

:run
if defined OVH_PY_ARGS goto :run_py3
"%OVH_PY%" "%OVH_CLI%" %*
exit /b %ERRORLEVEL%

:run_py3
"%OVH_PY%" -3 "%OVH_CLI%" %*
exit /b %ERRORLEVEL%

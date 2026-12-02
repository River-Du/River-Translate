@echo off
rem Stage a Windows onedir or onefile build with PyInstaller, then publish it to dist.
rem Replace the executable and runtime while preserving the packaged user_data directory.
setlocal EnableExtensions DisableDelayedExpansion

cd /d "%~dp0" || exit /b 1

set "APP_NAME=River Translate"
set "DEFAULT_MODE=onedir"
set "PROJECT_DIR=%CD%"
set "ICON_PATH=%PROJECT_DIR%\assets\app.ico"
set "ENTRY_PATH=%PROJECT_DIR%\src\main.py"
set "VENV_PY=%PROJECT_DIR%\.venv\Scripts\python.exe"
set "CHECK_PYTHON=import sys; v = sys.version_info; sys.exit(v < (3, 8) or v[:3] == (3, 10, 0))"
set "DIST_ROOT=%PROJECT_DIR%\dist"
set "RELEASE_DIR=%DIST_ROOT%\%APP_NAME%"
set "BUILD_DIR=%PROJECT_DIR%\build"
set "STAGE_DIR=%BUILD_DIR%\package"
set "STAGE_APP=%STAGE_DIR%\%APP_NAME%"
set "STAGE_EXE=%STAGE_APP%\%APP_NAME%.exe"
set "STAGE_RUNTIME=%STAGE_APP%\_internal"
set "PREVIOUS_RUNTIME=%BUILD_DIR%\previous_internal"
set "PY_CMD="
set "BUILD_MODE=%~1"
set "UPDATE_DATA="

if "%BUILD_MODE%"=="" set "BUILD_MODE=%DEFAULT_MODE%"

if /I "%BUILD_MODE%"=="onefile" (
    set "BUILD_MODE=onefile"
    set "PYINSTALLER_MODE=--onefile"
    set "DIST_PATH=%STAGE_APP%"
) else if /I "%BUILD_MODE%"=="onedir" (
    set "BUILD_MODE=onedir"
    set "PYINSTALLER_MODE=--onedir"
    set "DIST_PATH=%STAGE_DIR%"
    set UPDATE_DATA=--add-data "%PROJECT_DIR%\assets\apply-update.ps1;assets"
) else (
    echo [ERROR] Unknown build mode: "%BUILD_MODE%"
    echo Usage: build.bat [onefile^|onedir]
    echo Default mode: %DEFAULT_MODE%
    exit /b 1
)

set "OUTPUT_EXE=%RELEASE_DIR%\%APP_NAME%.exe"
set "OUTPUT_INTERNAL=%RELEASE_DIR%\_internal"

rem The old EXE is still in dist while the new EXE remains in staging.
if exist "%PREVIOUS_RUNTIME%\" if exist "%STAGE_EXE%" (
    echo [INFO] Restoring the previous runtime before rebuilding...
    call :restore_runtime || exit /b 1
)

if not exist "%ICON_PATH%" (
    echo [ERROR] Missing icon file: "%ICON_PATH%"
    echo Put a multi-size Windows .ico file at assets\app.ico, then run this script again.
    exit /b 1
)

if not exist "%ENTRY_PATH%" (
    echo [ERROR] Missing entry file: "%ENTRY_PATH%"
    exit /b 1
)

if exist "%VENV_PY%" (
    "%VENV_PY%" -c "%CHECK_PYTHON%" >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] Existing .venv Python is unsupported or broken.
        echo Use Python 3.8+ except Python 3.10.0, then delete .venv and retry.
        exit /b 1
    )
) else (
    py -3 -c "%CHECK_PYTHON%" >nul 2>nul
    if not errorlevel 1 set "PY_CMD=py -3"

    if not defined PY_CMD (
        python -c "%CHECK_PYTHON%" >nul 2>nul
        if not errorlevel 1 set "PY_CMD=python"
    )

    if not defined PY_CMD (
        echo [ERROR] A PyInstaller-compatible Python was not found.
        echo Install Python 3.8+ except Python 3.10.0 and enable Add python.exe to PATH.
        exit /b 1
    )
)

if defined PY_CMD (
    echo [INFO] Creating virtual environment with %PY_CMD%...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create .venv.
        exit /b 1
    )
)

"%VENV_PY%" -m pip --version >nul 2>nul
if errorlevel 1 (
    echo [INFO] Bootstrapping pip...
    "%VENV_PY%" -m ensurepip --upgrade
    if errorlevel 1 exit /b 1
)

rem PyInstaller 6 introduced the _internal layout used by directory builds.
"%VENV_PY%" -m pip --disable-pip-version-check install "PyInstaller>=6" || exit /b 1

echo [INFO] Cleaning temporary build files...
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"
if exist "%BUILD_DIR%" (
    echo [ERROR] Failed to clean build directory: "%BUILD_DIR%"
    exit /b 1
)

echo [INFO] Building %BUILD_MODE% executable...
"%VENV_PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --windowed ^
    %PYINSTALLER_MODE% ^
    --name "%APP_NAME%" ^
    --icon "%ICON_PATH%" ^
    --add-data "%PROJECT_DIR%\LICENSE;." ^
    --add-data "%ICON_PATH%;assets" ^
    %UPDATE_DATA% ^
    --distpath "%DIST_PATH%" ^
    --workpath "%BUILD_DIR%" ^
    --specpath "%BUILD_DIR%" ^
    "%ENTRY_PATH%"
if errorlevel 1 exit /b 1

if not exist "%STAGE_EXE%" (
    echo [ERROR] Staged executable was not found.
    exit /b 1
)

if /I "%BUILD_MODE%"=="onedir" (
    if not exist "%STAGE_RUNTIME%\" (
        echo [ERROR] Staged onedir runtime was not found.
        exit /b 1
    )
)

rem Publish only the executable and runtime. user_data stays at its original path.
if not exist "%RELEASE_DIR%\" (
    mkdir "%RELEASE_DIR%" || exit /b 1
)
if exist "%OUTPUT_INTERNAL%\" (
    move "%OUTPUT_INTERNAL%" "%PREVIOUS_RUNTIME%" >nul || exit /b 1
)
if /I "%BUILD_MODE%"=="onedir" (
    rem A just-built runtime can be briefly locked by another Windows process.
    for /l %%i in (1,1,10) do if exist "%STAGE_RUNTIME%\" (
        move "%STAGE_RUNTIME%" "%OUTPUT_INTERNAL%" >nul 2>nul || "%VENV_PY%" -c "import time; time.sleep(1)"
    )
    if exist "%STAGE_RUNTIME%\" goto :publish_failed
)
move /y "%STAGE_EXE%" "%OUTPUT_EXE%" >nul || goto :publish_failed

echo.
echo [OK] Build finished: "%OUTPUT_EXE%"
if /I "%BUILD_MODE%"=="onedir" echo Runtime files are in: "%OUTPUT_INTERNAL%"
echo App data directory: "%RELEASE_DIR%\user_data"
echo.
pause
exit /b 0

:publish_failed
echo [ERROR] Failed to publish. Close applications using the output files and check folder permissions.
call :restore_runtime
exit /b 1

:restore_runtime
if exist "%OUTPUT_INTERNAL%\" (
    if exist "%STAGE_RUNTIME%\" goto :rollback_failed
    move "%OUTPUT_INTERNAL%" "%STAGE_RUNTIME%" >nul || goto :rollback_failed
)
if exist "%PREVIOUS_RUNTIME%\" (
    move "%PREVIOUS_RUNTIME%" "%OUTPUT_INTERNAL%" >nul || goto :rollback_failed
)
exit /b 0

:rollback_failed
echo [ERROR] Could not restore the previous runtime. Close applications using the output files and rerun this script.
echo [INFO] Previous build files are in "%BUILD_DIR%".
exit /b 1

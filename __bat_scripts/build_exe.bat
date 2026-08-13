@echo off
setlocal EnableExtensions

pushd "%~dp0.."

set "PYTHON=.venv\Scripts\python.exe"

set "DEFAULT_APP_NAME=Hanluku_"
if defined APP_NAME_OVERRIDE (
    set "APP_NAME=%APP_NAME_OVERRIDE%"
) else (
    set "APP_NAME=%DEFAULT_APP_NAME%"
)
set "SPEC_FILE=.\packaging\windows.spec"

if /I not "%SKIP_APP_NAME_PROMPT%"=="Y" (
    call :prompt_with_default "EXE name without .exe ^(default starts with Hanluku_^):" "Build EXE Name" "%APP_NAME%" APP_NAME
)
call :normalize_app_name APP_NAME

echo Building %APP_NAME%...
echo.
echo ===== Pre-cleanup =====

if exist "dist" (
    for %%F in ("dist\*.exe") do (
        echo Preserving previous build: %%~nxF
        copy /y "%%F" "." >nul
    )
    rmdir /s /q "dist"
)

if exist "build" rmdir /s /q "build"
if exist "__pycache__" rmdir /s /q "__pycache__"

echo.
echo ===== Checks =====

if not exist "%PYTHON%" (
    echo ERROR: Python 3.11 environment not found at %PYTHON%.
    echo Run start-hanluku-system-monitor.bat --setup-only first.
    popd
    exit /b 1
)

"%PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
    echo ERROR: The existing .venv does not use Python 3.11.
    popd
    exit /b 1
)

if not exist "main.py" (
    echo ERROR: main.py not found.
    popd
    exit /b 1
)

if not exist "%SPEC_FILE%" (
    echo ERROR: Missing %SPEC_FILE%
    popd
    exit /b 1
)

if not exist "src\hanluku_system_monitor\assets\splash.png" (
    echo ERROR: Missing src\hanluku_system_monitor\assets\splash.png
    popd
    exit /b 1
)

if not exist "src\hanluku_system_monitor\native\windows\LibreHardwareMonitorLib.dll" (
    echo ERROR: Missing src\hanluku_system_monitor\native\windows\LibreHardwareMonitorLib.dll
    popd
    exit /b 1
)

if not exist "src\hanluku_system_monitor\native\windows\HidSharp.dll" (
    echo ERROR: Missing src\hanluku_system_monitor\native\windows\HidSharp.dll
    popd
    exit /b 1
)

if not exist "src\hanluku_system_monitor\assets\fonts\FiraCode-Regular.ttf" (
    echo ERROR: Missing src\hanluku_system_monitor\assets\fonts\FiraCode-Regular.ttf
    popd
    exit /b 1
)

if not exist "src\hanluku_system_monitor\assets\fonts\FiraCode-Bold.ttf" (
    echo ERROR: Missing src\hanluku_system_monitor\assets\fonts\FiraCode-Bold.ttf
    popd
    exit /b 1
)

echo.
echo ===== Build =====

set "APP_NAME_OVERRIDE=%APP_NAME%"
"%PYTHON%" -m PyInstaller --noconfirm --clean %SPEC_FILE%

if errorlevel 1 (
    echo.
    echo ERROR: Build failed.
    popd
    exit /b 1
)

echo.
echo ===== Post-build: copy EXE + cleanup =====

if exist "dist\*.exe" (
    for %%F in ("dist\*.exe") do (
        echo Copying %%~nxF to current folder...
        copy /y "%%F" "." >nul
    )
) else (
    echo ERROR: No executable found in dist.
    popd
    exit /b 1
)

if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"
if exist "__pycache__" rmdir /s /q "__pycache__"

echo.
echo Build complete. Created %APP_NAME%.exe next to this batch file.

popd
if not defined NO_PAUSE pause
exit /b 0

:prompt_with_default
set "PROMPT_RESULT="
for /f "usebackq delims=" %%R in (`powershell -NoProfile -Command "Add-Type -AssemblyName Microsoft.VisualBasic | Out-Null; $value = [Microsoft.VisualBasic.Interaction]::InputBox('%~1','%~2','%~3'); if ($null -ne $value) { [Console]::Write($value) }"`) do set "PROMPT_RESULT=%%R"
if not defined PROMPT_RESULT set "PROMPT_RESULT=%~3"
set "%~4=%PROMPT_RESULT%"
exit /b 0

:normalize_app_name
call set "NORMALIZED_VALUE=%%%~1%%"
setlocal EnableDelayedExpansion
set "NORMALIZED_VALUE=!NORMALIZED_VALUE:"=!"
if /I "!NORMALIZED_VALUE:~-4!"==".exe" set "NORMALIZED_VALUE=!NORMALIZED_VALUE:~0,-4!"
if not defined NORMALIZED_VALUE set "NORMALIZED_VALUE=%DEFAULT_APP_NAME%"
endlocal & set "%~1=%NORMALIZED_VALUE%"
exit /b 0

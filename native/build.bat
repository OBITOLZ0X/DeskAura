@echo off
rem Builds DeskAuraTaskbarTAP.dll (Windows 11 XAML taskbar TAP).
rem Run from an "x64 Native Tools Command Prompt for VS 2022", or from a
rem regular shell after calling vcvars64.bat.
setlocal
cd /d "%~dp0"

where cl >nul 2>nul
if errorlevel 1 (
    echo [error] cl.exe not found. Open the "x64 Native Tools Command Prompt for VS".
    exit /b 1
)

cl /nologo /O2 /EHsc /LD /DUNICODE /D_UNICODE ^
   DeskAuraTaskbarTAP.cpp ^
   /link /DEF:DeskAuraTaskbarTAP.def /OUT:..\DeskAuraTaskbarTAP.dll

if errorlevel 1 exit /b 1
echo.
echo Built ..\DeskAuraTaskbarTAP.dll

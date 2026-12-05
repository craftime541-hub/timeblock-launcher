@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo No se encontro .venv. Crea el entorno e instala requirements.txt.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean TimeBlock.spec
if errorlevel 1 (
  echo.
  echo Error al compilar TimeBlock Launcher.
  pause
  exit /b 1
)

echo.
echo Listo: dist\TimeBlockLauncher\TimeBlockLauncher.exe
pause

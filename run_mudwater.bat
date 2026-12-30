@echo off
cd /d "%~dp0"
set PY=py
where py >nul 2>nul || set PY=python
echo Mudwater wave 2: snapshot at block 26737577, then allocation.
echo.
set /p RPC=Paste your Ethereum RPC URL (e.g. https://eth-mainnet.g.alchemy.com/v2/YOUR_KEY) and press Enter: 
echo.
%PY% snapshot.py "%RPC%" 26737577
if not exist seed.txt (
  echo.
  echo The snapshot didn't finish. See the message above.
  pause
  exit /b 1
)
echo.
%PY% mudwater_wave2.py
echo.
echo Done. Your files are in this folder. The sha256 lines above should match the doc.
pause

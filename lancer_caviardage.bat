@echo off
cd /d "%~dp0"
echo Caviardage : http://localhost:8503
python -m streamlit run app_caviardage.py --server.port 8503 --server.address 127.0.0.1
if errorlevel 1 py -m streamlit run app_caviardage.py --server.port 8503 --server.address 127.0.0.1
pause

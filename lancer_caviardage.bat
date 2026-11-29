@echo off
cd /d "%~dp0"
python -m streamlit run app_caviardage.py
if errorlevel 1 py -m streamlit run app_caviardage.py
pause

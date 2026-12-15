@echo off
chcp 65001 > nul
cd /d "%~dp0"

if not exist "venv" (
    echo [1/3] Python仮想環境を作成しています...
    python -m venv venv
)

echo [2/3] 依存パッケージを確認しています...
call venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo [3/3] サーバーを起動し、ブラウザを開きます...
start "" http://127.0.0.1:8000
uvicorn app.main:app --host 127.0.0.1 --port 8000
pause

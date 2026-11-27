.\venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install pyinstaller==5.13.2
pyinstaller --noconsole --onedir --add-data "storage;storage" --add-data "settings.json;." main.py
pause

# Itinera Milestone 6.9 — Windows PowerShell setup

1. Extract the ZIP and open the project root in VS Code.
2. Open PowerShell in the project root:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

3. Configure the existing required keys in `.env` (Gemini, SerpApi and FX-Port). Never commit `.env` or share provider secrets.
4. Apply migrations and start the API:

```powershell
alembic upgrade head
.\run_backend.bat
```

5. In a second PowerShell window:

```powershell
cd frontend\react
npm install
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

6. Open `http://localhost:5173` and sign in. Use the microphone button to dictate a trip request. Grant microphone permission when prompted. Read the transcript and press **Ask Itinera**. Turn on the speaker control in the docked assistant to hear assistant responses.

## Voice troubleshooting

- Use current Chrome or Edge for best Web Speech API support.
- Microphone access is normally available on `localhost` or an HTTPS deployment.
- If speech recognition is unsupported, type into the composer instead.
- If no spoken response is audible, check device volume and installed browser speech voices.
- Spoken replies are opt-in and use local browser speech synthesis.

## Validation

```powershell
python -m compileall -q backend migrations tests
python -m pytest -q tests/test_milestone_65_68.py tests/test_milestone_62_64.py tests/test_admin.py
cd frontend\react
npm install
npm run build
```

Live API tests require your own provider credentials. SerpApi and FX-Port search results are not Itinera ticket or reservation confirmations.

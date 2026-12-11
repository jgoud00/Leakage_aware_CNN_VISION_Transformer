# NeuroVision-AI — agent / tool runbook

Single-page instructions for any AI agent or automation tool that needs to set up, run, test, or modify this project.

## 1. Project layout
```
NeuroVision-AI/
├── web/              # Frontend (no build step): index.html, app.js, styles.css, mark.svg
├── backend/          # FastAPI API: app.py (auth, patients, scans, exercises, reports), cert.py, seed.py
├── ml/               # Model pipeline: build_manifest.py, data.py, prepare.py, train.py, inference.py, evaluate.py
├── artifacts/        # Trained checkpoints (resnet18-4class-run1/model.pt is the connected one)
├── data/             # SQLite DB (neurovision.db), uploads, kaggle dataset, manifests
├── tests/            # pytest + node frontend tests
├── start.ps1         # PowerShell launcher (Windows)
└── requirements.txt  # Backend Python dependencies
```

## 2. Prerequisites
- Windows PowerShell
- Python 3.12
- No Node/npm required for the app itself (only for `node --test tests/test_frontend.mjs`)

## 3. First-time setup (run from the project root)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt   # only if retraining models
```

## 4. Start the server
```powershell
.\start.ps1
# Opens http://127.0.0.1:8000
```
For HTTPS (self-signed):
```powershell
.\start.ps1 -Https
```
Direct uvicorn fallback:
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

## 5. Connect the trained MRI model (required for predictions)
The app only loads a checkpoint when pointed at it:
```powershell
$env:NEUROVISION_MODEL = (Resolve-Path artifacts\resnet18-4class-run1\model.pt).Path
.\start.ps1
```
Verify: `GET http://127.0.0.1:8000/api/model` → should return `"status": "research_ready"` with labels `control, mild, moderate, verymild`.

Without this env var, the frontend shows **"No trained MRI model connected"** and no prediction is generated.

## 6. Sign in (workspace already seeded)
- **Email:** `admin123@gmail.com`
- **Password:** `admin123`
- **Role:** admin

First visit after a fresh DB shows **"Set up your workspace"** — creates the first admin account.

## 7. Core workflow (what the UI does)
1. Register a patient (name, DOB, consent).
2. **New assessment** → pick patient → upload a de-identified PNG/JPEG/DICOM slice → **tick the clinician confirmation checkbox** → Continue.
3. Save → open report.
4. Report shows the MRI observation centered (large image + 4 probability bars for control/mild/moderate/verymild research groups).
5. Clinician review notes can be added; report can be printed (Save as PDF) or exported as JSON.

**Important:** an assessment needs at least an image to save. No cognitive practice step remains in this version.

## 8. Tests
Backend:
```powershell
.\.venv\Scripts\python.exe -m pytest -q
```
Frontend:
```powershell
node --test tests\test_frontend.mjs
node --check web\app.js
```

## 9. Retrain / connect a new model
```powershell
.\.venv\Scripts\python.exe -m ml.build_manifest data\kaggle data\manifest.csv
.\.venv\Scripts\python.exe -m ml.prepare data\manifest.csv data\split.csv --seed 42
.\.venv\Scripts\python.exe -m ml.train --manifest data\split.csv --output artifacts\new-run --epochs 10 --batch-size 16 --imagenet --device auto --workers 4
```
Then point `NEUROVISION_MODEL` at `artifacts\new-run\model.pt` and restart.

## 10. Key backend endpoints
| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | GET | Health + setup_required flag |
| `/api/auth/setup` | POST | Create first admin account |
| `/api/auth/login` | POST | Sign in (sets session cookie) |
| `/api/auth/me` | GET | Current signed-in doctor |
| `/api/patients` | GET/POST | List / register patients |
| `/api/patients/{id}` | GET/DELETE | Patient detail / delete |
| `/api/patients/{id}/scans` | POST | Upload MRI slice |
| `/api/scans/{id}/image` | GET | Serve stored image |
| `/api/patients/{id}/assessments` | POST | Save assessment |
| `/api/assessments/{id}/review` | PUT | Save clinician review notes |
| `/api/model` | GET | Model status & metadata |
| `/api/doctors` | GET/POST | Clinician accounts (admin only) |
| `/api/audit` | GET | Audit trail (admin only) |
| `/api/backup` | GET | ZIP backup of DB + images (admin only) |

## 11. Boundaries (read before demonstrating)
- Single 2D MRI slices only; PNG/JPEG or single DICOM; no 3D volumes.
- Outputs are **uncalibrated research class probabilities**, not diagnoses or risk percentages.
- No medication recommendations, no disease-risk %, no clinical validity.
- SQLite + uploads are **not encrypted**; loopback-only prototype.
- `admin123` password is intentionally weak for demo — change it for real use.

## 12. Files an agent should edit for common tasks
- UI/visuals → `web/styles.css`, `web/app.js`, `web/index.html`
- API behavior → `backend/app.py`
- Model training/inference → `ml/train.py`, `ml/inference.py`, `ml/data.py`
- Tests → `tests/test_frontend.mjs`, `tests/test_ml.py`

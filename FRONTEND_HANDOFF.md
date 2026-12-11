# Frontend Handoff — NeuroVision AI

## 1. `web/` File Inventory

```
web/
├── index.html              (892 B)   — entry point, loads modules
├── api.js                  (3.8 KB)  — fetch wrapper + API endpoint constants
├── app.js                  (20.8 KB) — router, auth guard, page lifecycle
├── components.js           (15.3 KB) — shared UI components (tables, forms, modals)
├── state.js                (1.9 KB)  — global reactive store (doctor, patients, toasts)
├── styles.css              (38.9 KB) — complete design system
├── ui.js                   (9.6 KB)  — icons, esc(), date formatting, toasts, dialogs
├── test-bundle.js          (5.5 KB)  — dev-only test harness
├── test-compat.js          (30.1 KB) — browser compat polyfills
└── pages/
    ├── admin.js            (7.5 KB)  — /admin (audit log, backup, clinician mgmt)
    ├── assessment.js       (11.6 KB) — /assessment (scan upload, exercise, report)
    ├── auth.js             (6.1 KB)  — /setup, /login, /logout
    ├── model.js            (3.0 KB)  — /model (model status badge)
    ├── overview.js         (9.8 KB)  — / (dashboard)
    ├── patient.js          (4.8 KB)  — /patient/:id (detail)
    ├── patients.js         (6.9 KB)  — /patients (list + create)
    ├── report.js           (8.0 KB)  — /report/:id (read-only view)
    └── reports.js          (2.4 KB)  — /reports (list)
```

## 2. Backend API Endpoints (FastAPI, `backend/app.py`)

All endpoints are under `/api/`, require the `neurovision_session` cookie (except `/health` and `/api/auth/setup|login`), and return JSON. Errors use standard HTTP codes with `{"detail": "..."}`.

### Health & Auth
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/health` / `/api/health` | — | `{status, setup_required, purpose}` |
| POST | `/api/auth/setup` | `{name, email, password}` | `{id, name, email, role:"admin"}` (sets cookie) |
| POST | `/api/auth/login` | `{email, password}` | `{id, name, email, role}` (sets cookie) |
| GET | `/api/auth/me` | — | `{id, name, email, role}` |
| POST | `/api/auth/logout` | — | `{ok:true}` (clears cookie) |
| POST | `/api/auth/password` | `{current, new}` | `{ok:true}` |

### Clinician Admin (admin only)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/doctors` | — | `[{id, name, email, role}, ...]` |
| POST | `/api/doctors` | `{name, email, password}` | `{id, name, email, role:"doctor"}` |
| POST | `/api/doctors/{id}/reset-password` | — | `{password: "temp123"}` |

### Patients
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/patients` | — | `[{id, doctor_id, name, dob, notes, consent, created, assessment_count, last_assessment}, ...]` |
| POST | `/api/patients` | `{name, dob, notes?, consent:true}` | patient object |
| GET | `/api/patients/{id}` | — | patient + `assessments[]` (each `report` parsed JSON) |

### Scans
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/api/patients/{id}/scans` | multipart `file` (PNG/JPEG/DICOM ≤10 MB) | `{id, width, height, result:{status:"not_analyzed", probabilities:null, message:...}}` |
| GET | `/api/scans/{id}/image` | — | binary PNG (`Cache-Control: no-store`) |
| DELETE | `/api/scans/{id}` | — | `{ok:true}` |

### Exercises (practice, unvalidated)
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/api/patients/{id}/exercises` | — | `{id, words:[4], study_seconds:8, notice:...}` |
| POST | `/api/exercises/{id}/ready` | — | `{attention:[...], sequence:[...], instruction:...}` |
| POST | `/api/exercises/{id}/complete` | `{recall:string, attention:0-3, sequence:int}` | `{memory, memory_max:4, attention, attention_max:1, reasoning, reasoning_max:1, total, maximum:6, instrument, validated:false}` |

### Assessments
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/api/patients/{id}/assessments` | `{scan_id?, exercise_id?, confirmed_mri:false}` | `{id, report:{risk:null, risk_status, cognitive?, imaging?, mri_confirmed, recommendations[], limitations[]}}` |
| PUT | `/api/assessments/{id}/review` | `{note:string}` | `{ok:true}` |
| DELETE | `/api/assessments/{id}` | — | `{ok:true}` |

### Audit & Backup (admin only)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/audit` | — | `[{id, action, target, created, doctor}, ...]` (500 most recent) |
| GET | `/api/backup` | — | ZIP stream (`neurovision-backup-YYYYMMDD.zip`) containing `neurovision.db` + `uploads/*.png` |

### Model Status
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/api/model` | — | `{model, device, classes, status}` (from `ml.inference.status()`) |

## 3. Run FastAPI Server Locally

```bash
cd D:\College\KLH\2nd Year\Odd sem\Projects\zaid bhai\NeuroVision-AI
# using the existing venv
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --port 8000
# open http://localhost:8000
```

- First visit runs `/api/auth/setup` (creates admin clinician).
- Session cookie is `neurovision_session` (HttpOnly, SameSite=Strict, 8 h TTL).
- Set `NEUROVISION_HTTPS=1` to enable `secure` on the cookie.
- Database is `data/neurovision.db` (SQLite, created on first run).

## 4. Known `web/ui.js` `esc()` Bug

**File:** `web/ui.js`, line 57–59

```js
export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&', '<': '<', '>': '>', '"': '"', "'": '&apos;' }[c]));
}
```

**Bug:** The replacement map uses literal entity names (`&`, `<`, etc.) instead of the correct HTML entity references (`&amp;`, `&lt;`, `&gt;`, `&quot;`, `&#39;` or `&apos;`). This means **no escaping actually occurs** — the function returns the original string unchanged for all five characters.

**Fix (one-liner):**

```js
export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
```

**Impact:** Any user-supplied string rendered via `esc()` (patient names, notes, audit targets, toast messages, dialog content, error messages) is currently vulnerable to XSS. The fix restores intended escaping.

## 5. Handoff Checklist for Frontend Engineer

- [ ] Apply the `esc()` fix above and run `test_ui_full.py` (covers escaping cases).
- [ ] Verify all pages load via the router in `app.js` (hash-based, e.g., `#/patients`).
- [ ] Check that `api.js` constants match the endpoint table above (no drift).
- [ ] Confirm `styles.css` uses only CSS custom properties — no hard-coded colours outside `:root`.
- [ ] Ensure no `console.log` remains in production paths (search `web/` for `console.`).
- [ ] Remove `test-bundle.js`, `test-compat.js` from production build if present.
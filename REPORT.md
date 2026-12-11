# NeuroVision-AI — Full Project Report

| Field | Value |
| --- | --- |
| Project | NeuroVision-AI |
| Type | Local, clinician-facing research prototype |
| Version | `0.1.0` (`backend/app.py`) |
| Stack | FastAPI + SQLite + vanilla JavaScript SPA + PyTorch ResNet-18 |
| Location | `D:\College\KLH\2nd Year\Odd sem\Projects\zaid bhai\NeuroVision-AI` |
| Repository | Not a Git repository; no commit history or tags |
| License | No `LICENSE` file was found |
| Author / course | Not recorded anywhere in the project |
| Report date | 2026-12-07 |
| Evidence base | Source code, SQLite database, model artifacts, documentation, and test runs performed on this machine |

> **Status: research prototype, not a medical device.** The application stores real-looking patient records and MRI images, but its model outputs are uncalibrated research class probabilities. It provides no diagnosis, no disease-risk percentage, and no clinically validated cognitive score. It is loopback-only and has not had a privacy, security, clinical, or deployment review.

---

## Contents

1. [Executive summary](#1-executive-summary)
2. [What the project is](#2-what-the-project-is)
3. [Problem statement and objectives](#3-problem-statement-and-objectives)
4. [Scope](#4-scope)
5. [Repository map](#5-repository-map)
6. [Architecture](#6-architecture)
7. [Technology stack](#7-technology-stack)
8. [Backend](#8-backend)
9. [Machine-learning subsystem](#9-machine-learning-subsystem)
10. [Frontend](#10-frontend)
11. [Security, privacy, and clinical safety](#11-security-privacy-and-clinical-safety)
12. [Testing and verification](#12-testing-and-verification)
13. [Current workspace state](#13-current-workspace-state)
14. [Setup and operation](#14-setup-and-operation)
15. [Documentation and project hygiene](#15-documentation-and-project-hygiene)
16. [Recommendations](#16-recommendations)
17. [Conclusion](#17-conclusion)
18. [Appendix A — File inventory](#appendix-a--file-inventory)
19. [Appendix B — Glossary](#appendix-b--glossary)
20. [Appendix C — Evidence and reproduction commands](#appendix-c--evidence-and-reproduction-commands)

---

## 1. Executive summary

NeuroVision-AI is a complete, locally hosted web application for a single clinical workspace. A clinician can register patients, attach a de-identified 2D MRI slice, optionally run a short memory/attention exercise, save a structured observation report, add a review note, print or export the report, compare a patient's history, and delete records for retention. Administrators can create clinician accounts, reset passwords, inspect an audit trail, and download a ZIP backup.

The strongest part of the project is its **explicit safety framing**. The model is described as a research baseline, missing checkpoints fail closed, blank or saturated images are rejected, probabilities are labelled uncalibrated, risk is always reported as unavailable, and the documentation states that the near-perfect internal metrics are not clinical evidence. The UI, API, and report all repeat that framing rather than hiding it.

The weakest parts are **shipping quality and test truthfulness**:

- `esc()` in `web/ui.js` is effectively a **no-op**. Its replacement map maps `&`, `<`, `>`, and `"` to themselves, so interpolated patient names, notes, audit entries, and review text can inject HTML. This is a stored-XSS/HTML-injection defect.
- The Node frontend suite does **not test the production UI**. It loads `web/test-compat.js`, a separate legacy compatibility bundle, and currently **fails 2 of 4 tests**.
- Running `pytest -q` at the repository root produces **2 collection errors**, because the root Playwright scripts require a server on port 8001. `pytest tests -q` passes **16 tests**.
- The password-change endpoint requires the **current** password to be at least 12 characters, while setup allows 6. The seeded admin password `admin123` is 8 characters, and admins cannot reset their own password, so that account cannot change its password through the UI.
- Documentation contradicts itself and the workspace: README says no checkpoint is bundled, then calls a bundled run the bundled checkpoint; AGENT says cognitive practice was removed, while the backend, tests, and README still implement it; README says there are no default accounts, while the live database contains `admin123@gmail.com / admin123`.
- There is no Git history, no license, and roughly 40 one-off `fix-esc*.js` scripts remain in the project root.

**Overall assessment:** a capable final-year-style research prototype with unusually honest ML documentation, undermined by a real escaping bug, a misleading frontend test suite, and prototype-grade operational hygiene. It is suitable for a local demonstration with fictional data only, after the P0 fixes in [Recommendations](#16-recommendations).

---

## 2. What the project is

NeuroVision-AI is a **doctor-focused, local research workspace** that combines four things in one application:

1. **Patient records** — name, date of birth, free-text context, consent flag, and per-clinician ownership.
2. **2D MRI slice handling** — PNG/JPEG or a single-frame DICOM MR slice, decoded and re-encoded server-side so metadata is stripped.
3. **An optional cognitive practice exercise** — four words, attention and reasoning questions, server-side scoring, explicitly marked unvalidated.
4. **Clinician-reviewed reports** — a printable/exportable document that combines the image, any research model output, practice observations, conservative recommendations, limitations, and a clinician's review note.

The README states that the project is a new implementation inspired by a supplied brief and the public reference UI at `github.com/mdzaid-77/NeuroVision-AI`; it says no source code or trained model was copied from that repository. The reference belongs to its original author.

The application is served by FastAPI on `127.0.0.1:8000`. The frontend is plain HTML/CSS/ES modules with no build step and no npm dependencies. Data lives in a local SQLite database and a local uploads folder. Optional HTTPS uses a generated self-signed certificate.

### Intended user journey

1. First visit: create the workspace administrator account.
2. Administrator creates clinician accounts; each clinician signs in separately.
3. Clinician registers a patient and confirms permission to store observations.
4. Clinician starts an assessment and uploads an image (the UI requires an image; the API accepts an image or a completed exercise).
5. If an image is supplied and the clinician confirms it is an MRI, the server may run the configured research checkpoint.
6. Clinician saves the report, adds review notes, prints/Save-as-PDF, or exports JSON.
7. Clinician can compare saved assessments in the patient profile.
8. Records can be deleted individually or as a whole patient, subject to reference rules.
9. Administrator can review the last 500 audit entries and download a ZIP backup of the database and images.

---

## 3. Problem statement and objectives

The repository does not contain a formal requirements or design specification. The following objectives are **inferred from the README, UI copy, API behaviour, and model plan**:

- Give a single clinician a private, local place to organise de-identified MRI slices, cognitive observations, and narrative reports without a cloud service.
- Keep every patient record scoped to the clinician who created it, with an administrator able to manage accounts rather than read all records.
- Make the research status of the model impossible to miss: no diagnosis, no risk score, no fallback predictions, no invented confidence.
- Provide a reproducible ML baseline with patient-grouped splits, duplicate rejection, held-out evaluation, interval estimates, and calibration reporting.
- Make retention practical: delete a report, an image, an exercise, or an entire patient, with an audit trail.
- Stay runnable on a student laptop with Python and optional CUDA, without Docker, a database server, or a frontend toolchain.

The project explicitly does **not** try to predict future Alzheimer's disease, replace a radiologist, or produce a clinical risk category.

---

## 4. Scope

### In scope (implemented)

| Area | Implemented capability |
| --- | --- |
| Authentication | First-run admin setup, login, logout, self password change, session expiry, login throttling |
| Multi-clinician | Admin-created clinician accounts, admin password reset, per-owner record isolation |
| Patients | Create, list, view, delete; DOB validation; consent required; free-text notes |
| Imaging | PNG/JPEG or single-frame DICOM MR upload; size/dimension limits; metadata stripping; re-encoded PNG storage |
| Cognitive practice | Four-word study, attention question, sequence question, delayed recall; server scoring; 30-minute answer expiry |
| Assessments | Create from image and/or completed exercise; optional research inference; immutable report snapshot |
| Reports | Printable document, review note, JSON export, risk-unavailable banner, limitations |
| Administration | Clinician management, audit trail, ZIP backup |
| ML | Manifest validation, patient-grouped split, ResNet-18 training, evaluation, interval/calibration metrics, checkpoint contract |
| Safety | Fail-closed inference, image sanity gate, explicit non-clinical labelling |

### Out of scope (stated or evident)

- Clinical diagnosis, prognosis, or calibrated disease risk.
- 3D NIfTI volumes or assembled DICOM series.
- MRI anatomy detection, registration, skull stripping, bias correction, or acquisition QC.
- A validated cognitive instrument (the exercise is not MMSE or MoCA).
- Multimodal fusion with a trained weighting scheme.
- External or prospective validation.
- Patient portal, self-service registration, or email password reset.
- Encryption at rest, managed identity, compliance certification, or production deployment.
- Multi-site deployment, high availability, or horizontal scaling.

---

## 5. Repository map

```
NeuroVision-AI/
├── backend/
│   ├── app.py            FastAPI application, SQLite schema, auth, uploads, reports, audit, backup
│   ├── seed.py           Fictional demo workspace (refuses if any account exists)
│   └── cert.py           Self-signed certificate generator for local HTTPS
├── ml/
│   ├── build_manifest.py Kaggle folder tree → manifest CSV, duplicate skipping
│   ├── data.py           Manifest validation, preprocessing contract, image quality gate
│   ├── prepare.py        Seeded patient-grouped train/val/test split
│   ├── train.py          ResNet-18 training, validation selection, held-out metrics
│   ├── evaluate.py       Re-evaluate a checkpoint without retraining
│   └── inference.py      Optional checkpoint inference; no fallback
├── web/
│   ├── index.html        Shell, toast region, dialog element
│   ├── app.js            Boot, routing, event delegation, wizard/report actions
│   ├── api.js            Central same-origin API client
│   ├── state.js          Small observable store
│   ├── ui.js             Icons, helpers, toasts, dialogs, escaping helper
│   ├── components.js     Reusable UI primitives
│   ├── styles.css        Design tokens, responsive layout, print styles
│   ├── test-compat.js    Legacy compatibility bundle used by the Node tests
│   ├── test-bundle.js    Additional test bundle
│   ├── mark.svg          Logo mark
│   └── pages/            overview, patients, patient, assessment, reports, report,
│                         model, auth, admin
├── tests/
│   ├── test_api.py       API, auth, ownership, retention, audit, backup, DICOM
│   ├── test_ml.py        Manifests, splits, quality gate, training/inference smoke test
│   └── test_frontend.mjs Node tests against test-compat.js
├── docs/
│   ├── MODEL-PLAN.md     Model scope, evidence requirements, leakage/limitations
│   └── VERIFICATION.md   Dated verification record and unverified claims
├── artifacts/
│   ├── resnet18-4class-run1/  Current 4-class research checkpoint + metrics + model card
│   ├── resnet18-gpu-run1/     Binary control/AD GPU run + evaluated metrics
│   └── resnet18-run1/         Older CPU binary baseline
├── data/                 Ignored runtime data: SQLite DB, uploads, Kaggle images, dev cert/key
├── start.ps1             Windows launcher (HTTP or self-signed HTTPS)
├── requirements*.txt     Runtime, ML, and dev pins
├── README.md             User-facing documentation
├── AGENT.md              Implementation/runbook notes
├── findings.md           Frontend audit notes
├── progress.md           Implementation progress log
├── task_plan.md          Stale phase plan
├── test_ui_full.py       Root Playwright suite (requires server on :8001)
├── test_wizard.py        Root Playwright wizard suite (requires server on :8001)
└── fix-esc*.js (~40)     One-off repair scripts left in the root
```

`data/` is intentionally ignored by `.gitignore`, but the project is not currently a Git repository. The Kaggle dataset, uploads, SQLite database, a development private key, and a development certificate all exist locally.

---

## 6. Architecture

### 6.1 Runtime topology

```mermaid
flowchart LR
    B[Clinician browser] -->|same-origin fetch + HttpOnly cookie| A[FastAPI / Uvicorn]
    A -->|serve static files| W[web/ SPA]
    A -->|SQL| DB[(data/neurovision.db)]
    A -->|re-encoded PNGs| UP[(data/uploads/)]
    A -->|in-process call| ML[ml.inference]
    ML -->|load + validate| CK[model.pt + metadata]
    A -->|optional| CERT[dev self-signed cert]
```

There is no separate API gateway, message queue, cache, or external database. Inference runs in the same Python process as the web API. The browser and API are always same-origin, which is why the app can rely on `SameSite=strict` cookies and an Origin check instead of a CORS configuration.

### 6.2 Component responsibilities

| Component | Responsibility | Key file |
| --- | --- | --- |
| Browser SPA | Routing, forms, wizard, report rendering, print/export | `web/app.js`, `web/pages/*` |
| API client | JSON/FormData requests, error normalisation, 401 expiry event | `web/api.js` |
| API server | Auth, validation, ownership, uploads, scoring, reports, audit, backup | `backend/app.py` |
| Persistence | SQLite database and PNG upload files | `data/` (`NEUROVISION_DATA` override) |
| ML runtime | Checkpoint status and optional prediction | `ml/inference.py`, `ml/data.py` |
| ML pipeline | Manifest → split → train → evaluate | `ml/build_manifest.py`, `ml/prepare.py`, `ml/train.py`, `ml/evaluate.py` |
| Launcher | Venv check, optional cert, Uvicorn on loopback | `start.ps1`, `backend/cert.py` |

### 6.3 Assessment request flow

```mermaid
sequenceDiagram
    participant C as Clinician
    participant S as SPA
    participant A as FastAPI
    participant M as ml.inference

    C->>S: Choose image, confirm MRI
    S->>A: POST /api/patients/{id}/scans (multipart)
    A->>A: Decode, size/type checks, re-encode, strip metadata
    A-->>S: Scan ID + pixel-only preview
    C->>S: Save assessment
    S->>A: POST /api/patients/{id}/assessments
    alt Image present and clinician confirmed MRI
        A->>M: predict(image)
        M->>M: Quality gate + checkpoint contract check
        M-->>A: Research probabilities or unavailable/error
    end
    A->>A: Build report JSON, persist, audit
    A-->>S: Saved report
```

### 6.4 Trust boundaries

- **Browser → API:** authenticated cookie; state-changing requests checked for cross-origin `Origin`; all write payloads validated by Pydantic models with `extra='forbid'`.
- **Uploaded file → image decoder:** untrusted bytes; limited to PNG/JPEG/DICOM, dimension and pixel-count caps, re-encoding before storage.
- **API → model:** local trusted checkpoint path from an environment variable; metadata contract checked; failures fail closed.
- **API → SQLite/uploads:** both local and unencrypted; access control is entirely at the application layer.
- **Administrator → clinician records:** administrators manage accounts and read the audit log, but patient access remains owner-scoped.

---

## 7. Technology stack

| Layer | Technology | Pinned version | Role |
| --- | --- | --- | --- |
| Language | Python | 3.12 | Backend and ML |
| Web framework | FastAPI | `0.128.5` | Routes, validation, dependency injection |
| ASGI server | Uvicorn | `0.40.0` | Loopback server |
| Multipart | python-multipart | `0.0.22` | Upload parsing |
| Imaging | Pillow | `12.1.0` | Decode, EXIF transpose, re-encode |
| DICOM | pydicom | `3.0.2` | Single-frame MR slice parsing |
| Crypto | cryptography | `46.0.5` | Self-signed certificate generation |
| Database | SQLite (stdlib) | bundled | Records, sessions, audit |
| ML | PyTorch | `2.11.0` | ResNet-18 training/inference |
| ML | torchvision | `0.26.0` | ResNet-18 architecture and transforms |
| ML | scikit-learn | `1.8.0` | Metrics |
| Dev/test | pytest | `9.1.1` | Python test runner |
| Dev/test | httpx | `0.28.1` | FastAPI test client transport |
| Frontend | Native HTML/CSS/ES modules | n/a | No framework, no build |
| Frontend tests | Node.js test runner | Node 24.11.1 observed | `node --test` |
| Browser E2E | Playwright (Python) | installed in venv | Root scripts, not part of `tests/` |

Runtime requirements are intentionally split:

- `requirements.txt` — run the platform without ML.
- `requirements-ml.txt` — includes runtime plus PyTorch, torchvision, scikit-learn.
- `requirements-dev.txt` — includes runtime plus pytest and httpx.

PyTorch is optional at runtime: without a configured checkpoint, the application still runs and reports imaging as unavailable.

---

## 8. Backend

### 8.1 Modules

| File | Purpose |
| --- | --- |
| `backend/app.py` | Single-file application: settings, schema, auth, middleware, all routes, image processing, exercise logic, report generation, audit, backup |
| `backend/seed.py` | Creates a fictional demo workspace in an empty database |
| `backend/cert.py` | Generates an RSA-2048 self-signed certificate for `127.0.0.1` |

`backend/app.py` is about 605 lines and holds the entire server implementation. That keeps the project easy to run and inspect, but it couples HTTP handling, persistence, security, imaging, scoring, and report composition in one module.

### 8.2 Startup and configuration

| Setting | Default | Override |
| --- | --- | --- |
| Data directory | `<project>/data` | `NEUROVISION_DATA` |
| Database | `<data>/neurovision.db` | via data directory |
| Uploads | `<data>/uploads/` | via data directory |
| Checkpoint | none | `NEUROVISION_MODEL` |
| Secure cookie | off | `NEUROVISION_HTTPS=1` (set by `start.ps1 -Https`) |
| Host/port | `127.0.0.1:8000` | `start.ps1 -Port` |
| Session lifetime | 8 hours | fixed |
| App version | `0.1.0` | fixed |

Paths are resolved relative to the project, not the launching directory, so starting Uvicorn from another folder does not silently create a second empty database.

### 8.3 Database schema

SQLite foreign-key enforcement is enabled. The schema is created on import if missing. Existing databases predating multi-clinician support get a `role` column added with default `doctor`.

| Table | Columns | Notes |
| --- | --- | --- |
| `doctors` | `id` PK, `name`, `email` UNIQUE, `password`, `role` | Password stored as `salt:pbkdf2_sha256_hex`; role is `admin` or `doctor` |
| `sessions` | `token` PK, `doctor_id` FK, `expires` | `token` is the SHA-256 hex of the cookie value, not the cookie itself |
| `patients` | `id` PK, `doctor_id` FK, `name`, `dob`, `notes`, `consent`, `created` | Owned by one clinician |
| `scans` | `id` PK, `patient_id` FK, `filename`, `created`, `result` | `result` defaults to `not_analyzed`; image lives in uploads |
| `exercises` | `id` PK, `patient_id` FK, `created`, `stage`, `secret`, `result` | `secret`/`result` support the staged exercise |
| `assessments` | `id` PK, `patient_id` FK, `created`, `scan_id` UNIQUE, `exercise_id` UNIQUE, `report`, `review`, `reviewed` | `report` is a JSON snapshot; scan/exercise can belong to at most one saved assessment |
| `login_attempts` | `client`, `created` | Supports per-IP throttling |
| `audit_log` | `id` AUTOINCREMENT, `doctor_id`, `action`, `target`, `created` | Append-only from the application's perspective; no tamper-evident chain |

Notable schema decisions:

- No `ON DELETE CASCADE` clauses; the application performs cascade cleanup explicitly. This is safer for removing image files, but it means correctness depends on route code.
- `assessments.scan_id` and `assessments.exercise_id` are `UNIQUE`, enforcing one-to-one reuse at the database level.
- Timestamps are Unix seconds and rendered in the browser's local timezone.
- The audit log stores the actor ID and target text, not a full before/after diff.

### 8.4 API surface

All routes are under `/api` except the `/health` alias and the static file mount at `/`.

| Method | Path | Access | Purpose |
| --- | --- | --- | --- |
| GET | `/api/health` | Public | Status + `setup_required` + purpose string |
| GET | `/health` | Public | Alias for stale tabs |
| POST | `/api/auth/setup` | Public, once | Create the first account as administrator |
| POST | `/api/auth/login` | Public, throttled | Verify credentials and start an 8-hour session |
| GET | `/api/auth/me` | Session | Current clinician identity/role |
| POST | `/api/auth/logout` | Session | Delete session and clear cookie |
| POST | `/api/auth/password` | Session | Change own password; other sessions revoked |
| GET | `/api/doctors` | Admin | List clinician accounts |
| POST | `/api/doctors` | Admin | Create a clinician account |
| POST | `/api/doctors/{doctor_id}/reset-password` | Admin | Generate and return a temporary password |
| GET | `/api/patients` | Session | List the signed-in clinician's patients |
| POST | `/api/patients` | Session | Register a patient with consent |
| GET | `/api/patients/{patient_id}` | Session, owner | Patient detail + assessment history |
| DELETE | `/api/patients/{patient_id}` | Session, owner | Cascade delete patient, records, and images |
| GET | `/api/model` | Session | Checkpoint status/metadata (`research_ready`, `unavailable`, `error`) |
| POST | `/api/patients/{patient_id}/scans` | Session, owner | Upload and store a PNG/JPEG/DICOM slice |
| GET | `/api/scans/{scan_id}/image` | Session, owner | Serve the stored re-encoded image |
| DELETE | `/api/scans/{scan_id}` | Session, owner | Delete an unreferenced scan |
| POST | `/api/patients/{patient_id}/exercises` | Session, owner | Start a cognitive exercise |
| POST | `/api/exercises/{exercise_id}/ready` | Session, owner | Mark study period complete, return questions |
| POST | `/api/exercises/{exercise_id}/complete` | Session, owner | Submit answers and score |
| DELETE | `/api/exercises/{exercise_id}` | Session, owner | Delete an unreferenced exercise |
| POST | `/api/patients/{patient_id}/assessments` | Session, owner | Save an assessment/report |
| PUT | `/api/assessments/{assessment_id}/review` | Session, owner | Add or update the clinician review note |
| DELETE | `/api/assessments/{assessment_id}` | Session, owner | Delete a report |
| GET | `/api/audit` | Admin | 500 newest audit entries |
| GET | `/api/backup` | Admin | ZIP of database snapshot + stored PNGs |

Static files from `web/` are mounted at `/`, so `/` serves `index.html` and the SPA assets.

### 8.5 Authentication and sessions

- **Password hashing:** PBKDF2-HMAC-SHA256, 600,000 iterations, 16-byte random salt, stored as `salt:hash`.
- **Comparison:** `hmac.compare_digest` for password checks and token comparisons where applicable.
- **Session token:** `secrets.token_urlsafe(32)`; the cookie contains the raw token, the database stores only its SHA-256 hex digest.
- **Cookie:** HttpOnly, `SameSite=strict`, `Secure` when HTTPS mode is enabled, 8-hour `max_age`.
- **Expiry:** queries require `expires > now`; expired sessions are cleaned during login.
- **Password change:** verifies the current password, updates the hash, deletes all other sessions for that clinician, and keeps the current session.
- **Admin reset:** generates a temporary URL-safe password and returns it once; the endpoint refuses to reset the caller's own account, directing them to self-service change.
- **Login throttle:** records attempts per client IP and rejects after 10 attempts in 15 minutes.

**Password policy inconsistency:** `Setup` and `Credentials` allow 6–128 characters, but `PasswordChange` requires **both** `current` and `new` to be 12–128. An account created with a 6–11 character password cannot satisfy the change endpoint's validation for `current`. The seeded/demo admin `admin123` is 8 characters, and admins cannot reset their own password, so this account cannot change its password through the API or UI.

### 8.6 Request protections

| Protection | Implementation |
| --- | --- |
| Cross-origin writes | Non-GET/HEAD/OPTIONS requests with an `Origin` header not equal to the server base URL are rejected with 403 |
| Body size | `Content-Length` over 11 MB rejected with 413 (leaves multipart overhead above the 10 MB file limit) |
| MIME sniffing | `X-Content-Type-Options: nosniff` |
| Framing | `X-Frame-Options: DENY` and CSP `frame-ancestors 'none'` |
| Referrer leakage | `Referrer-Policy: same-origin` |
| Script injection | CSP `script-src 'self'`, `object-src 'none'`, `base-uri 'self'` |
| Styles | CSP allows `'unsafe-inline'` for styles because the UI uses inline styles |
| API caching | `Cache-Control: no-store` on `/api/` responses |
| Input shape | Pydantic models inherit `extra='forbid'` and strip whitespace |

There is no CSRF token. The combination of same-origin enforcement, `SameSite=strict`, and a JSON/form API is the intended mitigation. State-changing requests with no `Origin` header (for example, non-browser clients) are not blocked by the Origin check.

There is no global request rate limit, no account lockout beyond the per-IP login throttle, no MFA, and no security headers for HSTS (self-signed local HTTPS only).

### 8.7 Patient validation and ownership

- Name: 2–100 characters.
- DOB: real date from 1900 through today.
- Notes: up to 4,000 characters.
- Consent: required boolean.
- Every patient query includes `doctor_id = current doctor`.
- Scans, exercises, and assessments are reached through an owned patient; helpers raise 404 rather than revealing another clinician's record.
- Admin role grants account/audit/backup access, not a bypass of patient ownership.

### 8.8 Image ingestion

1. Accept multipart upload up to 10 MB.
2. Detect PNG/JPEG or DICOM.
3. For PNG/JPEG: open with Pillow, reject images below 64 px on either side or above 16 megapixels, apply EXIF orientation, convert to RGB, clear metadata (`image.info.clear()`), and re-encode as PNG.
4. For DICOM: require `Modality == MR`, a single frame, minimum 64 px, at most 16 megapixels; apply window centre/width rescaling when present; convert to 8-bit RGB.
5. Store only the re-encoded pixel data with a generated filename; no original filename metadata, EXIF, or DICOM tags are retained.
6. Serve the stored image only to the owning clinician.
7. At assessment time, if the clinician confirms the image is an MRI and a checkpoint is configured, pass the stored image to `ml.inference.predict`.

This is pixel-only storage, not anonymisation of the image content. Burned-in identifying text remains the uploader's responsibility, and the application says so.

### 8.9 Cognitive exercise

- Word pool: 12 words; 4 are selected per attempt.
- Study stage: words shown for a minimum of 8 seconds before questions unlock.
- Attention question: choose the different number from `4721 / 4721 / 4727 / 4721` (correct index 2).
- Reasoning/sequence question: `2, 4, 8, 16` → `32`.
- Delayed recall: type the four studied words with the list hidden.
- Score: memory out of 4 + attention out of 1 + reasoning out of 1 = **6**.
- Answers expire after 30 minutes.
- Result carries `validated: False`.

The exercise exists in the backend, tests, and README. The current UI assessment wizard is image-only and the save button is disabled without a scan, so the exercise cannot be reached through the redesigned UI. `AGENT.md` says the cognitive step was removed; that is only true of the UI, not the server.

### 8.10 Assessment and report generation

An assessment requires at least one of:

- a scan owned by the patient, or
- a completed exercise owned by the patient.

A scan or exercise can be referenced by only one saved assessment. If a scan is present and the clinician checked `confirmed_mri`, the server attempts research inference. Otherwise the scan result remains `not_analyzed`.

The stored report is a JSON snapshot that includes:

- patient identity and age at save time,
- scan metadata and, when available, research class probabilities,
- exercise observations with an explicit unvalidated flag,
- model metadata snapshot,
- `risk: null`,
- `risk_status: "Unavailable — no clinically validated risk model"`,
- conservative discussion prompts and limitations.

The report never computes a disease-risk percentage and never fuses image and exercise outputs into a score.

### 8.11 Deletion and retention

- A scan or exercise referenced by a saved assessment cannot be deleted directly; delete the assessment first.
- Deleting an assessment leaves its scan/exercise in place, where they can then be removed.
- Deleting a patient cascades through assessments, exercises, and scans and removes stored image files.
- Uploads from an abandoned wizard remain until the patient is deleted.
- No scheduled retention job or automatic purge exists; retention is manual.

### 8.12 Audit and backup

**Audit events** include setup, login, logout, password change, account create/reset, patient create, scan upload, exercise start/complete, assessment create/review/delete, scan delete, exercise delete, and patient delete. The administrator page shows the newest 500 entries.

**Backup** uses the SQLite online backup API to make a consistent snapshot in a temporary file, then builds a ZIP containing `neurovision.db` and `uploads/*.png`. The download is named `neurovision-backup-YYYYMMDD.zip`. Backups are unencrypted and do not include model artifacts or configuration.

---

## 9. Machine-learning subsystem

### 9.1 Positioning

The model is a **2D ResNet-18 slice classifier**, described as an engineering baseline. It classifies a single slice into research groups. It does not predict future Alzheimer's disease, does not ingest a volume, and does not produce a diagnosis or risk score.

Four-class label set: `control`, `mild`, `moderate`, `verymild` (severity-adjacent research groups derived from Kaggle folder names, not clinical diagnoses).

Binary historical label set: `control`, `ad`.

### 9.2 Dataset present in the workspace

The public Kaggle "Alzheimer's Dataset (4 class of images)" is present under `data/kaggle/Alzheimer_MRI_4_classes_dataset`:

| Folder | Mapped label | Images | Subjects (per folder numbering) |
| --- | --- | ---: | ---: |
| `NonDemented` | `control` | 3,200 | 32 |
| `VeryMildDemented` | `verymild` | 2,240 | 32 |
| `MildDemented` | `mild` | 896 | 32 |
| `ModerateDemented` | `moderate` | 64 | 32 |
| **Total** | | **6,400** | **128** |

The helper scopes subject IDs to the class folder (for example `nondemented-7`) because the Kaggle copy reuses numeric subject indexes across folders. The README warns that the dataset has known overlap and leakage concerns and that its classes are not clinical diagnoses.

Manifests and splits present:

- `data/manifest.csv` — binary `control`/`ad` manifest.
- `data/split.csv` — binary split.
- `data/manifest-4class.csv` — four-class manifest.
- `data/split-4class.csv` — four-class split.

### 9.3 Pipeline stages

```mermaid
flowchart LR
    K[Kaggle folders] --> BM[ml.build_manifest]
    BM --> M[manifest.csv]
    M --> P[ml.prepare --seed 42]
    P --> S[split.csv]
    S --> T[ml.train]
    T --> CK[model.pt]
    T --> MC[model-card.json]
    T --> MT[metrics.json]
    CK --> E[ml.evaluate]
    E --> ME[metrics-evaluated.json]
    CK --> I[ml.inference]
    I --> APP[FastAPI assessment]
```

Commands documented in the README:

```powershell
# 1. Convert the Kaggle folder tree into a manifest
.\.venv\Scripts\python.exe -m ml.build_manifest data\kaggle data\manifest.csv

# 2. Create a seeded, patient-grouped split
.\.venv\Scripts\python.exe -m ml.prepare data\manifest.csv data\split.csv --seed 42

# 3. Train
.\.venv\Scripts\python.exe -m ml.train --manifest data\split.csv `
  --output artifacts\resnet18-gpu-run1 --epochs 10 --batch-size 16 `
  --imagenet --device auto --workers 4

# 4. Re-evaluate without retraining
.\.venv\Scripts\python.exe -m ml.evaluate --manifest data\split.csv `
  --checkpoint artifacts\resnet18-gpu-run1\model.pt `
  --output artifacts\resnet18-gpu-run1\metrics-evaluated.json
```

`--imagenet` explicitly permits downloading generic ImageNet initialization, which is not Alzheimer-trained. Omitting it uses random initialization.

### 9.4 Data validation and leakage controls

`ml/data.py` enforces:

- Required columns: `path`, `patient_id`, `label` (and `split` for a prepared split).
- PNG/JPEG only; files must decode.
- Empty values rejected.
- Exact duplicate decoded pixels rejected by SHA-256, so the same image cannot appear under two labels or splits.
- A patient cannot have conflicting labels.
- A patient cannot appear in more than one split.
- At least two classes; every class must appear in train, validation, and test.
- Paths in the split are stored relative to the split file's folder, so the project remains portable.

`ml/prepare.py`:

- Splits **by patient**, stratified by class, seeded (`--seed 42`).
- Test gets `max(1, round(0.15 × patients_in_class))`, then validation, then training.
- Requires at least 3 patients per class.
- Refuses to overwrite an existing output.

`ml/train.py`:

- Patient-weighted sampling and class-balanced loss to reduce slice-count and class-imbalance bias.
- Checkpoint selection by **patient-level validation log loss**, not test performance.
- Held-out test evaluation once per run.
- Saves CPU tensors for portability.

### 9.5 Training configuration (4-class run)

| Setting | Value |
| --- | --- |
| Architecture | ResNet-18, final fully connected layer replaced |
| Initialization | ImageNet |
| Optimizer | AdamW |
| Learning rate | `1e-4` |
| Weight decay | `1e-4` |
| Epochs | 10 |
| Batch size | 16 |
| Seed | 42 |
| Determinism | Deterministic settings enabled |
| Device | CUDA (auto-selected) |
| GPU | NVIDIA RTX 3050 6 GB Laptop GPU |
| PyTorch | `2.11.0+cu128` |
| Training time | ~565 seconds for the binary GPU run; 4-class run recorded separately |
| Output | `model.pt` (~42.7 MB), `metrics.json`, `model-card.json` |

### 9.6 Dataset splits

| Split | Four-class run | Binary GPU/CPU runs |
| --- | --- | --- |
| Train | 4,400 images / 88 patients | 4,550 images / 90 patients |
| Validation | 1,000 images / 20 patients | 988 images / 19 patients |
| Test | 1,000 images / 20 patients | 862 images / 19 patients |
| Test composition | 5 patients per class | 14 `ad`, 5 `control` |

The four-class test split's image counts are highly imbalanced by class because the source folders are imbalanced (the `moderate` class has only 64 images in total). Patient-level averaging prevents one class's slice count from dominating the metric, but the patient sample remains tiny.

### 9.7 Results

#### Four-class run (`artifacts/resnet18-4class-run1`)

| Metric | Value |
| --- | --- |
| Test patients | 20 (5 per class) |
| Test images | 1,000 |
| Patient-level log loss | **0.05143** |
| Balanced accuracy | **1.000** |
| ROC-AUC | **1.000** |
| Per-class recall | 5/5 for every class = 1.000 |
| Wilson 95% recall interval (each class) | **[0.5655, 1.000]** |
| Balanced-accuracy 95% interval | **[0.5655, 1.000]** |
| Expected calibration error | **0.04817** |
| Confusion matrix | 5×5 diagonal |
| Precision / recall / F1 | 1.000 for every class |
| Best validation log loss | 0.0718 at epoch 7 (10 epochs) |

Reliability bins: 1 patient at 0.7–0.8 confidence (mean 0.799), 3 at 0.8–0.9 (mean 0.865), 16 at 0.9–1.0 (mean 0.978). The model is confident and, on this test set, correct.

Model card: `research_only: true`, `clinically_validated: false`, created `2026-11-05T16:16:00Z`, labels `["control","mild","moderate","verymild"]`, manifest SHA-256 prefix `e7dfa…`.

There is no `metrics-evaluated.json` for this run; only the training-time `metrics.json`.

#### Binary GPU run (`artifacts/resnet18-gpu-run1`)

| Metric | Value |
| --- | --- |
| Test patients | 19 |
| Test images | 862 |
| Patient-level log loss | **0.05666** |
| Balanced accuracy | **1.000** |
| ROC-AUC | **1.000** |
| `ad` recall | 14/14, Wilson 95% **[0.7847, 1.000]** |
| `control` recall | 5/5, Wilson 95% **[0.5655, 1.000]** |
| Balanced-accuracy 95% interval | **[0.6751, 1.000]** |
| Expected calibration error | **0.04748** |
| Best validation log loss | 0.0327 at epoch 8 |

#### Binary CPU baseline (`artifacts/resnet18-run1`)

| Metric | Value |
| --- | --- |
| Test patients / images | 19 / 862 |
| Patient-level log loss | **0.0496** |
| Balanced accuracy | **1.000** |
| ROC-AUC | **1.000** |
| Recall | 14/14 `ad`, 5/5 `control` |

### 9.8 How to read these numbers

The point estimates are perfect, but the evidence is weak:

- **Only 20 (or 19) test patients.** A 5/5 per-class recall has a Wilson lower bound of 0.566; the true recall could plausibly be far below 1.0. A single misclassified patient would move balanced accuracy by 5–7 points.
- **Dataset shortcuts are likely.** `docs/VERIFICATION.md` explicitly warns that perfect scores may reflect leakage, acquisition differences, or folder-specific cues in the Kaggle data rather than disease signal. A synthetic gray image was once classified `ad` at 0.996, which motivated the current sanity gate.
- **No external validation.** All results come from one internal split of one public dataset.
- **No patient-level biological confirmation.** The Kaggle labels are dataset annotations, not verified clinical diagnoses.
- **Calibration is measured, not corrected.** An ECE of ~0.048 with near-perfect accuracy mostly reflects a handful of patients and high confidence; it does not establish calibration on a realistic mix.
- **Test was evaluated once per run**, but multiple runs and configurations exist, so informal selection across artifacts is possible.
- **No risk threshold.** Even if probabilities were calibrated, the application deliberately refuses to turn them into low/medium/high risk.

The honest conclusion is that the pipeline is mechanically sound and the metrics are **not evidence of clinical accuracy**.

### 9.9 Inference contract and status

`ml/inference.py`:

- Loads the checkpoint lazily, cached by modification time.
- Rejects a checkpoint whose metadata does not match the expected input contract, architecture, research-only flag, and label set.
- Never falls back to random predictions.
- Runs the image quality gate before inference.
- Returns research probabilities and a `research_only` marker.
- Exposes status: `research_ready`, `unavailable`, or `error`.

Input contract: `RGB MRI slice PNG/JPEG, resize 224x224, ImageNet normalization`.

Quality gate rejects:

- standard deviation below 5,
- fewer than 16 gray levels,
- more than 99% clipped black or white pixels,
- mean edge magnitude below 8.

Verification data in `docs/VERIFICATION.md`: eight real slices had std 71–95, 223–255 gray levels, and edge means 12–17; a uniform image had std 0; a simple gradient had edge mean 4. The gate is a sanity check, not an MRI detector, and does not verify anatomy or acquisition.

To connect a checkpoint:

```powershell
$env:NEUROVISION_MODEL = (Resolve-Path artifacts\resnet18-4class-run1\model.pt).Path
.\start.ps1
```

`GET /api/model` then reports the checkpoint state and labels.

---

## 10. Frontend

### 10.1 Architecture

- Plain HTML, CSS, and native ES modules; no bundler, transpiler, or npm runtime.
- `index.html` contains a skip link, `#app`, a toast region with `role="status"` and `aria-live`, and a `<dialog>` with `aria-modal`.
- `app.js` handles boot, auth gating, `pushState` navigation (`#page`), the application shell, event delegation, dialogs, and page rendering.
- `api.js` centralises same-origin requests, sends cookies, handles JSON and FormData, normalises errors, and dispatches `auth:expired` on 401 (except auth POSTs).
- `state.js` is a small observer store holding user, patients, doctors, audit, model, current page, selected patient, report, wizard state, and toasts.
- `ui.js` provides icons, formatting helpers, toasts, dialog focus handling, loading/error states, and `esc`.
- `components.js` provides buttons, inputs, selects, checkboxes, avatars, pills, empty states, tables, search, stepper, upload zone, model notice, probability bars, verdict block, summary rows, and form actions.

Navigation is client-side with `history.pushState`; unknown pages fall back to overview. Logout clears state. Escape closes the dialog.

### 10.2 Page map

| Page | File | Contents |
| --- | --- | --- |
| Overview | `web/pages/overview.js` | Welcome hero, three real-record metrics, recent patients, model status |
| Patients | `web/pages/patients.js` | Searchable directory, register-patient dialog |
| Patient | `web/pages/patient.js` | Demographics, context, assessment history, delete/new assessment |
| Assessment | `web/pages/assessment.js` | Three-step wizard: patient → MRI → review/save |
| Reports | `web/pages/reports.js` | Patients who have at least one saved report |
| Report | `web/pages/report.js` | Printable report, research banner, findings, review form, export/print/delete |
| Model & Evidence | `web/pages/model.js` | Checkpoint status/metadata, evidence narrative, NIA and PyTorch links |
| Auth | `web/pages/auth.js` | First-run setup, login, password change |
| Admin | `web/pages/admin.js` | Clinician table/create/reset, backup download, audit table |

The sidebar shows Overview, Patients, Assessment, Reports, and Model & Evidence; administrators also see Clinicians and Audit log.

### 10.3 Assessment wizard

- Step 1 selects or creates a patient.
- Step 2 uploads an image; drag/drop and file picker; client-side 10 MB cap; accepts PNG/JPEG/DICOM; shows a preview.
- Replacing an image deletes the previous upload.
- Step 3 requires the clinician to confirm the image is an MRI before research inference; the save action is disabled without a scan.
- The summary explicitly shows "Disease risk estimate: Not provided".
- DICOM uploads are converted to pixel-only PNG; the UI explains that metadata is stripped.
- The wizard does **not** include the cognitive exercise, despite backend support.

### 10.4 Report

The report is a document-style page with:

- research-use pill,
- patient name, age, DOB, and save date,
- a risk banner: "Research observations, not a risk score",
- MRI image and acquisition note,
- top research group plus probability bars, with an explanation that this is not a diagnosis,
- conservative recommendations and limitations,
- clinician review form or saved review note,
- delete, export JSON, and print actions.

The print stylesheet hides navigation and chrome so the browser's Print / Save as PDF produces a clean document.

### 10.5 Design system

- Accent: clinical teal `#0d9488`.
- Background: cool neutral `#f8fafc`.
- Ink: navy `#0f172a`.
- Fluid typography via `clamp`.
- Responsive breakpoints near 1400, 1100, 840, and 600 px.
- Focus-visible styles, reduced-motion handling, skip link, semantic headings, and status announcements.
- Inline SVG icon set (Lucide-style) instead of an icon dependency.
- No formal accessibility audit was found.

### 10.6 Escaping defect

`web/ui.js` defines `esc()` with a replacement map that maps characters to themselves:

```js
// Effective behaviour: & < > " are unchanged; only ' becomes &apos;
```

A direct Node import confirmed:

```text
input:  <script>alert(1)</script> & "x"
output: <script>alert(1)</script> & "x"
```

Because tables, patient names, notes, audit targets, doctor names, and review text are interpolated into `innerHTML`, this is a stored HTML-injection/XSS defect. The CSP (`script-src 'self'`) blocks inline `<script>` and inline event handlers, which materially reduces exploitability, but markup injection, phishing content, layout abuse, and style injection remain possible, and the helper is simply wrong. The ~40 root `fix-esc*.js` scripts suggest repeated unsuccessful attempts to repair it.

---

## 11. Security, privacy, and clinical safety

### 11.1 Implemented controls

| Control | Status |
| --- | --- |
| Password hashing | PBKDF2-HMAC-SHA256, 600k iterations, per-user salt |
| Session token storage | SHA-256 hashed at rest |
| Session cookie | HttpOnly, SameSite=strict, Secure in HTTPS mode |
| Session expiry | 8 hours, expired cleanup |
| Login throttling | 10 attempts / 15 minutes per client IP |
| Authorization | Owner-scoped patient graph; admin role for account/audit/backup |
| Cross-origin writes | Origin check |
| Input validation | Pydantic `extra='forbid'`, bounded fields, DOB range |
| Upload limits | 10 MB, ≥64 px, ≤16 MP, PNG/JPEG or single-frame MR DICOM |
| Metadata stripping | EXIF cleared; DICOM tags not persisted; pixels re-encoded |
| Security headers | nosniff, DENY framing, referrer policy, CSP |
| API caching | `no-store` |
| Audit trail | Append-only application log, 500 newest shown |
| Backup | Consistent SQLite snapshot + uploads in a ZIP |
| Fail-closed model | Missing/invalid checkpoint returns unavailable/error, no random fallback |
| Image sanity gate | Blank/saturated/near-uniform rejection |
| Report honesty | No risk score, explicit limitations, unvalidated exercise flag |

### 11.2 Findings

| Severity | Finding | Evidence |
| --- | --- | --- |
| **High** | `esc()` does not escape `&`, `<`, `>`, or `"`; stored HTML injection/XSS in multiple views | `web/ui.js`; direct Node check |
| **High** | Password change requires a 12-character **current** password, while setup allows 6; demo admin `admin123` (8 chars) cannot change its password, and admins cannot self-reset | `PasswordChange` model in `backend/app.py`; `/api/doctors/{id}/reset-password` self-check |
| **Medium** | Live database contains a weak demo admin (`admin123@gmail.com` / `admin123`), contradicting README's "no default passwords" | SQLite inspection |
| **Medium** | Node frontend tests exercise a legacy compatibility bundle, not production UI; 2 of 4 fail | `tests/test_frontend.mjs`, `node --test` output |
| **Medium** | Root `pytest -q` errors on Playwright collection when no server is running on :8001 | Root test run |
| **Medium** | No encryption at rest for SQLite, uploads, exports, or backups | `README.md`, schema, backup code |
| **Medium** | Development private key and certificate are stored under `data/` in the workspace | `data/devkey.pem`, `data/devcert.pem` |
| **Low** | No Git history, no license, no author metadata | Project root |
| **Low** | No CSRF token (mitigated by Origin + SameSite), no MFA, no global rate limit | Middleware/auth code |
| **Low** | Audit log is not tamper-evident; an administrator with filesystem access can edit it | Schema/design |
| **Informational** | Loopback-only and no production/privacy review | README boundaries |

The XSS finding deserves emphasis because the application stores free-text clinician notes and patient names and renders them back into administrative and report views. CSP reduces script execution but does not make unescaped interpolation acceptable. Fix the helper and add a regression test that imports the real module.

### 11.3 Privacy posture

- Records are unencrypted at rest.
- Backups and JSON exports contain patient details in plaintext.
- Printed reports and browser PDFs contain patient details.
- Uploaded pixels may still contain burned-in identifiers.
- Consent is a checkbox, not a managed consent record.
- Retention is manual; there is no policy engine or scheduled purge.
- Access is limited to local accounts, but there is no external identity provider or MFA.
- The README explicitly says to use fictional or de-identified data and not to expose the service to a network.

### 11.4 Clinical safety posture

The project is unusually careful here:

- The model is labelled a research baseline, not a diagnostic tool.
- Missing or invalid checkpoints fail closed.
- No random predictions are shown.
- Blank/saturated images are rejected before inference.
- Checkpoints with a mismatched preprocessing contract are rejected.
- The UI reports research class probabilities, never a disease-risk percentage.
- Risk is always `null`, with an explicit "no clinically validated risk model" status.
- The exercise is marked `validated: False` and is not presented as MMSE/MoCA.
- Image and exercise outputs are not fused into a score.
- Recommendations are conservative discussion prompts, not treatment advice.
- The report repeats the limitations.

The remaining clinical gap is not honesty but evidence: there is no external validation, no representative cohort, no clinical review, and no calibration/threshold study. The project says so itself.

---

## 12. Testing and verification

### 12.1 Automated suites

| Suite | Location | What it covers | Current status |
| --- | --- | --- | --- |
| Python API/ML | `tests/test_api.py`, `tests/test_ml.py` | Workflow, persistence, honest report, validation, authorization, fail-closed model, throttling, EXIF stripping, DICOM rules, admin roles, session revocation, deletion/audit, backup ZIP, manifests, splits, duplicates, quality gate, device selection, Kaggle ingest, synthetic training/inference, contract rejection | **16 passed** |
| Node frontend | `tests/test_frontend.mjs` | Loads `web/test-compat.js`; report escaping, clinician form/dialog handlers | **2 of 4 failed** |
| Playwright UI | root `test_ui_full.py`, `test_wizard.py` | Browser flows, 18 + 8 checks per `progress.md` | Not run; requires server on `127.0.0.1:8001` and test accounts |
| Syntax | `node --check web/app.js` | Parse the main module | **OK** |

### 12.2 Results observed for this report (2026-12-07)

```text
.\.venv\Scripts\python.exe -m pytest tests -q
16 passed in 24.27s

.\.venv\Scripts\python.exe -m pytest -q
2 collection errors (test_ui_full.py, test_wizard.py): connection refused on 127.0.0.1:8001

node --test tests\test_frontend.mjs
2 of 4 tests failed:
  - expected /&lt;script&gt;test&lt;\/script&gt;/ but compatibility renderer emitted
    &#60;script&#62;test&#60;/script&#62;
  - TypeError: handlers.click is not a function

node --check web/app.js
OK

direct import of web/ui.js
esc('<script>alert(1)</script> & "x"') returned the input unchanged
```

The Python suite is genuinely useful: it exercises the full API workflow, cross-clinician isolation, fail-closed inference, EXIF removal, DICOM modality/frame rejection, admin role checks, retention, audit, and backup contents. The frontend suite is not a reliable signal because it targets a different bundle from the one the app serves.

### 12.3 Historical verification (from `docs/VERIFICATION.md`)

- 28 October 2026 sessions: Python tests grew 8 → 13 → 16; Node tests 4 → 5; Uvicorn, HTTPS, seed, backup, and DICOM checks were run.
- Kaggle baseline: 6,400 JPEGs, binary merge, train 4,550 images / 90 patients, validation 988 / 19, test 862 / 19 (14 `ad`, 5 `control`).
- Best validation log loss 0.0376; test log loss 0.0496; balanced accuracy 1.0; ROC-AUC 1.0.
- The document warns that the perfect score is likely due to dataset shortcuts and that 19 patients is too small.
- A synthetic gray image was classified `ad` at 0.996, motivating the sanity gate.
- 5 November 2026: fixed absolute split paths, added the sanity gate, checkpoint contract, Wilson/bootstrap/ECE metrics, and the evaluate script.
- Gate statistics: real slices std 71–95, 223–255 gray levels, edge 12–17; uniform std 0; gradient edge 4.
- Evaluation reproduced 19 patients / 862 images, balanced accuracy 1.0, ROC-AUC 1.0, ECE 0.044, 17/19 patients at ≥0.90 confidence.
- GPU retrain: 565 seconds, best validation log loss 0.0327 at epoch 8, RTX 3050.
- Explicitly **not verified**: live browser visual/mobile/print behaviour, real clinical validity, 3D series, external cohort, privacy compliance, load/pen tests, production readiness.

### 12.4 Testing gaps

- No test imports the real `web/ui.js`; the escaping bug is invisible to the suite.
- No test covers the password-change minimum-length mismatch.
- No browser E2E run is part of `tests/`; the root scripts require a manually started server and are collected by plain `pytest`.
- No test covers the cognitive exercise through the redesigned UI, because the UI does not expose it.
- No test verifies that the 4-class checkpoint is the one currently connected, or that a saved report's model snapshot matches the live model.
- No load, penetration, fuzz, or accessibility test.
- No CI configuration was found.

---

## 13. Current workspace state

Inspected on 2026-12-07.

### Database (`data/neurovision.db`)

| Table | Rows |
| --- | ---: |
| doctors | 1 |
| patients | 1 |
| scans | 1 |
| exercises | 0 |
| assessments | 1 |
| audit_log | 9 |

The single account is `Admin / admin123@gmail.com / admin` with password `admin123` (8 characters). This matches `AGENT.md`'s demo credentials, not `backend/seed.py` (which would create three clinicians with `demo-password-2026` and five fictional patients) and not the README's claim that there are no default accounts.

Because `admin123` is shorter than the 12-character minimum on `PasswordChange.current`, this admin cannot use the change-password form. Because the admin reset endpoint refuses self-reset, the account is effectively locked to that password through the UI.

### Model artifacts

| Artifact | Size | Contents |
| --- | ---: | --- |
| `artifacts/resnet18-4class-run1` | 42.7 MB `model.pt` | 4-class research checkpoint, model card, metrics; no `metrics-evaluated.json` |
| `artifacts/resnet18-gpu-run1` | 42.7 MB `model.pt` | Binary GPU checkpoint, model card, metrics, `metrics-evaluated.json`, `VERIFICATION.md` |
| `artifacts/resnet18-run1` | 42.7 MB `model.pt` | Older CPU binary baseline, metrics, verification notes |

The artifacts are present locally, but whether the running app uses one depends on `NEUROVISION_MODEL`. The model card for the 4-class run records CUDA, an RTX 3050 6 GB Laptop GPU, and `torch 2.11.0+cu128`.

### Data and secrets

- `data/kaggle/Alzheimer_MRI_4_classes_dataset/` — 6,400 images.
- `data/archive.zip` — source archive.
- `data/manifest.csv`, `data/split.csv`, `data/manifest-4class.csv`, `data/split-4class.csv`.
- `data/devkey.pem` — development private key.
- `data/devcert.pem` — self-signed certificate.
- `data/uploads/` — stored patient images.

These are ignored by `.gitignore`, but the directory is not under version control, so "ignored" currently means only "present on disk".

### Repository hygiene

- No `.git` directory, no commits, no tags.
- No `LICENSE`.
- ~40 root `fix-esc*.js` / `fix-esc-final*.js` scripts, plus `test-esc.js`, `test_ui_full.py`, and `test_wizard.py`.
- `web/test-compat.js` and `web/test-bundle.js` are served as static files but are test artifacts.
- `__pycache__/` and `.pytest_cache/` at the root.
- `.venv/` uses `--system-site-packages` in the current environment, per README.
- `task_plan.md` is stale (phase 2 `in_progress`, phases 3–7 pending, while `progress.md` claims the redesign and tests are complete).

---

## 14. Setup and operation

### 14.1 First run (Windows)

```powershell
cd "D:\College\KLH\2nd Year\Odd sem\Projects\zaid bhai\NeuroVision-AI"
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.ps1
```

Open `http://127.0.0.1:8000`. The first account created becomes the workspace administrator.

### 14.2 Optional HTTPS

```powershell
.\start.ps1 -Https
```

This generates `data/devcert.pem` and `data/devkey.pem` if missing and runs Uvicorn with the certificate. The browser will warn because the certificate is self-signed. `NEUROVISION_HTTPS=1` makes the session cookie `Secure`.

### 14.3 Direct server start

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

### 14.4 Demo seed (empty database only)

```powershell
.\.venv\Scripts\python.exe -m backend.seed
```

Creates three fictional clinicians (`ayesha@example.com` admin, `rohan@example.com`, `meera@example.com`) with password `demo-password-2026`, five fictional patients, three synthetic brain-like scans, three completed exercises, and three reviewed assessments. It refuses to run if any account exists, so it will not run against the current database.

### 14.5 ML setup and training

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt

.\.venv\Scripts\python.exe -m ml.build_manifest data\kaggle data\manifest.csv
.\.venv\Scripts\python.exe -m ml.prepare data\manifest.csv data\split.csv --seed 42
.\.venv\Scripts\python.exe -m ml.train --manifest data\split.csv `
  --output artifacts\resnet18-gpu-run1 --epochs 10 --batch-size 16 `
  --imagenet --device auto --workers 4
.\.venv\Scripts\python.exe -m ml.evaluate --manifest data\split.csv `
  --checkpoint artifacts\resnet18-gpu-run1\model.pt `
  --output artifacts\resnet18-gpu-run1\metrics-evaluated.json
```

Connect a checkpoint before starting the server:

```powershell
$env:NEUROVISION_MODEL = (Resolve-Path artifacts\resnet18-4class-run1\model.pt).Path
.\start.ps1
```

### 14.6 Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# Actual passing suite
.\.venv\Scripts\python.exe -m pytest tests -q

# Root command currently collects Playwright scripts and errors without a server
# .\.venv\Scripts\python.exe -m pytest -q

node --test tests\test_frontend.mjs   # currently 2 failures
node --check web\app.js               # passes
```

### 14.7 Environment variables

| Variable | Effect |
| --- | --- |
| `NEUROVISION_MODEL` | Absolute/relative path to a trusted `model.pt`; unset means imaging unavailable |
| `NEUROVISION_DATA` | Data directory for DB, uploads, cert/key |
| `NEUROVISION_HTTPS` | `1` marks the session cookie `Secure` |

---

## 15. Documentation and project hygiene

### 15.1 Documentation set

| File | Purpose | State |
| --- | --- | --- |
| `README.md` | Setup, workflow, model, training, boundaries | Detailed, but internally inconsistent |
| `AGENT.md` | Agent/developer runbook and endpoint summary | Accurate on many details, stale on cognitive exercise |
| `docs/MODEL-PLAN.md` | Model scope, evidence requirements, leakage concerns | Strong, honest |
| `docs/VERIFICATION.md` | Dated test/training evidence and unverified claims | Strong, unusually candid |
| `findings.md` | Prior frontend audit | Historical |
| `progress.md` | Redesign progress and bug-fix log | Claims complete; current test state differs |
| `task_plan.md` | Phase checklist | Stale |

### 15.2 Contradictions and drift

| Issue | Details |
| --- | --- |
| Checkpoint bundling | README line 56 says no dataset or checkpoint is bundled; line 104 calls `artifacts/resnet18-gpu-run1` the bundled GPU run. Three `model.pt` files and 6,400 images are present locally. |
| Cognitive exercise | README documents it; backend/tests implement it; `AGENT.md` says no cognitive step remains; the redesigned UI omits it. |
| Default accounts | README says "no default passwords or seeded patients"; `AGENT.md` publishes `admin123@gmail.com / admin123`; the live DB contains exactly that admin and one patient. |
| Test command | README recommends `pytest -q`; at the root it currently errors on Playwright collection. `pytest tests -q` is the passing command. |
| Frontend tests | README implies the Node tests check the app; they load `test-compat.js`, a different bundle. |
| Plan status | `task_plan.md` shows phases pending while `progress.md` claims completion. |
| Secrets | `README.md` says data is ignored, but `devkey.pem` exists in the workspace and there is no Git repository to enforce the ignore. |
| License/attribution | README credits the reference UI, but the project itself has no license. Kaggle dataset and ImageNet-derived weights carry their own terms. |

### 15.3 Root clutter

The root contains repeated repair scripts (`fix-esc.js`, `fix-esc-final.js`, and variants), `test-esc.js`, two Playwright scripts, and cache directories. These are not part of the application and make the project harder to review. The frontend test bundles (`web/test-compat.js`, `web/test-bundle.js`) are also shipped as static assets.

---

## 16. Recommendations

### P0 — fix before any demo beyond the developer's machine

1. **Fix `esc()` correctly.** Replace the identity map with proper escapes (`&amp;`, `&lt;`, `&gt;`, `&quot;`, `&#39;`), audit every `innerHTML` sink, prefer `textContent` where markup is not required, and add a Node test that imports the real `web/ui.js` and asserts escaping. Delete the `fix-esc*.js` scripts.
2. **Fix the password-change policy.** Set `current` to the same 6–128 range as login/setup, keep `new` at 12+, and allow the sole admin to rotate the demo password. Replace the seeded `admin123` credential and force a password change on first login for demo accounts.
3. **Make the test story truthful.** Point `tests/test_frontend.mjs` at the production modules, repair or delete `test-compat.js`, and either move the Playwright scripts to `e2e/` or set `testpaths = tests` (for example in `pytest.ini`) so `pytest -q` does not collect browser scripts that need a live server.

### P1 — before sharing the repository or using it with real (even de-identified) data

4. **Reconcile documentation.** Pick one truth for the cognitive exercise, checkpoint bundling, demo credentials, and test commands. Update `README.md`, `AGENT.md`, `progress.md`, and `task_plan.md`.
5. **Initialize Git and add a license.** Commit the source without `data/`, `.venv/`, `__pycache__/`, or artifacts unless their distribution is intended. Add a `LICENSE` and attribution for the reference UI, Kaggle dataset, and ImageNet initialization.
6. **Handle the development key deliberately.** Remove `data/devkey.pem` from shared copies, document regeneration, and ensure `.gitignore` actually protects it.
7. **Add regression tests** for XSS sinks, password change with a short current password, self-reset refusal, session revocation, and the real frontend bundle.
8. **Encrypt or restrict backups.** At minimum, document that backups are plaintext, store them outside `data/`, and consider password-protected archives.

### P2 — research and production hardening

9. **Strengthen the ML evidence.** Obtain a representative external cohort, quantify dataset shortcuts, report patient-level confidence intervals with more patients, analyse calibration on a realistic prevalence, and avoid tuning against the test split. Treat the current perfect scores as a plumbing check, not a result.
10. **Add scan QC and clinical review.** Anatomy/sequence checks, acquisition metadata, and a radiologist/clinician review are prerequisites for any claim beyond "research demo".
11. **Operational maturity.** Schema migrations, WAL/backup verification, audit integrity, dependency updates, structured logging, CI, load tests, and a security review.
12. **Decide the cognitive feature.** Either restore it in the UI with clear unvalidated labelling, or remove the backend/docs and tests. Shipping a server feature that the UI cannot reach is confusing.

---

## 17. Conclusion

NeuroVision-AI is a well-scoped student research prototype that actually works end to end: authentication, ownership isolation, image ingest with metadata stripping, an optional cognitive exercise, a safety-gated research classifier, printable reports, audit, and backups. Its documentation is candid about what the model cannot do, and its best engineering work is in the ML guardrails — patient-grouped splits, duplicate rejection, fail-closed checkpoints, a sanity gate, and interval/calibration reporting.

It is not production software and not clinical evidence. The near-perfect metrics come from a tiny internal test set of one public Kaggle dataset, and the project itself warns that dataset shortcuts are likely. The immediate blockers are practical: a broken escaping helper, a password-change policy that locks out the demo admin, frontend tests that validate the wrong bundle, root tests that fail on collection, stale documentation, weak demo credentials, and unencrypted local data.

Fix the P0 items, keep the honest reporting, and the project becomes a credible portfolio/demo artifact. Treat the model as a pipeline demonstration, not a medical result.

---

## Appendix A — File inventory

| Path | Lines / size | Role |
| --- | ---: | --- |
| `backend/app.py` | ~605 lines | Entire API, schema, auth, uploads, exercise, reports, audit, backup |
| `backend/seed.py` | small | Fictional demo workspace |
| `backend/cert.py` | small | Self-signed cert generator |
| `ml/data.py` | — | Manifest validation, preprocessing, quality gate |
| `ml/build_manifest.py` | — | Kaggle ingest |
| `ml/prepare.py` | — | Patient-grouped split |
| `ml/train.py` | — | Training/evaluation |
| `ml/evaluate.py` | — | Checkpoint re-evaluation |
| `ml/inference.py` | — | Runtime inference/status |
| `web/index.html` | — | SPA shell |
| `web/app.js` | ~570 lines | Boot, routing, shell, actions |
| `web/api.js` | — | API client |
| `web/state.js` | — | Store |
| `web/ui.js` | — | Helpers (including broken `esc`) |
| `web/components.js` | ~423 lines | UI primitives |
| `web/styles.css` | ~728 lines | Design system, responsive, print |
| `web/pages/*.js` | 9 files | Page renderers |
| `tests/test_api.py` | ~263 lines | API/security/retention tests |
| `tests/test_ml.py` | ~139 lines | ML pipeline tests |
| `tests/test_frontend.mjs` | 4 tests | Legacy bundle tests |
| `docs/MODEL-PLAN.md` | ~6.3 KB | Model scope/evidence plan |
| `docs/VERIFICATION.md` | ~10.5 KB | Verification record |
| `artifacts/*/model.pt` | 42.7 MB each | Checkpoints |
| `data/kaggle/...` | 6,400 images | Kaggle dataset |
| `data/neurovision.db` | — | Live SQLite database |
| `data/devkey.pem`, `data/devcert.pem` | — | Local HTTPS credentials |

## Appendix B — Glossary

| Term | Meaning |
| --- | --- |
| AD | Alzheimer's disease; in this project, a dataset label, not a clinical diagnosis |
| DICOM | Medical imaging file format; here only single-frame MR slices are accepted |
| ResNet-18 | 18-layer convolutional network used as a 2D slice classifier |
| Patient-grouped split | All slices from one subject stay in exactly one of train/validation/test |
| Patient-level metric | Slice probabilities averaged per patient before scoring |
| Balanced accuracy | Mean of per-class recall; reduces majority-class inflation |
| ROC-AUC | Ranking quality across thresholds; 1.0 is perfect |
| Wilson interval | Confidence interval for a proportion, used for recall |
| Bootstrap interval | Resampling-based interval, used for ROC-AUC |
| ECE | Expected calibration error; lower means predicted confidence matches observed accuracy |
| PBKDF2 | Password-based key derivation used for password hashing |
| CSP | Content Security Policy; restricts allowed script/style sources |
| XSS | Cross-site scripting; here stored HTML injection through unescaped fields |
| Fail closed | On missing/invalid model, report unavailability rather than guess |

## Appendix C — Evidence and reproduction commands

```powershell
# Python unit/API/ML tests (passing)
.\.venv\Scripts\python.exe -m pytest tests -q

# Root collection behaviour (currently 2 errors without a server on :8001)
.\.venv\Scripts\python.exe -m pytest -q

# Frontend tests (currently 2 failures against web/test-compat.js)
node --test tests\test_frontend.mjs

# Main module syntax
node --check web\app.js

# Inspect the escaping helper directly
node --input-type=module -e "import('./web/ui.js').then(m => console.log(m.esc('<script>alert(1)</script> & \"x\"')))"

# Database contents
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('data/neurovision.db'); print(c.execute('select name,email,role from doctors').fetchall()); print(c.execute('select count(*) from patients').fetchone()); print(c.execute('select count(*) from assessments').fetchone())"
```

Evidence for metrics and model metadata is in:

- `artifacts/resnet18-4class-run1/metrics.json`
- `artifacts/resnet18-4class-run1/model-card.json`
- `artifacts/resnet18-gpu-run1/metrics-evaluated.json`
- `artifacts/resnet18-gpu-run1/VERIFICATION.md`
- `artifacts/resnet18-run1/`
- `docs/VERIFICATION.md`

All source references in this report are to files under the project root. No authors, course details, or dates were invented; where the repository does not state something, this report says so.

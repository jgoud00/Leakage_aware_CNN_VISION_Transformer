# NeuroVision AI

A doctor-focused, local research prototype for organizing patient profiles, 2D MRI images, cognitive practice, and clinician-reviewed reports.

This is a new implementation inspired by the supplied project brief and the public [reference UI](https://github.com/mdzaid-77/NeuroVision-AI). The reference belongs to its original author. No source code or trained model was copied from that repository.

## Run on Windows

From this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.ps1
```

Open **http://127.0.0.1:8000**. Create the first clinician account on the first visit; it is the workspace administrator and can add other clinicians from the **Clinicians** page. There are no default passwords or seeded patients. The workspace permits initial setup once. Sessions last eight hours. Stop the server with Ctrl+C.

For a presentation workspace, seed fictional demo records into an empty database:

```powershell
.\.venv\Scripts\python.exe -m backend.seed
```

The seed refuses to run when any account already exists. Everything it writes is clearly fictional.

For a local HTTPS session with a self-signed certificate (the browser will warn):

```powershell
.\start.ps1 -Https
```

If PowerShell blocks scripts, run the server directly:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

The environment created during implementation reuses existing system Python packages (`--system-site-packages`). For an isolated installation on another machine, use the standard commands above. Node is needed only for the optional frontend checks; the app has no npm dependencies or frontend build step.

## Available workflow

1. Register a patient, record context, and confirm permission to store the observations.
2. Start an assessment for that patient.
3. Optionally upload a de-identified PNG/JPEG image or a single DICOM (.dcm) MRI slice. The server decodes the image, limits size/dimensions, and stores only re-encoded pixel data without EXIF or DICOM tags. Identifying text within pixels must be removed before upload.
4. Optionally complete an original practice exercise: study four words, answer attention/reasoning questions, then recall words with the study list hidden. Scoring happens on the server.
5. Save the observations in a report, add clinician review notes, print using the browser (including Save as PDF), or export JSON.
6. Open the patient profile to compare the raw practice observations across saved assessments.
7. Delete whole patients or individual assessments from the UI when retention requires it. Items referenced by a saved assessment must be deleted through that assessment first. Choosing another image in the wizard deletes the replaced upload; uploads left behind by an abandoned wizard stay until their patient is deleted.
8. Administrators manage clinician accounts, review the audit trail of recorded actions, and download a ZIP backup of the database and stored images.

At least one image or completed exercise is required to save an assessment. An image and exercise can each belong to only one saved assessment. Dashboard totals come from saved records, with no fabricated demo counts.

## What the model does today

**No Alzheimer’s dataset or trained MRI checkpoint is bundled.** Without a configured checkpoint, MRI prediction and disease risk remain unavailable. A missing or invalid model does not fall back to random predictions. Before inference, a basic sanity check rejects blank, saturated and near-uniform uploads; it is not an MRI detector and does not verify anatomy or acquisition. A checkpoint is also rejected if its recorded preprocessing contract does not match the code.

The included pipeline trains a **2D ResNet-18 research classifier**. It is a starting baseline, not evidence of clinical accuracy. It validates manifests, groups slices by patient, rejects exact duplicate decoded images, selects a checkpoint on validation loss, and evaluates held-out patients. See [the model and dataset plan](docs/MODEL-PLAN.md) before supplying data.

Practice scores are **unvalidated observations**, not MMSE or MoCA scores. No thresholds assign low/medium/high disease risk. MRI outputs and practice results are presented together without an untrained weighted fusion formula. Recommendations are conservative discussion prompts and optional practice ideas, not personalized medical treatment.

## Train a research model

Use Python 3.12. Install ML dependencies separately; PyTorch is not required to run the platform without a model.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```

Create a UTF-8 CSV, with paths relative to its location (absolute paths also work). IDs must identify real subjects across every scan/visit; do not invent a different patient ID per slice.

```csv
path,patient_id,label
images/subject001-slice1.png,subject001,control
images/subject001-slice2.png,subject001,control
images/subject002-slice1.png,subject002,ad
```

That abbreviated example documents the schema; it is too small to train. At least three patients per class are needed for a train/validation/test split, and credible evaluation needs substantially more. Keep data under ignored `data/` and obtain permission for its use.

The public [Kaggle Alzheimer's MRI dataset](https://www.kaggle.com/datasets/tourist55/alzheimers-dataset-4-class-of-images) (four class folders of JPEGs) can be converted automatically. Download and unzip it under `data/kaggle/`, then:

```powershell
.\.venv\Scripts\python.exe -m ml.build_manifest data\kaggle data\manifest.csv
```

The helper maps `NonDemented` to `control` and `VeryMildDemented`, `MildDemented`, and `ModerateDemented` to the severity-adjacent research groups `verymild`, `mild`, and `moderate`, skips exact duplicate images, takes the numeric subject index from each filename, and refuses to overwrite an existing manifest. This Kaggle copy numbers subjects 1–32 inside each class folder and reuses the numbers across classes, so the helper scopes each ID to its folder (for example `nondemented-7`) to keep patient groups honest. Review the CSV before training: if a dataset has no subject IDs in filenames, each image becomes its own patient, which weakens the evaluation. The Kaggle classes are not a clinical diagnosis and the dataset has known overlap and leakage concerns; treat any metrics as a baseline demonstration, not evidence.

```powershell
.\.venv\Scripts\python.exe -m ml.prepare data\manifest.csv data\split.csv --seed 42
.\.venv\Scripts\python.exe -m ml.train --manifest data\split.csv --output artifacts\resnet18-gpu-run1 --epochs 10 --batch-size 16 --imagenet --device auto --workers 4
```

`--imagenet` explicitly permits a download of generic ImageNet initialization from PyTorch. These are **not** Alzheimer-trained weights. Omit it for random initialization without a download. Training prefers CUDA when available and falls back to CPU; pass `--device cpu` to force the original CPU baseline. `--workers 4` speeds up image loading on GPU. Use a new output folder per run. The split helper preserves the original manifest and refuses to overwrite an output file. A supplied split CSV can instead contain `path,patient_id,label,split`, with `train`, `val`, and `test` values.

Each run writes `model.pt`, `model-card.json`, and `metrics.json`. Metrics include patient-level balanced accuracy, per-class precision/recall/F1, ROC-AUC, confusion matrix, log loss, per-class Wilson 95% intervals, bootstrap ROC-AUC intervals, and expected calibration error with reliability bins. Patient probabilities average all that patient's slices. The split CSV stores paths relative to its own folder, so it keeps working when the project moves. Do not repeatedly select configurations against the test set.

To re-evaluate the bundled checkpoint without retraining:

```powershell
.\.venv\Scripts\python.exe -m ml.evaluate --manifest data\split.csv --checkpoint artifacts\resnet18-gpu-run1\model.pt --output artifacts\resnet18-gpu-run1\metrics-evaluated.json
```

The bundled GPU run is `artifacts/resnet18-gpu-run1`; the older CPU run is kept for comparison. Its `metrics.json` already contains intervals and calibration. [Verification](docs/VERIFICATION.md) records the local Kaggle baseline, its internal metrics, and why they are not clinical evidence.

To connect a checkpoint produced by this pipeline:

```powershell
$env:NEUROVISION_MODEL = (Resolve-Path artifacts\resnet18-gpu-run1\model.pt).Path
.\start.ps1
```

Confirm the image's MRI identity and protocol in the assessment before research inference is requested. The application shows **single-slice, uncalibrated research class probabilities**, never a clinical disease-risk percentage. Only load local checkpoints you trust.

## Check the implementation

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/test_frontend.mjs
node --check web/app.js
```

The training smoke test needs ML dependencies and otherwise skips. It uses synthetic textured images solely to exercise training/checkpoint/inference plumbing, the input sanity gate, and preprocessing-contract rejection. Its metrics are not medical performance results. Dataset ingestion, account management, deletion, audit, backup, and DICOM conversion each have tests; browser-only behavior (visual layout, print pagination, self-signed certificate warning) is checked manually.

## Structure

| Location | Purpose |
| --- | --- |
| `backend/app.py` | FastAPI API, password hashing, sessions, SQLite records, uploads, exercise scoring, accounts, audit log, backup and reports |
| `backend/seed.py` | Fictional demo workspace for presentations (empty database only) |
| `backend/cert.py` | Self-signed certificate for local HTTPS |
| `web/` | Responsive UI, same-origin API calls, printable report |
| `ml/build_manifest.py` | Kaggle folder tree to manifest CSV, with duplicate-pixel skipping |
| `ml/data.py` | Dataset validation and shared preprocessing |
| `ml/prepare.py` | Seeded patient-grouped split |
| `ml/train.py` | Training, validation selection and held-out evaluation |
| `ml/inference.py` | Optional local research checkpoint inference; no prediction fallback |
| `ml/evaluate.py` | Re-evaluate a saved checkpoint with intervals and calibration; no retraining |
| `tests/` | API/ownership/account/retention checks, dataset checks, synthetic training smoke test and frontend rendering checks |
| `docs/` | Model plan, sources, limitations, and verification record |

Data defaults to `data/neurovision.db` and `data/uploads/`, relative to the project rather than the launching directory. Override with `NEUROVISION_DATA`. Reports retain a snapshot of model metadata and observations. Practice challenge answers expire after 30 minutes. Stored timestamps are Unix timestamps displayed in the browser's local timezone. The first account is the workspace administrator; administrators can create clinician accounts, reset passwords, review the audit trail, and download a ZIP backup containing the database and stored images.

## Boundaries

The workspace supports multiple clinician accounts. The first account created during setup is the administrator; administrators add further clinicians, and each clinician can change their own password. Ownership checks restrict every patient, scan, exercise, and report to the signed-in clinician, so accounts cannot read or write each other's records. There is no self-service registration, password reset by email, or patient portal; administrators hand over passwords out of band.

Use fictional or de-identified records. SQLite and image files are not encrypted at rest; browser exports, backups, and printed reports contain patient details. This is a loopback-only prototype, without a production privacy, compliance, clinical, or deployment review. Do not expose it to a network or use it for clinical decisions. The `-Https` switch creates a self-signed certificate for local testing only; it is not a substitute for managed certificates, approved identity/access management, or a production deployment review.

Password accounts, delete/export workflows, an audit trail, and local backups exist, but a production deployment would still need encryption at rest, external identity management, policy-driven retention, off-site encrypted backups, and appropriate privacy and clinical review.

Full NIfTI volume ingestion, 3D MRI preprocessing, calibrated disease risk, validated cognitive instruments, a trained multimodal model, external validation, and clinical recommendation personalization remain future work. Single-slice DICOM uploads are supported, but 3D DICOM series are not assembled. [Verification details](docs/VERIFICATION.md) separate tested behavior from unverified claims.

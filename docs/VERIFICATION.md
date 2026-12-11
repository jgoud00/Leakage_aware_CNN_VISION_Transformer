# Verification record

Implementation session: 28 October 2026 (Asia/Kolkata).

## Executed checks

- Python API/ML suite: 8 tests passed. Covers first-account setup, login/logout, session-protected records, persistence across re-login, recorded consent, invalid dates/images, removal of image metadata, cross-origin rejection, login throttling, cross-clinician authorization (including review-note writes), cross-patient input rejection, practice state/scoring, assessment input reuse rejection, report review, and missing/corrupt model handling.
- Dataset tests: patient-separated splitting, preservation of original/output manifests, explicit subject leakage rejection, and decoded-pixel duplicate rejection.
- CNN smoke test: one epoch of the real ResNet-18 training path on synthetic colored images, checkpoint output, patient-level evaluation, checkpoint loading, and research inference. This is plumbing evidence only. No real MRI model was trained and no synthetic metrics are presented as medical accuracy.
- Frontend checks: 4 Node tests passed for dashboard rendering/escaping, disabling an empty assessment save, report escaping/practice labels, and rendering the attention/sequence questions from the server response. These execute JavaScript with minimal DOM stubs, not a full browser.
- JavaScript syntax check and Python compilation passed.
- Uvicorn startup and HTTP responses checked on `127.0.0.1:8000`; initial setup was still required. No persistent demonstration account, patient, or clinical data was created in the application workspace.

The installed runtime used Python 3.12.10, Node 24.11.1, Torch 2.11.0+cu128, and Torchvision 0.26.0+cu128. Training smoke checks ran on CPU. One upstream AnyIO/Starlette deprecation warning appeared in the API tests.

## Not verified

No browser was available through the computer-use tool (browser inventory was empty). Visual appearance, browser interactions, mobile layout, keyboard behavior, native file picking, and print pagination were not verified in a live browser. The stylesheet includes responsive, focus, reduced-motion, and print rules; their presence is not proof of browser behavior.

No real MRI dataset, predictive accuracy, clinical validity, calibration, 3D DICOM series assembly, external cohort performance, privacy compliance, load test, penetration test, or production deployment was verified at audit time. The workspace then supported one clinician account; authorization isolation was tested using an additional test-only account inserted into a temporary database.

## Feature completion session (28 October 2026)

Added after the audit: multi-clinician accounts with admin role and password change/reset, deletion and retention actions, append-only audit trail, ZIP backup, optional local HTTPS, single-slice DICOM upload, Kaggle dataset ingest helper, and a fictional seed script.

### Executed checks

- Python suite: 13 tests passed. New coverage: admin-only account endpoints (403 for clinicians), duplicate email rejection, self password change and admin reset both revoking other sessions, cross-owner review-write rejection, referenced-scan/exercise delete conflicts, file removal on delete, full patient cascade, audit entries for key actions, backup archive contents, DICOM pixel extraction with PHI tags absent from the stored PNG, non-MR and multi-frame DICOM rejection, and Kaggle folder-tree manifest generation.
- Frontend: 5 Node tests passed, including administrator account rendering/escaping and both account dialogs. `node --check web/app.js` passed.
- Seed script: run against a temporary data directory; created 3 clinicians and 5 fictional patients with 3 scans, 3 exercises, and 3 assessments, and refused a second run on the same workspace.
- HTTPS: `python -m backend.cert` generated a PEM pair; uvicorn served `https://127.0.0.1` with it, `/api/health` returned 200, first-account setup returned 201 with an `HttpOnly; SameSite=strict; Secure` session cookie, and the response reported `role: admin`.
- Dataset ingest: exercised end to end on synthetic JPEG folder trees (three fake patients per class); duplicate decoded pixels are skipped and the manifest is validated before use.

### Not verified in this session

The self-signed certificate warning, visual layout, print pagination, and file-picker behavior were not checked in a live browser. No penetration test or load test was run; the loopback single-user assumption is unchanged.

Dependencies added: `pydicom==3.0.2` (installed and tested) and `cryptography==46.0.5` (already present via system packages, now pinned).

## Kaggle baseline training run (28 October 2026)

Dataset: tourist55 Kaggle 4-class MRI set (6,400 JPEGs), merged to binary `control` vs `ad`. This copy numbers subjects 1–32 inside each class folder, so ingest scopes IDs by folder (`nondemented-7`). The pixel-digest pass skipped no exact duplicates.

Split (patient-grouped, seed 42): train 4,550 images / 90 subjects; validation 988 / 19; test 862 / 19 (14 `ad`, 5 `control` subjects).

Training: `ml.train` on CPU by design at the time (superseded by the GPU retrain below), ImageNet initialization, 10 epochs, batch 16. Best validation patient log loss **0.0376** at epoch 6.

Held-out test (patient-level, mean of slice probabilities): log loss **0.0496**, balanced accuracy **1.0**, ROC-AUC **1.0**, confusion matrix 14/14 `ad` and 5/5 `control`.

Interpretation limits: 19 test subjects is too small for a credible accuracy claim, and this dataset has known overlap and leakage concerns. The perfect score most likely reflects dataset shortcuts, not clinical signal. No external cohort, confidence intervals, or calibration was evaluated.

App wiring: with `NEUROVISION_MODEL` pointing at `artifacts\resnet18-run1\model.pt`, `/api/model` reported `research_ready`, and an end-to-end assessment (upload → confirm MRI → save) returned 201 with uncalibrated probabilities. A synthetic 128×128 gray image was classified `ad` at 0.996, showing overconfidence on out-of-distribution input; the model is not a validity check for uploaded images. The November sanity gate below now rejects that kind of blank input before inference; the historical result is kept to document why the gate exists.

## Reproducibility and input-safety session (5 November 2026)

Changes:

- `ml.prepare` now writes paths relative to the split file instead of the absolute paths it received from `read_manifest`. The shipped `data/split.csv` contained stale absolute paths from a previous folder and could not be read at all; it was repaired in place to relative paths without changing any patient split assignment.
- `ml.inference` rejects blank, saturated and near-uniform images with `status: rejected` before running the network, and returns the reasons. This is a basic sanity check, not an MRI detector.
- Checkpoint loading now requires the recorded `input` preprocessing contract to match `ml.data.INPUT_CONTRACT`, so a checkpoint trained with different preprocessing cannot load silently.
- `ml.train` records intended use, creation time, and hyperparameters in the model card, and adds per-class Wilson 95% intervals, a bootstrap ROC-AUC interval, and expected calibration error with reliability bins to `metrics.json`.
- `ml.evaluate` re-evaluates a saved checkpoint on the test split without retraining.
- `requirements-ml.txt` pins scikit-learn to the tested version.

### Executed checks

- Python suite: 16 tests passed. New coverage: portable split paths, blank/saturated/gradient rejection by the sanity gate, confidence intervals and calibration fields in training metrics, device selection, and rejection of a checkpoint whose preprocessing contract was altered.
- `read_manifest('data/split.csv')` now succeeds with 6,400 images and the original 19 test patients.
- Gate statistics: eight sampled Kaggle slices had std 71–95, 223–255 gray levels, and edge mean 12–17; a uniform gray image had std 0 and one gray level; a smooth gradient had edge mean 4. All passed or rejected as intended.
- Existing 13 API/ML tests still pass after the changes.
- The bundled checkpoint records the hash of the pre-repair split file (`ea774c…`); the repaired file’s hash is `61f0f9…`. Only path formatting changed, so the trained/test patient assignments are identical. Retraining writes the new hash.
- `ml.evaluate` on the bundled checkpoint reproduced the original internal metrics: 19 patients / 862 images, balanced accuracy 1.0, ROC-AUC 1.0, ECE 0.044. Per-class Wilson 95% recall intervals: `ad` 0.785–1.0 (14/14), `control` 0.566–1.0 (5/5); averaged balanced-accuracy interval 0.675–1.0. Seventeen of 19 patients were predicted with confidence ≥ 0.90. This is a good fit to this internal set and a very wide uncertainty band, not evidence of general accuracy.

### Not verified

The gate does not detect non-brain photographs, wrong MRI sequences, motion, or a mismatched acquisition protocol; those still require the clinician confirmation step and a real quality-control model. All prior limitations remain.

## GPU retrain (5 November 2026)

`ml.train` now accepts `--device auto|cpu|cuda` and `--workers N`. `auto` prefers CUDA. CPU training remains available and strict-deterministic; CUDA training uses deterministic cuDNN settings with `warn_only=True`, because some CUDA kernels lack deterministic implementations. Checkpoints are saved as CPU tensors so they load on CPU-only machines.

Run: `python -m ml.train --manifest data\split.csv --output artifacts\resnet18-gpu-run1 --epochs 10 --batch-size 16 --imagenet --device cuda --workers 4`.

- Device: NVIDIA GeForce RTX 3050 6GB Laptop GPU, Torch 2.11.0+cu128, seed 42.
- Wall time: 565 seconds (about 9.4 minutes) for 10 epochs.
- Best validation patient log loss: **0.0327** at epoch 8.
- Held-out test (same 19 patients / 862 images): log loss **0.0567**, balanced accuracy **1.0**, ROC-AUC **1.0**, ECE **0.0475**.
- Per-class Wilson 95% recall intervals: `ad` 0.785–1.0 (14/14), `control` 0.566–1.0 (5/5); averaged balanced-accuracy interval 0.675–1.0.
- Checkpoint: 44.8 MB, loads with `weights_only=True`, `/api/model` reports `research_ready`, a sample upload returns `research_only`, and a blank image returns `rejected`.

This is a GPU-trained artifact with complete metadata, not better evidence. The dataset, split, and 19-patient test set are unchanged; the 1.0 still has the same wide interval and the same external-validity gap.

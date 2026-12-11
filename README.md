# Leakage-Aware CNN vs Vision Transformer Benchmark

**A methods/validity audit of volume-level Alzheimer's MRI classification — proving that common Kaggle splits leak 100% of test slices into training.**

This repository contains a controlled experiment comparing **ResNet-18**, **EfficientNet-B0**, **ViT-S/16**, and **Swin-Tiny** on the public Kaggle Alzheimer's MRI dataset (6,400 slices, 200 volumes, 3 classes) under four split protocols that isolate the effect of slice-level leakage.

## Key Finding (Pre-registered)

| Protocol | Leakage | Expected Test Score |
|---|---|---|
| `p0_random_slice` | **100%** (6,400/6,400 test images contaminated) | ~1.0 |
| `p1_inverted_zslice` | **100%** (inverted patient_id semantics) | ~1.0 |
| `p1_volume` (clean) | **0%** (patient-grouped, no cross-volume overlap) | 0.45–0.75 |
| `p2_cluster` | Near-duplicate audit: 0 cross-volume pairs at cos≥0.999 | — |

**If `p0_random_slice` and `p1_inverted_zslice` score near 1.0 while `p1_volume` scores 0.5–0.7, the leakage is proven and the benchmark is valid.**

## Project Structure

```
Leakage_aware_CNN_VISION_Transformer/
├── experiments/                    # ← THE BENCHMARK
│   ├── train_all.py               # 75-spec Stage-3 driver (ResNet/EffNet/ViT/Swin × 5 folds × 2 seeds + leakage controls)
│   ├── common.py                  # Shared data loading, metrics, training loop
│   ├── build_splits.py            # Generates 4 manifests (32k rows each)
│   ├── run_shortcuts.py           # 4 shortcut controls (histogram, border, silhouette, permutation)
│   ├── check_vit_recipe.py        # Fair ViT vs CNN recipe comparison
│   ├── p2_volume_audit.py         # Near-duplicate volume audit
│   ├── benchmark_1fold.py         # Single-fold baseline
│   ├── colab_train.ipynb          # Colab replication notebook
│   ├── manifests/                 # p0_random_slice.csv, p1_inverted_zslice.csv, p1_volume.csv, p2_cluster.csv
│   ├── results/                   # JSON summaries + stage3_summary.csv (regenerable via --summary)
│   └── runs/                      # Per-spec logits.npz, metrics.json, checkpoint.pt (gitignored)
├── ml/
│   ├── data.py                    # open_image, preprocessing, read_manifest (required by experiments)
│   └── __init__.py
├── web/                           # Frontend (vanilla JS SPA) — served by backend
├── backend/                       # FastAPI server — runs the API the frontend calls
├── data/                          # Kaggle dataset (6,400 JPGs, 33 MB) — gitignored
├── requirements.txt               # timm, torch, torchvision, numpy, pandas, scikit-learn
└── .gitignore
```

## Quick Start (Benchmark)

```powershell
# 1. Install dependencies (use the existing .venv)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. Run the full 75-spec matrix (~7.5 h on RTX 3050 6 GB)
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONWARNINGS='ignore'; $env:HF_HUB_DISABLE_SYMLINKS_WARNING='1'
.\.venv\Scripts\python.exe experiments\train_all.py

# 3. Resume-safe: if interrupted, re-run the same command — it skips completed specs
# 4. Quick summary without training:
.\.venv\Scripts\python.exe experiments\train_all.py --summary

# 5. Short batch for quick validation:
.\.venv\Scripts\python.exe experiments\train_all.py --limit 12
```

**Spec matrix (75 total):**
- **1–40**: `p1_volume` (clean) — 4 models × 5 folds × 2 seeds
- **41–50**: `p1_inverted_zslice` (leaky) — 2 models × 5 folds
- **51–60**: `p0_random_slice` (leaky) — 2 models × 5 folds
- **61–65**: `p1_volume_silhouette` (ablation) — ResNet-18 × 5 folds
- **66–75**: `p1_volume_coral` (ordinal loss) — 2 models × 5 folds

## Quick Start (Frontend + API)

```powershell
# The web UI is served by the FastAPI backend at the same origin
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --reload --port 8000
# Open http://localhost:8000
```

## Current Status

- **39 / 75 specs complete** (as of last pause)
- `stage3_errors.json` = `[]` (zero failures)
- Aggregate CSV (`stage3_summary.csv`) regenerates via `--summary`
- GPU: RTX 3050 6 GB, `WORKERS = 0` (measured faster than 6 workers on this hardware)
- Fixed: `batch_size=32`, 224×224, AMP fp16, 15–25 epochs, no early stopping

## Reproducibility

- All manifests are versioned in `experiments/manifests/`
- Every spec writes `metrics.json` + `logits.npz` — deterministic resume
- Random seeds: 42 and 43 (2-seed × 5-fold means are the reportable unit)
- Single-run numbers are **not** evidence — seed variance swamps model differences (±0.07–0.14 F1)

## What This Is / Is Not

| | |
|---|---|
| ✅ Methods audit: proves leakage in common splits | ❌ Clinical diagnostic tool |
| ✅ Fair CNN vs Transformer comparison | ❌ Evidence that any model "works" for Alzheimer's |
| ✅ Volume-level evaluation (32 slices → 1 vote) | ❌ Slice-level accuracy claims |
| ✅ Ordinal metrics (QWK) alongside F1 | ❌ Medical advice |

## License

MIT — see `LICENSE` (add if needed).
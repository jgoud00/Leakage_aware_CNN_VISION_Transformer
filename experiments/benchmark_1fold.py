"""Benchmark ResNet-18 against DINOv1 ViT-S/16 on one leakage-free fold.

Protocol P1 (volume-grouped): experiments/manifests/p1_volume.csv, fold 0.
Trained on `fit` slices, scored on `test` volumes (mean of slice probabilities).
Mirrors ml/train.py: AdamW 1e-4 / 1e-4, 10 epochs, no augmentation; adds AMP fp16 and
records seconds per epoch plus peak VRAM so the two architectures are comparable on this GPU.

    python experiments/benchmark_1fold.py
"""
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import torch
from torch.utils.data import DataLoader, Dataset

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml.data import open_image, preprocessing  # noqa: E402

MANIFEST_DIR = ROOT / 'experiments' / 'manifests'
RESULT_DIR = ROOT / 'experiments' / 'results'
EPOCHS, BATCH, LR, WD, SEED, FOLD = 10, 32, 1e-4, 1e-4, 42, '0'
VIT = 'hf_hub:timm/vit_small_patch16_224.dino'


def resolve(relative):
    for candidate in (ROOT / 'data' / relative, ROOT / relative, Path(relative)):
        if candidate.exists():
            return candidate
    raise FileNotFoundError(relative)


class Slices(Dataset):
    def __init__(self, rows, labels, transform):
        self.rows, self.labels, self.transform = rows, labels, transform

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        return (self.transform(open_image(resolve(row['path']))),
                self.labels.index(row['label_3class']), row['volume_id'])


def build(name, classes):
    import timm
    if name == 'resnet18':
        import torchvision
        model = torchvision.models.resnet18(
            weights=torchvision.models.ResNet18_Weights.IMAGENET1K_V1)
        model.fc = torch.nn.Linear(model.fc.in_features, classes)
        return model
    return timm.create_model(VIT, pretrained=True, num_classes=classes)


def volume_scores(model, loader, labels, truth):
    model.eval()
    probs = defaultdict(list)
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.float16):
        for images, _, volume_ids in loader:
            batch = model(images.cuda(non_blocking=True)).float().softmax(1).cpu().numpy()
            for volume_id, row in zip(volume_ids, batch):
                probs[volume_id].append(row)
    keys = sorted(probs)
    expected = np.array([truth[k] for k in keys])
    predicted = np.array([int(np.mean(probs[k], axis=0).argmax()) for k in keys])
    return keys, expected, predicted


def macro_f1(expected, predicted, classes):
    scores = []
    for index in range(len(classes)):
        hit = int(((predicted == index) & (expected == index)).sum())
        total = int((expected == index).sum())
        scores.append(hit / total if total else 0.0)
    # Macro over classes present in the fold; absent classes carry no information.
    present = [s for index, s in enumerate(scores) if (expected == index).sum()]
    return float(np.mean(present)) if present else 0.0, scores


def run(name, rows, labels):
    torch.manual_seed(SEED)
    train = [r for r in rows if r['split'] == 'fit']
    test = [r for r in rows if r['split'] == 'test']
    transform = preprocessing()
    train_loader = DataLoader(Slices(train, labels, transform), batch_size=BATCH,
                              shuffle=True, num_workers=0, pin_memory=True, drop_last=True)
    test_loader = DataLoader(Slices(test, labels, transform), batch_size=BATCH,
                             shuffle=False, num_workers=0, pin_memory=True)
    truth = {r['volume_id']: labels.index(r['label_3class']) for r in test}

    model = build(name, len(labels)).cuda()
    parameters = sum(p.numel() for p in model.parameters())
    criterion = torch.nn.CrossEntropyLoss()
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=WD)
    scaler = torch.amp.GradScaler('cuda')

    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    epoch_seconds, losses = [], []
    started = time.perf_counter()
    for epoch in range(EPOCHS):
        epoch_start = time.perf_counter()
        model.train()
        running, seen = 0.0, 0
        for images, targets, _ in train_loader:
            images = images.cuda(non_blocking=True)
            targets = targets.cuda(non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast('cuda', dtype=torch.float16):
                loss = criterion(model(images), targets)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            running += loss.item() * len(targets)
            seen += len(targets)
        epoch_seconds.append(time.perf_counter() - epoch_start)
        losses.append(running / seen)
        print(f'  {name:9s} epoch {epoch + 1:2d}/{EPOCHS}  '
              f'loss {losses[-1]:.4f}  {epoch_seconds[-1]:.1f}s')
    total_seconds = time.perf_counter() - started
    peak = torch.cuda.max_memory_allocated() / 1024 ** 2

    keys, expected, predicted = volume_scores(model, test_loader, labels, truth)
    score, per_class = macro_f1(expected, predicted, labels)
    matrix = [[int(((predicted == p) & (expected == e)).sum()) for p in range(len(labels))]
              for e in range(len(labels))]
    print(f'  {name:9s} macro-F1 {score:.4f}  per-class recall {dict(zip(labels, per_class))}  '
          f'confusion {matrix}  peak VRAM {peak:.0f} MB  '
          f'{np.mean(epoch_seconds):.1f}s/epoch')
    return {
        'model': name, 'params': parameters, 'classes': labels,
        'train_slices': len(train), 'test_volumes': len(keys),
        'epochs': EPOCHS, 'batch_size': BATCH, 'lr': LR, 'weight_decay': WD,
        'seconds_per_epoch': [round(s, 2) for s in epoch_seconds],
        'seconds_per_epoch_mean': round(float(np.mean(epoch_seconds)), 2),
        'seconds_total': round(total_seconds, 1),
        'peak_vram_mb': round(peak, 1),
        'train_loss': [round(v, 4) for v in losses],
        'macro_f1': round(score, 4), 'per_class_recall': dict(zip(labels, per_class)),
        'confusion_matrix': matrix,
        'test_label_counts': dict(sorted(Counter(r['label_3class'] for r in test).items())),
    }


def main():
    import csv
    with (MANIFEST_DIR / 'p1_volume.csv').open(encoding='utf-8', newline='') as stream:
        rows = [r for r in csv.DictReader(stream) if r['fold'] == FOLD]
    labels = sorted({r['label_3class'] for r in rows})
    print(f'fold {FOLD}  fit slices {sum(r["split"] == "fit" for r in rows)}  '
          f'test slices {sum(r["split"] == "test" for r in rows)}  '
          f'test volumes {len({r["volume_id"] for r in rows if r["split"] == "test"})}  '
          f'classes {labels}')
    # 3-class scoring: ModerateDemented has only 2 volumes total, so a held-out 4-class
    # macro-F1 is noise. label_3class keeps every fold's test set informative.
    results = [run(name, rows, labels) for name in ('resnet18', 'vit_small_dino')]
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    (RESULT_DIR / 'benchmark_1fold.json').write_text(
        json.dumps({'fold': FOLD, 'protocol': 'p1_volume', 'results': results}, indent=2),
        encoding='utf-8')
    print('\nmodel        params   test_vol  macro-F1  s/epoch  peak_vram_mb')
    for row in results:
        print(f'{row["model"]:11s} {row["params"] / 1e6:6.2f}M {row["test_volumes"]:>8} '
              f'{row["macro_f1"]:>9.4f} {row["seconds_per_epoch_mean"]:>8.1f} '
              f'{row["peak_vram_mb"]:>13.0f}')
    print(f'\nwrote {(RESULT_DIR / "benchmark_1fold.json").relative_to(ROOT)}')


if __name__ == '__main__':
    main()

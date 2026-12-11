"""Shared loading, masking, training and scoring for the experiments/ controls.

Only the two public image helpers are imported from ml/; nothing else is reused, because
ml.data.read_manifest() rejects the fit|cal_temp|cal_cp|test schema.

Scoring convention: slice-level metrics over every test slice, volume-level metrics over the
mean of that volume's slice probabilities (the same unit ml/train.py reports).
"""
import csv
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score
from torch.utils.data import DataLoader, Dataset

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from ml.data import open_image, preprocessing  # noqa: E402

MANIFESTS = ROOT / 'experiments' / 'manifests'
RESULTS = ROOT / 'experiments' / 'results'
SEED = 42
BATCH = 32
LABEL_KEY = 'label_3class'
BORDER = 0.2
HIST_BINS = 64


def resolve(path):
    for candidate in (ROOT / 'data' / path, ROOT / path):
        if candidate.exists():
            return candidate
    return Path(path)


def read_rows(manifest, fold=None):
    with (MANIFESTS / manifest).open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    return rows if fold is None else [row for row in rows if row['fold'] == fold]


def split(rows, name):
    return [row for row in rows if row['split'] == name]


def labels_of(rows, key=LABEL_KEY):
    return sorted({row[key] for row in rows})


class Slices(Dataset):
    """Slice rows -> (transformed image, class index, volume id)."""

    def __init__(self, rows, labels, transform, label_key=LABEL_KEY):
        self.rows = rows
        self.labels = labels
        self.transform = transform
        self.label_key = label_key

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        return (self.transform(open_image(resolve(row['path'])), row['path']),
                self.labels.index(row[self.label_key]),
                row['volume_id'])


# 0 beats 6 here: measured ResNet-18 3.6 min -> 6.6 min and ViT 8.2 -> 10.1 with workers.
WORKERS = 0


def loader(rows, labels, transform, batch=BATCH, shuffle=False):
    # Windows spawn: Slices and every transform passed here must be module-level picklable objects.
    return DataLoader(Slices(rows, labels, transform), batch_size=batch, shuffle=shuffle,
                      num_workers=WORKERS, pin_memory=True,
                      persistent_workers=WORKERS > 0, prefetch_factor=4 if WORKERS else None)


class Plain:
    """Picklable adapter to the (image, path) signature Slices expects."""

    def __init__(self, transform):
        self.transform = transform

    def __call__(self, image, path):
        return self.transform(image)


def plain(transform):
    return Plain(transform)


def frame_mask(image, keep, border=BORDER):
    """Keep only the outer border ring, or only the central region; zero the rest.

    Both variants stay at frame size so scale stays identical and masking is the only change.
    """
    width, height = image.size
    array = np.asarray(image).copy()
    left, right = int(width * border), int(width * (1 - border))
    top, bottom = int(height * border), int(height * (1 - border))
    if keep == 'border':
        array[top:bottom, left:right] = 0
    else:
        array[:top] = 0
        array[bottom:] = 0
        array[:, :left] = 0
        array[:, right:] = 0
    return Image.fromarray(array)


def histogram(image, bins=HIST_BINS):
    counts = np.bincount(np.asarray(image.convert('L'), dtype=np.uint8).ravel(),
                         minlength=256).astype(np.float32)
    counts = counts.reshape(bins, 256 // bins).sum(axis=1)
    return counts / counts.sum()


_BANK = {}


def features(rows, bins=HIST_BINS):
    """Intensity histograms, cached: the same 6,400 files recur in every fold."""
    out = np.zeros((len(rows), bins), dtype=np.float32)
    for index, row in enumerate(rows):
        if row['path'] not in _BANK:
            _BANK[row['path']] = histogram(open_image(resolve(row['path'])), bins)
        out[index] = _BANK[row['path']]
    return out


def otsu(counts):
    total = counts.sum()
    weighted = float((np.arange(256) * counts).sum())
    best, threshold, background, weight = 0.0, 0, 0.0, 0
    for level in range(256):
        weight += counts[level]
        if weight == 0:
            continue
        remaining = total - weight
        if remaining == 0:
            break
        background += level * counts[level]
        between = weight * remaining * (background / weight - (weighted - background) / remaining) ** 2
        if between > best:
            best, threshold = between, level
    return threshold


class Silhouette:
    """Binary brain mask, so only contour/shape survives and all internal texture is stripped."""

    def __init__(self):
        self.thresholds = {}

    def __call__(self, image, path):
        gray = np.asarray(image.convert('L'), dtype=np.uint8)
        if path not in self.thresholds:
            self.thresholds[path] = otsu(np.bincount(gray.ravel(), minlength=256))
        return Image.fromarray(((gray > self.thresholds[path]) * 255).astype(np.uint8)).convert('RGB')


def aggregate(truth, probability, volumes, n_classes):
    truth = np.asarray(truth)
    predicted = probability.argmax(axis=1)
    groups = defaultdict(list)
    for index, volume in enumerate(volumes):
        groups[volume].append(index)
    keys = sorted(groups)
    volume_truth = np.array([truth[groups[key][0]] for key in keys])
    volume_predicted = np.array([probability[groups[key]].mean(axis=0).argmax() for key in keys])
    proper = list(range(n_classes))
    return {
        'slice_macro_f1': round(float(f1_score(truth, predicted, labels=proper,
                                               average='macro', zero_division=0)), 4),
        'slice_balanced_accuracy': round(float(balanced_accuracy_score(truth, predicted)), 4),
        'volume_macro_f1': round(float(f1_score(volume_truth, volume_predicted, labels=proper,
                                                average='macro', zero_division=0)), 4),
        'volume_balanced_accuracy': round(float(balanced_accuracy_score(volume_truth,
                                                                       volume_predicted)), 4),
        'volume_confusion': confusion_matrix(volume_truth, volume_predicted,
                                             labels=proper).tolist(),
        'slice_n': int(len(truth)),
        'volume_n': int(len(keys)),
    }


def class_weights(rows, labels, label_key=LABEL_KEY):
    counts = np.array([sum(1 for row in rows if row[label_key] == label) for label in labels],
                      dtype=np.float64)
    return torch.tensor(counts.sum() / (len(labels) * counts), dtype=torch.float32, device='cuda')


def fit(model, train_loader, epochs, lr, wd=1e-4, weights=None, schedule=None):
    """Fixed-epoch loop. No early stopping and no held-out evaluation, so calibration stays clean."""
    model.cuda()
    criterion = torch.nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=wd)
    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, schedule) if schedule else None
    scaler = torch.amp.GradScaler('cuda')
    torch.cuda.reset_peak_memory_stats()
    losses, seconds = [], []
    for _ in range(epochs):
        model.train()
        started, running, batches = time.perf_counter(), 0.0, 0
        for images, targets, _ in train_loader:
            images = images.cuda(non_blocking=True)
            targets = targets.cuda(non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast('cuda', dtype=torch.float16):
                loss = criterion(model(images), targets)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            running += loss.item()
            batches += 1
        if scheduler:
            scheduler.step()
        losses.append(round(running / max(batches, 1), 4))
        seconds.append(round(time.perf_counter() - started, 1))
    return {'train_loss': losses, 'seconds_per_epoch': seconds,
            'peak_vram_mb': round(torch.cuda.max_memory_allocated() / 1024 ** 2, 1),
            'total_seconds': round(sum(seconds), 1)}


def score(model, test_loader, labels):
    model.eval()
    truth, probability, volumes = [], [], []
    with torch.inference_mode():
        for images, targets, batch_volumes in test_loader:
            with torch.autocast('cuda', dtype=torch.float16):
                logits = model(images.cuda(non_blocking=True))
            probability.append(logits.float().softmax(1).cpu().numpy())
            truth.append(targets.numpy())
            volumes.extend(batch_volumes)
    return aggregate(np.concatenate(truth), np.concatenate(probability), volumes, len(labels))

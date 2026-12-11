"""Stage-3 benchmark: 4 ImageNet-pretrained models across protocols, folds and seeds.

Resume-safe: any (experiment, model, fold, seed) whose metrics.json and logits.npz both exist
is skipped, so the job can be stopped and restarted at will.

    python experiments/train_all.py            # run everything outstanding, then summarise
    python experiments/train_all.py --summary  # rebuild stage3_summary.csv only
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import timm
import torch
import torch.nn.functional as F
from sklearn.metrics import (balanced_accuracy_score, cohen_kappa_score, confusion_matrix,
                             f1_score, log_loss)
from torchvision import transforms

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

ROOT = common.ROOT
RUNS = ROOT / 'experiments' / 'runs'
RESULTS = common.RESULTS

# Sorted label_3class order, which is the column order every logits array uses.
CLASSES = ['MildModerateDemented', 'NonDemented', 'VeryMildDemented']
# Ordinal severity used by QWK and by the CORAL head: control < very mild < mild/moderate.
LEVEL = np.array([2, 0, 1])            # class index -> ordinal level
CLASS_OF_LEVEL = np.argsort(LEVEL)     # ordinal level -> class index
LEVEL_T = torch.tensor(LEVEL)

ARCH = {
    'resnet18': 'cnn',
    'efficientnet_b0': 'cnn',
    'vit_small_patch16_224': 'vit',
    'swin_tiny_patch4_window7_224': 'vit',
}
RECIPE = {
    'cnn': {'epochs': 15, 'lr': 1e-4, 'wd': 1e-2, 'warmup': 2},
    'vit': {'epochs': 25, 'lr': 5e-5, 'wd': 0.05, 'warmup': 3},
}
BATCH = 32
AUGMENT = transforms.RandomAffine(degrees=7, translate=(0.05, 0.05))


def matrix():
    """Every run this stage owes, primary protocol first so partial results stay useful."""
    specs = []
    for fold in range(5):
        for seed in (42, 43):
            for model in ARCH:
                specs.append(dict(exp='p1_volume', manifest='p1_volume.csv', model=model,
                                  variant='plain', loss='ce', fold=fold, seed=seed))
    for exp, manifest in (('p1_inverted_zslice', 'p1_inverted_zslice.csv'),
                          ('p0_random_slice', 'p0_random_slice.csv')):
        for fold in range(5):
            for model in ('resnet18', 'vit_small_patch16_224'):
                specs.append(dict(exp=exp, manifest=manifest, model=model,
                                  variant='plain', loss='ce', fold=fold, seed=42))
    for fold in range(5):
        specs.append(dict(exp='p1_volume_silhouette', manifest='p1_volume.csv', model='resnet18',
                          variant='silhouette', loss='ce', fold=fold, seed=42))
    for fold in range(5):
        for model in ('resnet18', 'vit_small_patch16_224'):
            specs.append(dict(exp='p1_volume_coral', manifest='p1_volume.csv', model=model,
                              variant='plain', loss='coral', fold=fold, seed=42))
    return specs


class Pipeline:
    """Picklable pipeline; augmentation is off for test and for the binary silhouette variant."""

    def __init__(self, variant, augment=True):
        self.base = common.preprocessing()
        self.mask = common.Silhouette() if variant == 'silhouette' else None
        # Silhouette skips augmentation so the mask stays strictly binary: the control is shape-only.
        self.augment = AUGMENT if augment and self.mask is None else None

    def __call__(self, image, path):
        if self.mask is not None:
            return self.base(self.mask(image, path))
        return self.base(self.augment(image) if self.augment else image)


def transforms_for(variant):
    """(train, test) callables matching common.Slices, which passes (image, path)."""
    return Pipeline(variant, True), Pipeline(variant, False)


def build(model_name, outputs):
    model = timm.create_model(model_name, pretrained=True, num_classes=outputs)
    return model, sum(p.numel() for p in model.parameters())


def tempered_weights(rows, labels, power=0.5):
    counts = np.array([sum(1 for r in rows if r['label_3class'] == c) for c in labels], float)
    weights = (counts.sum() / counts) ** power
    weights /= weights.mean()
    return torch.tensor(weights, dtype=torch.float32, device='cuda')


def schedule(warmup, epochs):
    def factor(epoch):
        if warmup and epoch < warmup:
            return (epoch + 1) / warmup
        span = max(1, epochs - warmup)
        return 0.5 * (1 + math.cos(math.pi * (epoch - warmup) / span))
    return factor


def coral_loss(logits, levels):
    targets = (levels.unsqueeze(1) > torch.arange(logits.size(1), device=levels.device)).float()
    return F.binary_cross_entropy_with_logits(logits, targets)


def train(model, loader, recipe, weights, loss_kind):
    optimizer = torch.optim.AdamW(model.parameters(), lr=recipe['lr'], weight_decay=recipe['wd'])
    scheduler = torch.optim.lr_scheduler.LambdaLR(
        optimizer, schedule(recipe['warmup'], recipe['epochs']))
    scaler = torch.amp.GradScaler('cuda')
    criterion = torch.nn.CrossEntropyLoss(weight=weights, label_smoothing=0.05)
    model.cuda()
    torch.cuda.reset_peak_memory_stats()
    losses, start = [], time.perf_counter()
    for _ in range(recipe['epochs']):
        model.train()
        total, seen = 0.0, 0
        for images, targets, _ in loader:
            images = images.cuda(non_blocking=True)
            targets = targets.cuda(non_blocking=True)
            with torch.autocast('cuda', dtype=torch.float16):
                output = model(images)
                loss = coral_loss(output, LEVEL_T[targets]) if loss_kind == 'coral' \
                    else criterion(output, targets)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            total += loss.item() * targets.size(0)
            seen += targets.size(0)
        scheduler.step()
        losses.append(total / seen)
    return {'train_loss': losses, 'train_seconds': time.perf_counter() - start,
            'peak_vram_mb': torch.cuda.max_memory_allocated() / 1024 ** 2}


def infer(model, loader, loss_kind):
    model.eval()
    chunks, labels, volumes = [], [], []
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.float16):
        for images, targets, ids in loader:
            chunks.append(model(images.cuda(non_blocking=True)).float().cpu().numpy())
            labels.append(targets.numpy())
            volumes.extend(ids)
    logits = np.concatenate(chunks)
    return logits, np.concatenate(labels), np.array(volumes)


def probabilities(logits, loss_kind):
    """Class-order probabilities; the CORAL head emits K-1 ordered thresholds."""
    if loss_kind == 'coral':
        cumulative = 1 / (1 + np.exp(-logits.astype(np.float64)))
        probs = np.empty((len(logits), 3))
        probs[:, 0] = 1 - cumulative[:, 0]
        probs[:, 1] = cumulative[:, 0] - cumulative[:, 1]
        probs[:, 2] = cumulative[:, 1]
        probs = np.clip(probs, 0, None)
        probs /= probs.sum(axis=1, keepdims=True) + 1e-12
        return probs[:, CLASS_OF_LEVEL]
    shifted = logits.astype(np.float64) - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


def evaluate(truth, probs, volumes):
    probs = np.clip(probs, 1e-9, None)
    probs /= probs.sum(axis=1, keepdims=True)
    pred = probs.argmax(axis=1)
    labels = list(range(probs.shape[1]))
    groups = {}
    for index, volume in enumerate(volumes):
        groups.setdefault(volume, []).append(index)
    keys = sorted(groups)
    volume_truth = np.array([truth[groups[k][0]] for k in keys])
    volume_probs = np.array([probs[groups[k]].mean(axis=0) for k in keys])
    volume_pred = volume_probs.argmax(axis=1)
    return {
        'slice_macro_f1': float(f1_score(truth, pred, labels=labels, average='macro', zero_division=0)),
        'slice_balanced_accuracy': float(balanced_accuracy_score(truth, pred)),
        'slice_log_loss': float(log_loss(truth, probs, labels=labels)),
        'slice_qwk': float(cohen_kappa_score(LEVEL[truth], LEVEL[pred], weights='quadratic')),
        'volume_macro_f1': float(f1_score(volume_truth, volume_pred, labels=labels,
                                          average='macro', zero_division=0)),
        'volume_balanced_accuracy': float(balanced_accuracy_score(volume_truth, volume_pred)),
        'volume_log_loss': float(log_loss(volume_truth, volume_probs, labels=labels)),
        'volume_qwk': float(cohen_kappa_score(LEVEL[volume_truth], LEVEL[volume_pred],
                                              weights='quadratic')),
        'volume_confusion': confusion_matrix(volume_truth, volume_pred, labels=labels).tolist(),
        'slice_n': int(len(truth)),
        'volume_n': int(len(keys)),
    }


def wants_checkpoint(spec):
    """Weights are kept for Stage-4 XAI/profiling: all primary folds, plus fold 0 of the leaky protocols."""
    return spec['seed'] == 42 and (spec['manifest'] == 'p1_volume.csv' or spec['fold'] == 0)


def run_one(spec):
    outdir = RUNS / spec['exp'] / spec['model'] / f"fold{spec['fold']}_seed{spec['seed']}"
    if (outdir / 'metrics.json').exists() and (outdir / 'logits.npz').exists():
        return 'skip'
    outdir.mkdir(parents=True, exist_ok=True)

    torch.manual_seed(spec['seed'])
    np.random.seed(spec['seed'])
    rows = common.read_rows(spec['manifest'], fold=str(spec['fold']))
    labels = common.labels_of(rows)
    if labels != CLASSES:
        raise ValueError(f'Unexpected class order {labels}')
    fit_rows = common.split(rows, 'fit')
    train_transform, test_transform = transforms_for(spec['variant'])
    weights = tempered_weights(fit_rows, labels)

    model, parameters = build(spec['model'], 2 if spec['loss'] == 'coral' else 3)
    recipe = RECIPE[ARCH[spec['model']]]
    stats = train(model, common.loader(fit_rows, labels, train_transform, BATCH, shuffle=True),
                  recipe, weights, spec['loss'])

    payload = {'experiment': spec['exp'], 'protocol': spec['manifest'].replace('.csv', ''),
               'model': spec['model'], 'variant': spec['variant'], 'loss': spec['loss'],
               'fold': spec['fold'], 'seed': spec['seed'], 'labels': labels,
               'parameters': int(parameters), **recipe,
               'train_seconds': stats['train_seconds'], 'peak_vram_mb': stats['peak_vram_mb'],
               'train_loss': stats['train_loss']}
    arrays = {'labels': np.array(labels), 'classes': np.array(CLASSES), 'level': LEVEL}
    for partition in ('cal_temp', 'cal_cp', 'test'):
        part_rows = common.split(rows, partition)
        if not part_rows:
            continue
        logits, truth, volumes = infer(
            model, common.loader(part_rows, labels, test_transform, BATCH), spec['loss'])
        probs = probabilities(logits, spec['loss'])
        payload[partition] = evaluate(truth, probs, volumes)
        arrays[f'{partition}_logits'] = logits.astype(np.float32)
        arrays[f'{partition}_probs'] = probs.astype(np.float32)
        arrays[f'{partition}_labels'] = truth.astype(np.int16)
        arrays[f'{partition}_volume_id'] = volumes
        arrays[f'{partition}_z_slice'] = np.array([int(r['z_slice']) for r in part_rows],
                                                  dtype=np.int16)
    np.savez_compressed(outdir / 'logits.npz', **arrays)
    (outdir / 'metrics.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    if wants_checkpoint(spec):
        torch.save({'state_dict': model.state_dict(), 'model': spec['model'],
                    'classes': CLASSES, 'loss': spec['loss'], 'fold': spec['fold'],
                    'seed': spec['seed'], 'experiment': spec['exp']}, outdir / 'checkpoint.pt')
    del model
    torch.cuda.empty_cache()
    return f"volF1 {payload['test']['volume_macro_f1']:.4f} qwk {payload['test']['volume_qwk']:.4f}"


def summarise():
    records = []
    for path in RUNS.rglob('metrics.json'):
        data = json.loads(path.read_text(encoding='utf-8'))
        if 'test' not in data:
            continue
        records.append({
            'protocol': data['protocol'], 'model': data['model'], 'variant': data['variant'],
            'loss': data['loss'], 'fold': data['fold'], 'seed': data['seed'],
            **{key: data['test'][key] for key in
               ('volume_macro_f1', 'volume_balanced_accuracy', 'volume_qwk', 'volume_log_loss',
                'slice_macro_f1', 'slice_balanced_accuracy', 'slice_log_loss', 'slice_qwk')},
            'train_seconds': data['train_seconds'], 'peak_vram_mb': data['peak_vram_mb'],
            'parameters': data['parameters'],
        })
    if not records:
        return None
    frame = pd.DataFrame(records)
    keys = ['protocol', 'model', 'variant', 'loss']
    grouped = frame.groupby(keys, sort=True)
    summary = grouped.size().rename('n_runs').to_frame()
    for column in ('volume_macro_f1', 'volume_balanced_accuracy', 'volume_qwk',
                   'volume_log_loss', 'slice_macro_f1', 'slice_balanced_accuracy',
                   'slice_log_loss', 'slice_qwk', 'train_seconds', 'peak_vram_mb'):
        summary[f'{column}_mean'] = grouped[column].mean()
        summary[f'{column}_std'] = grouped[column].std().fillna(0.0)
    summary['parameters'] = grouped['parameters'].max()
    summary = summary.reset_index()
    summary.to_csv(RESULTS / 'stage3_summary.csv', index=False)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--summary', action='store_true', help='rebuild the CSV only')
    parser.add_argument('--limit', type=int, default=0, help='run only the first N specs (smoke test)')
    args = parser.parse_args()
    RESULTS.mkdir(parents=True, exist_ok=True)
    specs = matrix()
    if args.limit:
        specs = specs[:args.limit]
    if not args.summary:
        errors, done = [], 0
        start = time.perf_counter()
        for index, spec in enumerate(specs, start=1):
            tag = f"{spec['exp']}/{spec['model']}/fold{spec['fold']}_seed{spec['seed']}"
            try:
                outcome = run_one(spec)
            except Exception as error:  # keep the sweep alive; the error log names the culprit
                outcome = f'ERROR {type(error).__name__}: {error}'
                errors.append({'run': tag, 'error': outcome})
                torch.cuda.empty_cache()
            done += outcome != 'skip'
            elapsed = time.perf_counter() - start
            rate = elapsed / done if done else 0
            print(f'[{index}/{len(specs)}] {tag}  {outcome}  '
                  f'({elapsed / 60:.1f} min elapsed, {rate * (len(specs) - index) / 60:.0f} min left)',
                  flush=True)
            (RESULTS / 'stage3_errors.json').write_text(json.dumps(errors, indent=2),
                                                        encoding='utf-8')
            summarise()
    frame = summarise()
    if frame is None:
        print('no completed runs yet')
        return
    columns = ['protocol', 'model', 'variant', 'n_runs', 'volume_macro_f1_mean',
               'volume_macro_f1_std', 'volume_balanced_accuracy_mean', 'volume_qwk_mean',
               'slice_macro_f1_mean']
    print(frame[columns].to_string(index=False, float_format=lambda v: f'{v:.4f}'))


if __name__ == '__main__':
    main()

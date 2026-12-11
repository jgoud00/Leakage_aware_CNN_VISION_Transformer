"""Step 2 shortcut controls: does a trivial or degenerated feature set already carry the label?

Four controls. Each trains on `split == 'fit'` and scores on `split == 'test'` only, at both slice
and volume level. cal_temp / cal_cp are never read. Class-balanced weighting is applied
everywhere, so these are strong controls rather than strawmen.

    python experiments/run_shortcuts.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from torchvision.models import ResNet18_Weights, resnet18

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

MANIFESTS = ('p0_random_slice.csv', 'p1_inverted_zslice.csv', 'p1_volume.csv')
EPOCHS = 10
LR = 1e-4
BASE = common.preprocessing()


def resnet(n_classes):
    model = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
    model.fc = torch.nn.Linear(model.fc.in_features, n_classes)
    return model


def run_model(manifest, transform, tag, permute=False, epochs=EPOCHS):
    rows = common.read_rows(manifest, '0')
    labels = common.labels_of(rows)
    fit_rows = [dict(row) for row in common.split(rows, 'fit')]
    test_rows = common.split(rows, 'test')
    if permute:
        # One permuted label per training volume, so a volume keeps a single fake identity.
        truth = {row['volume_id']: row['label_3class'] for row in fit_rows}
        keys = sorted(truth)
        shuffled = list(np.random.default_rng(common.SEED).permutation([truth[k] for k in keys]))
        fake = dict(zip(keys, shuffled))
        for row in fit_rows:
            row['label_3class'] = fake[row['volume_id']]
    model = resnet(len(labels))
    stats = common.fit(model, common.loader(fit_rows, labels, transform, shuffle=True), epochs, LR,
                       weights=common.class_weights(fit_rows, labels))
    metrics = common.score(model, common.loader(test_rows, labels, transform), labels)
    print(f'{tag:<22} {manifest:<22} sliceF1 {metrics["slice_macro_f1"]:.4f} '
          f'sliceBA {metrics["slice_balanced_accuracy"]:.4f} volF1 {metrics["volume_macro_f1"]:.4f} '
          f'volBA {metrics["volume_balanced_accuracy"]:.4f} {stats["total_seconds"]:>6.1f}s '
          f'{stats["peak_vram_mb"]:>7.1f}MB')
    return {**metrics, **stats, 'manifest': manifest, 'control': tag, 'fold': '0'}


def histogram_control():
    out = []
    print('\n(a) intensity histogram, 64 bins, all folds')
    for manifest in MANIFESTS:
        rows = common.read_rows(manifest)
        labels = common.labels_of(rows)
        for fold in sorted({row['fold'] for row in rows}):
            held = [row for row in rows if row['fold'] == fold]
            fit_rows, test_rows = common.split(held, 'fit'), common.split(held, 'test')
            x_fit, x_test = common.features(fit_rows), common.features(test_rows)
            y_fit = np.array([labels.index(row['label_3class']) for row in fit_rows])
            y_test = np.array([labels.index(row['label_3class']) for row in test_rows])
            volumes = [row['volume_id'] for row in test_rows]
            models = (
                ('hist_logreg', make_pipeline(
                    StandardScaler(),
                    LogisticRegression(class_weight='balanced', max_iter=2000))),
                ('hist_hgb', HistGradientBoostingClassifier(
                    max_iter=200, random_state=common.SEED, class_weight='balanced')),
            )
            for name, model in models:
                model.fit(x_fit, y_fit)
                probability = np.zeros((len(x_test), len(labels)))
                probability[:, model.classes_] = model.predict_proba(x_test)
                metrics = common.aggregate(y_test, probability, volumes, len(labels))
                print(f'{name:<22} {manifest:<22} fold {fold}  sliceF1 '
                      f'{metrics["slice_macro_f1"]:.4f} sliceBA '
                      f'{metrics["slice_balanced_accuracy"]:.4f} volF1 '
                      f'{metrics["volume_macro_f1"]:.4f} volBA '
                      f'{metrics["volume_balanced_accuracy"]:.4f}')
                out.append({**metrics, 'manifest': manifest, 'control': name, 'fold': fold})
    return out


def main():
    common.RESULTS.mkdir(parents=True, exist_ok=True)
    payload = {'histogram': histogram_control(), 'mask': [], 'silhouette': [], 'permutation': []}
    path = common.RESULTS / 'shortcuts.json'

    print('\n(b) border-only vs center-only, ResNet-18, fold 0')
    for manifest in ('p1_volume.csv', 'p1_inverted_zslice.csv'):
        for keep in ('border', 'center'):
            transform = lambda image, path, keep=keep: BASE(common.frame_mask(image, keep))
            payload['mask'].append(run_model(manifest, transform, f'resnet18_{keep}'))
            path.write_text(json.dumps(payload, indent=2), encoding='utf-8')

    print('\n(c) binarized silhouette, ResNet-18, fold 0')
    for manifest in ('p1_volume.csv', 'p1_inverted_zslice.csv'):
        silhouette = common.Silhouette()
        transform = lambda image, path, mask=silhouette: BASE(mask(image, path))
        payload['silhouette'].append(run_model(manifest, transform, 'resnet18_silhouette'))
        path.write_text(json.dumps(payload, indent=2), encoding='utf-8')

    print('\n(d) permuted fit labels, ResNet-18, fold 0')
    for manifest in MANIFESTS:
        payload['permutation'].append(run_model(manifest, common.plain(BASE), 'resnet18_permuted',
                                                permute=True))
        path.write_text(json.dumps(payload, indent=2), encoding='utf-8')

    print(f'\nwrote {path.relative_to(common.ROOT)}')


if __name__ == '__main__':
    main()

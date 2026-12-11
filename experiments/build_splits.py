"""Build 5-fold manifests for three leakage protocols.

p0_random_slice   : folds assigned per slice, ignoring volume.
p1_inverted_zslice: folds assigned per leading filename integer (the legacy key, i.e. z-slice).
p1_volume         : folds assigned per real volume (class folder + parenthesised integer).

Writes only under experiments/. Existing data/*.csv and ml/ are read-only inputs.

    python experiments/build_splits.py
"""
import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.model_selection import StratifiedGroupKFold, StratifiedKFold

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / 'data' / 'kaggle' / 'Alzheimer_MRI_4_classes_dataset'
MANIFEST_DIR = ROOT / 'experiments' / 'manifests'
RESULT_DIR = ROOT / 'experiments' / 'results'
SEED = 42
N_FOLDS = 5
SLICES_PER_VOLUME = 32

# MildDemented has 28 volumes and ModerateDemented only 2, so a subject-level 4-class
# comparison is impossible; 3-class keeps every fold populated.
MERGE = {
    'NonDemented': 'NonDemented',
    'VeryMildDemented': 'VeryMildDemented',
    'MildDemented': 'MildModerateDemented',
    'ModerateDemented': 'MildModerateDemented',
}
NAME = re.compile(r'(\d+)(?: \((\d+)\))?')
# 100 fit / 20 cal_temp / 40 cal_cp out of 160 outer-train volumes.
CAL_FIT, CAL_TEMP, CAL_CP = 0.625, 0.125, 0.25
FIELDS = ['fold', 'split', 'path', 'volume_id', 'z_slice', 'label_4class', 'label_3class']


def scan():
    """Filenames are Windows collision renames: leading integer is the z-slice, parenthesised is the volume."""
    rows = []
    for path in sorted(DATASET.rglob('*.jpg')):
        match = NAME.fullmatch(path.stem)
        if not match:
            raise ValueError(f'Unparseable filename: {path}')
        folder = path.parent.name
        if folder not in MERGE:
            raise ValueError(f'Unexpected class folder: {folder}')
        rows.append({
            'path': path.relative_to(ROOT).as_posix(),
            'volume_id': f'{folder}-{int(match.group(2) or 1)}',
            'z_slice': int(match.group(1)),
            'label_4class': folder,
            'label_3class': MERGE[folder],
        })
    if len(rows) != 6400:
        raise ValueError(f'Expected 6400 slices, found {len(rows)}')
    volumes = Counter(row['volume_id'] for row in rows)
    if set(volumes.values()) != {SLICES_PER_VOLUME}:
        raise ValueError('Every volume must contribute exactly 32 slices')
    return rows


def assign_cal(units, labels, rng):
    """Split outer-train units into fit/cal_temp/cal_cp at this protocol's own grouping level.

    Calibration must inherit the protocol's leak, otherwise the leak is measured against a clean
    calibration set and the comparison is unfair.
    """
    out, by_label = {}, defaultdict(list)
    for unit in units:
        by_label[labels[unit]].append(unit)
    for label in sorted(by_label):
        group = sorted(by_label[label])
        rng.shuffle(group)
        n = len(group)
        n_temp = max(1, round(n * CAL_TEMP)) if n >= 3 else 0
        n_cp = max(1, round(n * CAL_CP)) if n >= 3 else 0
        n_fit = n - n_temp - n_cp
        if n_fit < 1:
            n_fit, n_temp, n_cp = n, 0, 0
        for index, unit in enumerate(group):
            out[unit] = ('fit' if index < n_fit
                         else 'cal_temp' if index < n_fit + n_temp
                         else 'cal_cp')
    return out


def protocol(rows, name, unit_of, unit_labels, splits):
    per_fold = []
    for fold, (train_index, test_index) in enumerate(splits):
        role = {int(i): 'test' for i in test_index}
        units = sorted({unit_of[int(i)] for i in train_index})
        if not units:
            raise ValueError('Empty outer-train set')
        cal = assign_cal(units, unit_labels, random.Random(SEED + fold))
        for i in train_index:
            role[int(i)] = cal[unit_of[int(i)]]
        if set(role.values()) - {'fit', 'cal_temp', 'cal_cp', 'test'}:
            raise ValueError('Unexpected split value')
        per_fold.append(role)
    write(rows, name, per_fold)
    return per_fold


def write(rows, name, per_fold):
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    destination = MANIFEST_DIR / f'{name}.csv'
    with destination.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for fold, role in enumerate(per_fold):
            for index, row in enumerate(rows):
                writer.writerow({'fold': fold, 'split': role[index], **row})
    print(f'wrote {destination.relative_to(ROOT)} ({len(rows) * N_FOLDS} rows)')


def summarise(rows, name, per_fold):
    volumes = np.array([row['volume_id'] for row in rows])
    stats = {'protocol': name, 'folds': []}
    for fold, role in enumerate(per_fold):
        split_of = np.array([role[i] for i in range(len(rows))])
        counts = Counter(split_of.tolist())
        test_mask = split_of == 'test'
        test_volumes = set(volumes[test_mask])
        train_volumes = set(volumes[~test_mask])
        leaked = int(np.isin(volumes[test_mask], list(train_volumes)).sum())
        stats['folds'].append({
            'fold': fold,
            'images': dict(sorted(counts.items())),
            'volumes': {split: len(set(volumes[split_of == split]))
                        for split in ('fit', 'cal_temp', 'cal_cp', 'test')},
            'test_volumes_also_in_train_side': len(test_volumes & train_volumes),
            'test_images_with_training_slice_of_same_volume': leaked,
        })
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    (RESULT_DIR / f'{name}-summary.json').write_text(json.dumps(stats, indent=2), encoding='utf-8')
    return stats


def main():
    rows = scan()
    print(f'scanned {len(rows)} slices / {len({r["volume_id"] for r in rows})} volumes')

    y = np.array([row['label_3class'] for row in rows])
    volume_of = np.array([row['volume_id'] for row in rows])
    z_of = np.array([row['z_slice'] for row in rows])
    index = np.arange(len(rows))

    volume_label = {}
    for row in rows:
        volume_label[row['volume_id']] = row['label_3class']

    specs = {
        'p0_random_slice': (
            index,
            {int(i): y[i] for i in index},
            lambda: list(StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
                         .split(index.reshape(-1, 1), y)),
        ),
        'p1_inverted_zslice': (
            z_of,
            {int(z): '_' for z in set(z_of.tolist())},
            lambda: list(StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
                         .split(index.reshape(-1, 1), y, groups=z_of)),
        ),
        'p1_volume': (
            volume_of,
            volume_label,
            lambda: list(StratifiedGroupKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
                         .split(index.reshape(-1, 1), y, groups=volume_of)),
        ),
    }

    summary = []
    for name, (unit_of, unit_labels, splits) in specs.items():
        per_fold = protocol(rows, name, unit_of, unit_labels, splits())
        summary.append(summarise(rows, name, per_fold))

    print('\nprotocol              test_vols_in_train  test_imgs_with_train_slice_of_same_vol')
    for item in summary:
        leaks = [fold['test_volumes_also_in_train_side'] for fold in item['folds']]
        images = [fold['test_images_with_training_slice_of_same_volume'] for fold in item['folds']]
        tests = [fold['images'].get('test', 0) for fold in item['folds']]
        print(f'{item["protocol"]:22s} {sum(leaks)}/{sum(f["volumes"]["test"] for f in item["folds"]):<17d}'
              f' {sum(images)}/{sum(tests)}'
              f'  ({100 * sum(images) / max(1, sum(tests)):.1f}%)')

    print('\nper-fold images (fit / cal_temp / cal_cp / test):')
    for item in summary:
        cells = ['/'.join(str(fold['images'].get(s, 0))
                          for s in ('fit', 'cal_temp', 'cal_cp', 'test'))
                 for fold in item['folds']]
        print(f'  {item["protocol"]:22s} ' + '  '.join(cells))
    print('\nper-fold volumes (fit / cal_temp / cal_cp / test):')
    for item in summary:
        cells = ['/'.join(str(fold['volumes'][s])
                          for s in ('fit', 'cal_temp', 'cal_cp', 'test'))
                 for fold in item['folds']]
        print(f'  {item["protocol"]:22s} ' + '  '.join(cells))


if __name__ == '__main__':
    main()

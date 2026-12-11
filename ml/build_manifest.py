"""python -m ml.build_manifest data/kaggle data/manifest.csv — Kaggle folder tree to manifest CSV."""
import argparse
import csv
import os
from pathlib import Path
import re

from ml.data import pixel_digest, read_manifest

# Kaggle 4-class folder names map to four research groups, so outputs read as severity-adjacent
# observations instead of a binary call. They are folder-level image sources, not clinical stages.
FOLDERS = {'nondemented': 'control', 'verymilddemented': 'verymild', 'milddemented': 'mild', 'moderatedemented': 'moderate'}


def label_for(folder):
    name = folder.lower().replace('_', '').replace('-', '').replace(' ', '')
    for key, label in FOLDERS.items():
        if key in name:
            return label
    return None


def patient_id_for(image):
    # This Kaggle copy numbers subjects 1..32 inside each class folder, so scope the ID to the folder.
    match = re.match(r'(\d+)', image.stem)
    folder = re.sub(r'[^a-z]', '', image.parent.name.lower())
    return f'{folder}-{match.group(1) if match else image.stem.lower()}'


def build(source, destination, max_per_class=None):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists():
        raise ValueError('Use a new output file; existing manifests are preserved')
    rows, counts, seen = [], {}, set()
    for image in sorted(source.rglob('*')):
        if not image.is_file() or image.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            continue
        label = label_for(image.parent.name)
        if not label or (max_per_class and counts.get(label, 0) >= max_per_class):
            continue
        digest = pixel_digest(image)
        if digest in seen:
            continue
        seen.add(digest)
        rows.append({'path': os.path.relpath(image, destination.parent), 'patient_id': patient_id_for(image), 'label': label})
        counts[label] = counts.get(label, 0) + 1
    if not rows:
        raise ValueError('No labeled images found; check the unzipped folder names')
    with destination.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['path', 'patient_id', 'label'])
        writer.writeheader()
        writer.writerows(rows)
    try:
        read_manifest(destination, require_splits=False)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    parser.add_argument('--max-per-class', type=int, default=None)
    args = parser.parse_args()
    print(build(args.source, args.destination, args.max_per_class))

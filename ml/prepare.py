"""python -m ml.prepare unsplit.csv split.csv --seed 42"""
import argparse
import csv
import os
from pathlib import Path
import random

from ml.data import read_manifest


def portable(path, base):
    """Keep the written split usable after the project folder moves."""
    try:
        return os.path.relpath(path, base)
    except ValueError:
        return path


def prepare(source, destination, seed=42):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if source == destination or destination.exists():
        raise ValueError('Use a new output file; original manifests are preserved')
    rows, labels = read_manifest(source, require_splits=False)
    rng = random.Random(seed)
    assignments = {}
    for label in labels:
        patients = sorted({r['patient_id'] for r in rows if r['label'] == label})
        if len(patients) < 3:
            raise ValueError('Need at least 3 distinct patients per class; useful evaluation needs substantially more')
        rng.shuffle(patients)
        count = max(1, round(len(patients) * .15))
        for i, patient in enumerate(patients):
            assignments[patient] = 'test' if i < count else 'val' if i < count * 2 else 'train'
    with destination.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['path', 'patient_id', 'label', 'split'])
        writer.writeheader()
        for row in rows:
            writer.writerow({'path': portable(row['path'], destination.parent), 'patient_id': row['patient_id'], 'label': row['label'], 'split': assignments[row['patient_id']]})
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    print(prepare(args.source, args.destination, args.seed))

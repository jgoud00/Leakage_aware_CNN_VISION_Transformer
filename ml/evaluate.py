"""Re-evaluate a saved checkpoint on its held-out test split without retraining.

python -m ml.evaluate --manifest data/split.csv --checkpoint artifacts/resnet18-run1/model.pt --output artifacts/resnet18-run1/metrics-evaluated.json
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from ml.data import open_image, preprocessing, read_manifest
from ml.inference import load_checkpoint
from ml.train import patient_metrics


def evaluate(manifest, checkpoint, output):
    import numpy as np
    import torch

    checkpoint = Path(checkpoint).resolve()
    rows, labels = read_manifest(manifest)
    model, metadata = load_checkpoint(str(checkpoint), checkpoint.stat().st_mtime_ns)
    if metadata['labels'] != labels:
        raise ValueError('Checkpoint labels do not match the manifest')

    grouped, truth = defaultdict(list), {}
    transform = preprocessing()
    with torch.inference_mode():
        for row in rows:
            if row['split'] != 'test':
                continue
            values = model(transform(open_image(row['path'])).unsqueeze(0)).softmax(1)[0].tolist()
            grouped[row['patient_id']].append(values)
            truth[row['patient_id']] = labels.index(row['label'])

    probabilities = np.array([np.mean(values, axis=0) for values in grouped.values()])
    targets = np.array([truth[patient] for patient in grouped])
    loss = float(-np.log(np.clip(probabilities[np.arange(len(targets)), targets], 1e-9, 1)).mean())
    metrics = patient_metrics(targets, probabilities, labels, loss, n_images=sum(row['split'] == 'test' for row in rows))
    metrics.update({
        'checkpoint': str(checkpoint),
        'manifest_sha256': sha256(Path(manifest).read_bytes()).hexdigest(),
        'evaluation_note': 'Re-evaluation of a saved checkpoint; no retraining. Still an internal split.',
    })
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    return metrics


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.manifest, args.checkpoint, args.output), indent=2))

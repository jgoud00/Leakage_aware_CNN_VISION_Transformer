"""Train a research 2D ResNet-18 baseline, select by validation loss, evaluate held-out patients."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import random

from ml.data import INPUT_CONTRACT, open_image, preprocessing, read_manifest

# Required by cuBLAS before the CUDA context exists when determinism is requested.
os.environ.setdefault('CUBLAS_WORKSPACE_CONFIG', ':4096:8')


class SliceDataset:
    """Plain dataset class so Windows DataLoader workers can pickle it."""

    def __init__(self, rows, labels, split, transform):
        self.rows = [row for row in rows if row['split'] == split]
        self.labels = labels
        self.transform = transform

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        return self.transform(open_image(row['path'])), self.labels.index(row['label']), row['patient_id']


def resolve_device(requested='auto'):
    import torch
    if requested == 'auto':
        return 'cuda' if torch.cuda.is_available() else 'cpu'
    if requested.startswith('cuda') and not torch.cuda.is_available():
        raise ValueError('CUDA was requested but is not available')
    return requested


def cuda_name(device):
    import torch
    if not device.startswith('cuda'):
        return None
    index = int(device.split(':')[1]) if ':' in device else 0
    return torch.cuda.get_device_name(index)


def bootstrap_ci(targets, probabilities, metric, samples=1000, seed=42):
    """95% patient-level interval. Resamples with a missing class are skipped."""
    import numpy as np
    rng = np.random.default_rng(seed)
    expected = len(np.unique(targets))
    values = []
    for _ in range(samples):
        index = rng.integers(0, len(targets), len(targets))
        if len(np.unique(targets[index])) != expected:
            continue
        try:
            values.append(float(metric(targets[index], probabilities[index])))
        except ValueError:
            continue
    if not values:
        return None
    return [float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))]


def wilson(successes, total, z=1.96):
    """Wilson score interval; unlike the bootstrap it does not collapse at 100%."""
    if not total:
        return None
    proportion = successes / total
    denominator = 1 + z * z / total
    center = (proportion + z * z / (2 * total)) / denominator
    half = z * ((proportion * (1 - proportion) / total + z * z / (4 * total * total)) ** .5) / denominator
    return [max(0.0, center - half), min(1.0, center + half)]


def calibration(targets, probabilities, bins=10):
    """Expected calibration error and reliability bins for the chosen class probability."""
    import numpy as np
    confidence = probabilities.max(1)
    correct = probabilities.argmax(1) == targets
    ece, reliability = 0.0, []
    for lower in range(bins):
        low, high = lower / bins, (lower + 1) / bins
        selected = (confidence > low) & (confidence <= high)
        if lower == 0:
            selected = (confidence >= low) & (confidence <= high)
        if selected.any():
            accuracy, mean_confidence = float(correct[selected].mean()), float(confidence[selected].mean())
            reliability.append({'lower': low, 'upper': high, 'patients': int(selected.sum()), 'accuracy': accuracy, 'confidence': mean_confidence})
            ece += selected.sum() / len(targets) * abs(accuracy - mean_confidence)
    return float(ece), reliability


def patient_metrics(targets, probabilities, labels, log_loss, n_images=None, history=None):
    """Shared patient-level metrics for training and checkpoint re-evaluation."""
    from sklearn.metrics import balanced_accuracy_score, classification_report, confusion_matrix, roc_auc_score

    predictions = probabilities.argmax(1)

    def auc_metric(t, p):
        return roc_auc_score(t, p[:, 1]) if len(labels) == 2 else roc_auc_score(t, p, multi_class='ovr', average='macro')

    per_class_recall = {}
    for index, label in enumerate(labels):
        support = int((targets == index).sum())
        correct = int(((predictions == index) & (targets == index)).sum())
        per_class_recall[label] = {'patients': support, 'correct': correct, 'recall': correct / support if support else None, 'recall_95': wilson(correct, support)}
    recalls = [value['recall_95'] for value in per_class_recall.values() if value['recall_95']]
    balanced_interval = [sum(bound[0] for bound in recalls) / len(recalls), sum(bound[1] for bound in recalls) / len(recalls)] if recalls else None
    ece, reliability = calibration(targets, probabilities)
    metrics = {
        'unit': 'patient (mean of slice probabilities)',
        'test_patient_log_loss': float(log_loss),
        'n_test_patients': int(len(targets)),
        'balanced_accuracy': balanced_accuracy_score(targets, predictions),
        'roc_auc': float(auc_metric(targets, probabilities)),
        'per_class_recall': per_class_recall,
        'confidence_intervals_95': {
            'balanced_accuracy': balanced_interval,
            'roc_auc': bootstrap_ci(targets, probabilities, auc_metric),
        },
        'interval_method': 'Balanced accuracy = mean of per-class Wilson 95% intervals; ROC-AUC = patient bootstrap (1000 resamples), which can collapse at a perfect score.',
        'expected_calibration_error': ece,
        'reliability': reliability,
        'confusion_matrix': confusion_matrix(targets, predictions, labels=list(range(len(labels)))).tolist(),
        'classification_report': classification_report(targets, predictions, labels=list(range(len(labels))), target_names=labels, output_dict=True, zero_division=0),
        'limitations': 'Internal research split only. Intervals reflect a small test cohort. No external validation, subgroup analysis, or demonstrated clinical utility.',
    }
    if n_images is not None:
        metrics['n_test_images'] = int(n_images)
    if history is not None:
        metrics['history'] = history
    return metrics


def train(manifest, output, epochs=10, batch_size=16, seed=42, imagenet=False, device='auto', workers=0):
    import numpy as np
    import torch
    from torch.utils.data import DataLoader
    from torchvision.models import ResNet18_Weights, resnet18

    if epochs < 1 or batch_size < 1:
        raise ValueError('epochs and batch_size must be positive')
    rows, labels = read_manifest(manifest)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    device = resolve_device(device)
    print(json.dumps({'device': device, 'torch': str(torch.__version__), 'cuda_device': cuda_name(device)}), flush=True)
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if device.startswith('cuda'):
        torch.cuda.manual_seed_all(seed)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False
        torch.use_deterministic_algorithms(True, warn_only=True)
    else:
        torch.use_deterministic_algorithms(True)
        torch.set_num_threads(4)
    transform = preprocessing()

    loaders = {split: DataLoader(SliceDataset(rows, labels, split, transform), batch_size=batch_size, shuffle=split == 'train', num_workers=workers, pin_memory=device.startswith('cuda')) for split in ('train', 'val', 'test')}
    model = resnet18(weights=ResNet18_Weights.DEFAULT if imagenet else None)
    model.fc = torch.nn.Linear(model.fc.in_features, len(labels))
    model = model.to(device)
    # Weight each patient equally, then balance classes at patient level.
    patient_slices = Counter(r['patient_id'] for r in rows if r['split'] == 'train')
    class_patients = Counter({label: len({r['patient_id'] for r in rows if r['split'] == 'train' and r['label'] == label}) for label in labels})
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-4, weight_decay=1e-4)
    best, history = float('inf'), []
    metadata = {
        'architecture': 'resnet18', 'input': INPUT_CONTRACT, 'labels': labels,
        'research_only': True, 'clinically_validated': False,
        'intended_use': 'Research demonstration only. Not a diagnostic device, risk score, or substitute for clinical assessment.',
        'created_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'initialization': 'ImageNet' if imagenet else 'random', 'seed': seed,
        'device': device, 'torch_version': str(torch.__version__),
        'cuda_device': cuda_name(device),
        'hyperparameters': {'epochs': epochs, 'batch_size': batch_size, 'optimizer': 'AdamW', 'learning_rate': 1e-4, 'weight_decay': 1e-4},
        'manifest_sha256': sha256(Path(manifest).read_bytes()).hexdigest(),
        'split_counts': {s: {'images': sum(r['split'] == s for r in rows), 'patients': len({r['patient_id'] for r in rows if r['split'] == s})} for s in loaders},
    }

    def evaluate(split):
        model.eval()
        grouped, truth = defaultdict(list), {}
        with torch.inference_mode():
            for images, targets, ids in loaders[split]:
                images, targets = images.to(device, non_blocking=True), targets.to(device, non_blocking=True)
                for patient, target, probs in zip(ids, targets.tolist(), model(images).softmax(1).tolist()):
                    grouped[patient].append(probs)
                    truth[patient] = target
        probabilities = np.array([np.mean(v, axis=0) for v in grouped.values()])
        targets = np.array([truth[p] for p in grouped])
        loss = float(-np.log(np.clip(probabilities[np.arange(len(targets)), targets], 1e-9, 1)).mean())
        return targets, probabilities, loss

    for epoch in range(epochs):
        model.train()
        for images, targets, ids in loaders['train']:
            optimizer.zero_grad()
            images, targets = images.to(device, non_blocking=True), targets.to(device, non_blocking=True)
            losses = torch.nn.functional.cross_entropy(model(images), targets, reduction='none')
            weights = torch.tensor([1 / (patient_slices[p] * class_patients[labels[t]]) for p, t in zip(ids, targets.tolist())], device=device)
            loss = (losses * weights * len(loaders['train'].dataset) / len(labels)).mean()
            loss.backward()
            optimizer.step()
        _, _, val_loss = evaluate('val')
        history.append({'epoch': epoch + 1, 'validation_patient_log_loss': val_loss})
        print(json.dumps(history[-1]), flush=True)
        if val_loss < best:
            best = val_loss
            torch.save({'state_dict': {name: value.detach().cpu() for name, value in model.state_dict().items()}, 'metadata': metadata}, output / 'model.pt')

    model.load_state_dict(torch.load(output / 'model.pt', map_location=device, weights_only=True)['state_dict'])
    targets, probabilities, test_loss = evaluate('test')
    metrics = patient_metrics(targets, probabilities, labels, test_loss, n_images=sum(r['split'] == 'test' for r in rows), history=history)
    (output / 'metrics.json').write_text(json.dumps(metrics, indent=2), encoding='utf-8')
    (output / 'model-card.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    return metrics


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--epochs', type=int, default=10)
    parser.add_argument('--batch-size', type=int, default=16)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--imagenet', action='store_true', help='Explicitly allow download of generic ImageNet initialization; not Alzheimer-trained weights')
    parser.add_argument('--device', default='auto', help='auto, cpu, cuda, or cuda:0; auto prefers CUDA')
    parser.add_argument('--workers', type=int, default=0, help='DataLoader workers; 4 is a reasonable GPU default')
    args = parser.parse_args()
    print(json.dumps(train(args.manifest, args.output, args.epochs, args.batch_size, args.seed, args.imagenet, args.device, args.workers), indent=2))

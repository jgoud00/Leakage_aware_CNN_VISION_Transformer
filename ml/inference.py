"""Local research checkpoints only. Never translate softmax into disease risk."""
from functools import lru_cache
import logging
import math
import os
from pathlib import Path

from ml.data import INPUT_CONTRACT, open_image, preprocessing, quality_issues


@lru_cache(maxsize=1)
def load_checkpoint(path, modified):
    import torch
    from torchvision.models import resnet18
    checkpoint = torch.load(path, map_location='cpu', weights_only=True)
    metadata = checkpoint['metadata']
    labels = metadata['labels']
    if metadata.get('input') != INPUT_CONTRACT or metadata['architecture'] != 'resnet18' or not metadata['research_only'] or not isinstance(labels, list) or len(labels) < 2 or len(set(labels)) != len(labels) or any(not isinstance(label, str) for label in labels):
        raise ValueError('Unsupported model metadata or preprocessing contract')
    model = resnet18(weights=None)
    model.fc = torch.nn.Linear(model.fc.in_features, len(labels))
    model.load_state_dict(checkpoint['state_dict'], strict=True)
    model.eval()
    return model, metadata


def checkpoint():
    configured = os.environ.get('NEUROVISION_MODEL')
    if not configured:
        return None
    path = Path(configured).resolve()
    return load_checkpoint(str(path), path.stat().st_mtime_ns)


def status():
    try:
        loaded = checkpoint()
        if loaded:
            return {'status': 'research_ready', 'message': 'Research CNN loaded. Outputs are uncalibrated class probabilities, not disease risk.', 'metadata': loaded[1]}
        return {'status': 'unavailable', 'message': 'No trained checkpoint configured. MRI risk cannot be estimated.', 'metadata': None}
    except Exception:
        logging.exception('Model checkpoint could not be loaded')
        return {'status': 'error', 'message': 'Checkpoint could not be loaded. Review local server logs.', 'metadata': None}


def predict(path):
    try:
        loaded = checkpoint()
        if not loaded:
            return {'status': 'unavailable', 'probabilities': None, 'message': 'No trained checkpoint configured. No MRI prediction was made.'}
        import torch
        model, metadata = loaded
        image = open_image(path)
        issues = quality_issues(image)
        if issues:
            return {'status': 'rejected', 'probabilities': None, 'quality': issues, 'message': 'Image failed a basic sanity check (' + '; '.join(issues) + '). No prediction was made. This check does not confirm that the image is a brain MRI.'}
        with torch.inference_mode():
            values = model(preprocessing()(image).unsqueeze(0)).softmax(1)[0].tolist()
        if not all(math.isfinite(v) for v in values):
            raise ValueError('Model produced nonfinite outputs')
        return {'status': 'research_only', 'probabilities': dict(zip(metadata['labels'], values)), 'message': 'Uncalibrated single-slice research output; not a patient-level diagnosis or Alzheimer’s risk percentage.', 'model': metadata}
    except Exception:
        logging.exception('MRI research inference failed')
        return {'status': 'error', 'probabilities': None, 'message': 'Research analysis failed. No prediction was made.'}

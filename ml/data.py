"""Patient-grouped manifests; image-level random splitting is deliberately unsupported."""
import csv
from hashlib import sha256
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

INPUT_CONTRACT = 'RGB MRI slice PNG/JPEG, resize 224x224, ImageNet normalization'


def pixel_digest(path):
    with Image.open(path) as image:
        pixels = ImageOps.exif_transpose(image).convert('RGB')
        # Compare decoded pixels too: the same image encoded differently is leakage.
        return sha256(str(pixels.size).encode() + pixels.tobytes()).hexdigest()


def read_manifest(path, require_splits=True):
    path = Path(path).resolve()
    with path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        required = {'path', 'patient_id', 'label'} | ({'split'} if require_splits else set())
        if not required.issubset(reader.fieldnames or []):
            raise ValueError(f'Manifest needs columns: {sorted(required)}')
        rows = list(reader)
    if not rows:
        raise ValueError('Manifest is empty')
    patients, images = {}, {}
    for row in rows:
        if any(not row.get(k, '').strip() for k in required):
            raise ValueError('Manifest contains empty required values')
        for key in required:
            row[key] = row[key].strip()
        source = (path.parent / row['path']).resolve()
        row['path'] = str(source)
        if source.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
            raise ValueError('Baseline supports PNG/JPEG slices only')
        digest = pixel_digest(source)
        if digest in images:
            raise ValueError(f'Duplicate image content: {source} and {images[digest]}')
        images[digest] = str(source)
        group = (row['label'], row.get('split'))
        if row['patient_id'] in patients and patients[row['patient_id']] != group:
            raise ValueError('A patient has conflicting labels or appears in multiple splits')
        patients[row['patient_id']] = group
        if require_splits and row['split'] not in ('train', 'val', 'test'):
            raise ValueError('split must be train, val, or test')
    labels = sorted({row['label'] for row in rows})
    if len(labels) < 2:
        raise ValueError('At least two classes are required')
    if require_splits:
        for split in ('train', 'val', 'test'):
            if {row['label'] for row in rows if row['split'] == split} != set(labels):
                raise ValueError(f'Every class must occur in {split}')
    return rows, labels


def preprocessing():
    from torchvision import transforms
    return transforms.Compose([
        transforms.Resize((224, 224)), transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])


def open_image(path):
    with Image.open(path) as image:
        return ImageOps.exif_transpose(image).convert('RGB')


def quality_issues(image):
    """Catch blank, saturated and near-uniform uploads before a confident prediction.

    This is a basic sanity check, not an MRI/brain detector or an acquisition check.
    """
    gray = image.convert('L')
    histogram = gray.histogram()
    total = sum(histogram)
    if not total:
        return ['empty image']
    levels = sum(1 for count in histogram if count)
    mean = sum(index * count for index, count in enumerate(histogram)) / total
    variance = sum((index - mean) ** 2 * count for index, count in enumerate(histogram)) / total
    clipped = (histogram[0] + histogram[255]) / total
    edges = gray.filter(ImageFilter.FIND_EDGES).histogram()
    edge_mean = sum(index * count for index, count in enumerate(edges)) / total
    issues = []
    if variance ** 0.5 < 5:
        issues.append('almost uniform intensity')
    if levels < 16:
        issues.append('too few distinct gray levels')
    if clipped > 0.99:
        issues.append('almost entirely black or saturated')
    if edge_mean < 8:
        issues.append('no visible image structure')
    return issues

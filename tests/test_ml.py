import csv
import os
from pathlib import Path

from PIL import Image, ImageDraw
import pytest

from ml.data import quality_issues, read_manifest
from ml.prepare import prepare


def make_manifest(tmp_path, duplicate=False):
    rows = []
    for label_index, label in enumerate(['control', 'ad']):
        for patient in range(4):
            for slice_index in range(2):
                path = tmp_path / f'{label}-{patient}-{slice_index}.png'
                # Textured fixtures so the sanity gate is exercised, not bypassed.
                image = Image.linear_gradient('L').resize((64, 64)).convert('RGB')
                draw = ImageDraw.Draw(image)
                tint = (label_index * 100 + patient * 15 + slice_index, 70, 80)
                for x in range(0, 64, 8):
                    draw.line((x, 0, x, 63), fill=tint)
                image.save(path)
                rows.append({'path': str(path), 'patient_id': f'{label}-{patient}', 'label': label})
    if duplicate:
        rows[-1]['path'] = rows[0]['path']
    source = tmp_path / 'source.csv'
    with source.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=['path', 'patient_id', 'label'])
        writer.writeheader()
        writer.writerows(rows)
    return source


def test_grouped_split_and_no_overwrite(tmp_path):
    source = make_manifest(tmp_path)
    output = prepare(source, tmp_path / 'split.csv')
    rows, labels = read_manifest(output)
    assert len(rows) == 16 and len(labels) == 2
    for patient_id in {r['patient_id'] for r in rows}:
        assert len({r['split'] for r in rows if r['patient_id'] == patient_id}) == 1
    with pytest.raises(ValueError, match='preserved'):
        prepare(source, output)
    text = Path(output).read_text()
    Path(output).write_text(text.replace('control-0,control,train', 'control-0,control,test', 1))
    # Explicitly introduce leakage regardless of the deterministic assignment.
    with Path(output).open(newline='') as stream:
        records = list(csv.DictReader(stream))
    records[1]['split'] = 'val' if records[0]['split'] != 'val' else 'test'
    records[1]['patient_id'] = ' ' + records[0]['patient_id'] + ' '
    with Path(output).open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['path', 'patient_id', 'label', 'split'])
        writer.writeheader(); writer.writerows(records)
    with pytest.raises(ValueError, match='multiple splits'):
        read_manifest(output)


def test_duplicate_pixels_rejected(tmp_path):
    source = make_manifest(tmp_path, duplicate=True)
    with pytest.raises(ValueError, match='Duplicate image'):
        read_manifest(source, require_splits=False)


def test_prepare_writes_portable_paths(tmp_path):
    source = make_manifest(tmp_path)
    output = prepare(source, tmp_path / 'split.csv')
    with output.open(newline='', encoding='utf-8') as stream:
        written = list(csv.DictReader(stream))
    assert written and all(not os.path.isabs(row['path']) for row in written)
    assert len(read_manifest(output)[0]) == 16


def test_quality_gate_rejects_blank_images():
    assert quality_issues(Image.new('RGB', (64, 64), (128, 128, 128)))
    assert quality_issues(Image.new('RGB', (64, 64), (0, 0, 0)))
    textured = Image.linear_gradient('L').resize((64, 64)).convert('RGB')
    draw = ImageDraw.Draw(textured)
    for x in range(0, 64, 8):
        draw.line((x, 0, x, 63), fill=(120, 70, 80))
    assert quality_issues(textured) == []


def test_device_selection():
    pytest.importorskip('torch')
    from ml.train import resolve_device
    assert resolve_device('cpu') == 'cpu'
    assert resolve_device('auto') in ('cpu', 'cuda')


def test_build_manifest_from_kaggle_tree(tmp_path):
    from ml.build_manifest import build
    root = tmp_path / 'kaggle'
    for folder_name, offset in (('NonDemented', 0), ('MildDemented', 100), ('VeryMildDemented', 150)):
        folder = root / 'train' / folder_name
        folder.mkdir(parents=True)
        for patient in range(3):
            Image.new('RGB', (64, 64), (patient * 20 + offset, 90, 70)).save(folder / f'{patient + offset} (1).jpg')
    manifest = build(root, tmp_path / 'manifest.csv')
    records, labels = read_manifest(manifest, require_splits=False)
    assert labels == ['control', 'mild', 'verymild']
    assert len({record['patient_id'] for record in records}) == 9
    assert {record['label'] for record in records if record['patient_id'] in ('nondemented-0', 'nondemented-1', 'nondemented-2')} == {'control'}
    with pytest.raises(ValueError, match='preserved'):
        build(root, manifest)


def test_training_and_inference_contract(tmp_path, monkeypatch):
    pytest.importorskip('torch')
    pytest.importorskip('torchvision')
    pytest.importorskip('sklearn')
    from ml.train import train
    from ml.inference import predict, status
    source = make_manifest(tmp_path)
    split = prepare(source, tmp_path / 'split.csv')
    output = tmp_path / 'artifact'
    # Synthetic colored images check plumbing only; these metrics are not medical evidence.
    metrics = train(split, output, epochs=1, batch_size=4, device='cpu')
    assert metrics['unit'].startswith('patient')
    assert 0 <= metrics['balanced_accuracy'] <= 1
    assert metrics['n_test_patients'] >= 2
    assert metrics['confidence_intervals_95']['balanced_accuracy'] is not None
    assert 0 <= metrics['expected_calibration_error'] <= 1
    monkeypatch.setenv('NEUROVISION_MODEL', str(output / 'model.pt'))
    assert status()['status'] == 'research_ready'
    result = predict(tmp_path / 'ad-0-0.png')
    assert result['status'] == 'research_only'
    assert sum(result['probabilities'].values()) == pytest.approx(1)
    assert result['model']['clinically_validated'] is False
    blank = tmp_path / 'blank.png'
    Image.new('RGB', (64, 64), (128, 128, 128)).save(blank)
    assert predict(blank)['status'] == 'rejected'
    # A checkpoint trained under different preprocessing must not load silently.
    import torch
    checkpoint = torch.load(output / 'model.pt', weights_only=True)
    checkpoint['metadata']['input'] = 'different resize and normalization'
    torch.save(checkpoint, tmp_path / 'bad-contract.pt')
    monkeypatch.setenv('NEUROVISION_MODEL', str(tmp_path / 'bad-contract.pt'))
    assert status()['status'] == 'error'

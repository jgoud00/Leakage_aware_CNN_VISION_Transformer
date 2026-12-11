import importlib
from io import BytesIO
import json
import time
import zipfile

from fastapi.testclient import TestClient
from PIL import Image
import pytest


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv('NEUROVISION_DATA', str(tmp_path))
    monkeypatch.delenv('NEUROVISION_MODEL', raising=False)
    import backend.app as module
    module = importlib.reload(module)
    with TestClient(module.app) as client:
        yield client, module


def setup(client, email='doctor@example.com'):
    response = client.post('/api/auth/setup', json={'name': 'Dr Test', 'email': email, 'password': 'correct-horse-battery'})
    assert response.status_code == 201, response.text
    return response.json()


def patient(client):
    response = client.post('/api/patients', json={'name': 'Fictional Patient', 'dob': '1960-05-12', 'notes': '<script>alert(1)</script>', 'consent': True})
    assert response.status_code == 201, response.text
    return response.json()['id']


def png():
    output = BytesIO()
    Image.new('RGB', (96, 96), '#a4b5c6').save(output, format='PNG')
    return output.getvalue()


def exercise(client, module, patient_id):
    result = client.post(f'/api/patients/{patient_id}/exercises').json()
    exercise_id = result['id']
    assert client.post(f'/api/exercises/{exercise_id}/ready').status_code == 409
    with module.database() as con:
        con.execute('UPDATE exercises SET created=? WHERE id=?', (time.time() - 10, exercise_id))
    assert client.post(f'/api/exercises/{exercise_id}/ready').status_code == 200
    response = client.post(f'/api/exercises/{exercise_id}/complete', json={'recall': ', '.join(result['words'] + result['words']), 'attention': 2, 'sequence': 32})
    assert response.status_code == 200
    assert response.json()['total'] == 6
    assert client.post(f'/api/exercises/{exercise_id}/complete', json={'recall': '', 'attention': 0, 'sequence': 1}).status_code == 409
    return exercise_id


def test_full_workflow_persists_honest_report(workspace):
    client, module = workspace
    assert client.get('/api/patients').status_code == 401
    assert client.get('/api/health').json()['setup_required'] is True
    setup(client)
    assert client.post('/api/auth/setup', json={'name': 'Other', 'email': 'other@example.com', 'password': 'correct-horse-battery'}).status_code == 409
    patient_id = patient(client)
    scan = client.post(f'/api/patients/{patient_id}/scans', files={'file': ('scan.png', png(), 'image/png')})
    assert scan.status_code == 201, scan.text
    scan_id = scan.json()['id']
    assert client.get(f'/api/scans/{scan_id}/image').status_code == 200
    exercise_id = exercise(client, module, patient_id)
    payload = {'scan_id': scan_id, 'exercise_id': exercise_id, 'confirmed_mri': True}
    saved = client.post(f'/api/patients/{patient_id}/assessments', json=payload)
    assert saved.status_code == 201, saved.text
    report = saved.json()['report']
    assert report['risk'] is None
    assert report['imaging']['probabilities'] is None
    assert report['imaging']['status'] == 'unavailable'
    assert report['cognitive']['validated'] is False
    assert report['cognitive']['total'] == 6
    assert client.post(f'/api/patients/{patient_id}/assessments', json=payload).status_code == 409
    assessment_id = saved.json()['id']
    assert client.put(f'/api/assessments/{assessment_id}/review', json={'note': 'Fictional clinician review.'}).status_code == 200
    client.post('/api/auth/logout')
    assert client.get(f'/api/scans/{scan_id}/image').status_code == 401
    assert client.post('/api/auth/login', json={'email': 'doctor@example.com', 'password': 'correct-horse-battery'}).status_code == 200
    history = client.get(f'/api/patients/{patient_id}').json()['assessments']
    assert len(history) == 1
    assert history[0]['review'] == 'Fictional clinician review.'
    assert client.get('/api/patients').json()[0]['assessment_count'] == 1
    assert client.get('/api/patients').headers['cache-control'] == 'no-store'


def test_validation_and_authorization(workspace):
    client, module = workspace
    setup(client)
    assert client.post('/api/patients', json={'name': 'Test', 'dob': '2099-01-01', 'consent': True}).status_code == 422
    assert client.post('/api/patients', json={'name': 'Test', 'dob': '1960-01-01', 'consent': False}).status_code == 422
    one, two = patient(client), patient(client)
    assert client.post(f'/api/patients/{one}/scans', files={'file': ('fake.png', b'not an image', 'image/png')}).status_code == 422
    assert client.post(f'/api/patients/{one}/assessments', json={}).status_code == 422
    scan_id = client.post(f'/api/patients/{one}/scans', files={'file': ('x.png', png(), 'image/png')}).json()['id']
    assert client.post(f'/api/patients/{two}/assessments', json={'scan_id': scan_id}).status_code == 422
    assessment_id = client.post(f'/api/patients/{one}/assessments', json={'scan_id': scan_id}).json()['id']
    assert client.post('/api/auth/logout', headers={'origin': 'https://attacker.invalid'}).status_code == 403
    with module.database() as con:
        con.execute("INSERT INTO doctors (id,name,email,password) VALUES (?,?,?,?)", ('other', 'Other Doctor', 'other@example.com', module.password_hash('different-test-password')))
    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json={'email': 'other@example.com', 'password': 'different-test-password'}).status_code == 200
    assert client.get('/api/patients').json() == []
    assert client.get(f'/api/patients/{one}').status_code == 404
    assert client.get(f'/api/scans/{scan_id}/image').status_code == 404
    assert client.put(f'/api/assessments/{assessment_id}/review', json={'note': 'Cross-clinician write'}).status_code == 404


def test_missing_and_bad_model_fail_closed(workspace, tmp_path, monkeypatch):
    client, _ = workspace
    setup(client)
    assert client.get('/api/model').json()['status'] == 'unavailable'
    fake = tmp_path / 'broken.pt'
    fake.write_text('not a model')
    monkeypatch.setenv('NEUROVISION_MODEL', str(fake))
    assert client.get('/api/model').json()['status'] == 'error'


def test_login_throttle(workspace):
    client, _ = workspace
    setup(client)
    client.post('/api/auth/logout')
    for _ in range(10):
        assert client.post('/api/auth/login', json={'email': 'doctor@example.com', 'password': 'incorrect-password'}).status_code == 401
    assert client.post('/api/auth/login', json={'email': 'doctor@example.com', 'password': 'incorrect-password'}).status_code == 429


def test_image_metadata_is_removed(workspace):
    client, _ = workspace
    setup(client)
    patient_id = patient(client)
    image = Image.new('RGB', (96, 96), 'gray')
    exif = Image.Exif()
    exif[315] = 'Fictional identifying metadata'
    raw = BytesIO()
    image.save(raw, format='JPEG', exif=exif)
    response = client.post(f'/api/patients/{patient_id}/scans', files={'file': ('x.jpg', raw.getvalue(), 'image/jpeg')})
    assert response.status_code == 201
    stored = client.get(f"/api/scans/{response.json()['id']}/image")
    with Image.open(BytesIO(stored.content)) as decoded:
        assert not decoded.getexif()
        assert not decoded.info


def dicom_bytes(modality='MR', frames=1):
    from pydicom.dataset import FileDataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = generate_uid()
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    data = FileDataset(None, {}, file_meta=meta, preamble=b'\0' * 128)
    data.SOPClassUID = meta.MediaStorageSOPClassUID
    data.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    data.Modality = modality
    data.PatientName = 'Fictional Person'
    data.Rows, data.Columns = 64, 64
    data.SamplesPerPixel = 1
    data.PhotometricInterpretation = 'MONOCHROME2'
    data.BitsAllocated = 16
    data.BitsStored = 16
    data.HighBit = 15
    data.PixelRepresentation = 0
    data.WindowCenter, data.WindowWidth = 1000, 2000
    data.NumberOfFrames = frames
    data.PixelData = b'\x00\x00' * 64 * 64 * frames
    output = BytesIO()
    data.save_as(output, enforce_file_format=True)
    return output.getvalue()


def test_dicom_slice_keeps_pixels_not_metadata(workspace):
    client, _ = workspace
    setup(client)
    patient_id = patient(client)
    response = client.post(f'/api/patients/{patient_id}/scans', files={'file': ('slice.dcm', dicom_bytes(), 'application/dicom')})
    assert response.status_code == 201, response.text
    stored = client.get(f"/api/scans/{response.json()['id']}/image")
    with Image.open(BytesIO(stored.content)) as decoded:
        assert decoded.mode == 'RGB'
        assert not decoded.getexif()
        assert not decoded.info
    assert b'Fictional Person' not in stored.content
    assert client.post(f'/api/patients/{patient_id}/scans', files={'file': ('us.dcm', dicom_bytes('US'), 'application/dicom')}).status_code == 422
    assert client.post(f'/api/patients/{patient_id}/scans', files={'file': ('stack.dcm', dicom_bytes(frames=2), 'application/dicom')}).status_code == 422


def test_admin_manages_clinicians_and_passwords(workspace):
    client, module = workspace
    setup(client)
    created = client.post('/api/doctors', json={'name': 'Dr Second', 'email': 'second@example.com', 'password': 'another-long-password'})
    assert created.status_code == 201, created.text
    assert client.post('/api/doctors', json={'name': 'Dr Duplicate', 'email': 'second@example.com', 'password': 'another-long-password'}).status_code == 409
    assert {doctor['role'] for doctor in client.get('/api/doctors').json()} == {'admin', 'doctor'}
    me = client.get('/api/auth/me').json()
    assert client.post(f"/api/doctors/{me['id']}/reset-password").status_code == 422

    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json={'email': 'second@example.com', 'password': 'another-long-password'}).status_code == 200
    assert client.get('/api/doctors').status_code == 403
    assert client.get('/api/audit').status_code == 403
    assert client.get('/api/backup').status_code == 403
    assert client.post(f"/api/doctors/{me['id']}/reset-password").status_code == 403
    assert client.post('/api/auth/password', json={'current': 'wrong-password-here', 'new': 'third-long-password'}).status_code == 401
    with module.database() as con:
        con.execute("INSERT INTO sessions VALUES ('another-device', (SELECT id FROM doctors WHERE email='second@example.com'), ?)", (time.time() + 3600,))
    assert client.post('/api/auth/password', json={'current': 'another-long-password', 'new': 'third-long-password'}).status_code == 200
    with module.database() as con:
        assert con.execute("SELECT count(*) FROM sessions WHERE doctor_id=(SELECT id FROM doctors WHERE email='second@example.com')").fetchone()[0] == 1

    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json={'email': 'second@example.com', 'password': 'third-long-password'}).status_code == 200
    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json={'email': 'second@example.com', 'password': 'another-long-password'}).status_code == 401

    assert client.post('/api/auth/login', json={'email': 'doctor@example.com', 'password': 'correct-horse-battery'}).status_code == 200
    temporary = client.post(f"/api/doctors/{created.json()['id']}/reset-password").json()['password']
    with module.database() as con:
        assert con.execute('SELECT count(*) FROM sessions WHERE doctor_id=?', (created.json()['id'],)).fetchone()[0] == 0
    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json={'email': 'second@example.com', 'password': temporary}).status_code == 200


def test_deletion_retention_and_audit(workspace):
    client, module = workspace
    setup(client)
    patient_id = patient(client)
    scan_id = client.post(f'/api/patients/{patient_id}/scans', files={'file': ('x.png', png(), 'image/png')}).json()['id']
    exercise_id = exercise(client, module, patient_id)
    assessment_id = client.post(f'/api/patients/{patient_id}/assessments', json={'scan_id': scan_id, 'exercise_id': exercise_id}).json()['id']
    assert client.delete(f'/api/scans/{scan_id}').status_code == 409
    assert client.delete(f'/api/exercises/{exercise_id}').status_code == 409
    assert (module.DATA / 'uploads' / f'{scan_id}.png').exists()
    assert client.delete(f'/api/assessments/{assessment_id}').status_code == 200
    assert client.delete(f'/api/scans/{scan_id}').status_code == 200
    assert not (module.DATA / 'uploads' / f'{scan_id}.png').exists()
    assert client.delete(f'/api/exercises/{exercise_id}').status_code == 200

    other = patient(client)
    other_scan = client.post(f'/api/patients/{other}/scans', files={'file': ('y.png', png(), 'image/png')}).json()['id']
    assert client.post(f'/api/patients/{other}/assessments', json={'scan_id': other_scan}).status_code == 201
    assert client.delete(f'/api/patients/{other}').status_code == 200
    assert not (module.DATA / 'uploads' / f'{other_scan}.png').exists()
    assert client.get(f'/api/patients/{other}').status_code == 404

    actions = {row['action'] for row in client.get('/api/audit').json()}
    assert {'patient.create', 'scan.upload', 'assessment.create', 'assessment.delete', 'scan.delete', 'exercise.delete', 'patient.delete'} <= actions


def test_backup_archive_contains_database_and_uploads(workspace):
    client, module = workspace
    setup(client)
    patient_id = patient(client)
    scan_id = client.post(f'/api/patients/{patient_id}/scans', files={'file': ('x.png', png(), 'image/png')}).json()['id']
    response = client.get('/api/backup')
    assert response.status_code == 200
    assert response.headers['content-type'] == 'application/zip'
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        names = archive.namelist()
        assert 'neurovision.db' in names
        assert f'uploads/{scan_id}.png' in names
        assert archive.getinfo('neurovision.db').file_size > 0

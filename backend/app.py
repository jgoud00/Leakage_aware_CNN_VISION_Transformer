from contextlib import contextmanager
from datetime import date
from hashlib import pbkdf2_hmac, sha256
import hmac
from io import BytesIO
import json
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import time
from typing import Annotated
import zipfile

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get('NEUROVISION_DATA', ROOT / 'data'))
DATA.mkdir(parents=True, exist_ok=True)
(DATA / 'uploads').mkdir(exist_ok=True)
DB = DATA / 'neurovision.db'
COOKIE = 'neurovision_session'
app = FastAPI(title='NeuroVision AI', version='0.1.0')


@contextmanager
def database():
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


with database() as con:
    con.executescript('''
    CREATE TABLE IF NOT EXISTS doctors (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'doctor');
    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY, doctor_id TEXT REFERENCES doctors(id), expires REAL);
    CREATE TABLE IF NOT EXISTS patients (
        id TEXT PRIMARY KEY, doctor_id TEXT REFERENCES doctors(id), name TEXT NOT NULL,
        dob TEXT NOT NULL, notes TEXT NOT NULL, consent INTEGER NOT NULL, created REAL);
    CREATE TABLE IF NOT EXISTS scans (
        id TEXT PRIMARY KEY, patient_id TEXT REFERENCES patients(id), filename TEXT,
        created REAL, result TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS exercises (
        id TEXT PRIMARY KEY, patient_id TEXT REFERENCES patients(id), created REAL,
        stage TEXT, secret TEXT, result TEXT);
    CREATE TABLE IF NOT EXISTS assessments (
        id TEXT PRIMARY KEY, patient_id TEXT REFERENCES patients(id), created REAL,
        scan_id TEXT UNIQUE REFERENCES scans(id), exercise_id TEXT UNIQUE REFERENCES exercises(id),
        report TEXT NOT NULL, review TEXT NOT NULL DEFAULT '', reviewed REAL);
    CREATE TABLE IF NOT EXISTS login_attempts (client TEXT, created REAL);
    CREATE TABLE IF NOT EXISTS audit_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT, doctor_id TEXT, action TEXT NOT NULL,
        target TEXT, created REAL NOT NULL);
    ''')
    # Existing databases predating multi-clinician accounts get the role column.
    if 'role' not in {row['name'] for row in con.execute('PRAGMA table_info(doctors)')}:
        con.execute("ALTER TABLE doctors ADD COLUMN role TEXT NOT NULL DEFAULT 'doctor'")


def audit(doctor_id, action, target=''):
    with database() as con:
        con.execute('INSERT INTO audit_log (doctor_id,action,target,created) VALUES (?,?,?,?)', (doctor_id, action, target or None, time.time()))


def require_admin(doctor):
    if doctor['role'] != 'admin':
        raise HTTPException(403, 'Administrator access required')


@app.middleware('http')
async def protect(request: Request, call_next):
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        if origin and origin != str(request.base_url).rstrip('/'):
            return Response('Cross-origin request rejected', status_code=403)
        if int(request.headers.get('content-length', '0')) > 11 * 1024 * 1024:
            return Response('Upload exceeds 10 MB', status_code=413)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
    if request.url.path.startswith('/api/'):
        response.headers['Cache-Control'] = 'no-store'
    return response


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class Credentials(Input):
    email: str = Field(min_length=3, max_length=200, pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    password: str = Field(min_length=6, max_length=128)

    @field_validator('email')
    @classmethod
    def email_lower(cls, value):
        return value.lower()


class Setup(Credentials):
    name: str = Field(min_length=2, max_length=100)


class Patient(Input):
    name: str = Field(min_length=2, max_length=100)
    dob: date
    notes: str = Field(default='', max_length=4000)
    consent: bool

    @field_validator('dob')
    @classmethod
    def real_date(cls, value):
        if value > date.today() or value.year < 1900:
            raise ValueError('Enter a birth date between 1900 and today')
        return value


def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ':' + pbkdf2_hmac('sha256', password.encode(), salt.encode(), 600_000).hex()


def current_doctor(request: Request):
    token = sha256(request.cookies.get(COOKIE, '').encode()).hexdigest()
    with database() as con:
        row = con.execute('SELECT d.id,d.name,d.email,d.role FROM doctors d JOIN sessions s ON d.id=s.doctor_id WHERE s.token=? AND s.expires>?', (token, time.time())).fetchone()
    if not row:
        raise HTTPException(401, 'Sign in to continue')
    return dict(row)


Doctor = Annotated[dict, Depends(current_doctor)]


def owned_patient(patient_id, doctor):
    with database() as con:
        row = con.execute('SELECT * FROM patients WHERE id=? AND doctor_id=?', (patient_id, doctor['id'])).fetchone()
    if not row:
        raise HTTPException(404, 'Patient not found')
    return dict(row)


def start_session(response, doctor_id):
    token = secrets.token_urlsafe(32)
    with database() as con:
        con.execute('DELETE FROM sessions WHERE expires<?', (time.time(),))
        con.execute('INSERT INTO sessions VALUES (?,?,?)', (sha256(token.encode()).hexdigest(), doctor_id, time.time() + 8 * 3600))
    response.set_cookie(COOKIE, token, httponly=True, samesite='strict', secure=os.environ.get('NEUROVISION_HTTPS') == '1', max_age=8 * 3600)


@app.get('/api/health')
@app.get('/health')  # alias: stale cached tabs still poll the pre-redesign endpoint
def health():
    with database() as con:
        setup_required = con.execute('SELECT count(*) FROM doctors').fetchone()[0] == 0
    return {'status': 'ok', 'setup_required': setup_required, 'purpose': 'research prototype'}


@app.post('/api/auth/setup', status_code=201)
def setup(body: Setup, response: Response):
    doctor_id = secrets.token_hex(12)
    with database() as con:
        con.execute('BEGIN IMMEDIATE')
        if con.execute('SELECT count(*) FROM doctors').fetchone()[0]:
            raise HTTPException(409, 'Workspace already configured. Sign in instead.')
        con.execute("INSERT INTO doctors (id,name,email,password,role) VALUES (?,?,?,?,'admin')", (doctor_id, body.name, body.email, password_hash(body.password)))
    audit(doctor_id, 'setup', body.email)
    start_session(response, doctor_id)
    return {'id': doctor_id, 'name': body.name, 'email': body.email, 'role': 'admin'}


@app.post('/api/auth/login')
def login(body: Credentials, request: Request, response: Response):
    client = request.client.host if request.client else 'local'
    with database() as con:
        con.execute('DELETE FROM login_attempts WHERE created<?', (time.time() - 900,))
        if con.execute('SELECT count(*) FROM login_attempts WHERE client=?', (client,)).fetchone()[0] >= 10:
            raise HTTPException(429, 'Too many attempts. Try again in 15 minutes.')
        con.execute('INSERT INTO login_attempts VALUES (?,?)', (client, time.time()))
        row = con.execute('SELECT * FROM doctors WHERE email=?', (body.email,)).fetchone()
    expected = row['password'] if row else password_hash('unavailable-account')
    actual = password_hash(body.password, expected.split(':')[0])
    if not row or not hmac.compare_digest(actual, expected):
        raise HTTPException(401, 'Email or password is incorrect')
    with database() as con:
        con.execute('DELETE FROM login_attempts WHERE client=?', (client,))
    audit(row['id'], 'login', client)
    start_session(response, row['id'])
    return {'id': row['id'], 'name': row['name'], 'email': row['email'], 'role': row['role']}


@app.get('/api/auth/me')
def me(doctor: Doctor):
    return doctor


@app.post('/api/auth/logout')
def logout(request: Request, response: Response):
    token = sha256(request.cookies.get(COOKIE, '').encode()).hexdigest()
    with database() as con:
        row = con.execute('SELECT doctor_id FROM sessions WHERE token=?', (token,)).fetchone()
        con.execute('DELETE FROM sessions WHERE token=?', (token,))
    if row:
        audit(row['doctor_id'], 'logout')
    response.delete_cookie(COOKIE)
    return {'ok': True}


class PasswordChange(Input):
    current: str = Field(min_length=12, max_length=128)
    new: str = Field(min_length=12, max_length=128)


@app.post('/api/auth/password')
def change_password(body: PasswordChange, request: Request, doctor: Doctor):
    with database() as con:
        row = con.execute('SELECT password FROM doctors WHERE id=?', (doctor['id'],)).fetchone()
    actual = password_hash(body.current, row['password'].split(':')[0])
    if not hmac.compare_digest(actual, row['password']):
        raise HTTPException(401, 'Current password is incorrect')
    token = sha256(request.cookies.get(COOKIE, '').encode()).hexdigest()
    with database() as con:
        con.execute('UPDATE doctors SET password=? WHERE id=?', (password_hash(body.new), doctor['id']))
        # Other devices signed in with the old password lose access; this session stays.
        con.execute('DELETE FROM sessions WHERE doctor_id=? AND token<>?', (doctor['id'], token))
    audit(doctor['id'], 'password.change')
    return {'ok': True}


@app.get('/api/doctors')
def list_doctors(doctor: Doctor):
    require_admin(doctor)
    with database() as con:
        return [dict(r) for r in con.execute('SELECT id,name,email,role FROM doctors ORDER BY name')]


@app.post('/api/doctors', status_code=201)
def add_doctor(body: Setup, doctor: Doctor):
    require_admin(doctor)
    doctor_id = secrets.token_hex(12)
    with database() as con:
        try:
            con.execute("INSERT INTO doctors (id,name,email,password,role) VALUES (?,?,?,?,'doctor')", (doctor_id, body.name, body.email, password_hash(body.password)))
        except sqlite3.IntegrityError:
            raise HTTPException(409, 'Email is already registered')
    audit(doctor['id'], 'account.create', body.email)
    return {'id': doctor_id, 'name': body.name, 'email': body.email, 'role': 'doctor'}


@app.post('/api/doctors/{doctor_id}/reset-password')
def reset_password(doctor_id: str, doctor: Doctor):
    require_admin(doctor)
    if doctor_id == doctor['id']:
        raise HTTPException(422, 'Use change password for your own account')
    with database() as con:
        row = con.execute('SELECT email FROM doctors WHERE id=?', (doctor_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'Clinician not found')
        temporary = secrets.token_urlsafe(9)
        con.execute('UPDATE doctors SET password=? WHERE id=?', (password_hash(temporary), doctor_id))
        con.execute('DELETE FROM sessions WHERE doctor_id=?', (doctor_id,))
    audit(doctor['id'], 'password.reset', row['email'])
    return {'password': temporary}


@app.get('/api/patients')
def patients(doctor: Doctor):
    with database() as con:
        return [dict(r) for r in con.execute('''SELECT p.*,count(a.id) AS assessment_count,
          max(a.created) AS last_assessment FROM patients p LEFT JOIN assessments a ON p.id=a.patient_id
          WHERE p.doctor_id=? GROUP BY p.id ORDER BY p.created DESC''', (doctor['id'],))]


@app.post('/api/patients', status_code=201)
def add_patient(body: Patient, doctor: Doctor):
    if not body.consent:
        raise HTTPException(422, 'Consent is required before storing patient information')
    patient_id = secrets.token_hex(8)
    with database() as con:
        con.execute('INSERT INTO patients VALUES (?,?,?,?,?,?,?)', (patient_id, doctor['id'], body.name, body.dob.isoformat(), body.notes, 1, time.time()))
    audit(doctor['id'], 'patient.create', patient_id)
    return owned_patient(patient_id, doctor)


@app.get('/api/patients/{patient_id}')
def patient_detail(patient_id: str, doctor: Doctor):
    patient = owned_patient(patient_id, doctor)
    with database() as con:
        patient['assessments'] = [dict(r) for r in con.execute('SELECT * FROM assessments WHERE patient_id=? ORDER BY created DESC', (patient_id,))]
    for assessment in patient['assessments']:
        assessment['report'] = json.loads(assessment['report'])
    return patient


@app.get('/api/model')
def model_status(doctor: Doctor):
    from ml.inference import status
    return status()


def dicom_image(raw):
    import pydicom
    data = pydicom.dcmread(BytesIO(raw), force=False)
    if str(getattr(data, 'Modality', '')).upper() != 'MR':
        raise ValueError('Only MR images are accepted')
    if int(getattr(data, 'NumberOfFrames', 1)) != 1:
        raise ValueError('Only single-slice DICOM files are accepted')
    rows, columns = int(getattr(data, 'Rows', 0)), int(getattr(data, 'Columns', 0))
    if min(rows, columns) < 64 or rows * columns > 16_000_000:
        raise ValueError('Image dimensions are outside the accepted range')
    pixels = data.pixel_array.astype('float32')
    center, width = getattr(data, 'WindowCenter', None), getattr(data, 'WindowWidth', None)
    center = center[0] if isinstance(center, (list, tuple)) else center
    width = width[0] if isinstance(width, (list, tuple)) else width
    if center is not None and width is not None and float(width) > 0:
        low, high = float(center) - float(width) / 2, float(center) + float(width) / 2
    else:
        low, high = float(pixels.min()), float(pixels.max())
    if high <= low:
        high = low + 1
    scaled = ((pixels - low) / (high - low) * 255).clip(0, 255).astype('uint8')
    return Image.fromarray(scaled).convert('RGB')


def decode_upload(raw):
    try:
        image = Image.open(BytesIO(raw))
        if image.format not in ('PNG', 'JPEG') or image.width * image.height > 16_000_000 or min(image.size) < 64:
            raise ValueError()
        image.load()
        image = ImageOps.exif_transpose(image).convert('RGB')
        image.info.clear()
        return image
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, 'Use a valid PNG/JPEG image, at least 64 × 64 and at most 16 megapixels')


def decode_dicom(raw):
    from pydicom.errors import InvalidDicomError
    try:
        return dicom_image(raw)
    except InvalidDicomError:
        raise HTTPException(422, 'Use a valid PNG/JPEG image or a DICOM (.dcm) slice')
    # NotImplementedError: compressed transfer syntax without a decoder installed.
    except (ValueError, KeyError, TypeError, AttributeError, NotImplementedError):
        raise HTTPException(422, 'Use a valid de-identified MR DICOM slice between 64 and 16 megapixels')


@app.post('/api/patients/{patient_id}/scans', status_code=201)
async def upload_scan(patient_id: str, doctor: Doctor, file: UploadFile = File(...)):
    owned_patient(patient_id, doctor)
    raw = await file.read(10 * 1024 * 1024 + 1)
    await file.close()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(413, 'Image must be at most 10 MB')
    is_dicom = (file.filename or '').lower().endswith('.dcm') or (file.content_type or '') in ('application/dicom', 'image/dicom')
    image = decode_dicom(raw) if is_dicom else decode_upload(raw)
    scan_id = secrets.token_hex(12)
    path = DATA / 'uploads' / f'{scan_id}.png'
    image.save(path)
    result = {'status': 'not_analyzed', 'probabilities': None, 'message': 'MRI identity and acquisition protocol require clinician confirmation. No diagnostic result.'}
    try:
        with database() as con:
            con.execute('INSERT INTO scans VALUES (?,?,?,?,?)', (scan_id, patient_id, 'De-identified image', time.time(), json.dumps(result)))
    except Exception:
        path.unlink(missing_ok=True)
        raise
    audit(doctor['id'], 'scan.upload', scan_id)
    return {'id': scan_id, 'width': image.width, 'height': image.height, 'result': result}


@app.get('/api/scans/{scan_id}/image')
def scan_image(scan_id: str, doctor: Doctor):
    with database() as con:
        row = con.execute('SELECT patient_id FROM scans WHERE id=?', (scan_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Scan not found')
    owned_patient(row['patient_id'], doctor)
    return FileResponse(DATA / 'uploads' / f'{scan_id}.png', media_type='image/png', headers={'Cache-Control': 'no-store'})


@app.post('/api/patients/{patient_id}/exercises', status_code=201)
def start_exercise(patient_id: str, doctor: Doctor):
    owned_patient(patient_id, doctor)
    words = secrets.SystemRandom().sample(['apple', 'river', 'chair', 'garden', 'key', 'window', 'horse', 'pencil', 'cloud', 'bottle', 'flower', 'train'], 4)
    exercise_id = secrets.token_hex(12)
    with database() as con:
        con.execute('INSERT INTO exercises VALUES (?,?,?,?,?,NULL)', (exercise_id, patient_id, time.time(), 'study', json.dumps({'words': words})))
    audit(doctor['id'], 'exercise.start', exercise_id)
    return {'id': exercise_id, 'words': words, 'study_seconds': 8, 'notice': 'Unvalidated practice exercise. Not MMSE, MoCA, or a diagnostic test.'}


def owned_exercise(exercise_id, doctor):
    with database() as con:
        row = con.execute('SELECT * FROM exercises WHERE id=?', (exercise_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Exercise not found')
    owned_patient(row['patient_id'], doctor)
    if time.time() - row['created'] > 1800:
        raise HTTPException(409, 'Exercise expired. Start a new one.')
    return dict(row)


@app.post('/api/exercises/{exercise_id}/ready')
def ready(exercise_id: str, doctor: Doctor):
    exercise = owned_exercise(exercise_id, doctor)
    if exercise['stage'] != 'study' or time.time() - exercise['created'] < 8:
        raise HTTPException(409, 'Study the words for at least eight seconds before continuing')
    with database() as con:
        con.execute("UPDATE exercises SET stage='answer' WHERE id=? AND stage='study'", (exercise_id,))
    return {'attention': ['4721', '4721', '4727', '4721'], 'sequence': [2, 4, 8, 16], 'instruction': 'Select the different number and complete the sequence.'}


class Answers(Input):
    recall: str = Field(max_length=200)
    attention: int = Field(ge=0, le=3, strict=True)
    sequence: int = Field(ge=-10000, le=10000, strict=True)


@app.post('/api/exercises/{exercise_id}/complete')
def complete(exercise_id: str, body: Answers, doctor: Doctor):
    exercise = owned_exercise(exercise_id, doctor)
    if exercise['stage'] != 'answer':
        raise HTTPException(409, 'Exercise is not awaiting answers')
    words = json.loads(exercise['secret'])['words']
    recalled = set(body.recall.lower().replace(',', ' ').split())
    result = {'memory': len(set(words) & recalled), 'memory_max': 4, 'attention': int(body.attention == 2), 'attention_max': 1, 'reasoning': int(body.sequence == 32), 'reasoning_max': 1, 'instrument': 'NeuroVision practice v1', 'validated': False}
    result['total'] = result['memory'] + result['attention'] + result['reasoning']
    result['maximum'] = 6
    with database() as con:
        updated = con.execute("UPDATE exercises SET stage='complete',result=? WHERE id=? AND stage='answer'", (json.dumps(result), exercise_id))
        if updated.rowcount != 1:
            raise HTTPException(409, 'Exercise already completed')
    audit(doctor['id'], 'exercise.complete', exercise_id)
    return result


class Assessment(Input):
    scan_id: str | None = None
    exercise_id: str | None = None
    confirmed_mri: bool = False


@app.post('/api/patients/{patient_id}/assessments', status_code=201)
def add_assessment(patient_id: str, body: Assessment, doctor: Doctor):
    owned_patient(patient_id, doctor)
    if not body.scan_id and not body.exercise_id:
        raise HTTPException(422, 'Add an MRI image or complete a cognitive exercise')
    cognitive, imaging = None, None
    with database() as con:
        if body.exercise_id:
            row = con.execute("SELECT result FROM exercises WHERE id=? AND patient_id=? AND stage='complete'", (body.exercise_id, patient_id)).fetchone()
            if not row:
                raise HTTPException(422, 'Complete the exercise for this patient first')
            cognitive = json.loads(row['result'])
        if body.scan_id:
            row = con.execute('SELECT result FROM scans WHERE id=? AND patient_id=?', (body.scan_id, patient_id)).fetchone()
            if not row:
                raise HTTPException(422, 'Scan does not belong to this patient')
            imaging = json.loads(row['result'])
    if body.scan_id and body.confirmed_mri:
        from ml.inference import predict
        imaging = predict(DATA / 'uploads' / f'{body.scan_id}.png')
    recommendations = ['Review the assessment with a qualified clinician. These observations cannot establish or exclude Alzheimer’s disease.', 'If memory changes are affecting everyday life, arrange a clinical evaluation.']
    if cognitive:
        recommendations.append('For practice, try word recall, reading, or familiar puzzles at a comfortable pace. These exercises are not a treatment or prevention claim.')
    report = {'risk': None, 'risk_status': 'Unavailable — no clinically validated risk model', 'cognitive': cognitive, 'imaging': imaging, 'mri_confirmed': body.confirmed_mri if body.scan_id else False, 'recommendations': recommendations, 'limitations': ['Research prototype; not a medical diagnosis.', 'Practice scores have no validated clinical thresholds.', 'MRI and cognitive observations are presented together; no validated fusion model is available.', 'An uploaded image is not automatically verified to be a brain MRI. PNG/JPEG and single de-identified DICOM slices only; no full 3D MRI analysis.']}
    assessment_id = secrets.token_hex(12)
    try:
        with database() as con:
            con.execute('INSERT INTO assessments (id,patient_id,created,scan_id,exercise_id,report) VALUES (?,?,?,?,?,?)', (assessment_id, patient_id, time.time(), body.scan_id, body.exercise_id, json.dumps(report)))
    except sqlite3.IntegrityError:
        raise HTTPException(409, 'This scan or exercise is already in a saved assessment')
    audit(doctor['id'], 'assessment.create', assessment_id)
    return {'id': assessment_id, 'report': report}


class Review(Input):
    note: str = Field(min_length=2, max_length=4000)


@app.put('/api/assessments/{assessment_id}/review')
def review(assessment_id: str, body: Review, doctor: Doctor):
    owned_assessment(assessment_id, doctor)
    with database() as con:
        con.execute('UPDATE assessments SET review=?,reviewed=? WHERE id=?', (body.note, time.time(), assessment_id))
    audit(doctor['id'], 'assessment.review', assessment_id)
    return {'ok': True}


def owned_assessment(assessment_id, doctor):
    with database() as con:
        row = con.execute('SELECT patient_id FROM assessments WHERE id=?', (assessment_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Assessment not found')
    owned_patient(row['patient_id'], doctor)
    return dict(row)


@app.delete('/api/assessments/{assessment_id}')
def delete_assessment(assessment_id: str, doctor: Doctor):
    owned_assessment(assessment_id, doctor)
    with database() as con:
        con.execute('DELETE FROM assessments WHERE id=?', (assessment_id,))
    audit(doctor['id'], 'assessment.delete', assessment_id)
    return {'ok': True}


@app.delete('/api/scans/{scan_id}')
def delete_scan(scan_id: str, doctor: Doctor):
    with database() as con:
        row = con.execute('SELECT patient_id FROM scans WHERE id=?', (scan_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Scan not found')
    owned_patient(row['patient_id'], doctor)
    with database() as con:
        if con.execute('SELECT 1 FROM assessments WHERE scan_id=?', (scan_id,)).fetchone():
            raise HTTPException(409, 'This image belongs to a saved assessment. Delete the assessment first.')
        con.execute('DELETE FROM scans WHERE id=?', (scan_id,))
    (DATA / 'uploads' / f'{scan_id}.png').unlink(missing_ok=True)
    audit(doctor['id'], 'scan.delete', scan_id)
    return {'ok': True}


@app.delete('/api/exercises/{exercise_id}')
def delete_exercise(exercise_id: str, doctor: Doctor):
    with database() as con:
        row = con.execute('SELECT patient_id FROM exercises WHERE id=?', (exercise_id,)).fetchone()
    if not row:
        raise HTTPException(404, 'Exercise not found')
    owned_patient(row['patient_id'], doctor)
    with database() as con:
        if con.execute('SELECT 1 FROM assessments WHERE exercise_id=?', (exercise_id,)).fetchone():
            raise HTTPException(409, 'This practice belongs to a saved assessment. Delete the assessment first.')
        con.execute('DELETE FROM exercises WHERE id=?', (exercise_id,))
    audit(doctor['id'], 'exercise.delete', exercise_id)
    return {'ok': True}


@app.delete('/api/patients/{patient_id}')
def delete_patient(patient_id: str, doctor: Doctor):
    owned_patient(patient_id, doctor)
    with database() as con:
        scan_ids = [row['id'] for row in con.execute('SELECT id FROM scans WHERE patient_id=?', (patient_id,))]
        con.execute('DELETE FROM assessments WHERE patient_id=?', (patient_id,))
        con.execute('DELETE FROM exercises WHERE patient_id=?', (patient_id,))
        con.execute('DELETE FROM scans WHERE patient_id=?', (patient_id,))
        con.execute('DELETE FROM patients WHERE id=?', (patient_id,))
    for scan_id in scan_ids:
        (DATA / 'uploads' / f'{scan_id}.png').unlink(missing_ok=True)
    audit(doctor['id'], 'patient.delete', patient_id)
    return {'ok': True}


@app.get('/api/audit')
def audit_log(doctor: Doctor):
    require_admin(doctor)
    with database() as con:
        rows = con.execute('''SELECT a.id,a.action,a.target,a.created,d.name AS doctor FROM audit_log a
            LEFT JOIN doctors d ON d.id=a.doctor_id ORDER BY a.id DESC LIMIT 500''').fetchall()
    return [dict(row) for row in rows]


@app.get('/api/backup')
def backup(doctor: Doctor):
    require_admin(doctor)
    snapshot = Path(tempfile.gettempdir()) / f'neurovision-backup-{secrets.token_hex(4)}.db'
    buffer = BytesIO()
    try:
        with database() as con:
            target = sqlite3.connect(snapshot)
            try:
                con.backup(target)
            finally:
                target.close()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.write(snapshot, 'neurovision.db')
            for upload in sorted((DATA / 'uploads').glob('*.png')):
                archive.write(upload, f'uploads/{upload.name}')
    finally:
        snapshot.unlink(missing_ok=True)
    buffer.seek(0)
    filename = f'neurovision-backup-{date.today().strftime("%Y%m%d")}.zip'
    return StreamingResponse(buffer, media_type='application/zip', headers={'Content-Disposition': f'attachment; filename={filename}'})


app.mount('/', StaticFiles(directory=ROOT / 'web', html=True), name='web')

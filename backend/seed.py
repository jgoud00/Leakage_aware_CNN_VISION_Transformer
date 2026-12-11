"""python -m backend.seed — fill an empty workspace with fictional demo records."""
import json
import secrets
import time
from pathlib import Path

from PIL import Image, ImageDraw

from backend.app import DATA, database, password_hash

DISPLAY_PASSWORD = 'demo-password-2026'
DOCTORS = [
    ('Dr Ayesha Fictional', 'ayesha@example.com', 'admin'),
    ('Dr Rohan Fictional', 'rohan@example.com', 'doctor'),
    ('Dr Meera Fictional', 'meera@example.com', 'doctor'),
]
PATIENTS = [
    ('Anita Example', '1952-03-14', 'Referral for memory complaints. Fictional demo record.'),
    ('Bhaskar Sample', '1948-11-02', 'Follow-up after family reported repetition. Fictional demo record.'),
    ('Chitra Placeholder', '1960-07-21', 'Routine cognitive review. Fictional demo record.'),
    ('Dev Dummy', '1971-01-30', 'Research participant. Fictional demo record.'),
    ('Esha Fictitious', '1955-09-09', 'Second opinion request. Fictional demo record.'),
]
WORDS = ['apple', 'river', 'chair', 'garden']
REPORT_NOTE = 'Fictional demo data for presentation only.'


def brain_slice(path, tone):
    image = Image.new('RGB', (320, 320), '#0d1418')
    draw = ImageDraw.Draw(image)
    draw.ellipse((58, 38, 262, 282), fill=tone)
    draw.ellipse((118, 108, 202, 196), fill='#0b0f14')
    draw.line((160, 38, 160, 282), fill='#1b262c', width=5)
    image.save(path)


def report(cognitive, imaging):
    return {
        'risk': None,
        'risk_status': 'Unavailable — no clinically validated risk model',
        'cognitive': cognitive,
        'imaging': imaging,
        'mri_confirmed': True,
        'recommendations': [
            'Review the assessment with a qualified clinician. These observations cannot establish or exclude Alzheimer’s disease.',
            'This workspace contains fictional demo data only.',
        ],
        'limitations': [
            'Research prototype; not a medical diagnosis.',
            'Practice scores have no validated clinical thresholds.',
            'MRI and cognitive observations are presented together; no validated fusion model is available.',
            'An uploaded image is not automatically verified to be a brain MRI. PNG/JPEG and single de-identified DICOM slices only; no full 3D MRI analysis.',
        ],
    }


def main():
    with database() as con:
        if con.execute('SELECT count(*) FROM doctors').fetchone()[0]:
            raise SystemExit('Workspace already has accounts. Seed data only fills an empty workspace.')
    now = time.time()
    doctor_ids = []
    with database() as con:
        for index, (name, email, role) in enumerate(DOCTORS):
            doctor_id = secrets.token_hex(12)
            doctor_ids.append(doctor_id)
            con.execute('INSERT INTO doctors (id,name,email,password,role) VALUES (?,?,?,?,?)', (doctor_id, name, email, password_hash(DISPLAY_PASSWORD), role))
        for index, (name, dob, notes) in enumerate(PATIENTS):
            patient_id = secrets.token_hex(8)
            created = now - (len(PATIENTS) - index) * 86400 * 4
            con.execute('INSERT INTO patients VALUES (?,?,?,?,?,?,?)', (patient_id, doctor_ids[index % len(doctor_ids)], name, dob, notes, 1, created))
            if index >= 3:
                continue
            scan_id, exercise_id, assessment_id = secrets.token_hex(12), secrets.token_hex(12), secrets.token_hex(12)
            image_path = DATA / 'uploads' / f'{scan_id}.png'
            brain_slice(image_path, '#6f7d84' if index % 2 else '#7d7a6f')
            imaging = {'status': 'not_analyzed', 'probabilities': None, 'message': 'MRI identity and acquisition protocol require clinician confirmation. No diagnostic result.'}
            con.execute('INSERT INTO scans VALUES (?,?,?,?,?)', (scan_id, patient_id, 'De-identified image', created + 60, json.dumps(imaging)))
            cognitive = {'memory': 3 - index % 2, 'memory_max': 4, 'attention': 1, 'attention_max': 1, 'reasoning': index % 2, 'reasoning_max': 1, 'instrument': 'NeuroVision practice v1', 'validated': False}
            cognitive['total'] = cognitive['memory'] + cognitive['attention'] + cognitive['reasoning']
            cognitive['maximum'] = 6
            con.execute('INSERT INTO exercises VALUES (?,?,?,?,?,?)', (exercise_id, patient_id, created + 120, 'complete', json.dumps({'words': WORDS}), json.dumps(cognitive)))
            con.execute('INSERT INTO assessments (id,patient_id,created,scan_id,exercise_id,report,review,reviewed) VALUES (?,?,?,?,?,?,?,?)',
                        (assessment_id, patient_id, created + 300, scan_id, exercise_id, json.dumps(report(cognitive, imaging)), REPORT_NOTE, created + 400))
    print(f'Seeded {len(DOCTORS)} clinicians and {len(PATIENTS)} fictional patients.')
    print(f'Sign in as ayesha@example.com / {DISPLAY_PASSWORD}')


if __name__ == '__main__':
    main()

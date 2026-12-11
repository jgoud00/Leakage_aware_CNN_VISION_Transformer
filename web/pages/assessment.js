/**
 * Assessment Wizard Page -- 3 steps: Patient -> MRI -> Save
 */
import { store } from '../state.js';
import { esc, icon, formatDate, calculateAge, initials, toast, openDialog, closeDialog } from '../ui.js';
import { Button, Pill, UploadZone, ModelNotice, SummaryRows, Stepper, FormActions, Select, Input, Checkbox } from '../components.js';
import { endpoints } from '../api.js';

export async function renderAssessment(container) {
  const wizard = store.get('wizard') || { step: 0, patientId: '', scan: null, confirmed: false };
  const patients = store.get('patients');
  const model = store.get('model');

  const steps = ['Patient', 'MRI image', 'Save assessment'];

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">New assessment</h1>
        <p class="page-subtitle">Gather observations at the patient's pace. Save a clear record for review.</p>
      </div>
    </header>

    ${Stepper({ steps, currentStep: wizard.step }).outerHTML}

    <section class="panel assessment-panel">
      ${renderStep(wizard.step, wizard, patients, model)}
    </section>
  `;

  attachStepListeners(container, wizard, patients, model);
}

function renderStep(step, wizard, patients, model) {
  switch (step) {
    case 0: return renderPatientStep(wizard, patients);
    case 1: return renderScanStep(wizard, model);
    case 2: return renderSaveStep(wizard);
    default: return renderPatientStep(wizard, patients);
  }
}

function renderPatientStep(wizard, patients) {
  return `
    <div class="step-header">${icon('users')}<h2>Who is this assessment for?</h2><p>Select a registered patient. Each assessment stays with their history.</p></div>
    <form id="select-patient">
      ${Select({ label: 'Patient', name: 'patient', value: wizard.patientId, options: patients.map(p => ({ value: p.id, label: `${p.name} * NV-${p.id.slice(0, 6).toUpperCase()}` })), required: true }).outerHTML}
      <p class="field-hint">New to this workspace? ${Button({ label: 'Register a patient', variant: 'ghost', 'data-action': 'add-patient' }).outerHTML}</p>
      ${FormActions({ actions: [
        { label: 'Continue', icon: 'arrowRight', variant: 'primary', type: 'submit' },
      ]}).outerHTML}
    </form>
  `;
}

function renderScanStep(wizard, model) {
  const hasScan = !!wizard.scan;
  const isReady = model?.status === 'research_ready';

  return `
    <div class="step-header">${icon('scan')}<h2>Add an MRI image</h2><p>Upload a de-identified PNG, JPEG, or DICOM slice, up to 10 MB.</p></div>
    <div class="notice">Single 2D slices only. DICOM pixel data is re-encoded as a PNG; identifying tags are never stored. Remove identifying text burned into images before uploading. NIfTI volumes are not supported.</div>

    ${hasScan ? `
      <div class="scan-preview">
        <img src="/api/scans/${wizard.scan.id}/image" alt="Uploaded image for clinician review" class="scan-preview-img">
        <div class="scan-preview-info">
          ${Pill({ children: 'Image recorded', variant: 'success' }).outerHTML}
          <h3>${wizard.scan.width} x ${wizard.scan.height} pixels</h3>
          <p>Metadata removed on storage. Image content has not been verified.</p>
          ${Button({ label: 'Choose another image', icon: 'upload', variant: 'secondary', 'data-action': 'replace-scan' }).outerHTML}
        </div>
      </div>
      ${Checkbox({ label: 'I confirm this is an appropriate brain MRI slice for the configured model\'s acquisition and preprocessing protocol.', name: 'confirm-mri', checked: wizard.confirmed, id: 'confirm-mri' }).outerHTML}
    ` : `
      <form id="upload-form">
        ${UploadZone({ onFileSelect: handleFileUpload }).outerHTML}
        <p class="field-error" role="alert"></p>
        ${Button({ label: 'Upload image', variant: 'secondary', type: 'submit' }).outerHTML}
      </form>
    `}

    ${ModelNotice({ status: model?.status, message: isReady ? 'Outputs are research class probabilities, not clinical risk estimates.' : 'You can save the image for review. No prediction will be generated.' }).outerHTML}

    ${FormActions({ actions: [
      { label: 'Back', variant: 'secondary', 'data-action': 'step-back' },
      { label: hasScan ? 'Continue' : 'Continue without MRI', variant: 'primary', 'data-action': 'scan-next' },
    ], split: true }).outerHTML}
  `;
}

function renderSaveStep(wizard) {
  const patient = store.get('patients').find(p => p.id === wizard.patientId);
  const hasScan = !!wizard.scan;

  return `
    <div class="step-header">${icon('fileText')}<h2>Ready for clinician review</h2><p>Check the observations before saving ${esc(patient?.name || 'this patient')}'s assessment.</p></div>
    ${SummaryRows({ rows: [
      { label: 'Patient', value: esc(patient?.name || '--') },
      { label: 'MRI image', value: hasScan ? (wizard.confirmed ? 'Recorded * clinician confirmed' : 'Recorded * unconfirmed') : 'Not provided' },
      { label: 'Disease risk estimate', value: 'Not provided' },
    ]}).outerHTML}
    <div class="notice"><strong>Research output, no diagnosis.</strong> MRI similarity ratings and practice scores are recorded as observations. No validated disease-risk estimate or MRI-cognition fusion is included.</div>
    ${FormActions({ actions: [
      { label: 'Back', variant: 'secondary', 'data-action': 'step-back' },
      { label: 'Save assessment', icon: 'check', variant: 'primary', 'data-action': 'save-assessment', disabled: !hasScan },
    ], split: true }).outerHTML}
  `;
}

function attachStepListeners(container, wizard, patients, model) {
  // Patient step
  container.querySelector('#select-patient')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const data = Object.fromEntries(new FormData(form));
    if (wizard.patientId !== data.patient) {
      wizard.scan = null;
      wizard.confirmed = false;
    }
    wizard.patientId = data.patient;
    wizard.step = 1;
    store.set('wizard', wizard);
    renderAssessment(container);
  });

  container.querySelector('[data-action="add-patient"]')?.addEventListener('click', () => openPatientForm(container));

  // Scan step
  container.querySelector('#upload-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    // Upload handled by UploadZone
  });

  // UploadZone is interpolated via outerHTML, so its internal change listener
  // is lost on serialization -- re-attach it to the rendered input.
  container.querySelector('.upload-zone input[type="file"]')?.addEventListener('change', (e) => {
    const file = e.target.files[0];
    if (file) handleFileUpload(file);
  });

  container.querySelector('[data-action="replace-scan"]')?.addEventListener('click', async () => {
    if (wizard.scan) await endpoints.scans.delete(wizard.scan.id);
    wizard.scan = null;
    wizard.confirmed = false;
    store.set('wizard', wizard);
    renderAssessment(container);
  });

  container.querySelector('[data-action="scan-next"]')?.addEventListener('click', () => {
    wizard.confirmed = document.getElementById('confirm-mri')?.checked ?? false;
    wizard.step = 2;
    store.set('wizard', wizard);
    renderAssessment(container);
  });

  // Save step
  container.querySelector('[data-action="save-assessment"]')?.addEventListener('click', async (e) => {
    const btn = e.target;
    btn.disabled = true;
    try {
      const result = await endpoints.assessments.create(wizard.patientId, {
        scan_id: wizard.scan?.id || null,
        confirmed_mri: !!wizard.confirmed,
      });
      await refreshPatients();
      const patient = await endpoints.patients.get(wizard.patientId);
      const assessment = patient.assessments.find(a => a.id === result.id);
      store.set('selectedPatient', patient);
      store.set('report', assessment);
      store.set('wizard', null);
      navigate('report');
      toast('Assessment saved. Ready for clinician review.');
    } catch (error) {
      btn.disabled = false;
      toast(error.message, 'error');
    }
  });

  // Back navigation
  container.querySelector('[data-action="step-back"]')?.addEventListener('click', () => {
    wizard.step = Math.max(0, wizard.step - 1);
    store.set('wizard', wizard);
    renderAssessment(container);
  });
}

async function handleFileUpload(file) {
  const wizard = store.get('wizard');
  if (!wizard.patientId) {
    toast('Select a patient first', 'error');
    return;
  }
  const formData = new FormData();
  formData.append('file', file);
  try {
    const scan = await endpoints.scans.upload(wizard.patientId, formData);
    wizard.scan = scan;
    store.set('wizard', wizard);
    toast('Image uploaded.');
    renderAssessment(document.getElementById('main'));
  } catch (error) {
    toast(error.message, 'error');
  }
}

function openPatientForm(container) {
  const html = `
    <form id="patient-form">
      <header class="panel-header"><h2 class="panel-title">Register patient</h2><button class="btn btn-icon" data-action="close-dialog" aria-label="Close">${icon('x')}</button></header>
      <p class="field-hint">Use fictional or de-identified details for this prototype.</p>
      <div class="panel-body">
        ${Input({ label: 'Patient name', name: 'name', required: true, minlength: 2, maxlength: 100, autocomplete: 'off' }).outerHTML}
        ${Input({ label: 'Date of birth', type: 'date', name: 'dob', required: true, min: '1900-01-01', max: new Date().toISOString().split('T')[0] }).outerHTML}
        ${Input({ label: 'Clinical context', type: 'textarea', name: 'notes', maxlength: 4000, rows: 3, placeholder: 'Reason for assessment, relevant history...' }).outerHTML}
        ${Checkbox({ label: 'I confirm permission to store these details and assessment observations in this workspace.', name: 'consent', required: true }).outerHTML}
        <p class="field-error" role="alert"></p>
        ${FormActions({ actions: [
          { label: 'Cancel', variant: 'secondary', 'data-action': 'close-dialog' },
          { label: 'Register patient', variant: 'primary', type: 'submit' },
        ]}).outerHTML}
      </div>
    </form>
  `;
  openDialog(html);
  document.getElementById('patient-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const submitBtn = form.querySelector('[type="submit"]');
    const errorEl = form.querySelector('.field-error');
    submitBtn.disabled = true;
    errorEl.textContent = '';
    try {
      const data = Object.fromEntries(new FormData(form));
      data.consent = data.consent === 'on';
      const patient = await endpoints.patients.create(data);
      closeDialog();
      await refreshPatients();
      const wizard = store.get('wizard');
      wizard.patientId = patient.id;
      wizard.step = 1;
      store.set('wizard', wizard);
      toast('Patient registered.');
      renderAssessment(container);
    } catch (error) {
      errorEl.textContent = error.message;
    } finally {
      submitBtn.disabled = false;
    }
  });
}

async function refreshPatients() {
  try {
    const patients = await endpoints.patients.list();
    store.set('patients', patients);
  } catch (error) {
    toast(error.message, 'error');
  }
}

function navigate(page) {
  store.set('page', page);
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page } }));
}
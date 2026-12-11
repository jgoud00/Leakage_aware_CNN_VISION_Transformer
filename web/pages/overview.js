/**
 * Overview / Dashboard Page
 */
import { store, selectors } from '../state.js';
import { esc, icon, iconLg, formatDate, calculateAge, initials, toast, openDialog, closeDialog } from '../ui.js';
import { Button, EmptyState, Table, Pill, SummaryRows, UploadZone, ModelNotice, ProbabilityBars, FindingVerdict, Input, Checkbox, FormActions } from '../components.js';
import { endpoints } from '../api.js';

export async function renderOverview(container) {
  const state = store.get();
  const user = state.user;
  const patients = state.patients;
  const model = state.model;

  const totalAssessments = selectors.assessmentCount(state);
  const assessedPatients = selectors.assessedPatientCount(state);

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">Your cognitive health workspace</h1>
        <p class="page-subtitle">Welcome back, ${esc(user.name)}. A considered view of every patient's journey.</p>
      </div>
      <div class="page-actions">
        ${Button({ label: 'New assessment', icon: 'clipboard', variant: 'primary', 'data-action': 'new-assessment' }).outerHTML}
      </div>
    </header>

    <section class="welcome-panel" aria-labelledby="welcome-title">
      <div>
        <span class="welcome-kicker">Connected observations. Informed decisions.</span>
        <h2 id="welcome-title">See the whole picture<br>of cognitive health.</h2>
        <p>Bring MRI observations and cognitive practice together.<br>Keep every assessment in the context of your patient.</p>
        ${Button({ label: 'Start an assessment', icon: 'arrowRight', variant: 'ghost', 'data-action': 'new-assessment' }).outerHTML}
      </div>
      <div class="brain-visual" aria-hidden="true">
        <svg viewBox="0 0 260 230" fill="none" class="brain-svg">
          <g stroke="currentColor" stroke-width="1.5">
            <path d="M130 37c-21-20-46-7-48 12-26-5-43 16-36 36-24 12-25 42-8 55-12 28 8 49 30 45 6 27 41 32 62 13 21 19 56 14 62-13 22 4 42-17 30-45 17-13 16-43-8-55 7-20-10-41-36-36-2-19-27-32-48-12v161"/>
            <path d="M82 49c2 23 24 20 24 39m-60-3c18-9 43 1 42 23m-50 32c15 10 43 3 49-14m-19 59c-4-21 4-32 23-34m15-63c14 3 24 14 24 30m48-69c-2 23-24 20-24 39m60-3c-18-9-43 1-42 23m50 32c-15 10-43 3-49-14m19 59c4-21-4-32-23-34m-15-63c-14 3-24 14-24 30M92 169c14 7 24 5 38-7m38 7c-14 7-24 5-38-7"/>
          </g>
          <g fill="#ccfbf1">
            <circle cx="82" cy="49" r="4"/><circle cx="88" cy="108" r="4"/><circle cx="87" cy="126" r="4"/>
            <circle cx="130" cy="118" r="5"/><circle cx="173" cy="126" r="4"/><circle cx="178" cy="49" r="4"/>
            <circle cx="130" cy="162" r="4"/>
          </g>
        </svg>
        <span class="visual-caption">Imaging + cognition + continuity</span>
      </div>
    </section>

    <div class="metrics" role="region" aria-label="Key metrics">
      <article class="metric-card">
        <div class="metric-icon">${iconLg('users')}</div>
        <div>
          <p>Patients in your care</p>
          <strong>${patients.length}</strong>
          <small>Registered in this workspace</small>
        </div>
      </article>
      <article class="metric-card">
        <div class="metric-icon accent">${iconLg('clipboard')}</div>
        <div>
          <p>Saved assessments</p>
          <strong>${totalAssessments}</strong>
          <small>Observations, securely organized</small>
        </div>
      </article>
      <article class="metric-card">
        <div class="metric-icon success">${iconLg('fileText')}</div>
        <div>
          <p>Patients assessed</p>
          <strong>${assessedPatients}</strong>
          <small>With at least one assessment</small>
        </div>
      </article>
    </div>

    <section class="panel" aria-labelledby="recent-title">
      <header class="panel-header">
        <h2 class="panel-title" id="recent-title">Recent patients</h2>
        <span class="panel-count">${patients.length}</span>
        <div class="panel-actions">
          ${Button({ label: 'Register patient', icon: 'plus', variant: 'secondary', 'data-action': 'add-patient' }).outerHTML}
          ${Button({ label: 'View all', icon: 'arrowRight', variant: 'ghost', 'data-nav': 'patients' }).outerHTML}
        </div>
      </header>
      <div class="panel-body">
        ${renderPatientTable(patients.slice(0, 5))}
      </div>
    </section>

    ${model ? `
    <section class="panel" aria-labelledby="model-title">
      <header class="panel-header">
        <h2 class="panel-title" id="model-title">${icon('brain')} Model status</h2>
      </header>
      <div class="panel-body">
        ${ModelNotice({ status: model.status, message: model.message }).outerHTML}
      </div>
    </section>
    ` : ''}
  `;

  // Add event listeners
  container.querySelector('[data-action="new-assessment"]')?.addEventListener('click', () => navigateToAssessment());
  container.querySelector('[data-action="add-patient"]')?.addEventListener('click', () => openPatientForm());
  container.querySelector('[data-nav="patients"]')?.addEventListener('click', () => navigate('patients'));

  container.querySelectorAll('[data-patient]').forEach(btn => {
    btn.addEventListener('click', () => openPatient(btn.dataset.patient));
  });
}

function renderPatientTable(patients) {
  if (!patients.length) {
    return EmptyState({
      icon: 'users',
      title: 'No patients yet',
      description: 'Register your first patient to begin their assessment history.',
      action: Button({ label: 'Register patient', icon: 'plus', variant: 'secondary', 'data-action': 'add-patient' })
    }).outerHTML;
  }

  return Table({
    columns: [
      { header: 'Patient', field: 'name', render: (p) => {
        const el = document.createElement('td');
        el.innerHTML = `<div class="person"><span class="avatar avatar-soft">${esc(initials(p.name))}</span><div><strong>${esc(p.name)}</strong><small>NV-${esc(p.id.slice(0, 6).toUpperCase())}</small></div></div>`;
        return el;
      }},
      { header: 'Age', field: 'dob', render: (p) => `<td>${calculateAge(p.dob)}</td>` },
      { header: 'Assessments', field: 'assessment_count' },
      { header: 'Last assessment', field: 'last_assessment', render: (p) => `<td>${formatDate(p.last_assessment)}</td>` },
      { header: '', render: (p) => `<td><button class="btn btn-icon" data-patient="${p.id}" aria-label="Open ${esc(p.name)}'s profile">${icon('arrowRight')}</button></td>` },
    ],
    rows: patients,
    keyField: 'id',
  }).outerHTML;
}

function navigate(page) {
  store.set('page', page);
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page } }));
}

function navigateToAssessment() {
  store.set('wizard', { step: 0, patientId: '', scan: null, confirmed: false });
  navigate('assessment');
}

function openPatientForm() {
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
  document.getElementById('patient-form')?.addEventListener('submit', handlePatientSubmit);
}

async function handlePatientSubmit(e) {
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
    toast('Patient registered.');
    if (store.get('page') === 'assessment') {
      store.set('wizard', { ...store.get('wizard'), patientId: patient.id });
      window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page: 'assessment' } }));
    } else {
      openPatient(patient.id);
    }
  } catch (error) {
    errorEl.textContent = error.message;
  } finally {
    submitBtn.disabled = false;
  }
}

async function openPatient(id) {
  try {
    const patient = await endpoints.patients.get(id);
    store.set('selectedPatient', patient);
    navigate('patient');
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function refreshPatients() {
  try {
    const patients = await endpoints.patients.list();
    store.set('patients', patients);
  } catch (error) {
    toast(error.message, 'error');
  }
}
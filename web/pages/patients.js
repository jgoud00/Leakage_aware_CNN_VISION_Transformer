/**
 * Patients Directory Page
 */
import { store } from '../state.js';
import { esc, icon, formatDate, calculateAge, initials, toast, openDialog, closeDialog, debounce } from '../ui.js';
import { Button, EmptyState, Table, SearchInput, Pill, Input, Checkbox, FormActions } from '../components.js';
import { endpoints } from '../api.js';

export async function renderPatients(container) {
  const state = store.get();
  const patients = state.patients;

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">Patients</h1>
        <p class="page-subtitle">A continuous record of the people in your care.</p>
      </div>
      <div class="page-actions">
        ${Button({ label: 'Register patient', icon: 'plus', variant: 'primary', 'data-action': 'add-patient' }).outerHTML}
      </div>
    </header>

    <section class="panel" aria-labelledby="directory-title">
      <header class="panel-header">
        <h2 class="panel-title" id="directory-title">Patient directory</h2>
        <span class="panel-count">${patients.length}</span>
      </header>
      <div class="panel-body">
        <div class="search-wrapper" style="margin-bottom: var(--space-4);">
          ${SearchInput({ placeholder: 'Search by name or patient ID', value: '', onChange: handleSearch, id: 'patient-search' }).outerHTML}
        </div>
        <div id="patient-results">${renderPatientTable(patients)}</div>
      </div>
    </section>
  `;

  container.querySelector('[data-action="add-patient"]')?.addEventListener('click', () => openPatientForm());
  container.querySelector('#patient-search')?.addEventListener('input', debounce(handleSearch, 150));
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
      { header: 'Patient', render: (p) => {
        const el = document.createElement('td');
        el.innerHTML = `<div class="person"><span class="avatar avatar-soft">${esc(initials(p.name))}</span><div><strong>${esc(p.name)}</strong><small>NV-${esc(p.id.slice(0, 6).toUpperCase())}</small></div></div>`;
        return el;
      }},
      { header: 'Age', render: (p) => `<td>${calculateAge(p.dob)}</td>` },
      { header: 'Assessments', field: 'assessment_count' },
      { header: 'Last assessment', render: (p) => `<td>${formatDate(p.last_assessment)}</td>` },
      { header: '', render: (p) => `<td><button class="btn btn-icon" data-patient="${p.id}" aria-label="Open ${esc(p.name)}'s profile">${icon('arrowRight')}</button></td>` },
    ],
    rows: patients,
    keyField: 'id',
  }).outerHTML;
}

function handleSearch(e) {
  const query = e.target.value.toLowerCase();
  const patients = store.get('patients');
  const matches = patients.filter(p => `${p.name} NV-${p.id}`.toLowerCase().includes(query));
  const resultsContainer = document.getElementById('patient-results');
  if (resultsContainer) {
    resultsContainer.innerHTML = matches.length ? renderPatientTable(matches) : EmptyState({ title: 'No matching patients', description: 'Try another name or patient ID.' }).outerHTML;
    resultsContainer.querySelectorAll('[data-patient]').forEach(btn => {
      btn.addEventListener('click', () => openPatient(btn.dataset.patient));
    });
  }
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
    const resultsContainer = document.getElementById('patient-results');
    if (resultsContainer) resultsContainer.innerHTML = renderPatientTable(patients);
    const countEl = document.querySelector('.panel-count');
    if (countEl) countEl.textContent = patients.length;
  } catch (error) {
    toast(error.message, 'error');
  }
}

function navigate(page) {
  store.set('page', page);
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page } }));
}

// Import Input, Checkbox, FormActions from components
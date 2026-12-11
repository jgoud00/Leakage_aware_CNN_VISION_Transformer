/**
 * Patient Profile Page
 */
import { store } from '../state.js';
import { esc, icon, formatDate, formatDateTime, calculateAge, initials, toast, openDialog, closeDialog } from '../ui.js';
import { Button, EmptyState, Table, Pill, Avatar } from '../components.js';
import { endpoints } from '../api.js';

export async function renderPatient(container) {
  const patient = store.get('selectedPatient');
  if (!patient) return navigate('patients');

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">${esc(patient.name)}</h1>
        <p class="page-subtitle">NV-${esc(patient.id.slice(0, 6).toUpperCase())} * Age ${calculateAge(patient.dob)} * Registered ${formatDate(patient.created)}</p>
      </div>
      <div class="page-actions">
        ${Button({ label: 'Delete patient', icon: 'trash', variant: 'secondary', 'data-action': 'delete-patient', 'data-id': patient.id }).outerHTML}
        ${Button({ label: 'New assessment', icon: 'clipboard', variant: 'primary', 'data-action': 'new-assessment', 'data-id': patient.id }).outerHTML}
      </div>
    </header>

    <div class="patient-layout">
      <aside class="panel patient-context">
        ${Avatar({ name: patient.name, size: 'xl', className: 'avatar-soft' }).outerHTML}
        <h2>Patient context</h2>
        <dl class="context-list">
          <dt>Date of birth</dt>
          <dd>${esc(patient.dob)}</dd>
          <dt>Consent</dt>
          <dd>Recorded at registration</dd>
          <dt>Clinical notes</dt>
          <dd class="preserve">${esc(patient.notes || 'No notes recorded.')}</dd>
        </dl>
      </aside>

      <section class="panel" aria-labelledby="history-title">
        <header class="panel-header">
          <h2 class="panel-title" id="history-title">Assessment history</h2>
          <p class="panel-subtitle">Practice observations over time. Scores are not diagnostic.</p>
        </header>
        <div class="panel-body">
          ${renderHistoryTable(patient.assessments || [])}
        </div>
      </section>
    </div>
  `;

  container.querySelector('[data-action="delete-patient"]')?.addEventListener('click', handleDeletePatient);
  container.querySelector('[data-action="new-assessment"]')?.addEventListener('click', handleNewAssessment);
  container.querySelectorAll('[data-report]').forEach(btn => {
    btn.addEventListener('click', () => openReport(btn.dataset.report));
  });
}

function renderHistoryTable(assessments) {
  if (!assessments.length) {
    return EmptyState({
      icon: 'fileText',
      title: 'A fresh assessment history',
      description: 'Saved assessments and clinician notes will appear here.'
    }).outerHTML;
  }

  return Table({
    columns: [
      { header: 'Date', render: (a) => `<td>${formatDate(a.created)}</td>` },
      { header: 'MRI observation', render: (a) => `<td>${Pill({ children: a.scan_id ? (a.report.imaging?.status === 'research_only' ? 'Research output' : 'Image recorded') : 'No image', variant: 'neutral' }).outerHTML}</td>` },
      { header: 'Review', render: (a) => `<td>${Pill({ children: a.reviewed ? 'Reviewed' : 'Awaiting review', variant: a.reviewed ? 'success' : 'warning' }).outerHTML}</td>` },
      { header: '', render: (a) => `<td><button class="btn btn-ghost" data-report="${a.id}">Open ${icon('arrowRight')}</button></td>` },
    ],
    rows: assessments,
    keyField: 'id',
  }).outerHTML;
}

async function handleDeletePatient(e) {
  const patient = store.get('selectedPatient');
  if (!patient) return;
  if (!confirm(`Delete ${patient.name} and every stored image, practice record, and assessment? This cannot be undone.`)) return;
  try {
    await endpoints.patients.delete(patient.id);
    await refreshPatients();
    store.set('selectedPatient', null);
    navigate('patients');
    toast('Patient deleted.');
  } catch (error) {
    toast(error.message, 'error');
  }
}

function handleNewAssessment(e) {
  const patientId = e.target.dataset.id;
  store.set('wizard', { step: 0, patientId, scan: null, confirmed: false });
  navigate('assessment');
}

function openReport(reportId) {
  const patient = store.get('selectedPatient');
  const report = patient.assessments.find(a => a.id === reportId);
  if (report) {
    store.set('report', report);
    navigate('report');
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

function navigate(page) {
  store.set('page', page);
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page } }));
}
/**
 * Reports List Page
 */
import { store } from '../state.js';
import { esc, icon, formatDate, calculateAge, initials, toast } from '../ui.js';
import { Button, EmptyState, Table, Pill } from '../components.js';
import { endpoints } from '../api.js';

export async function renderReports(container) {
  const patients = store.get('patients').filter(p => p.assessment_count > 0);

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">Reports</h1>
        <p class="page-subtitle">Open a patient's history to review and print saved assessment reports.</p>
      </div>
    </header>

    <section class="panel" aria-labelledby="reports-title">
      <header class="panel-header">
        <h2 class="panel-title" id="reports-title">Patient assessment records</h2>
      </header>
      <div class="panel-body">
        ${renderPatientTable(patients)}
      </div>
    </section>
  `;

  container.querySelectorAll('[data-patient]').forEach(btn => {
    btn.addEventListener('click', () => openPatient(btn.dataset.patient));
  });
}

function renderPatientTable(patients) {
  if (!patients.length) {
    return EmptyState({
      icon: 'fileText',
      title: 'No assessment reports yet',
      description: 'Complete an assessment for a patient to generate a report.'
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
      { header: '', render: (p) => `<td><button class="btn btn-icon" data-patient="${p.id}" aria-label="Open ${esc(p.name)}'s reports">${icon('arrowRight')}</button></td>` },
    ],
    rows: patients,
    keyField: 'id',
  }).outerHTML;
}

function openPatient(id) {
  store.set('page', 'patient');
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page: 'patient', patientId: id } }));
}
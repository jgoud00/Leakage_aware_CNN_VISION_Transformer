/**
 * Assessment Report Page -- printable document
 */
import { store } from '../state.js';
import { esc, icon, iconLg, formatDate, formatDateTime, calculateAge, initials, toast } from '../ui.js';
import { Button, Pill, ProbabilityBars, FindingVerdict, Input, FormActions } from '../components.js';
import { endpoints } from '../api.js';

const groupLabels = {
  ad: 'Dementia research group',
  control: 'Non-dementia research group',
  verymild: 'Very mild impairment research group',
  mild: 'Mild dementia research group',
  moderate: 'Moderate dementia research group',
};

export async function renderReport(container) {
  const report = store.get('report');
  const patient = store.get('selectedPatient');
  const user = store.get('user');

  if (!report || !patient) return navigate('reports');

  const r = report.report;
  const hasImaging = r.imaging && r.imaging.probabilities;

  container.innerHTML = `
    <header class="page-header no-print">
      <div class="page-title-group">
        <h1 class="page-title">Assessment report</h1>
        <p class="page-subtitle">${esc(patient.name)} * ${formatDate(report.created)} * NV-${esc(report.id.slice(0, 8).toUpperCase())}</p>
      </div>
      <div class="page-actions">
        ${Button({ label: 'Delete', icon: 'trash', variant: 'secondary', 'data-action': 'delete-assessment' }).outerHTML}
        ${Button({ label: 'Export JSON', icon: 'download', variant: 'secondary', 'data-action': 'export' }).outerHTML}
        ${Button({ label: 'Print', icon: 'printer', variant: 'primary', 'data-action': 'print' }).outerHTML}
      </div>
    </header>

    <article class="report-doc">
      <header class="report-brand">
        <img src="/mark.svg" alt="" class="report-brand-img">
        <div>
          <strong class="report-brand-title">NeuroVision AI</strong>
          <span class="report-brand-sub">Clinical observation record</span>
        </div>
        ${Pill({ children: 'Research use only', variant: 'warning' }).outerHTML}
      </header>

      <div class="report-patient">
        <div>
          <span class="report-patient-label">Patient</span>
          <h2 class="report-patient-name">${esc(patient.name)}</h2>
          <p class="report-patient-meta">Age ${calculateAge(patient.dob)} * Date of birth ${esc(patient.dob)}</p>
        </div>
        <div>
          <span class="report-patient-label">Prepared for</span>
          <strong>${esc(user.name)}</strong>
          <p class="report-patient-meta">${formatDate(report.created)}</p>
        </div>
      </div>

      <section class="risk-banner">
        <strong>Research observations, not a risk score</strong>
        <p>This report records an MRI image comparison. It cannot confirm or rule out Alzheimer's disease, and it does not estimate the patient's chance of having it.</p>
      </section>

      <section class="report-mri" aria-labelledby="mri-title">
        <h2 id="mri-title">${iconLg('scan')} MRI observation</h2>
        ${report.scan_id ? `
          <img class="report-scan" src="/api/scans/${report.scan_id}/image" alt="Recorded MRI slice">
          <p>${r.mri_confirmed ? 'Clinician confirmed image suitability.' : 'Image identity not confirmed. No research analysis was requested.'}</p>
          ${report.scan_id && !r.mri_confirmed && !r.imaging ? `
            <p class="muted">To get a research group rating, start a new assessment, upload the image again, and tick the clinician confirmation in the MRI step before saving.</p>
          ` : ''}
        ` : '<p>No MRI image provided.</p>'}
        ${hasImaging ? FindingVerdict({ imaging: r.imaging }).outerHTML : (r.imaging ? `<p>${esc(r.imaging.message)}</p>` : '')}
      </section>

      <section class="report-section" aria-labelledby="recs-title">
        <h2 id="recs-title">Discussion & next steps</h2>
        <ul>
          ${r.recommendations.map(item => `<li>${esc(item)}</li>`).join('')}
        </ul>
      </section>

      <section class="report-section" aria-labelledby="review-title">
        <h2 id="review-title">Clinician review</h2>
        ${report.reviewed ? `
          ${Pill({ children: 'Reviewed', variant: 'success' }).outerHTML}
          <p class="preserve"><strong>${esc(user.name)}</strong> * ${formatDate(report.reviewed)}</p>
          <p class="preserve">${esc(report.review)}</p>
        ` : `
          <form id="review-form">
            ${Input({ label: 'Review notes', type: 'textarea', name: 'note', required: true, minlength: 2, maxlength: 4000, rows: 4, placeholder: 'Record your clinical interpretation and next steps...' }).outerHTML}
            <p class="field-error" role="alert"></p>
            ${FormActions({ actions: [
              { label: 'Save review', icon: 'check', variant: 'primary', type: 'submit' },
            ]}).outerHTML}
          </form>
        `}
      </section>

      <section class="report-section" aria-labelledby="limitations-title">
        <h2 id="limitations-title">Limitations</h2>
        <ul>
          ${r.limitations.map(item => `<li>${esc(item)}</li>`).join('')}
        </ul>
      </section>
    </article>
  `;

  container.querySelector('[data-action="delete-assessment"]')?.addEventListener('click', handleDeleteAssessment);
  container.querySelector('[data-action="export"]')?.addEventListener('click', handleExport);
  container.querySelector('[data-action="print"]')?.addEventListener('click', () => window.print());
  container.querySelector('#review-form')?.addEventListener('submit', handleReviewSubmit);
}

async function handleDeleteAssessment() {
  const report = store.get('report');
  const patient = store.get('selectedPatient');
  if (!report || !patient) return;
  if (!confirm('Delete this saved assessment and its review notes? The image and practice record stay until deleted separately.')) return;
  try {
    await endpoints.assessments.delete(report.id);
    const updatedPatient = await endpoints.patients.get(patient.id);
    store.set('selectedPatient', updatedPatient);
    store.set('report', null);
    navigate('patient');
    toast('Assessment deleted.');
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function handleExport() {
  const report = store.get('report');
  const patient = store.get('selectedPatient');
  if (!report || !patient) return;
  const blob = new Blob([JSON.stringify({
    patient: { id: patient.id, name: patient.name, dob: patient.dob },
    assessment: report,
  }, null, 2)], { type: 'application/json' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `neurovision-${report.id}.json`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function handleReviewSubmit(e) {
  e.preventDefault();
  const form = e.target;
  const submitBtn = form.querySelector('[type="submit"]');
  const errorEl = form.querySelector('.field-error');
  submitBtn.disabled = true;
  errorEl.textContent = '';
  try {
    const data = Object.fromEntries(new FormData(form));
    const report = store.get('report');
    await endpoints.assessments.review(report.id, data.note);
    const patient = store.get('selectedPatient');
    const updatedPatient = await endpoints.patients.get(patient.id);
    const updatedReport = updatedPatient.assessments.find(a => a.id === report.id);
    store.set('selectedPatient', updatedPatient);
    store.set('report', updatedReport);
    renderReport(document.getElementById('app').querySelector('main') || container);
    toast('Clinician review saved.');
  } catch (error) {
    errorEl.textContent = error.message;
  } finally {
    submitBtn.disabled = false;
  }
}

function navigate(page) {
  store.set('page', page);
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page } }));
}
/**
 * NeuroVision AI -- Main Application Entry Point
 * Modern modular architecture with reactive state management
 */

import { store } from './state.js';
import { initToasts, toast, showLoading, showError, esc, icon, initials, openDialog, closeDialog } from './ui.js';
import { renderOverview } from './pages/overview.js';
import { renderPatients } from './pages/patients.js';
import { renderPatient } from './pages/patient.js';
import { renderAssessment } from './pages/assessment.js';
import { renderReports } from './pages/reports.js';
import { renderReport } from './pages/report.js';
import { renderModel } from './pages/model.js';
import { renderAuth, renderPasswordChange, boot as authBoot } from './pages/auth.js';
import { renderClinicians, renderAudit } from './pages/admin.js';
import { Input, Checkbox, FormActions } from './components.js';

// Page renderer map
const pageRenderers = {
  overview: renderOverview,
  patients: renderPatients,
  patient: renderPatient,
  assessment: renderAssessment,
  reports: renderReports,
  report: renderReport,
  model: renderModel,
  clinicians: renderClinicians,
  audit: renderAudit,
};

// Admin-only pages
const adminPages = new Set(['clinicians', 'audit']);

// DOM references
const appRoot = document.getElementById('app');
const mainContent = () => document.getElementById('main') || appRoot.querySelector('main') || appRoot;

// Initialize
initToasts();
initEventListeners();
boot();

// Page labels for breadcrumb + nav
const pageLabels = {
  overview: 'Workspace', patients: 'Patients', patient: 'Patient profile',
  assessment: 'New assessment', reports: 'Reports', report: 'Assessment report',
  model: 'Model & Evidence', clinicians: 'Clinicians', audit: 'Audit log',
};
const navItems = [
  { page: 'overview', icon: 'layout', label: 'Overview' },
  { page: 'patients', icon: 'users', label: 'Patients' },
  { page: 'assessment', icon: 'clipboard', label: 'Assessment' },
  { page: 'reports', icon: 'fileText', label: 'Reports' },
  { page: 'model', icon: 'brain', label: 'Model & Evidence' },
];
const adminNavItems = [
  { page: 'clinicians', icon: 'userPlus', label: 'Clinicians' },
  { page: 'audit', icon: 'history', label: 'Audit log' },
];

// Adapted from the original shell design; pages render into #main.
function navGroup(page) {
  if (page === 'patient') return 'patients';
  if (page === 'report') return 'reports';
  return page;
}

// Build the app shell (sidebar + topbar + workspace main). Pages render into #main.
function renderShell() {
  const user = store.get('user');
  const page = store.get('page') || 'overview';
  const current = navGroup(page);
  const isAdmin = user?.role === 'admin';
  const patientCount = store.get('patients')?.length;

  appRoot.innerHTML = `
    <aside class="sidebar">
      <div class="sidebar-header">
        <a class="brand" href="#overview"><img class="brand-img" src="/mark.svg" alt="">NeuroVision<span>AI</span></a>
      </div>
      <nav class="sidebar-nav" aria-label="Main navigation">
        ${navItems.map(item => `
          <button type="button" class="nav-btn ${current === item.page ? 'active' : ''}" data-nav="${item.page}">
            ${icon(item.icon)}<span class="nav-btn-text">${esc(item.label)}</span>${item.page === 'patients' && patientCount ? `<span class="nav-btn-count">${patientCount}</span>` : ''}
          </button>
        `).join('')}
        ${isAdmin ? `
          <span class="nav-section-label">Administration</span>
          ${adminNavItems.map(item => `
            <button type="button" class="nav-btn ${current === item.page ? 'active' : ''}" data-nav="${item.page}">
              ${icon(item.icon)}<span class="nav-btn-text">${esc(item.label)}</span>
            </button>
          `).join('')}
        ` : ''}
      </nav>
      <div class="sidebar-footer">
        <div class="research-note">
          ${icon('brain')}
          <div class="research-note-content"><strong>Care starts with context.</strong><p>AI supports the conversation. Clinical judgment leads it.</p></div>
        </div>
        <div class="account">
          <span class="avatar">${esc(initials(user?.name || ''))}</span>
          <div class="account-info"><span class="account-name">${esc(user?.name || '')}</span><span class="account-role">${isAdmin ? 'Administrator' : 'Clinician'}</span></div>
          <div class="account-actions">
            <button type="button" class="btn btn-icon" data-action="change-password" aria-label="Change password">${icon('lock')}</button>
            <button type="button" class="btn btn-icon" data-action="logout" aria-label="Sign out">${icon('logout')}</button>
          </div>
        </div>
      </div>
    </aside>
    <div class="workspace">
      <header class="topbar">
        <div class="topbar-left">
          <div class="breadcrumb">Workspace <span class="breadcrumb-sep">/</span> <span class="breadcrumb-current">${pageLabels[page] || pageLabels.overview}</span></div>
        </div>
        <div class="topbar-right">
          <span class="status-indicator"><span class="status-dot"></span> Local workspace</span>
          <span class="topbar-divider"></span>
          <time>${new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })}</time>
        </div>
      </header>
      <main id="main" tabindex="-1"></main>
    </div>
  `;
}

function initEventListeners() {
  // Navigation events
  window.addEventListener('app:navigate', (e) => navigate(e.detail.page, e.detail));

  // Auth expiration
  window.addEventListener('auth:expired', () => {
    store.set('user', null);
    toast('Session expired. Please sign in again.', 'error');
    renderAuth(appRoot, false);
  });

  // Global click delegation for dynamic elements
  document.addEventListener('click', handleGlobalClick);

  // Keyboard shortcuts
  document.addEventListener('keydown', handleKeydown);
}

async function boot() {
  const main = mainContent();
  showLoading(main, 'Loading workspace...');

  try {
    await authBoot();
    // authBoot handles navigation internally
  } catch (error) {
    showError(main, error.message, 'Retry', boot);
  }
}

async function navigate(page, params = {}) {
  const user = store.get('user');

  // Check auth -- render over the whole root so the shell is removed
  if (!user && page !== 'auth') {
    return renderAuth(appRoot, false);
  }

  // Check admin access
  if (adminPages.has(page) && user?.role !== 'admin') {
    toast('Administrator access required', 'error');
    return navigate('overview');
  }

  // Load required data for page
  await loadPageData(page, params);

  // Build/update the shell (sidebar + topbar) so #main exists for the page
  renderShell();

  // Render page
  const main = mainContent();
  const renderer = pageRenderers[page];
  if (renderer) {
    try {
      await renderer(main);
    } catch (error) {
      console.error(`Error rendering ${page}:`, error);
      showError(main, error.message, 'Retry', () => navigate(page, params));
    }
  } else {
    console.warn(`Unknown page: ${page}`);
    navigate('overview');
  }

  // Update URL without reload
  window.history.pushState({ page }, '', `#${page}`);
  window.scrollTo(0, 0);
}

async function loadPageData(page, params) {
  switch (page) {
    case 'overview':
    case 'assessment':
    case 'patients':
      // Patients already loaded in authBoot
      break;
    case 'patient':
      if (params.patientId) {
        const patient = await import('./api.js').then(m => m.endpoints.patients.get(params.patientId));
        store.set('selectedPatient', patient);
      }
      break;
    case 'report':
      // Report data set when navigating from patient/assessment
      break;
    case 'clinicians':
      const doctors = await import('./api.js').then(m => m.endpoints.doctors.list());
      store.set('doctors', doctors);
      break;
    case 'audit':
      const audit = await import('./api.js').then(m => m.endpoints.audit.list());
      store.set('audit', audit);
      break;
    case 'model':
      const model = await import('./api.js').then(m => m.endpoints.model.status());
      store.set('model', model);
      break;
  }
}

function handleGlobalClick(e) {
  const target = e.target.closest('[data-action],[data-nav],[data-patient],[data-report]');
  if (!target) return;

  e.preventDefault();

  if (target.dataset.nav) {
    navigate(target.dataset.nav);
  } else if (target.dataset.patient) {
    openPatient(target.dataset.patient);
  } else if (target.dataset.report) {
    openReport(target.dataset.report);
  } else if (target.dataset.action) {
    handleAction(target.dataset.action, target);
  }
}

async function handleAction(action, target) {
  const wizard = store.get('wizard');

  switch (action) {
    case 'add-patient':
      openPatientForm();
      break;
    case 'add-doctor':
      openDoctorForm();
      break;
    case 'change-password':
      renderPasswordChange(document.getElementById('dialog'));
      break;
    case 'logout':
      await handleLogout();
      break;
    case 'new-assessment':
      const patientId = target.dataset.id || '';
      store.set('wizard', { step: 0, patientId, scan: null, confirmed: false });
      navigate('assessment');
      break;
    case 'step-back':
      if (wizard) {
        wizard.step = Math.max(0, wizard.step - 1);
        store.set('wizard', wizard);
        navigate('assessment');
      }
      break;
    case 'replace-scan':
      if (wizard?.scan) {
        await import('./api.js').then(m => m.endpoints.scans.delete(wizard.scan.id));
        wizard.scan = null;
        wizard.confirmed = false;
        store.set('wizard', wizard);
        navigate('assessment');
      }
      break;
    case 'scan-next':
      if (wizard) {
        wizard.confirmed = document.getElementById('confirm-mri')?.checked ?? false;
        wizard.step = 2;
        store.set('wizard', wizard);
        navigate('assessment');
      }
      break;
    case 'save-assessment':
      await handleSaveAssessment(target);
      break;
    case 'delete-patient':
      await handleDeletePatient(target.dataset.id);
      break;
    case 'delete-assessment':
      await handleDeleteAssessment();
      break;
    case 'reset-password':
      await handleResetPassword(target.dataset.id);
      break;
    case 'backup':
      await handleBackup();
      break;
    case 'print':
      window.print();
      break;
    case 'export':
      await handleExport();
      break;
    case 'close-dialog':
      closeDialog();
      break;
  }
}

async function openPatient(id) {
  try {
    const patient = await import('./api.js').then(m => m.endpoints.patients.get(id));
    store.set('selectedPatient', patient);
    navigate('patient');
  } catch (error) {
    toast(error.message, 'error');
  }
}

function openReport(reportId) {
  const patient = store.get('selectedPatient');
  const report = patient?.assessments?.find(a => a.id === reportId);
  if (report) {
    store.set('report', report);
    navigate('report');
  }
}

async function handleSaveAssessment(target) {
  const wizard = store.get('wizard');
  if (!wizard?.patientId || !wizard.scan) return;

  target.disabled = true;
  try {
    const result = await import('./api.js').then(m => m.endpoints.assessments.create(wizard.patientId, {
      scan_id: wizard.scan.id,
      confirmed_mri: !!wizard.confirmed,
    }));
    await refreshPatients();
    const patient = await import('./api.js').then(m => m.endpoints.patients.get(wizard.patientId));
    const assessment = patient.assessments.find(a => a.id === result.id);
    store.set('selectedPatient', patient);
    store.set('report', assessment);
    store.set('wizard', null);
    navigate('report');
    toast('Assessment saved. Ready for clinician review.');
  } catch (error) {
    target.disabled = false;
    toast(error.message, 'error');
  }
}

async function handleDeletePatient(id) {
  const patient = store.get('selectedPatient');
  if (!patient || patient.id !== id) return;
  if (!confirm(`Delete ${patient.name} and every stored image, practice record, and assessment? This cannot be undone.`)) return;
  try {
    await import('./api.js').then(m => m.endpoints.patients.delete(id));
    await refreshPatients();
    store.set('selectedPatient', null);
    navigate('patients');
    toast('Patient deleted.');
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function handleDeleteAssessment() {
  const report = store.get('report');
  const patient = store.get('selectedPatient');
  if (!report || !patient) return;
  if (!confirm('Delete this saved assessment and its review notes? The image and practice record stay until deleted separately.')) return;
  try {
    await import('./api.js').then(m => m.endpoints.assessments.delete(report.id));
    const updatedPatient = await import('./api.js').then(m => m.endpoints.patients.get(patient.id));
    store.set('selectedPatient', updatedPatient);
    store.set('report', null);
    navigate('patient');
    toast('Assessment deleted.');
  } catch (error) {
    toast(error.message, 'error');
  }
}

async function handleResetPassword(doctorId) {
  if (!confirm('Replace this clinician\'s password with a temporary one?')) return;
  try {
    const result = await import('./api.js').then(m => m.endpoints.doctors.resetPassword(doctorId));
    showTemporaryPassword(result.password);
  } catch (error) {
    toast(error.message, 'error');
  }
}

function showTemporaryPassword(password) {
  const html = `
    <div class="section-heading"><h2>Temporary password</h2><button class="btn btn-icon" data-action="close-dialog" aria-label="Close">${icon('x')}</button></div>
    <p class="field-hint">Share this with the clinician over a secure channel. It replaces their previous password.</p>
    <p><code>${esc(password)}</code></p>
    ${FormActions({ actions: [
      { label: 'Done', variant: 'primary', 'data-action': 'close-dialog' },
    ]}).outerHTML}
  `;
  openDialog(html);
}

async function handleBackup() {
  try {
    const response = await import('./api.js').then(m => m.endpoints.backup.download());
    if (!response.ok) throw new Error('Backup failed');
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `neurovision-backup-${new Date().toISOString().split('T')[0]}.zip`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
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

async function handleLogout() {
  try {
    await import('./api.js').then(m => m.endpoints.auth.logout());
    store.set('user', null);
    store.set('selectedPatient', null);
    store.set('report', null);
    store.set('wizard', null);
    navigate('overview');
  } catch (error) {
    toast(error.message, 'error');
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
      const patient = await import('./api.js').then(m => m.endpoints.patients.create(data));
      closeDialog();
      await refreshPatients();
      const wizard = store.get('wizard');
      if (wizard) {
        wizard.patientId = patient.id;
        wizard.step = 1;
        store.set('wizard', wizard);
        navigate('assessment');
      } else {
        openPatient(patient.id);
      }
      toast('Patient registered.');
    } catch (error) {
      errorEl.textContent = error.message;
    } finally {
      submitBtn.disabled = false;
    }
  });
}

function openDoctorForm() {
  const html = `
    <form id="doctor-form">
      <header class="panel-header"><h2 class="panel-title">Add clinician</h2><button class="btn btn-icon" data-action="close-dialog" aria-label="Close">${icon('x')}</button></header>
      <p class="field-hint">The new clinician signs in with these details and sees only their own patients.</p>
      <div class="panel-body">
        ${Input({ label: 'Clinician name', name: 'name', required: true, minlength: 2, maxlength: 100, autocomplete: 'off' }).outerHTML}
        ${Input({ label: 'Email address', type: 'email', name: 'email', required: true, placeholder: 'doctor@example.com' }).outerHTML}
        ${Input({ label: 'Temporary password', type: 'text', name: 'password', required: true, minlength: 12, maxlength: 128, autocomplete: 'new-password' }).outerHTML}
        <p class="field-error" role="alert"></p>
        ${FormActions({ actions: [
          { label: 'Cancel', variant: 'secondary', 'data-action': 'close-dialog' },
          { label: 'Create account', variant: 'primary', type: 'submit' },
        ]}).outerHTML}
      </div>
    </form>
  `;
  openDialog(html);
  document.getElementById('doctor-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const submitBtn = form.querySelector('[type="submit"]');
    const errorEl = form.querySelector('.field-error');
    submitBtn.disabled = true;
    errorEl.textContent = '';
    try {
      const data = Object.fromEntries(new FormData(form));
      await import('./api.js').then(m => m.endpoints.doctors.create(data));
      closeDialog();
      const doctors = await import('./api.js').then(m => m.endpoints.doctors.list());
      store.set('doctors', doctors);
      toast('Clinician account created.');
      if (store.get('page') === 'clinicians') {
        navigate('clinicians');
      }
    } catch (error) {
      errorEl.textContent = error.message;
    } finally {
      submitBtn.disabled = false;
    }
  });
}

async function refreshPatients() {
  try {
    const patients = await import('./api.js').then(m => m.endpoints.patients.list());
    store.set('patients', patients);
  } catch (error) {
    toast(error.message, 'error');
  }
}

function handleKeydown(e) {
  // Escape to close dialog
  if (e.key === 'Escape') {
    const dialog = document.getElementById('dialog');
    if (dialog.open) {
      closeDialog();
    }
  }
}
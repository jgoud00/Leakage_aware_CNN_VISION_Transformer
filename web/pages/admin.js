/**
 * Admin Pages -- Clinicians & Audit Trail
 */
import { store } from '../state.js';
import { esc, icon, formatDateTime, initials, toast, openDialog, closeDialog } from '../ui.js';
import { Button, EmptyState, Table, Pill, Input, FormActions } from '../components.js';
import { endpoints } from '../api.js';

export async function renderClinicians(container) {
  const doctors = store.get('doctors');
  const user = store.get('user');

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">Clinicians</h1>
        <p class="page-subtitle">Each clinician sees only their own patients. Administrators manage accounts and backups.</p>
      </div>
      <div class="page-actions">
        ${Button({ label: 'Download backup', icon: 'download', variant: 'secondary', 'data-action': 'backup' }).outerHTML}
        ${Button({ label: 'Add clinician', icon: 'userPlus', variant: 'primary', 'data-action': 'add-doctor' }).outerHTML}
      </div>
    </header>

    <section class="panel" aria-labelledby="accounts-title">
      <header class="panel-header">
        <h2 class="panel-title" id="accounts-title">Accounts</h2>
        <span class="panel-count">${doctors.length}</span>
      </header>
      <div class="panel-body">
        ${renderDoctorsTable(doctors, user)}
      </div>
    </section>
  `;

  container.querySelector('[data-action="backup"]')?.addEventListener('click', handleBackup);
  container.querySelector('[data-action="add-doctor"]')?.addEventListener('click', () => openDoctorForm());
  container.querySelectorAll('[data-action="reset-password"]').forEach(btn => {
    btn.addEventListener('click', () => handleResetPassword(btn.dataset.id));
  });
}

function renderDoctorsTable(doctors, currentUser) {
  if (!doctors.length) {
    return EmptyState({
      icon: 'users',
      title: 'No clinicians',
      description: 'Add the first clinician account.'
    }).outerHTML;
  }

  return Table({
    columns: [
      { header: 'Clinician', render: (d) => {
        const el = document.createElement('td');
        el.innerHTML = `<div class="person"><span class="avatar avatar-soft">${esc(initials(d.name))}</span><div><strong>${esc(d.name)}</strong></div></div>`;
        return el;
      }},
      { header: 'Email', field: 'email' },
      { header: 'Role', render: (d) => `<td>${Pill({ children: d.role === 'admin' ? 'Administrator' : 'Clinician', variant: d.role === 'admin' ? 'accent' : 'neutral' }).outerHTML}</td>` },
      { header: '', render: (d) => d.id === currentUser.id ? '<td></td>' : `<td>${Button({ label: 'Reset password', variant: 'ghost', 'data-action': 'reset-password', 'data-id': d.id }).outerHTML}</td>` },
    ],
    rows: doctors,
    keyField: 'id',
  }).outerHTML;
}

async function handleBackup() {
  try {
    const response = await endpoints.backup.download();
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
      await endpoints.doctors.create(data);
      closeDialog();
      const doctors = await endpoints.doctors.list();
      store.set('doctors', doctors);
      renderClinicians(document.getElementById('app').querySelector('main') || container);
      toast('Clinician account created.');
    } catch (error) {
      errorEl.textContent = error.message;
    } finally {
      submitBtn.disabled = false;
    }
  });
}

async function handleResetPassword(doctorId) {
  if (!confirm('Replace this clinician\'s password with a temporary one?')) return;
  try {
    const result = await endpoints.doctors.resetPassword(doctorId);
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

export async function renderAudit(container) {
  const audit = store.get('audit');

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">Audit trail</h1>
        <p class="page-subtitle">Most recent 500 recorded actions in this workspace, newest first.</p>
      </div>
    </header>

    <section class="panel" aria-labelledby="audit-title">
      <header class="panel-header">
        <h2 class="panel-title" id="audit-title">Activity log</h2>
      </header>
      <div class="panel-body">
        ${renderAuditTable(audit)}
      </div>
    </section>
  `;
}

function renderAuditTable(audit) {
  if (!audit.length) {
    return EmptyState({
      icon: 'history',
      title: 'No audit entries',
      description: 'Actions will appear here as clinicians use the workspace.'
    }).outerHTML;
  }

  return Table({
    columns: [
      { header: 'When', render: (row) => `<td>${formatDateTime(row.created)}</td>` },
      { header: 'Clinician', field: 'doctor' },
      { header: 'Action', field: 'action' },
      { header: 'Record', render: (row) => `<td><small>${esc(row.target || '')}</small></td>` },
    ],
    rows: audit,
    keyField: 'id',
  }).outerHTML;
}
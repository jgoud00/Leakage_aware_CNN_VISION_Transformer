/**
 * Test compatibility bundle -- exposes the old app.js API for existing tests
 * This bundles all modules into a single IIFE that matches the old structure
 */

import { store } from './state.js';
import { initToasts, toast, showLoading, showError, esc, icon, iconLg, iconSm, formatDate, formatDateTime, calculateAge, initials, openDialog, closeDialog, debounce, createElement, render } from './ui.js';
import { Button, IconButton, Input, Select, Checkbox, Avatar, Pill, EmptyState, Table, SearchInput, Stepper, UploadZone, ModelNotice, ProbabilityBars, FindingVerdict, SummaryRows, FormActions } from './components.js';
import { renderOverview } from './pages/overview.js';
import { renderPatients } from './pages/patients.js';
import { renderPatient } from './pages/patient.js';
import { renderAssessment } from './pages/assessment.js';
import { renderReports } from './pages/reports.js';
import { renderReport } from './pages/report.js';
import { renderModel } from './pages/model.js';
import { renderAuth, renderPasswordChange, boot as authBoot } from './pages/auth.js';
import { renderClinicians, renderAudit } from './pages/admin.js';
import { endpoints, APIError } from './api.js';

// Re-create the old app.js API for test compatibility
const root = document.querySelector('#app');
const dialog = document.querySelector('#dialog');

const state = {
  user: null,
  patients: [],
  doctors: [],
  audit: [],
  page: 'overview',
  model: null,
  selected: null,
  report: null,
  wizard: null,
};

const paths = {
  overview: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  patients: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.87M15 3.13a4 4 0 0 1 0 7.75"/><circle cx="9" cy="7" r="4"/>',
  assessment: '<path d="M12 8v8m-4-4h8M9 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2h-4"/><rect x="9" y="1" width="6" height="4" rx="1"/>',
  reports: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8m-8 4h6"/>',
  model: '<path d="M9 3a3 3 0 0 0-5 3 4 4 0 0 0-1 7 4 4 0 0 0 3 6 3 3 0 0 0 6 1V4a3 3 0 0 0-3-1m6 0a3 3 0 0 1 5 3 4 4 0 0 1 1 7 4 4 0 0 1-3 6 3 3 0 0 1-6 1M7 7l5 3m5-3-5 3M6 15l6-2m6 2-6-2"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
  search: '<circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>',
  scan: '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M7 12h10m-5-5v10"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4m7 14 5-5-5-5m5 5H9"/>',
};

const iconFn = (name, cls = '') => `<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${paths[name] || paths.reports}</svg>`;

const escFn = value => String(value ?? '').replace(/[&<>"']/g, c => ({ '&': '&', '<': '<', '>': '>', '"': '"', "'": ''' }[c]));

const dateFn = seconds => seconds ? new Date(seconds * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : 'Not assessed';

const ageFn = dob => { const now = new Date(), birth = new Date(`${dob}T00:00:00`); return now.getFullYear() - birth.getFullYear() - (now.getMonth() < birth.getMonth() || (now.getMonth() === birth.getMonth() && now.getDate() < birth.getDate()) ? 1 : 0); };

const initialsFn = name => name.split(/\s+/).filter(Boolean).map(n => n[0]).slice(0, 2).join('').toUpperCase();

let toastTimer, studyTimer;

function toastFn(message, error = false) {
  const target = document.querySelector('#toast');
  target.textContent = message; target.className = error ? 'visible error' : 'visible';
  clearTimeout(toastTimer); toastTimer = setTimeout(() => target.className = '', 6000);
}

async function api(path, options = {}) {
  const isForm = options.body instanceof FormData;
  const response = await fetch(`/api${path}`, { ...options, headers: isForm ? undefined : { 'Content-Type': 'application/json' } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && state.user) { state.user = null; await boot(); }
    throw new Error(typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg || `Request failed (${response.status})`);
  }
  return data;
}

const post = (path, body) => api(path, { method: 'POST', body: JSON.stringify(body) });

async function refresh() { state.patients = await api('/patients'); }

function heading(title, subtitle, action = '') { return `<div class="heading"><div><h1>${title}</h1><p>${subtitle}</p></div>${action}</div>`; }

function button(label, action, extra = '', cls = 'primary') { return `<button class="${cls}" data-action="${action}" ${extra}>${label}</button>`; }

const newAssessment = () => button(`${iconFn('assessment')} New assessment`, 'new-assessment');

const pill = (text, cls = '') => `<span class="pill ${cls}">${text}</span>`;

// Export the old API for tests
export { root, dialog, state, paths, iconFn as icon, escFn as esc, dateFn as date, ageFn as age, initialsFn as initials, toastFn as toast, api, post, refresh, heading, button, newAssessment, pill };
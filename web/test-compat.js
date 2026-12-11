/**
 * Test compatibility layer -- mimics old app.js API for existing tests
 * This is a single script that can run in vm context
 */

// Polyfill for vm context
if (typeof globalThis === 'undefined') globalThis = self;
if (typeof console === 'undefined') console = { log: () => {}, error: () => {}, warn: () => {} };

// State - exposed globally for tests
globalThis.state = {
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

// Icon paths (matching old app.js)
const paths = {
  overview: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  patients: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.87M15 3.13a4 4 0 0 1 0 7.75"/><circle cx="9" cy="7" r="4"/>',
  assessment: '<path d="M12 8v8m-4-4h8M9 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2-2V5a2 2 0 0 0 2-2h-4"/><rect x="9" y="1" width="6" height="4" rx="1"/>',
  reports: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zM14 2v6h6M8 13h8m-8 4h6"/>',
  model: '<path d="M9 3a3 3 0 0 0-5 3 4 4 0 0 0-1 7 4 4 0 0 0 3 6 3 3 0 0 0 6 1V4a3 3 0 0 0-3-1m6 0a3 3 0 0 1 5 3 4 4 0 0 1 1 7 4 4 0 0 1-3 6 3 3 0 0 1-6 1M7 7l5 3m5-3-5 3M6 15l6-2m6 2-6-2"/>',
  arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>',
  search: '<circle cx="10.5" cy="10.5" r="7.5"/><path d="m16 16 5 5"/>',
  scan: '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M7 12h10m-5-5v10"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4m7 14 5-5-5-5m5 5H9"/>',
};

function icon(name, cls = '') {
  return `<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${paths[name] || paths.reports}</svg>`;
}

function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, c => ({
    '&': '&',
    '<': '&#60;',
    '>': '&#62;',
    '"': '&#34;',
    "'": '&#39;'
  }[c] || c));
}

function date(seconds) {
  return seconds ? new Date(seconds * 1000).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }) : 'Not assessed';
}

function age(dob) {
  const now = new Date(), birth = new Date(`${dob}T00:00:00`);
  return now.getFullYear() - birth.getFullYear() - (now.getMonth() < birth.getMonth() || (now.getMonth() === birth.getMonth() && now.getDate() < birth.getDate()) ? 1 : 0);
}

function initials(name) {
  return name.split(/\s+/).filter(Boolean).map(n => n[0]).slice(0, 2).join('').toUpperCase();
}

let toastTimer, studyTimer;

function toast(message, error = false) {
  const target = globalThis.document?.querySelector('#toast');
  if (target) { target.textContent = message; target.className = error ? 'visible error' : 'visible'; clearTimeout(toastTimer); toastTimer = setTimeout(() => target.className = '', 6000); }
}

async function api(path, options = {}) {
  const isForm = options.body instanceof FormData;
  const response = await fetch(`/api${path}`, { ...options, headers: isForm ? undefined : { 'Content-Type': 'application/json' } });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 401 && globalThis.state.user) { globalThis.state.user = null; await boot(); }
    throw new Error(typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg || `Request failed (${response.status})`);
  }
  return data;
}

const post = (path, body) => api(path, { method: 'POST', body: JSON.stringify(body) });

async function refresh() { globalThis.state.patients = await api('/patients'); }

function heading(title, subtitle, action = '') { return `<div class="heading"><div><h1>${title}</h1><p>${subtitle}</p></div>${action}</div>`; }

function button(label, action, extra = '', cls = 'primary') { return `<button class="${cls}" data-action="${action}" ${extra}>${label}</button>`; }

const newAssessment = () => button(`${icon('assessment')} New assessment`, 'new-assessment');

const pill = (text, cls = '') => `<span class="pill ${cls}">${text}</span>`;

function login(setup) {
  const root = globalThis.document?.querySelector('#app');
  if (root) root.innerHTML = `<main id="main" class="auth"><section class="auth-story"><a class="brand" href="/"><img src="/mark.svg" alt="">NeuroVision<span>AI</span></a><div><p class="auth-caption">A clearer view of cognitive health</p><h1>Better context.<br>Thoughtful care.</h1><p>Bring imaging observations, cognitive practice, and patient history into one considered clinical workspace.</p><div class="orbit" aria-hidden="true"><span></span><img src="/mark.svg" alt=""><i></i><b></b></div></div><p class="muted">Built for research. Guided by clinical judgment.</p></section><section class="auth-form"><div class="auth-card">${pill('Local research workspace', 'teal')}<h2>${setup ? 'Set up your workspace' : 'Welcome back'}</h2><p>${setup ? 'Create the first clinician account. Your records stay in this local workspace.' : 'Sign in to your clinical workspace.'}</p><form id="auth-form" data-setup="${setup}">${setup ? '<label>Clinician name<input name="name" autocomplete="name" minlength="2" maxlength="100" placeholder="Dr. Ayesha Khan" required></label>' : ''}<label>Email address<input name="email" type="email" autocomplete="username" required placeholder="doctor@example.com"></label><label>Password<input name="password" type="password" autocomplete="${setup ? 'new-password' : 'current-password'}" minlength="6" maxlength="128" required placeholder="At least 6 characters"></label><p class="form-error" role="alert"></p><button class="primary wide" type="submit">${setup ? 'Create workspace' : 'Sign in'} ${icon('arrow')}</button></form><div class="notice">Use fictional or de-identified information for this prototype. It is not approved for clinical care.</div></div></section></main>`;
}

function shell() {
  const labels = { overview: 'Overview', patients: 'Patients', assessment: 'New assessment', reports: 'Reports', model: 'Model & evidence' };
  if (globalThis.state.user?.role === 'admin') Object.assign(labels, { clinicians: 'Clinicians', audit: 'Audit trail' });
  const navIcons = { clinicians: 'patients', audit: 'reports' };
  const root = globalThis.document?.querySelector('#app');
  if (root) root.innerHTML = `<aside class="sidebar"><a class="brand" href="#overview"><img src="/mark.svg" alt="">NeuroVision<span>AI</span></a><div class="workspace-label">Clinical workspace</div><nav aria-label="Main navigation">${Object.entries(labels).map(([key, label]) => `<button data-nav="${key}" class="${globalThis.state.page === key || globalThis.state.page === 'patient' && key === 'patients' || globalThis.state.page === 'report' && key === 'reports' ? 'active' : ''}">${icon(navIcons[key] || key)}<span>${label}</span>${key === 'patients' ? `<small>${globalThis.state.patients.length}</small>` : ''}</button>`).join('')}</nav><div class="sidebar-bottom"><div class="research-note">${icon('model')}<strong>Care starts with context.</strong><p>AI supports the conversation. Clinical judgment leads it.</p>${pill('Research prototype')}</div><div class="account"><span class="avatar">${esc(initials(globalThis.state.user?.name || ''))}</span><div><strong>${esc(globalThis.state.user?.name || '')}</strong><small>Clinician</small></div><button class="icon-button" data-action="change-password" aria-label="Change password">${icon('lock')}</button><button class="icon-button" data-action="logout" aria-label="Sign out">${icon('logout')}</button></div></div></aside><div class="workspace"><header class="topbar"><div class="breadcrumb">Workspace <span>/</span> <strong>${labels[globalThis.state.page] || (globalThis.state.page === 'patient' ? 'Patient profile' : 'Assessment report')}</strong></div><div class="topbar-right"><span class="local-dot"></span> Local workspace <span class="separator"></span><time>${new Date().toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' })}</time><button class="icon-button mobile-signout" data-action="change-password" aria-label="Change password">${icon('lock')}</button><button class="icon-button mobile-signout" data-action="logout" aria-label="Sign out">${icon('logout')}</button></div></header><main id="main" tabindex="-1"></main><footer>NeuroVision AI <span>Research use only · Not a diagnostic service</span></footer></div>`;
  const pages = { overview, patients, patient: patientPage, assessment, reports, report: reportPage, model: modelPage, clinicians: cliniciansPage, audit: auditPage };
  const main = globalThis.document?.querySelector('#main');
  if (main) main.innerHTML = pages[globalThis.state.page]?.() || '';
}

function overview() {
  const total = globalThis.state.patients.reduce((sum, p) => sum + (p.assessment_count || 0), 0);
  const assessed = globalThis.state.patients.filter(p => p.assessment_count > 0).length;
  const modelReady = globalThis.state.model?.status === 'research_ready';
  return `${heading('Your cognitive health workspace', 'Welcome, ' + esc(globalThis.state.user?.name || '') + '. A considered view of every patient\'s journey.', newAssessment())}<section class="welcome-panel"><div><span class="welcome-kicker">Connected observations. Informed decisions.</span><h2>See the whole picture<br>of cognitive health.</h2><p>Bring MRI observations and cognitive practice together.<br>Keep every assessment in the context of your patient.</p>${button('Start an assessment ' + icon('arrow'), 'new-assessment', '', 'light')}</div><div class="brain-visual" aria-hidden="true"><div class="brain-grid"></div><svg viewBox="0 0 260 230" fill="none"><g stroke="currentColor" stroke-width="2"><path d="M130 37c-21-20-46-7-48 12-26-5-43 16-36 36-24 12-25 42-8 55-12 28 8 49 30 45 6 27 41 32 62 13 21 19 56 14 62-13 22 4 42-17 30-45 17-13 16-43-8-55 7-20-10-41-36-36-2-19-27-32-48-12v161"/><path d="M82 49c2 23 24 20 24 39m-60-3c18-9 43 1 42 23m-50 32c15 10 43 3 49-14m-19 59c4-21 4-32 23-34m15-63c14 3 24 14 24 30M92 169c14 7 24 5 38-7m38 7c-14 7-24 5-38-7"/></g><g fill="#d5f6ed"><circle cx="82" cy="49" r="4"/><circle cx="88" cy="108" r="4"/><circle cx="130" cy="118" r="5"/><circle cx="173" cy="126" r="4"/><circle cx="178" cy="49" r="4"/><circle cx="130" cy="162" r="4"/></g></svg><span class="visual-caption">Imaging + cognition + continuity</span></div></section><div class="metrics"><article><span class="metric-icon">${icon('patients')}</span><div><p>Patients in your care</p><strong>${globalThis.state.patients.length}</strong><small>Registered in this workspace</small></div></article><article><span class="metric-icon coral">${icon('assessment')}</span><div><p>Saved assessments</p><strong>${total}</strong><small>Observations, securely organized</small></div></article><article><span class="metric-icon blue">${icon('reports')}</span><div><p>Patients assessed</p><strong>${assessed}</strong><small>With at least one assessment</small></div></article></div><div class="dashboard-grid"><section class="panel"><div class="section-heading"><div><h2>Patient overview</h2><p>Your most recently registered patients</p></div>${button('View all ' + icon('arrow'), 'go-patients', '', 'text-button')}</div>${patientTable(globalThis.state.patients.slice(0, 5))}</section><aside class="panel next-steps"><h2>A thoughtful assessment</h2><p style="font-size:12px;margin-top:5px">Three parts of a clearer clinical picture.</p><ol><li><strong>Know the patient</strong><span>Record context and consent.</span></li><li><strong>Gather observations</strong><span>Add an image and cognitive practice.</span></li><li><strong>Review together</strong><span>Read the report and add your notes.</span></li></ol><div class="model-note">${icon('model')}<div><strong>${modelReady ? 'Research CNN connected' : 'MRI model not available'}</strong><p>${modelReady ? 'Uncalibrated research outputs only.' : 'A trained, evaluated model is needed.'}</p></div></div>${button('View model & evidence ' + icon('arrow'), 'go-model', '', 'text-button')}</aside></div>`;
}

function patientTable(items) {
  if (!items.length) return `<div class="empty"><span class="empty-icon">${icon('patients')}</span><h3>No patients yet</h3><p>Register your first patient to begin their assessment history.</p>${button('Register patient', 'add-patient', '', 'secondary')}</div>`;
  return `<div class="table-wrap"><table><thead><tr><th scope="col">Patient</th><th scope="col">Age</th><th scope="col">Assessments</th><th scope="col">Last assessment</th><th scope="col"><span class="sr-only">Open profile</span></th></tr></thead><tbody>${items.map(p => `<tr><td><div class="person"><span class="avatar soft">${esc(initials(p.name))}</span><div><strong>${esc(p.name)}</strong><small>NV-${esc(p.id.slice(0, 6).toUpperCase())}</small></div></div></td><td>${age(p.dob)}</td><td>${p.assessment_count || 0}</td><td>${date(p.last_assessment)}</td><td><button class="icon-button" data-patient="${p.id}" aria-label="Open ${esc(p.name)}'s profile">${icon('arrow')}</button></td></tr>`).join('')}</tbody></table></div>`;
}

function patients() {
  return `${heading('Patients', 'A continuous record of the people in your care.', button('+ Register patient', 'add-patient'))}<section class="panel"><div class="section-heading"><h2>Patient directory <span class="count">${globalThis.state.patients.length}</span></h2><label class="search">${icon('search')}<input id="patient-search" type="search" placeholder="Search by name or patient ID" aria-label="Search patients"></label></div><div id="patient-results">${patientTable(globalThis.state.patients)}</div></section>`;
}

function patientPage() {
  const p = globalThis.state.selected;
  return `${heading(esc(p.name), 'NV-' + esc(p.id.slice(0, 6).toUpperCase()) + ' \u00b7 Age ' + age(p.dob) + ' \u00b7 Registered ' + date(p.created), '<div class="button-row">' + button('Delete patient', 'delete-patient', 'data-id="' + p.id + '"', 'secondary') + button('New assessment', 'new-assessment', 'data-id="' + p.id + '"') + '</div>')}<div class="patient-layout"><aside class="panel patient-context"><span class="avatar large soft">${esc(initials(p.name))}</span><h2>Patient context</h2><dl><dt>Date of birth</dt><dd>${esc(p.dob)}</dd><dt>Consent</dt><dd>Recorded at registration</dd><dt>Clinical notes</dt><dd class="preserve">${esc(p.notes || 'No notes recorded.')}</dd></dl></aside><section class="panel"><div class="section-heading"><div><h2>Assessment history</h2><p>Practice observations over time. Scores are not diagnostic.</p></div></div>${historyTable(p.assessments)}</section></div>`;
}

function historyTable(items) {
  if (!items.length) return `<div class="empty">${icon('reports')}<h3>A fresh assessment history</h3><p>Saved assessments and clinician notes will appear here.</p></div>`;
  return `<div class="table-wrap"><table><thead><tr><th>Date</th><th>MRI observation</th><th>Review</th><th></th></tr></thead><tbody>${items.map(a => `<tr><td>${date(a.created)}</td><td>${pill(a.scan_id ? a.report.imaging?.status === 'research_only' ? 'Research output' : 'Image recorded' : 'No image', 'neutral')}</td><td>${pill(a.reviewed ? 'Reviewed' : 'Awaiting review', a.reviewed ? 'teal' : 'amber')}</td><td><button class="text-button" data-report="${a.id}">Open ${icon('arrow')}</button></td></tr>`).join('')}</tbody></table></div>`;
}

function assessment() {
  const w = globalThis.state.wizard || (globalThis.state.wizard = { step: 0, patientId: '', scan: null, confirmed: false });
  const titles = ['Patient', 'MRI image', 'Save assessment'];
  const subtitle = 'Gather observations at the patient\'s pace. Save a clear record for review.';
  return `${heading('New assessment', subtitle)}<ol class="stepper">${titles.map((title, i) => `<li class="${w.step === i ? 'current' : w.step > i ? 'done' : ''}"><span>${w.step > i ? icon('check') : i + 1}</span>${title}</li>`).join('')}</ol><section class="panel assessment-panel">${[patientStep, scanStep, saveStep][w.step]()}</section>`;
}

function patientStep() {
  return `<div class="step-header">${icon('patients')}<h2>Who is this assessment for?</h2><p>Select a registered patient. Each assessment stays with their history.</p></div><form id="select-patient"><label>Patient<select name="patient" required><option value="">Select a patient</option>${globalThis.state.patients.map(p => `<option value="${p.id}" ${globalThis.state.wizard.patientId === p.id ? 'selected' : ''}>${esc(p.name)} \u00b7 NV-${esc(p.id.slice(0, 6).toUpperCase())}</option>`).join('')}</select></label><p class="muted">New to this workspace? <button type="button" class="text-button" data-action="add-patient">Register a patient</button></p><div class="form-actions"><button class="primary" type="submit">Continue ${icon('arrow')}</button></div></form>`;
}

function scanStep() {
  const w = globalThis.state.wizard;
  const modelReady = globalThis.state.model?.status === 'research_ready';
  return `<div class="step-header">${icon('scan')}<h2>Add an MRI image</h2><p>Upload a de-identified PNG, JPEG, or DICOM slice, up to 10 MB.</p></div><div class="notice">Single 2D slices only. DICOM pixel data is re-encoded as a PNG; identifying tags are never stored. Remove identifying text burned into images before uploading. NIfTI volumes are not supported.</div>${w.scan ? `<div class="scan-preview"><img src="/api/scans/${w.scan.id}/image" alt="Uploaded image for clinician review"><div>${pill('Image recorded', 'teal')}<h3>${w.scan.width} \u00d7 ${w.scan.height} pixels</h3><p>Metadata removed on storage. Image content has not been verified.</p>${button('Choose another image', 'replace-scan', '', 'secondary')}</div></div><label class="checkbox"><input id="confirm-mri" type="checkbox" ${w.confirmed ? 'checked' : ''}><span>I confirm this is an appropriate brain MRI slice for the configured model\'s acquisition and preprocessing protocol.</span></label>` : `<form id="upload-form"><label class="upload-zone">${icon('scan')}<strong>Choose an MRI image</strong><span>PNG, JPEG, or DICOM \u00b7 64 px minimum \u00b7 16 MP maximum</span><input name="file" type="file" accept="image/png,image/jpeg,application/dicom,.dcm" required aria-label="Choose MRI image"></label><p class="form-error" role="alert"></p><button class="secondary" type="submit">Upload image</button></form>`}<div class="model-notice">${icon('model')}<div><strong>${modelReady ? 'Research CNN available' : 'No trained MRI model connected'}</strong><p>${modelReady ? 'Outputs are research class probabilities, not clinical risk estimates.' : 'You can save the image for review. No prediction will be generated.'}</p></div></div><div class="form-actions split">${button('Back', 'step-back', '', 'secondary')}${button(w.scan ? 'Continue' : 'Continue without MRI', 'scan-next')}</div>`;
}

function saveStep() {
  const w = globalThis.state.wizard, p = globalThis.state.patients.find(p => p.id === w.patientId);
  return `<div class="step-header">${icon('reports')}<h2>Ready for clinician review</h2><p>Check the observations before saving ${esc(p?.name || '')}'s assessment.</p></div><div class="summary-rows"><div><span>Patient</span><strong>${esc(p?.name || '')}</strong></div><div><span>MRI image</span><strong>${w.scan ? w.confirmed ? 'Recorded \u00b7 clinician confirmed' : 'Recorded \u00b7 unconfirmed' : 'Not provided'}</strong></div><div><span>Disease risk estimate</span><strong>Not provided</strong></div></div><div class="notice"><strong>Research output, no diagnosis.</strong> MRI similarity ratings and practice scores are recorded as observations. No validated disease-risk estimate or MRI\u2013cognition fusion is included.</div><div class="form-actions split">${button('Back', 'step-back', '', 'secondary')}${button('Save assessment ' + icon('check'), 'save-assessment', !w.scan ? 'disabled' : '')}</div>`;
}

function reports() {
  const subtitle = 'Open a patient\'s history to review and print saved assessment reports.';
  return `${heading('Reports', subtitle)}<section class="panel"><div class="section-heading"><h2>Patient assessment records</h2></div>${patientTable(globalThis.state.patients.filter(p => p.assessment_count))}</section>`;
}

const groupLabel = { ad: 'Dementia research group', control: 'Non-dementia research group', verymild: 'Very mild impairment research group', mild: 'Mild dementia research group', moderate: 'Moderate dementia research group' };

function imageFinding(imaging) {
  const entries = Object.entries(imaging.probabilities).sort((a, b) => b[1] - a[1]);
  const [topLabel, topValue] = entries[0];
  const top = groupLabel[topLabel] || `research group "${topLabel}"`;
  const pct = value => `${(value * 100).toFixed(1)}%`;
  return `<div class="finding-verdict"><p>This slice was closest to the <strong>${esc(top)}</strong> \u2014 model rating <strong>${pct(topValue)}</strong>.</p></div><h3>How the model rated this image</h3>${entries.map(([label, value]) => `<div class="probability"><span>${esc(groupLabel[label] || `Research group "${label}"`)}</span><div class="bar" aria-hidden="true"><i style="width:${Math.round(value * 100)}%"></i></div><strong>${pct(value)}</strong></div>`).join('')}<p class="muted">The model compared a single 2D slice with groups of research images and picked the closer group. It sees only one slice \u2014 no severity, no age, no symptoms. A non-dementia rating on one slice does not mean the patient is unaffected. It is not a diagnosis, and it is not the chance of developing Alzheimer's disease.</p>`;
}

function reportPage() {
  const a = globalThis.state.report, r = a.report, p = globalThis.state.selected;
  return `${heading('Assessment report', esc(p.name) + ' \u00b7 ' + date(a.created) + ' \u00b7 NV-' + esc(a.id.slice(0, 8).toUpperCase()), '<div class="button-row">' + button('Delete assessment', 'delete-assessment', '', 'secondary') + button('Export JSON', 'export', '', 'secondary') + button('Print report', 'print') + '</div>')}<article class="report-document"><div class="report-brand"><img src="/mark.svg" alt=""><div><strong>NeuroVision AI</strong><span>Clinical observation record</span></div>${pill('Research use only', 'amber')}</div><div class="report-patient"><div><small>Patient</small><h2>${esc(p.name)}</h2><p>Age ${age(p.dob)} \u00b7 Date of birth ${esc(p.dob)}</p></div><div><small>Prepared for</small><strong>${esc(globalThis.state.user.name)}</strong><p>${date(a.created)}</p></div></div><section class="risk-banner"><strong>Research observations, not a risk score</strong><p>This report records an MRI image comparison. It cannot confirm or rule out Alzheimer's disease, and it does not estimate the patient's chance of having it.</p></section><section class="report-mri"><h2>${icon('scan')} MRI observation</h2>${a.scan_id ? `<img class="report-scan" src="/api/scans/${a.scan_id}/image" alt="Recorded image"><p>${r.mri_confirmed ? 'Clinician confirmed image suitability.' : 'Image identity not confirmed. No research analysis was requested.'}</p>${a.scan_id && !r.mri_confirmed && !r.imaging ? `<p class="muted">To get a research group rating, start a new assessment, upload the image again, and tick the clinician confirmation in the MRI step before saving.</p>` : ''}` : '<p>No MRI image provided.</p>'}${r.imaging ? (r.imaging.probabilities ? imageFinding(r.imaging) : `<p>${esc(r.imaging.message)}</p>`) : ''}</section><section class="report-section"><h2>Discussion & next steps</h2><ul>${r.recommendations.map(item => `<li>${esc(item)}</li>`).join('')}</ul></section><section class="report-section"><h2>Clinician review</h2>${a.reviewed ? `${pill('Reviewed', 'teal')}<p class="preserve"><strong>${esc(a.review)}</strong></p><small>Last reviewed ${date(a.reviewed)}</small>` : '<p>No clinician review recorded.</p>'}<form id="review-form" class="no-print"><label>Add or update review notes<textarea name="note" rows="3" minlength="2" maxlength="4000" required>${esc(a.review)}</textarea></label><button class="secondary" type="submit">Save review</button></form></section><section class="limitations"><h3>Interpretation limits</h3><ul>${r.limitations.map(item => `<li>${esc(item)}</li>`).join('')}</ul></section></article>`;
}

function modelPage() {
  const m = globalThis.state.model;
  return `${heading('Model & evidence', 'Know what the system can support, and what remains to be demonstrated.')}<div class="evidence-grid"><section class="panel padded"><span class="small-icon">${icon('model')}</span><h2>ResNet-18 research baseline</h2>${pill(m?.status === 'research_ready' ? 'Research model connected' : 'No usable checkpoint', 'amber')}<p>${esc(m?.message)}</p><dl><dt>Input</dt><dd>De-identified 2D MRI slices (PNG/JPEG/DICOM)</dd><dt>Preprocessing</dt><dd>RGB \u00b7 224 \u00d7 224 \u00b7 ImageNet normalization</dd><dt>Training selection</dt><dd>Lowest patient-level validation log loss</dd><dt>Evaluation</dt><dd>Held-out patients \u2014 Balanced accuracy, per-class recall, ROC-AUC and confusion matrix</dd><dt>Clinical validation</dt><dd>Not demonstrated</dd></dl>${m?.metadata ? `<h3>Connected model metadata</h3><pre>${esc(JSON.stringify(m.metadata, null, 2))}</pre>` : ''}</section><section class="panel padded"><h2>Quality comes from evidence</h2><p>A CNN architecture alone does not establish accuracy. Validated clinical weights are not bundled; a locally trained research checkpoint can be connected and is summarised above.</p><ul class="evidence-list"><li><strong>Patient-separated data</strong><p>All slices from a patient stay in one split. Conflicting labels and exact duplicate image content are rejected.</p></li><li><strong>Honest observations</strong><p>Practice scores and research image outputs stay separate. No invented combined risk score.</p></li><li><strong>External evaluation still needed</strong><p>Performance on a new cohort, calibration, acquisition quality, subgroup behavior, and clinical utility need evaluation before clinical use.</p></li></ul><h3>Further reading</h3><p><a href="https://www.nia.nih.gov/health/alzheimers-symptoms-and-diagnosis/how-alzheimers-disease-diagnosed" target="_blank" rel="noreferrer">NIA: How is Alzheimer's disease diagnosed?</a></p><p><a href="https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html" target="_blank" rel="noreferrer">PyTorch: ResNet-18 documentation</a></p></section></div>`;
}

function cliniciansPage() {
  return `${heading('Clinicians', 'Each clinician sees only their own patients. Administrators manage accounts and backups.', '<div class="button-row">' + button('Download backup', 'backup', '', 'secondary') + button('+ Add clinician', 'add-doctor') + '</div>')}<section class="panel"><div class="section-heading"><h2>Accounts <span class="count">${globalThis.state.doctors.length}</span></h2></div><div class="table-wrap"><table><thead><tr><th scope="col">Clinician</th><th scope="col">Email</th><th scope="col">Role</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead><tbody>${globalThis.state.doctors.map(d => `<tr><td><div class="person"><span class="avatar soft">${esc(initials(d.name))}</span><div><strong>${esc(d.name)}</strong></div></div></td><td>${esc(d.email)}</td><td>${pill(d.role === 'admin' ? 'Administrator' : 'Clinician', d.role === 'admin' ? 'teal' : 'neutral')}</td><td>${d.id === globalThis.state.user.id ? '' : button('Reset password', 'reset-password', 'data-id="' + d.id + '"', 'text-button')}</td></tr>`).join('')}</tbody></table></div></section>`;
}

function auditPage() {
  return `${heading('Audit trail', 'Most recent 500 recorded actions in this workspace, newest first.')}<section class="panel"><div class="table-wrap"><table><thead><tr><th scope="col">When</th><th scope="col">Clinician</th><th scope="col">Action</th><th scope="col">Record</th></tr></thead><tbody>${globalThis.state.audit.map(row => `<tr><td>${new Date(row.created * 1000).toLocaleString('en-IN')}</td><td>${esc(row.doctor || 'Deleted account')}</td><td>${esc(row.action)}</td><td><small>${esc(row.target || '')}</small></td></tr>`).join('')}</tbody></table></div></section>`;
}

async function navigate(page) {
  if (page === 'clinicians') globalThis.state.doctors = await api('/doctors');
  if (page === 'audit') globalThis.state.audit = await api('/audit');
  globalThis.state.page = page; shell(); globalThis.window?.scrollTo?.(0, 0);
}

async function boot() {
  const health = await api('/health');
  if (health.setup_required) return login(true);
  try { globalThis.state.user = await api('/auth/me'); } catch { return login(false); }
  await refresh(); globalThis.state.model = await api('/model');
  if (globalThis.state.user?.role === 'admin') globalThis.state.doctors = await api('/doctors');
  shell();
}

// Expose for tests
globalThis.state = globalThis.state;
globalThis.shell = shell;
globalThis.navigate = navigate;
globalThis.boot = boot;
globalThis.icon = icon;
globalThis.esc = esc;
globalThis.date = date;
globalThis.age = age;
globalThis.initials = initials;
globalThis.toast = toast;
globalThis.api = api;
globalThis.post = post;
globalThis.refresh = refresh;
globalThis.heading = heading;
globalThis.button = button;
globalThis.newAssessment = newAssessment;
globalThis.pill = pill;
globalThis.login = login;
globalThis.overview = overview;
globalThis.patients = patients;
globalThis.patientPage = patientPage;
globalThis.historyTable = historyTable;
globalThis.assessment = assessment;
globalThis.patientStep = patientStep;
globalThis.scanStep = scanStep;
globalThis.saveStep = saveStep;
globalThis.reports = reports;
globalThis.reportPage = reportPage;
globalThis.modelPage = modelPage;
globalThis.cliniciansPage = cliniciansPage;
globalThis.auditPage = auditPage;
globalThis.groupLabel = groupLabel;
globalThis.imageFinding = imageFinding;

// Auto-boot if in test context (mock document exists)
if (globalThis.document?.querySelector) {
  boot().catch(err => { console.error('Boot failed:', err); });
}
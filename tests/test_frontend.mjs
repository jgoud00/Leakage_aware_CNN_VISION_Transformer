// DOM-independent checks of rendering, escaping, and the assessment workflow.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

async function workspace() {
  const handlers = {}, calls = [];
  const nodes = Object.fromEntries(['#app', '#dialog', '#main', '#toast'].map(id => [id, { innerHTML: '', textContent: '', className: '', showModal() {}, close() {} }]));
  const user = { id: 'doctor', name: 'Dr Example', email: 'doctor@example.com', role: 'admin' };
  const patient = { id: 'patient-one', name: '<img src=x onerror=alert(1)>', dob: '1960-01-01', created: 1700000000, assessment_count: 0 };
  const responses = { '/health': { setup_required: false }, '/auth/me': user, '/patients': [patient], '/model': { status: 'unavailable', message: 'No checkpoint' }, '/doctors': [{ id: 'doctor', name: 'Dr Example', email: 'doctor@example.com', role: 'admin' }, { id: 'other', name: '<b>Other</b>', email: 'other@example.com', role: 'doctor' }], '/audit': [] };
  const context = vm.createContext({
    document: { querySelector: id => nodes[id] || null, addEventListener: (type, callback) => handlers[type] = callback },
    window: { scrollTo() {} }, console, setTimeout: () => 1, clearTimeout() {}, clearInterval() {}, setInterval: () => 1,
    Blob, URL, FormData, confirm: () => true,
    fetch: async (url, options) => {
      calls.push({ url, options });
      const path = url.replace('/api', '');
      return { ok: true, json: async () => responses[path] || {} };
    },
  });
  vm.runInContext(readFileSync(new URL('../web/test-compat.js', import.meta.url), 'utf8'), context);
  await new Promise(resolve => setImmediate(resolve));
  return { context, handlers, nodes, calls };
}

test('dashboard shows actual counts and escapes patient content', async () => {
  const { nodes } = await workspace();
  assert.match(nodes['#main'].innerHTML, /Patients in your care/);
  assert.match(nodes['#main'].innerHTML, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.doesNotMatch(nodes['#main'].innerHTML, /<img src=x/);
  assert.match(nodes['#main'].innerHTML, /MRI model not available/);
});

test('assessment with no inputs cannot be saved; risk is not invented', async () => {
  const { context, handlers, nodes } = await workspace();
  await handlers.click({ target: { closest: () => ({ dataset: { action: 'new-assessment' } }) } });
  assert.match(nodes['#main'].innerHTML, /Who is this assessment for/);
  vm.runInContext("state.wizard.patientId='patient-one';state.wizard.step=2;shell()", context);
  assert.match(nodes['#main'].innerHTML, /data-action="save-assessment" disabled/);
  assert.match(nodes['#main'].innerHTML, /Disease risk estimate<\/span><strong>Not provided/);
});

test('report is MRI-centered and escapes review notes', async () => {
  const { context, nodes } = await workspace();
  vm.runInContext(`state.selected={name:'Example',dob:'1960-01-01'};state.report={id:'testreport',created:1700000000,review:'<script>test</script>',reviewed:1700000000,report:{imaging:{status:'research_only',message:'Uncalibrated',probabilities:{control:0.987,mild:0.013}},recommendations:[],limitations:['Research only']}};state.page='report';shell()`, context);
  assert.match(nodes['#main'].innerHTML, /&lt;script&gt;test&lt;\/script&gt;/);
  assert.match(nodes['#main'].innerHTML, /MRI observation/);
  assert.match(nodes['#main'].innerHTML, /Research observations, not a risk score/);
  assert.match(nodes['#main'].innerHTML, /Non-dementia research group/);
  assert.match(nodes['#main'].innerHTML, /98.7%/);
  assert.doesNotMatch(nodes['#main'].innerHTML, /Cognitive practice/);
});

test('administrator sees clinician accounts and the add-clinician form', async () => {
  const { handlers, nodes } = await workspace();
  assert.match(nodes['#app'].innerHTML, /Clinicians/);
  await handlers.click({ target: { closest: () => ({ dataset: { nav: 'clinicians' } }) } });
  assert.match(nodes['#main'].innerHTML, /other@example\.com/);
  assert.match(nodes['#main'].innerHTML, /&lt;b&gt;Other&lt;\/b&gt;/);
  await handlers.click({ target: { closest: () => ({ dataset: { action: 'add-doctor' } }) } });
  assert.match(nodes['#dialog'].innerHTML, /id="doctor-form"/);
  await handlers.click({ target: { closest: () => ({ dataset: { action: 'change-password' } }) } });
  assert.match(nodes['#dialog'].innerHTML, /id="password-form"/);
});



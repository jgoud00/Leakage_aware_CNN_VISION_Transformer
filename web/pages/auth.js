/**
 * Auth Pages -- Login, Setup, Password Change
 */
import { store } from '../state.js';
import { esc, icon, iconLg, toast, openDialog, closeDialog } from '../ui.js';
import { Button, Input, Pill, FormActions } from '../components.js';
import { endpoints } from '../api.js';

export async function renderAuth(container, isSetup = false) {
  container.innerHTML = `
    <main id="main" class="auth">
      <section class="auth-story">
        <a class="brand" href="#overview"><img src="/mark.svg" alt="">NeuroVision<span>AI</span></a>
        <div class="auth-story-content">
          <p class="auth-kicker">A clearer view of cognitive health</p>
          <h1>Better context.<br>Thoughtful care.</h1>
          <p>Bring imaging observations, cognitive practice, and patient history into one considered clinical workspace.</p>
          <div class="auth-orbit" aria-hidden="true">
            <span></span>
            <img src="/mark.svg" alt="" class="auth-orbit-img">
            <i></i>
            <b></b>
          </div>
        </div>
        <p class="auth-footer">Built for research. Guided by clinical judgment.</p>
      </section>

      <section class="auth-form">
        <div class="auth-card">
          ${Pill({ children: 'Local research workspace', variant: 'accent' }).outerHTML}
          <h2>${isSetup ? 'Set up your workspace' : 'Welcome back'}</h2>
          <p>${isSetup ? 'Create the first clinician account. Your records stay in this local workspace.' : 'Sign in to your clinical workspace.'}</p>
          <form id="auth-form" data-setup="${isSetup}">
            ${isSetup ? Input({ label: 'Clinician name', name: 'name', required: true, minlength: 2, maxlength: 100, autocomplete: 'name', placeholder: 'Dr. Ayesha Khan' }).outerHTML : ''}
            ${Input({ label: 'Email address', type: 'email', name: 'email', required: true, autocomplete: 'username', placeholder: 'doctor@example.com' }).outerHTML}
            ${Input({ label: 'Password', type: 'password', name: 'password', required: true, minlength: 6, maxlength: 128, autocomplete: isSetup ? 'new-password' : 'current-password', placeholder: 'At least 6 characters' }).outerHTML}
            <p class="field-error" role="alert"></p>
            ${Button({ label: isSetup ? 'Create workspace' : 'Sign in', icon: 'arrowRight', variant: 'primary', type: 'submit', className: 'btn-wide' }).outerHTML}
          </form>
          <div class="auth-notice">Use fictional or de-identified information for this prototype. It is not approved for clinical care.</div>
        </div>
      </section>
    </main>
  `;

  container.querySelector('#auth-form')?.addEventListener('submit', handleAuthSubmit);
}

async function handleAuthSubmit(e) {
  e.preventDefault();
  const form = e.target;
  const submitBtn = form.querySelector('[type="submit"]');
  const errorEl = form.querySelector('.field-error');
  submitBtn.disabled = true;
  errorEl.textContent = '';

  try {
    const data = Object.fromEntries(new FormData(form));
    const isSetup = form.dataset.setup === 'true';
    const user = isSetup
      ? await endpoints.auth.setup(data)
      : await endpoints.auth.login(data);
    store.set('user', user);
    await boot();
  } catch (error) {
    errorEl.textContent = error.message;
  } finally {
    submitBtn.disabled = false;
  }
}

export async function renderPasswordChange(container) {
  container.innerHTML = `
    <form id="password-form">
      <header class="panel-header"><h2 class="panel-title">Change password</h2><button class="btn btn-icon" data-action="close-dialog" aria-label="Close">${icon('x')}</button></header>
      <div class="panel-body">
        ${Input({ label: 'Current password', type: 'password', name: 'current', required: true, minlength: 12, maxlength: 128, autocomplete: 'current-password' }).outerHTML}
        ${Input({ label: 'New password', type: 'password', name: 'new', required: true, minlength: 12, maxlength: 128, autocomplete: 'new-password' }).outerHTML}
        <p class="field-error" role="alert"></p>
        ${FormActions({ actions: [
          { label: 'Cancel', variant: 'secondary', 'data-action': 'close-dialog' },
          { label: 'Change password', variant: 'primary', type: 'submit' },
        ]}).outerHTML}
      </div>
    </form>
  `;

  container.querySelector('#password-form')?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    const submitBtn = form.querySelector('[type="submit"]');
    const errorEl = form.querySelector('.field-error');
    submitBtn.disabled = true;
    errorEl.textContent = '';
    try {
      const data = Object.fromEntries(new FormData(form));
      await endpoints.auth.changePassword(data);
      closeDialog();
      toast('Password changed.');
    } catch (error) {
      errorEl.textContent = error.message;
    } finally {
      submitBtn.disabled = false;
    }
  });
}

export async function boot() {
  try {
    const health = await endpoints.health();
    if (health.setup_required) return renderAuth(document.getElementById('app'), true);
    const user = await endpoints.auth.me();
    store.set('user', user);
    await refreshAll();
    navigate('overview');
  } catch (error) {
    store.set('user', null);
    renderAuth(document.getElementById('app'), false);
  }
}

async function refreshAll() {
  try {
    const [patients, model] = await Promise.all([
      endpoints.patients.list(),
      endpoints.model.status(),
    ]);
    store.set('patients', patients);
    store.set('model', model);
    const user = store.get('user');
    if (user?.role === 'admin') {
      const doctors = await endpoints.doctors.list();
      store.set('doctors', doctors);
    }
  } catch (error) {
    toast(error.message, 'error');
  }
}

function navigate(page) {
  store.set('page', page);
  window.dispatchEvent(new CustomEvent('app:navigate', { detail: { page } }));
}
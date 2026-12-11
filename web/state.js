/**
 * State Management -- single source of truth for app state
 * Reactive via simple observer pattern
 */
class Store {
  constructor(initialState = {}) {
    this.state = { ...initialState };
    this.listeners = new Set();
  }

  get(key) {
    return key ? this.state[key] : this.state;
  }

  set(key, value) {
    const oldValue = this.state[key];
    if (oldValue === value) return;
    this.state[key] = value;
    this.notify(key, value, oldValue);
  }

  setMultiple(updates) {
    let changed = false;
    for (const [key, value] of Object.entries(updates)) {
      if (this.state[key] !== value) {
        this.state[key] = value;
        changed = true;
      }
    }
    if (changed) this.notify(null, this.state, null);
  }

  subscribe(listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  notify(key, newValue, oldValue) {
    for (const listener of this.listeners) {
      try { listener(key, newValue, oldValue, this.state); } catch (e) { console.error('Store listener error:', e); }
    }
  }
}

const initialState = {
  user: null,
  patients: [],
  doctors: [],
  audit: [],
  model: null,
  page: 'overview',
  selectedPatient: null,
  report: null,
  wizard: null,
  toasts: [],
};

export const store = new Store(initialState);

// Selectors for common derived state
export const selectors = {
  currentPatient: (state) => state.selectedPatient,
  currentReport: (state) => state.report,
  wizardState: (state) => state.wizard,
  isAdmin: (state) => state.user?.role === 'admin',
  patientCount: (state) => state.patients.length,
  assessmentCount: (state) => state.patients.reduce((sum, p) => sum + (p.assessment_count || 0), 0),
  assessedPatientCount: (state) => state.patients.filter(p => p.assessment_count > 0).length,
};
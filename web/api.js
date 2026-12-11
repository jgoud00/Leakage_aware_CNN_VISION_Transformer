/**
 * API Client -- centralized fetch logic with error handling
 * Per api-and-interface-design: validate at boundaries, consistent error semantics
 */
const COOKIE_NAME = 'neurovision_session';

class APIError extends Error {
  constructor(message, status, details) {
    super(message);
    this.name = 'APIError';
    this.status = status;
    this.details = details;
  }
}

async function request(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = isFormData ? {} : { 'Content-Type': 'application/json' };

  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { ...headers, ...options.headers },
    credentials: 'include',
  });

  let data;
  const contentType = response.headers.get('content-type');
  if (contentType?.includes('application/json')) {
    data = await response.json().catch(() => ({}));
  } else {
    data = await response.text().catch(() => '');
  }

  if (!response.ok) {
    // 401 on auth endpoints means wrong credentials -- the caller shows it inline.
    // Only other endpoints mean the session actually expired.
    const isAuthAttempt = options.method === 'POST' && path.startsWith('/auth/') && path !== '/auth/logout';
    if (response.status === 401 && !isAuthAttempt) {
      window.dispatchEvent(new CustomEvent('auth:expired'));
    }
    const message = data?.detail?.[0]?.msg || data?.detail || data?.message || `Request failed (${response.status})`;
    throw new APIError(message, response.status, data?.detail);
  }

  return data;
}

export const api = {
  get: (path) => request(path),
  post: (path, body) => request(path, { method: 'POST', body: JSON.stringify(body) }),
  put: (path, body) => request(path, { method: 'PUT', body: JSON.stringify(body) }),
  delete: (path) => request(path, { method: 'DELETE' }),
  postForm: (path, formData) => request(path, { method: 'POST', body: formData }),
};

// Convenience methods for common endpoints
export const endpoints = {
  health: () => api.get('/health'),
  auth: {
    me: () => api.get('/auth/me'),
    setup: (data) => api.post('/auth/setup', data),
    login: (data) => api.post('/auth/login', data),
    logout: () => api.post('/auth/logout', {}),
    changePassword: (data) => api.post('/auth/password', data),
  },
  patients: {
    list: () => api.get('/patients'),
    get: (id) => api.get(`/patients/${id}`),
    create: (data) => api.post('/patients', data),
    delete: (id) => api.delete(`/patients/${id}`),
  },
  scans: {
    upload: (patientId, formData) => api.postForm(`/patients/${patientId}/scans`, formData),
    getImage: (scanId) => `/api/scans/${scanId}/image`,
    delete: (scanId) => api.delete(`/scans/${scanId}`),
  },
  exercises: {
    start: (patientId) => api.post(`/patients/${patientId}/exercises`, {}),
    ready: (exerciseId) => api.post(`/exercises/${exerciseId}/ready`, {}),
    complete: (exerciseId, data) => api.post(`/exercises/${exerciseId}/complete`, data),
    delete: (exerciseId) => api.delete(`/exercises/${exerciseId}`),
  },
  assessments: {
    create: (patientId, data) => api.post(`/patients/${patientId}/assessments`, data),
    review: (assessmentId, note) => api.put(`/assessments/${assessmentId}/review`, { note }),
    delete: (assessmentId) => api.delete(`/assessments/${assessmentId}`),
  },
  doctors: {
    list: () => api.get('/doctors'),
    create: (data) => api.post('/doctors', data),
    resetPassword: (id) => api.post(`/doctors/${id}/reset-password`, {}),
  },
  audit: {
    list: () => api.get('/audit'),
  },
  model: {
    status: () => api.get('/model'),
  },
  backup: {
    download: () => fetch('/api/backup', { credentials: 'include' }),
  },
};

export { APIError };
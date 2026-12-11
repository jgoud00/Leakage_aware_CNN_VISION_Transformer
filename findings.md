# Findings - NeuroVision AI Frontend Redesign

## Current Frontend Analysis

### Structure
- **index.html**: Minimal entry point, loads styles.css and app.js as module
- **styles.css**: 668 lines - comprehensive design system with tokens, base, controls, shell, components, overlays, responsive, print
- **app.js**: 225 lines - vanilla JS SPA with state management, routing, rendering, API calls

### Current Design System (from styles.css)
- **Colors**: 
  - --paper: #faf7f4 (warm cream background)
  - --surface: #ffffff
  - --ink: #141414
  - --muted: #7a746e
  - --line: #dcd6d0
  - --accent: #5c4a7a (purple)
  - --accent-hover: #4a3d62
  - --accent-dim: #e9e3ee

- **Typography**: 
  - --font: system-ui stack
  - --font-display: Georgia/Cambria/Times serif stack
  - Scale: h1 30px, h2 20px, h3 14px, body 15px/1.7

- **Spacing**: --radius-s: 3px, --radius: 6px
- **Focus**: 2px solid accent

### Current Features
1. **Auth**: Setup (first clinician), Login, Password change
2. **Sidebar Navigation**: Overview, Patients, Assessment, Reports, Model, Clinicians (admin), Audit (admin)
3. **Pages**: Overview (metrics, welcome), Patients (table + search), Patient Profile, Assessment Wizard (3 steps), Reports, Report Document (printable), Model & Evidence, Clinicians, Audit
4. **Components**: Tables, forms, dialogs, toasts, steppers, upload zones, pills, avatars, badges
5. **Responsive**: Breakpoints at 1500px, 1150px, 800px, 580px
6. **Print**: Dedicated print stylesheet for reports

### API Endpoints (from backend/app.py)
- `/api/health` - Health check
- `/api/auth/setup` - First admin setup
- `/api/auth/login` - Login
- `/api/auth/me` - Current user
- `/api/auth/logout` - Logout
- `/api/auth/password` - Change password
- `/api/patients` - List/create patients
- `/api/patients/{id}` - Patient detail
- `/api/patients/{id}/scans` - Upload MRI
- `/api/scans/{id}/image` - Get scan image
- `/api/patients/{id}/exercises` - Start cognitive exercise
- `/api/exercises/{id}/ready` - Start recall phase
- `/api/exercises/{id}/complete` - Complete exercise
- `/api/patients/{id}/assessments` - Create assessment
- `/api/assessments/{id}/review` - Add clinician review
- `/api/assessments/{id}` - Delete assessment
- `/api/scans/{id}` - Delete scan
- `/api/exercises/{id}` - Delete exercise
- `/api/patients/{id}` - Delete patient
- `/api/doctors` - List clinicians (admin)
- `/api/doctors` - Add clinician (admin)
- `/api/doctors/{id}/reset-password` - Reset password (admin)
- `/api/audit` - Audit log (admin)
- `/api/backup` - Download backup (admin)
- `/api/model` - Model status

### Test Coverage (test_frontend.mjs)
- Dashboard shows actual counts and escapes patient content
- Assessment with no inputs cannot be saved; risk is not invented
- Report is MRI-centered and escapes review notes
- Administrator sees clinician accounts and add-clinician form

### Issues Identified
1. **Single file architecture**: All JS in app.js (225 lines) - will grow
2. **String-based templating**: HTML built via template literals - hard to maintain
3. **No TypeScript**: No type safety for API contracts
4. **No code splitting**: All JS loads upfront
5. **No build step**: Direct browser ESM - no optimization
6. **Design feels generic**: Warm cream + purple is a common default (per frontend-design skill)
7. **No component library**: Components duplicated in template strings
8. **No centralized API client**: fetch calls scattered
9. **No error boundary pattern**: try/catch in each handler
10. **Limited test coverage**: Only 4 tests

### Design Opportunities (per frontend-design skill)
- Current palette (#faf7f4 + #5c4a7a) reads as "AI-generated default"
- Could use more distinctive palette tied to medical/neuroscience domain
- Typography could be more deliberate (single family or clearly distinct pair)
- Motion is minimal - could add one orchestrated moment
- Copy could be more conversational and specific

### Performance Baseline
- No bundle size measurement
- No Lighthouse scores recorded
- No web-vitals tracking
- Images (MRI uploads) not optimized in UI (served as PNG)
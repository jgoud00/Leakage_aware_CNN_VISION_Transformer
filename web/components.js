/**
 * Reusable UI Components
 */

import { esc, icon, iconSm, iconLg, cn, formatDate, calculateAge, initials, toast, openDialog, closeDialog, debounce } from './ui.js';

// Button component
export function Button({ label, onClick, variant = 'primary', icon: iconName, disabled, type = 'button', 'aria-label': ariaLabel, className = '', ...attrs }) {
  const btn = document.createElement('button');
  btn.type = type;
  btn.className = cn('btn', `btn-${variant}`, className);
  btn.disabled = disabled;
  if (ariaLabel) btn.setAttribute('aria-label', ariaLabel);
  if (iconName) {
    btn.innerHTML = `${icon(iconName)} <span>${esc(label)}</span>`;
  } else {
    btn.textContent = label;
  }
  if (onClick) btn.addEventListener('click', onClick);
  Object.entries(attrs).forEach(([key, value]) => btn.setAttribute(key, value));
  return btn;
}

// Icon button
export function IconButton({ icon: iconName, onClick, variant = 'icon', 'aria-label': ariaLabel, disabled, className = '', ...attrs }) {
  const btn = document.createElement('button');
  btn.className = cn('btn', `btn-${variant}`, className);
  btn.disabled = disabled;
  btn.setAttribute('aria-label', ariaLabel);
  btn.innerHTML = icon(iconName);
  if (onClick) btn.addEventListener('click', onClick);
  Object.entries(attrs).forEach(([key, value]) => btn.setAttribute(key, value));
  return btn;
}

// Input field
export function Input({ label, type = 'text', name, value = '', placeholder, required, disabled, error, hint, onChange, className = '', ...attrs }) {
  const wrapper = document.createElement('div');
  wrapper.className = cn('field', className);

  if (label) {
    const labelEl = document.createElement('label');
    labelEl.className = 'field-label';
    labelEl.textContent = label;
    wrapper.appendChild(labelEl);
  }

  const input = document.createElement(type === 'textarea' ? 'textarea' : 'input');
  if (type !== 'textarea') input.type = type;
  input.className = cn('field-input', error ? 'field-error' : '');
  input.name = name;
  input.value = value;
  input.placeholder = placeholder || '';
  input.required = required || false;
  input.disabled = disabled || false;
  input.setAttribute('aria-invalid', error ? 'true' : 'false');
  if (error) input.setAttribute('aria-describedby', `${name}-error`);
  if (onChange) input.addEventListener('input', onChange);
  Object.entries(attrs).forEach(([key, val]) => input.setAttribute(key, val));
  wrapper.appendChild(input);

  if (error) {
    const errorEl = document.createElement('p');
    errorEl.className = 'field-error';
    errorEl.id = `${name}-error`;
    errorEl.textContent = error;
    wrapper.appendChild(errorEl);
  } else if (hint) {
    const hintEl = document.createElement('p');
    hintEl.className = 'field-hint';
    hintEl.textContent = hint;
    wrapper.appendChild(hintEl);
  }

  return wrapper;
}

// Select field
export function Select({ label, name, value = '', options = [], required, disabled, error, hint, onChange, className = '', ...attrs }) {
  const wrapper = document.createElement('div');
  wrapper.className = cn('field', className);

  if (label) {
    const labelEl = document.createElement('label');
    labelEl.className = 'field-label';
    labelEl.textContent = label;
    wrapper.appendChild(labelEl);
  }

  const select = document.createElement('select');
  select.className = cn('field-select', error ? 'field-error' : '');
  select.name = name;
  select.required = required || false;
  select.disabled = disabled || false;
  select.setAttribute('aria-invalid', error ? 'true' : 'false');
  if (error) select.setAttribute('aria-describedby', `${name}-error`);
  if (onChange) select.addEventListener('change', onChange);

  options.forEach(opt => {
    const option = document.createElement('option');
    option.value = opt.value;
    option.textContent = opt.label;
    option.selected = opt.value === value;
    select.appendChild(option);
  });

  wrapper.appendChild(select);

  if (error) {
    const errorEl = document.createElement('p');
    errorEl.className = 'field-error';
    errorEl.id = `${name}-error`;
    errorEl.textContent = error;
    wrapper.appendChild(errorEl);
  } else if (hint) {
    const hintEl = document.createElement('p');
    hintEl.className = 'field-hint';
    hintEl.textContent = hint;
    wrapper.appendChild(hintEl);
  }

  return wrapper;
}

// Checkbox field
export function Checkbox({ label, name, checked = false, required, disabled, onChange, className = '', ...attrs }) {
  const wrapper = document.createElement('label');
  wrapper.className = cn('checkbox', className);

  const input = document.createElement('input');
  input.type = 'checkbox';
  input.name = name;
  input.checked = checked;
  input.required = required || false;
  input.disabled = disabled || false;
  if (onChange) input.addEventListener('change', onChange);
  Object.entries(attrs).forEach(([key, val]) => input.setAttribute(key, val));
  wrapper.appendChild(input);

  const span = document.createElement('span');
  span.textContent = label;
  wrapper.appendChild(span);

  return wrapper;
}

// Avatar component
export function Avatar({ name, size = 'md', className = '' }) {
  const sizes = { sm: 32, md: 36, lg: 48, xl: 64 };
  const fontSizes = { sm: '0.75rem', md: '0.875rem', lg: '1.125rem', xl: '1.5rem' };
  const el = document.createElement('span');
  el.className = cn('avatar', className);
  el.style.width = `${sizes[size]}px`;
  el.style.height = `${sizes[size]}px`;
  el.style.fontSize = fontSizes[size];
  el.textContent = initials(name);
  return el;
}

// Pill/Badge component
export function Pill({ children, variant = 'default', className = '' }) {
  const variants = {
    default: 'pill-default',
    accent: 'pill-accent',
    warning: 'pill-warning',
    success: 'pill-success',
    error: 'pill-error',
    neutral: 'pill-neutral',
  };
  const el = document.createElement('span');
  el.className = cn('pill', variants[variant], className);
  if (typeof children === 'string') el.textContent = children;
  else if (children instanceof Node) el.appendChild(children);
  else el.textContent = String(children);
  return el;
}

// Empty state
export function EmptyState({ icon: iconName = 'fileText', title, description, action }) {
  const el = document.createElement('div');
  el.className = 'empty';
  el.innerHTML = `
    <div class="empty-icon">${iconLg(iconName)}</div>
    <h3>${esc(title)}</h3>
    <p>${esc(description)}</p>
    ${action ? `<div class="empty-actions"></div>` : ''}
  `;
  if (action) {
    el.querySelector('.empty-actions').appendChild(action);
  }
  return el;
}

// Table component
export function Table({ columns, rows, emptyMessage = 'No data', keyField = 'id', onRowClick }) {
  const wrapper = document.createElement('div');
  wrapper.className = 'table-wrap';

  if (!rows.length) {
    wrapper.appendChild(EmptyState({ title: emptyMessage, description: '' }));
    return wrapper;
  }

  const table = document.createElement('table');
  table.className = 'table';

  // Header
  const thead = document.createElement('thead');
  const headerRow = document.createElement('tr');
  columns.forEach(col => {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = col.header;
    if (col.width) th.style.width = col.width;
    headerRow.appendChild(th);
  });
  thead.appendChild(headerRow);
  table.appendChild(thead);

  // Body
  // render() may return a Node or an HTML string (full <td> markup, or bare
  // cell HTML which gets wrapped) -- handled uniformly here.
  const tbody = document.createElement('tbody');
  rows.forEach(row => {
    const tr = document.createElement('tr');
    if (onRowClick) {
      tr.style.cursor = 'pointer';
      tr.addEventListener('click', () => onRowClick(row));
    }
    tr.innerHTML = columns.map(col => {
      if (!col.render) return `<td>${esc(String(row[col.field] ?? ''))}</td>`;
      const out = col.render(row);
      if (out instanceof Node) return out.outerHTML;
      const html = String(out).trim();
      return html.startsWith('<td') ? html : `<td>${html}</td>`;
    }).join('');
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  wrapper.appendChild(table);
  return wrapper;
}

// Search input
export function SearchInput({ placeholder = 'Search...', value = '', onChange, className = '' }) {
  const wrapper = document.createElement('div');
  wrapper.className = cn('search-field', className);
  wrapper.innerHTML = `${iconSm('search')} `;
  const input = document.createElement('input');
  input.type = 'search';
  input.className = 'field-input';
  input.placeholder = placeholder;
  input.value = value;
  input.setAttribute('aria-label', placeholder);
  if (onChange) input.addEventListener('input', debounce(onChange, 150));
  wrapper.appendChild(input);
  return wrapper;
}

// Stepper component
export function Stepper({ steps, currentStep, onStepClick }) {
  const ol = document.createElement('ol');
  ol.className = 'stepper';
  steps.forEach((step, index) => {
    const li = document.createElement('li');
    li.className = `stepper-item ${index === currentStep ? 'active' : ''} ${index < currentStep ? 'complete' : ''}`;
    const marker = document.createElement('span');
    marker.className = 'stepper-marker';
    if (index < currentStep) marker.innerHTML = iconSm('check');
    else marker.textContent = index + 1;
    const label = document.createElement('span');
    label.textContent = step;
    li.append(marker, label);
    if (onStepClick && index <= currentStep) {
      li.style.cursor = 'pointer';
      li.addEventListener('click', () => onStepClick(index));
    }
    ol.appendChild(li);
  });
  return ol;
}

// Upload zone component
export function UploadZone({ onFileSelect, acceptedTypes = 'image/png,image/jpeg,application/dicom,.dcm', maxSize = 10 * 1024 * 1024, currentFile = null, onRemove }) {
  const wrapper = document.createElement('div');
  wrapper.className = 'upload-zone';

  if (currentFile) {
    wrapper.innerHTML = `
      <div class="upload-preview">
        <img class="upload-preview-img" src="${esc(currentFile.url)}" alt="Uploaded image preview">
        <div class="upload-preview-info">
          <h3>${esc(currentFile.name)}</h3>
          <p>${currentFile.width} x ${currentFile.height} px * ${formatBytes(currentFile.size)}</p>
        </div>
        <button class="btn btn-icon" data-action="remove" aria-label="Remove image">${icon('x')}</button>
      </div>
    `;
    wrapper.querySelector('[data-action="remove"]')?.addEventListener('click', onRemove);
    return wrapper;
  }

  wrapper.innerHTML = `
    ${iconLg('scan')}
    <strong>Choose an MRI image</strong>
    <span>PNG, JPEG, or DICOM * 64 px minimum * 16 MP maximum * 10 MB max</span>
    <input type="file" accept="${acceptedTypes}" aria-label="Choose MRI image">
  `;

  const input = wrapper.querySelector('input');
  const zone = wrapper;

  ['dragenter', 'dragover'].forEach(evt => zone.addEventListener(evt, e => {
    e.preventDefault(); e.stopPropagation();
    zone.classList.add('drag-active');
  }));
  ['dragleave', 'drop'].forEach(evt => zone.addEventListener(evt, e => {
    e.preventDefault(); e.stopPropagation();
    zone.classList.remove('drag-active');
  }));

  zone.addEventListener('drop', e => {
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  });

  input.addEventListener('change', e => {
    const file = e.target.files[0];
    if (file) handleFile(file);
  });

  function handleFile(file) {
    if (file.size > maxSize) {
      toast(`File exceeds ${formatBytes(maxSize)} limit`, 'error');
      return;
    }
    onFileSelect(file);
  }

  return wrapper;
}

// Model notice component
export function ModelNotice({ status, message }) {
  const el = document.createElement('div');
  el.className = 'model-notice';
  const isReady = status === 'research_ready';
  el.innerHTML = `
    ${icon('shield', isReady ? 'text-success' : 'text-warning')}
    <div class="model-notice-content">
      <strong>${isReady ? 'Research model connected' : 'No trained MRI model connected'}</strong>
      <p>${esc(message)}</p>
    </div>
  `;
  return el;
}

// Probability bars
export function ProbabilityBars({ probabilities, labels = {} }) {
  const entries = Object.entries(probabilities).sort((a, b) => b[1] - a[1]);
  const el = document.createElement('div');
  el.innerHTML = entries.map(([label, value]) => `
    <div class="probability">
      <span class="probability-label">${esc(labels[label] || label)}</span>
      <div class="probability-bar"><i class="probability-bar-fill" style="width:${Math.round(value * 100)}%"></i></div>
      <strong class="probability-value">${(value * 100).toFixed(1)}%</strong>
    </div>
  `).join('');
  return el;
}

// Finding verdict
export function FindingVerdict({ imaging }) {
  const entries = Object.entries(imaging.probabilities).sort((a, b) => b[1] - a[1]);
  const [topLabel, topValue] = entries[0];
  const groupLabels = {
    ad: 'Dementia research group',
    control: 'Non-dementia research group',
    verymild: 'Very mild impairment research group',
    mild: 'Mild dementia research group',
    moderate: 'Moderate dementia research group',
  };
  const top = groupLabels[topLabel] || `research group "${topLabel}"`;

  const el = document.createElement('div');
  el.className = 'finding-verdict';
  el.innerHTML = `
    <p>This slice was closest to the <strong>${esc(top)}</strong> -- model rating <strong>${(topValue * 100).toFixed(1)}%</strong>.</p>
    <h3>How the model rated this image</h3>
    ${ProbabilityBars({ probabilities: imaging.probabilities, labels: groupLabels }).innerHTML}
    <p class="muted">The model compared a single 2D slice with groups of research images and picked the closer group. It sees only one slice -- no severity, no age, no symptoms. A non-dementia rating on one slice does not mean the patient is unaffected. It is not a diagnosis, and it is not the chance of developing Alzheimer's disease.</p>
  `;
  return el;
}

// Summary rows
export function SummaryRows({ rows }) {
  const el = document.createElement('div');
  el.className = 'summary-rows';
  el.innerHTML = rows.map(row => `
    <div class="summary-row">
      <span class="summary-label">${esc(row.label)}</span>
      <strong class="summary-value">${esc(row.value)}</strong>
    </div>
  `).join('');
  return el;
}

// Form actions
export function FormActions({ actions, split = false }) {
  const div = document.createElement('div');
  div.className = cn('form-actions', split ? 'form-actions-split' : '');
  actions.forEach(action => {
    div.appendChild(Button(action));
  });
  return div;
}

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}
/**
 * Model & Evidence Page
 */
import { store } from '../state.js';
import { esc, icon, iconLg } from '../ui.js';
import { Button, Pill, EmptyState } from '../components.js';
import { endpoints } from '../api.js';

export async function renderModel(container) {
  const model = store.get('model');

  container.innerHTML = `
    <header class="page-header">
      <div class="page-title-group">
        <h1 class="page-title">Model & evidence</h1>
        <p class="page-subtitle">Know what the system can support, and what remains to be demonstrated.</p>
      </div>
    </header>

    <div class="evidence-grid">
      <section class="panel padded">
        <h2>${iconLg('brain')} ResNet-18 research baseline</h2>
        ${Pill({ children: model?.status === 'research_ready' ? 'Research model connected' : 'No usable checkpoint', variant: model?.status === 'research_ready' ? 'success' : 'warning' }).outerHTML}
        <p>${esc(model?.message || 'No model status available')}</p>
        <dl class="model-specs">
          <dt>Input</dt><dd>De-identified 2D MRI slices (PNG/JPEG/DICOM)</dd>
          <dt>Preprocessing</dt><dd>RGB * 224 x 224 * ImageNet normalization</dd>
          <dt>Training selection</dt><dd>Lowest patient-level validation log loss</dd>
          <dt>Evaluation</dt><dd>Held-out patients * Balanced accuracy, per-class recall, ROC-AUC and confusion matrix</dd>
          <dt>Clinical validation</dt><dd>Not demonstrated</dd>
        </dl>
        ${model?.metadata ? `
          <h3>Connected model metadata</h3>
          <pre>${esc(JSON.stringify(model.metadata, null, 2))}</pre>
        ` : ''}
      </section>

      <section class="panel padded">
        <h2>Quality comes from evidence</h2>
        <p>A CNN architecture alone does not establish accuracy. Validated clinical weights are not bundled; a locally trained research checkpoint can be connected and is summarised above.</p>
        <ul class="evidence-list">
          <li><strong>Patient-separated data</strong><p>All slices from a patient stay in one split. Conflicting labels and exact duplicate image content are rejected.</p></li>
          <li><strong>Honest observations</strong><p>Practice scores and research image outputs stay separate. No invented combined risk score.</p></li>
          <li><strong>External evaluation still needed</strong><p>Performance on a new cohort, calibration, acquisition quality, subgroup behavior, and clinical utility need evaluation before clinical use.</p></li>
        </ul>
        <h3>Further reading</h3>
        <p><a href="https://www.nia.nih.gov/health/alzheimers-symptoms-and-diagnosis/how-alzheimers-disease-diagnosed" target="_blank" rel="noreferrer">NIA: How is Alzheimer's disease diagnosed?</a></p>
        <p><a href="https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html" target="_blank" rel="noreferrer">PyTorch ResNet-18 reference</a></p>
      </section>
    </div>
  `;
}
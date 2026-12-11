# Model and dataset plan

## Define the scientific target first

Classifying an existing MRI slice as resembling a dataset's AD/control categories is a different task from predicting future Alzheimer's disease. An early-risk claim needs a specified prediction horizon, longitudinal outcomes, baseline-only inputs, and a cohort that matches the intended population. This implementation makes no such claim.

Clinical diagnosis uses history and multiple investigations. MRI can support an evaluation and help rule out other causes; an uploaded image is not a complete diagnosis. Source: [National Institute on Aging: How is Alzheimer's disease diagnosed?](https://www.nia.nih.gov/health/alzheimers-symptoms-and-diagnosis/how-alzheimers-disease-diagnosed).

## Starting architecture

ResNet-18 is the implemented baseline because it provides an established CNN implementation with a manageable training path. Its selection is an engineering starting point; no experiment here establishes it as the best Alzheimer classifier. Optional ImageNet initialization is generic natural-image pretraining, not medical pretraining. [Official Torchvision model documentation](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html).

The baseline resizes de-identified 2D slices to 224 × 224, converts to RGB, and applies ImageNet channel normalization. Train and inference share this preprocessing. It does not perform registration, skull stripping, bias-field correction, orientation checks, MRI detection, or volumetric analysis. The dataset owner must specify consistent MRI sequence, slice selection, orientation, and preprocessing outside this application.

If standardized 3D T1 volumes become available, compare this baseline with an appropriate 3D medical-imaging CNN on the same subject partitions. Also compare a simple non-imaging baseline and, if justified, a second established 2D CNN such as DenseNet-121. Choose based on held-out evidence, generalization, calibration, and the input protocol rather than architecture name or a target accuracy picked in advance. These comparisons are planned, not implemented.

## Dataset acquisition

[ADNI](https://adni.loni.usc.edu/data-samples/adni-data/) includes longitudinal imaging and clinical assessments. Access requires an application and the applicable data-use agreement. No application was submitted, agreement accepted, or dataset downloaded in this task.

Before accepting any dataset, retain its provenance, permitted uses, participant IDs, acquisition protocol, label definitions, visit dates, and preprocessing record. A folder of cropped slices without reliable patient IDs is insufficient for defensible patient-separated evaluation. Do not treat “very mild dementia” labels from an arbitrary image collection as verified preclinical Alzheimer's outcomes.

Use subject IDs consistent across scans and visits. This baseline rejects a subject appearing with conflicting labels; choose a single clinically defined baseline visit/target per subject, or redesign the longitudinal target explicitly. Labels are supplied by the dataset; the code cannot establish their medical validity.

## Implemented checks

- Seeded splits allocate whole patients within each label, approximately 70/15/15 for larger cohorts. Small cohorts can have substantially different ratios.
- Every class must occur in train, validation, and test.
- A patient cannot appear across splits or with conflicting labels.
- Exact decoded pixel duplicates are rejected, even if filenames differ. This does not detect near-duplicates, resized copies, or hidden subject overlap caused by wrong IDs; curate those separately.
- Training weights account for the number of slices per patient and patient counts per class.
- The best checkpoint minimizes validation loss after averaging predictions per patient. The test cohort is evaluated after selection, without using test results to select an epoch.
- Test output records balanced accuracy, per-class precision/recall/F1, ROC-AUC, confusion matrix, and log loss at patient level.
- Checkpoints record labels, architecture, initialization, seed, split counts, a manifest hash, intended use, and hyperparameters. Loading rejects a checkpoint whose preprocessing contract differs from the code.
- Inference rejects blank, saturated and near-uniform images before prediction. This is a basic sanity check, not an MRI detector or an acquisition-quality model.
- Training reports bootstrap 95% patient-level confidence intervals and expected calibration error with reliability bins. Calibration is measured, not yet corrected; the bundled artifact predates these fields.
- No random or missing-model fallback produces clinical predictions.

## Required evidence before strengthening claims

1. A sufficiently sized, representative cohort with expert-reviewed targets and a frozen analysis protocol.
2. No subject or visit leakage, no duplicate/near-duplicate leakage, and no test-set tuning. Perform site-separated evaluation when site information permits.
3. External-cohort evaluation, patient-level confidence intervals, and subgroup analysis for scanner/site, age, sex, language, and other relevant factors supported by the data.
4. Calibration and clinically justified operating thresholds evaluated on data separate from the final test set, with sensitivity/specificity and predictive values for the intended setting.
5. Review of unusable scans, image acquisition shifts, non-brain uploads, abstention behavior, and false negatives. A clinician checkbox does not replace automated quality validation.
6. A validated, appropriately licensed cognitive assessment administered under its requirements. The bundled practice exercise is not a clinical instrument and has repeat-exposure effects.
7. For multimodal modeling, paired MRI and cognitive data from the same subjects/visits, training-only fitting, validation-set model selection, and untouched external evaluation. Do not combine scores with arbitrary weights.
8. Clinical review, privacy and consent processes, and prospective evidence appropriate to the intended use.

No disease detection accuracy, clinical sensitivity, future-risk prediction performance, calibration, external validity, or treatment benefit has been established by this project.

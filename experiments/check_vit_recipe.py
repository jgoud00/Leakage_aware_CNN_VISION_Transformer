"""Step 2b: fair recipe check on the clean split, ResNet-18 vs ImageNet ViT-S/16.

Both models train to a fixed final epoch with no early stopping, so cal_temp / cal_cp / test are
never used for model selection. DINOv1 weights are deliberately not used here: the earlier run
compared an undertrained ViT against a converged ResNet.

    python experiments/check_vit_recipe.py
"""
import json
import math
import sys
from pathlib import Path

import torch
import torchvision.transforms as transforms
from torchvision.models import ResNet18_Weights, resnet18

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

MANIFEST = 'p1_volume.csv'
FOLD = '0'
RECIPES = {
    'resnet18': {'epochs': 20, 'lr': 1e-4, 'wd': 1e-4, 'warmup': 0},
    'vit_small_patch16_224': {'epochs': 25, 'lr': 5e-5, 'wd': 0.05, 'warmup': 3},
}
BASE = common.preprocessing()
# Anatomy-preserving only: no flips (laterality is meaningful) and no intensity/colour jitter.
AUGMENT = transforms.RandomAffine(degrees=7, translate=(0.05, 0.05))


def build(name, n_classes):
    if name == 'resnet18':
        model = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1)
        model.fc = torch.nn.Linear(model.fc.in_features, n_classes)
        return model, sum(parameter.numel() for parameter in model.parameters())
    import timm
    for candidate in ('vit_small_patch16_224', 'hf_hub:timm/vit_small_patch16_224.augreg_in1k'):
        try:
            model = timm.create_model(candidate, pretrained=True, num_classes=n_classes)
            return model, sum(parameter.numel() for parameter in model.parameters())
        except Exception as error:
            print(f'  {candidate} unavailable: {error}')
    raise SystemExit('no ImageNet ViT-S/16 weights available')


def cosine(warmup, epochs):
    def factor(epoch):
        if epoch < warmup:
            return (epoch + 1) / warmup
        return 0.5 * (1 + math.cos(math.pi * (epoch - warmup) / max(1, epochs - warmup)))
    return factor


def main():
    common.RESULTS.mkdir(parents=True, exist_ok=True)
    path = common.RESULTS / 'vit_recipe_check.json'
    rows = common.read_rows(MANIFEST, FOLD)
    labels = common.labels_of(rows)
    fit_rows, test_rows = common.split(rows, 'fit'), common.split(rows, 'test')
    weights = common.class_weights(fit_rows, labels)
    train_transform = lambda image, path: BASE(AUGMENT(image))
    test_transform = common.plain(BASE)
    wanted = sys.argv[1:] or list(RECIPES)
    previous = json.loads(path.read_text(encoding='utf-8')).get('runs', {}) if path.exists() else {}
    payload = {
        'manifest': MANIFEST, 'fold': FOLD, 'labels': labels,
        'fit_slices': len(fit_rows), 'test_slices': len(test_rows),
        'test_volumes': len({row['volume_id'] for row in test_rows}),
        'augmentation': 'RandomAffine(degrees=7, translate=(0.05, 0.05))',
        'selection': 'fixed final epoch, no early stopping', 'runs': dict(previous),
    }
    print(f'fold {FOLD}: {len(fit_rows)} fit slices, {len(test_rows)} test slices / '
          f'{payload["test_volumes"]} volumes, classes {labels}')
    for name in wanted:
        recipe = RECIPES[name]
        torch.manual_seed(common.SEED)
        model, parameters = build(name, len(labels))
        schedule = cosine(recipe['warmup'], recipe['epochs']) if recipe['warmup'] else None
        stats = common.fit(model, common.loader(fit_rows, labels, train_transform, shuffle=True),
                           recipe['epochs'], recipe['lr'], wd=recipe['wd'], weights=weights,
                           schedule=schedule)
        metrics = common.score(model, common.loader(test_rows, labels, test_transform), labels)
        payload['runs'][name] = {**recipe, 'parameters': parameters, **stats, **metrics}
        path.write_text(json.dumps(payload, indent=2), encoding='utf-8')
        print(f'{name:<24} {parameters / 1e6:>5.2f}M epochs {recipe["epochs"]:>2}  '
              f'volF1 {metrics["volume_macro_f1"]:.4f} volBA '
              f'{metrics["volume_balanced_accuracy"]:.4f} sliceF1 '
              f'{metrics["slice_macro_f1"]:.4f} {stats["total_seconds"]:>6.1f}s '
              f'{stats["peak_vram_mb"]:>7.1f}MB')
        print(f'  train loss   {stats["train_loss"]}')
        print(f'  confusion    {metrics["volume_confusion"]}')
    print(f'wrote {path.relative_to(common.ROOT)}')


if __name__ == '__main__':
    main()

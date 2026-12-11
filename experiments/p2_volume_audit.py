"""P2: do any two volumes contain the same anatomy, and is any signal able to tell?

Three fingerprints, weakest to strongest:
  1. DINOv1 ViT-S/16 mean slice embedding (semantic cosine).
  2. 64-bit dHash of the pixel-wise median image of the volume's 32 slices.
  3. Per-slice near-duplicate scan: 64-bit dHash AND 32x32 mean-centred thumbnail cosine.

(1) and (2) are reported as approved sweep tables; (3) is the decisive test because a duplicated
scan resurfaces as near-identical slices, not as a similar volume average.

    python experiments/p2_volume_audit.py
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml.data import open_image, preprocessing  # noqa: E402

MANIFEST_DIR = ROOT / 'experiments' / 'manifests'
RESULT_DIR = ROOT / 'experiments' / 'results'
VIT = 'hf_hub:timm/vit_small_patch16_224.dino'
BATCH = 64
DHASH_SIZE = 8
THRESHOLDS = [round(0.80 + 0.01 * i, 2) for i in range(20)]
DHASH_ONLY = list(range(0, 9))
THUMB = 32
# Candidate slice edges: loosest gate, filtered down for the sweep.
CAND_COSINE, CAND_HAMMING = 0.98, 2
# Primary duplicate call.
PRIMARY_COSINE, PRIMARY_HAMMING = 0.99, 2


def load_volumes():
    with (MANIFEST_DIR / 'p1_volume.csv').open(encoding='utf-8', newline='') as stream:
        rows = [row for row in csv.DictReader(stream) if row['fold'] == '0']
    volumes, label = defaultdict(list), {}
    for row in rows:
        volumes[row['volume_id']].append(row['path'])
        label[row['volume_id']] = row['label_4class']
    return {key: (sorted(paths), label[key]) for key, paths in volumes.items()}


class Slices:
    def __init__(self, items):
        self.items = items
        self.transform = preprocessing()

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        return self.transform(open_image(self.items[index]))


def dhash_bits(small):
    value = 0
    for bit in (small[:, 1:] > small[:, :-1]).flatten():
        value = (value << 1) | int(bit)
    return np.uint64(value)


def dino_embeddings(volumes):
    import timm
    import torch
    from torch.utils.data import DataLoader

    keys = sorted(volumes)
    paths = [p for key in keys for p in volumes[key][0]]
    owner = np.repeat(np.arange(len(keys)), [len(volumes[key][0]) for key in keys])
    model = timm.create_model(VIT, pretrained=True, num_classes=0).cuda().eval()
    # num_workers=0: DataLoader workers cannot pickle a dataset built at runtime on Windows.
    loader = DataLoader(Slices(paths), batch_size=BATCH, num_workers=0, pin_memory=True)
    chunks = []
    with torch.inference_mode(), torch.autocast('cuda', dtype=torch.float16):
        for batch in loader:
            chunks.append(model(batch.cuda(non_blocking=True)).float().cpu())
    slices = torch.cat(chunks).numpy().astype(np.float32)
    slices /= np.linalg.norm(slices, axis=1, keepdims=True) + 1e-8
    vectors = np.zeros((len(keys), slices.shape[1]), dtype=np.float32)
    for i in range(len(keys)):
        mean = slices[owner == i].mean(axis=0)
        vectors[i] = mean / (np.linalg.norm(mean) + 1e-8)
    return keys, vectors


def median_dhash(volumes):
    keys = sorted(volumes)
    out = np.zeros(len(keys), dtype=np.uint64)
    for i, key in enumerate(keys):
        stack = np.stack([np.asarray(open_image(p).convert('L'), dtype=np.float32)
                          for p in volumes[key][0]])
        median = np.clip(np.median(stack, axis=0), 0, 255).astype(np.uint8)
        out[i] = dhash_bits(np.asarray(
            Image.fromarray(median).resize((DHASH_SIZE + 1, DHASH_SIZE), Image.LANCZOS),
            dtype=np.int16))
    return keys, out


def slice_descriptors(volumes):
    keys = sorted(volumes)
    owner, hashes, thumbs = [], [], []
    for i, key in enumerate(keys):
        for path in volumes[key][0]:
            gray = np.asarray(open_image(path).convert('L'), dtype=np.uint8)
            hashes.append(dhash_bits(np.asarray(
                Image.fromarray(gray).resize((DHASH_SIZE + 1, DHASH_SIZE), Image.LANCZOS),
                dtype=np.int16)))
            thumbs.append(np.asarray(Image.fromarray(gray).resize((THUMB, THUMB), Image.BILINEAR),
                                    dtype=np.float32).ravel())
            owner.append(i)
    vectors = np.stack(thumbs)
    vectors -= vectors.mean(axis=1, keepdims=True)  # mean-centre: compares structure, not brightness
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True) + 1e-8
    return keys, np.array(owner), np.array(hashes, dtype=np.uint64), vectors


def slice_edges(owner, hashes, vectors):
    """Cross-volume pairs that could be the same slice."""
    edges = []
    total = len(owner)
    for start in range(0, total, 512):
        stop = min(start + 512, total)
        cosine = vectors[start:stop] @ vectors.T
        hamming = np.bitwise_count(hashes[start:stop, None] ^ hashes[None, :])
        rows, cols = np.nonzero((cosine >= CAND_COSINE) & (hamming <= CAND_HAMMING))
        for row, col in zip(rows.tolist(), cols.tolist()):
            i = start + row
            if col <= i or owner[col] == owner[i]:
                continue
            edges.append((i, col, float(cosine[row, col]), int(hamming[row, col])))
    return edges


def components(adjacency):
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components
    return connected_components(csr_matrix(adjacency), directed=False)


def describe(labels, count, volume_labels, keys):
    sizes = Counter(labels.tolist())
    members = defaultdict(list)
    for i in range(len(keys)):
        members[int(labels[i])].append(i)
    cross = same = cross_volumes = 0
    for group in members.values():
        if len(group) < 2:
            continue
        if len({volume_labels[keys[i]] for i in group}) > 1:
            cross += 1
            cross_volumes += len(group)
        else:
            same += 1
    singletons = sum(1 for n in sizes.values() if n == 1)
    return {
        'components': int(count),
        'largest_component_volumes': int(max(sizes.values())),
        'largest_component_pct': round(100 * max(sizes.values()) / len(keys), 2),
        'singleton_components': int(singletons),
        'non_singleton_components': int(count - singletons),
        'multi_class_components': cross,
        'volumes_in_multi_class_components': cross_volumes,
        'same_class_merge_components': same,
    }


def volume_sweep(cosine, hamming, keys, volume_labels):
    table = []
    modes = (('dino', None, None), ('dino_or_dhash_le3', 'or', 3), ('dino_or_dhash_le4', 'or', 4),
             ('dino_and_dhash_le4', 'and', 4))
    for mode, operator, limit in modes:
        for threshold in THRESHOLDS:
            adjacency = cosine >= threshold
            if operator == 'or':
                adjacency = adjacency | (hamming <= limit)
            elif operator == 'and':
                adjacency = adjacency & (hamming <= limit)
            np.fill_diagonal(adjacency, False)
            count, labels = components(adjacency)
            table.append({'mode': mode, 'threshold': threshold, 'labels': labels,
                          **describe(labels, count, volume_labels, keys)})
    for limit in DHASH_ONLY:
        adjacency = hamming <= limit
        np.fill_diagonal(adjacency, False)
        count, labels = components(adjacency)
        table.append({'mode': f'dhash_le{limit}', 'threshold': -limit, 'labels': labels,
                      **describe(labels, count, volume_labels, keys)})
    return table


def split_id(volume_id):
    folder, _, number = volume_id.rpartition('-')
    return folder, int(number)


def paren_diagnostic(cosine, hamming, keys):
    """Same parenthesised integer in two class folders: one patient twice, or a per-folder counter?"""
    folder = [split_id(k)[0] for k in keys]
    paren = np.array([split_id(k)[1] for k in keys])
    same, other = [], []
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            if folder[i] != folder[j]:
                (same if paren[i] == paren[j] else other).append((i, j))
    out = {}
    for name, pairs in (('cross_class_same_paren', same), ('cross_class_different_paren', other)):
        idx = np.array(pairs)
        values = cosine[idx[:, 0], idx[:, 1]]
        out[name] = {'pairs': int(len(idx)),
                     'mean_cosine': round(float(values.mean()), 4),
                     'median_cosine': round(float(np.median(values)), 4),
                     'cosine_ge_0.98': int((values >= 0.98).sum()),
                     'mean_dhash_bits': round(float(hamming[idx[:, 0], idx[:, 1]].mean()), 2),
                     'dhash_le_4': int((hamming[idx[:, 0], idx[:, 1]] <= 4).sum())}
    return out


def distribution(values):
    q = np.percentile(values, [0, 1, 5, 25, 50, 75, 95, 99, 100])
    return {name: round(float(v), 4) for name, v in
            zip(('min', 'p1', 'p5', 'p25', 'p50', 'p75', 'p95', 'p99', 'max'), q)}


def main():
    volumes = load_volumes()
    volume_labels = {k: v[1] for k, v in volumes.items()}
    keys = sorted(volumes)
    print(f'volumes: {len(volumes)}  classes: {dict(sorted(Counter(volume_labels.values()).items()))}')

    _, embeddings = dino_embeddings(volumes)
    hkeys, hashes = median_dhash(volumes)
    if hkeys != keys:
        raise ValueError('Volume ordering diverged between fingerprints')
    keys_s, owner, slice_hashes, thumbs = slice_descriptors(volumes)
    if keys_s != keys or len(owner) != 6400:
        raise ValueError('Slice descriptors out of order')

    cosine = (embeddings @ embeddings.T).astype(np.float32)
    hamming = np.bitwise_count(hashes[:, None] ^ hashes[None, :]).astype(np.int32)
    upper = np.triu_indices(len(keys), 1)
    print(f'pairwise volume cosine  {distribution(cosine[upper])}')
    print(f'pairwise volume dhash   {distribution(hamming[upper])}')
    RESULT_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(RESULT_DIR / 'p2_fingerprints.npz',
                        keys=np.array(keys), embeddings=embeddings, hashes=hashes)

    table = volume_sweep(cosine, hamming, keys, volume_labels)
    header = (f'{"thr":>5} {"comps":>6} {"largest":>8} {"largest%":>9} {"non_single":>11} '
              f'{"multi_class":>12} {"same_class":>11}')
    for mode in ('dino', 'dino_or_dhash_le3', 'dino_or_dhash_le4', 'dino_and_dhash_le4'):
        print(f'\n--- {mode} ---\n{header}')
        for row in table:
            if row['mode'] == mode:
                print(f'{row["threshold"]:>5} {row["components"]:>6} '
                      f'{row["largest_component_volumes"]:>8} {row["largest_component_pct"]:>9} '
                      f'{row["non_singleton_components"]:>11} {row["multi_class_components"]:>12} '
                      f'{row["same_class_merge_components"]:>11}')
    print(f'\n--- dhash_only (median image) ---\n{header}')
    for row in table:
        if row['mode'].startswith('dhash_le'):
            print(f'{-row["threshold"]:>5} {row["components"]:>6} '
                  f'{row["largest_component_volumes"]:>8} {row["largest_component_pct"]:>9} '
                  f'{row["non_singleton_components"]:>11} {row["multi_class_components"]:>12} '
                  f'{row["same_class_merge_components"]:>11}')

    edges = slice_edges(owner, slice_hashes, thumbs)
    print(f'\n--- slice-level near-duplicate scan ---\ncandidate cross-volume pairs '
          f'(cosine >= {CAND_COSINE} and dhash <= {CAND_HAMMING}): {len(edges)}')
    slice_table = []
    for cos_limit in (0.98, 0.99, 0.995, 0.999):
        for ham_limit in (0, 2):
            kept = [e for e in edges if e[2] >= cos_limit and e[3] <= ham_limit]
            adjacency = np.zeros((len(keys), len(keys)), dtype=bool)
            for i, j, _, _ in kept:
                adjacency[owner[i], owner[j]] = True
                adjacency[owner[j], owner[i]] = True
            count, labels = components(adjacency)
            row = {'cosine': cos_limit, 'hamming': ham_limit, 'pairs': len(kept),
                   'labels': labels, **describe(labels, count, volume_labels, keys)}
            slice_table.append(row)
            print(f'  cos>={cos_limit:<5} d<={ham_limit}  pairs={len(kept):<4} '
                  f'components={row["components"]:<4} largest={row["largest_component_volumes"]:<4} '
                  f'multi_class={row["multi_class_components"]:<3} '
                  f'same_class={row["same_class_merge_components"]:<3}')

    print('\n--- cross-class parenthesised-id diagnostic ---')
    paren = paren_diagnostic(cosine, hamming, keys)
    for name, values in paren.items():
        print(f'  {name:30s} {json.dumps(values)}')

    primary = next(row for row in slice_table
                   if row['cosine'] == PRIMARY_COSINE and row['hamming'] == PRIMARY_HAMMING)
    print(f'\nprimary duplicate call: slice cosine >= {PRIMARY_COSINE} and dhash <= '
          f'{PRIMARY_HAMMING} -> {primary["pairs"]} cross-volume pairs, '
          f'{primary["non_singleton_components"]} merged clusters, '
          f'{primary["multi_class_components"]} spanning classes')

    members = defaultdict(list)
    for i, key in enumerate(keys):
        members[int(primary['labels'][i])].append(key)
    ranked = sorted(members.values(), key=lambda group: (-len(group), group[0]))
    if any(len(group) > 1 for group in ranked):
        print('non-singleton clusters:')
        for number, group in enumerate(ranked, start=1):
            if len(group) > 1:
                print(f'  cluster {number} n={len(group)} '
                      f'{dict(Counter(volume_labels[k] for k in group))}: {group}')

    cluster_of = {key: (number, len(group))
                  for number, group in enumerate(ranked, start=1) for key in group}
    with (MANIFEST_DIR / 'p1_volume.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    with (MANIFEST_DIR / 'p2_cluster.csv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]) + ['cluster_id', 'cluster_size'])
        writer.writeheader()
        for row in rows:
            number, size = cluster_of[row['volume_id']]
            writer.writerow({**row, 'cluster_id': number, 'cluster_size': size})
    print(f'\nwrote {(MANIFEST_DIR / "p2_cluster.csv").relative_to(ROOT)} ({len(rows)} rows)')

    payload = {
        'primary': {'cosine': PRIMARY_COSINE, 'hamming': PRIMARY_HAMMING,
                    'pairs': primary['pairs'],
                    'non_singleton_components': primary['non_singleton_components'],
                    'multi_class_components': primary['multi_class_components'],
                    'same_class_merge_components': primary['same_class_merge_components']},
        'volumes_in_duplicate_clusters': sum(len(g) for g in ranked if len(g) > 1),
        'parenthesised_id': paren,
        'pairwise_volume_cosine': distribution(cosine[upper]),
        'pairwise_volume_dhash': distribution(hamming[upper]),
        'volume_table': [{k: v for k, v in row.items() if k != 'labels'} for row in table],
        'slice_table': [{k: v for k, v in row.items() if k != 'labels'} for row in slice_table],
    }
    (RESULT_DIR / 'p2_sweep.json').write_text(json.dumps(payload, indent=2), encoding='utf-8')
    print(f'wrote {(RESULT_DIR / "p2_sweep.json").relative_to(ROOT)}')


if __name__ == '__main__':
    main()

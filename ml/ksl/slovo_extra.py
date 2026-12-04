"""Slovo clips (many different RSL signers) for the Kazakh words whose sign is
the same as in RSL (rsl_overlap.py). Used as extra training examples of those
Kazakh classes. Signers the RSL network never saw (its held-out bucket) come
first, so the examples look like real new people to the frozen body."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'ml/rsl/data'
OVERLAP = DATA / 'ksl-words/rsl-overlap.json'


def load_slovo_extra(labels: set[str], per_class: int, max_rank: int = 3, seed: int = 0):
    if per_class <= 0 or not OVERLAP.exists():
        return [], []
    pairs = {m['rsl']: m['kk'] for m in json.loads(OVERLAP.read_text())['matches']
             if m['rank'] <= max_rank and m['kk'] in labels}
    d = np.load(DATA / 'slovo-word-features-v5.npz')
    x, off, ids = d['x'], d['offsets'], d['ids']
    meta = {r['attachment_id']: r for r in csv.DictReader((DATA / 'slovo-annotations.csv').read_text().splitlines(), delimiter='\t')}
    rng = np.random.default_rng(seed)
    by_text: dict[str, list[tuple[int, int, str]]] = {}
    for i, a in enumerate(ids):
        r = meta.get(a)
        if r and r['text'] in pairs:
            unseen = int(hashlib.sha256(r['user_id'].encode()).hexdigest()[:8], 16) % 10 < 2
            by_text.setdefault(r['text'], []).append((0 if unseen else 1, int(rng.integers(1 << 30)), i, r['user_id']))
    clips, out = [], []
    for text, rows in by_text.items():
        seen = set()
        for _, _, i, user in sorted(rows):
            if user in seen:
                continue
            seen.add(user)
            clips.append(x[off[i]:off[i + 1]].astype(np.float32))
            out.append({'label': pairs[text], 'signer': 'slovo-' + user[:8], 'source': 'slovo', 'kind': 'slovo', 'rsl': text})
            if len(seen) >= per_class:
                break
    return clips, out

"""Kazakh words whose sign is the same as in Russian Sign Language.

A SURDO.KZ word is taken as "same sign as Slovo class X" only when BOTH hold:
  1. meaning: X is the Russian translation of the Kazakh word (glossaries in
     frontend/src/sign/kazakhGlossary*.ts, inverted, or the label itself);
  2. form: the RSL words-v5 ensemble (trained on hundreds of Slovo signers),
     shown the SURDO.KZ clip, ranks X among its top RANK of 1000 classes.
Matched words then get Slovo clips of many different people as extra training
examples (ksl_words_probe.py / train_ksl_phrases.py with SLOVO=1).

  ml/rsl/.venv/bin/python -I ml/ksl/rsl_overlap.py   → ml/rsl/data/ksl-words/rsl-overlap.json
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'rsl'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import train_ksl_words as K  # noqa: E402
from train_ksl_words import ROOT, T, resample  # noqa: E402
from seqnet import reference_forward  # noqa: E402
from ksl_words_probe import MEMBERS  # noqa: E402

RANK = int(__import__('os').environ.get('RANK', 3))
OUT = ROOT / 'ml/rsl/data/ksl-words/rsl-overlap.json'


def low(s: str) -> str:
    return re.sub(r'[!?.,«»"]', '', s).strip().lower().replace('ё', 'е')


def glossary() -> dict[str, set[str]]:
    """Kazakh word → Russian words (the TS glossaries map Russian → Kazakh)."""
    out: dict[str, set[str]] = {}
    for f in ('kazakhGlossary.ts', 'kazakhGlossaryExtra.ts'):
        src = (ROOT / 'frontend/src/sign' / f).read_text()
        for ru, kk in re.findall(r'"?([^",:{}\n]+?)"?\s*:\s*"([^"]+)"', src):
            for k in re.split(r'\s*/\s*|,\s*', kk):
                if k.strip():
                    out.setdefault(low(k), set()).add(low(ru))
    return out


def main():
    clips, meta = K.load_data()
    gl = glossary()
    members = [json.loads(p.read_text()) for p in MEMBERS]
    rsl = members[0]['labels']
    rsl_low = {}
    for i, l in enumerate(rsl):
        rsl_low.setdefault(low(l), []).append(i)
    idx = [i for i, m in enumerate(meta) if m['source'] == 'surdo']
    labels = sorted({meta[i]['label'] for i in idx})
    P = {}
    for i in idx:
        x = resample(clips[i], T)
        P[i] = np.mean([reference_forward(m, x) for m in members], 0)
    matches, meaning_only = [], []
    for lab in labels:
        ru = gl.get(low(lab), set()) | {low(lab)}
        cls = sorted({c for r in ru for c in rsl_low.get(r, [])})
        if not cls:
            continue
        best = None
        for i in (j for j in idx if meta[j]['label'] == lab):
            order = np.argsort(-P[i])
            for c in cls:
                r = int(np.flatnonzero(order == c)[0]) + 1
                if best is None or r < best[0]:
                    best = (r, c, float(P[i][c]), meta[i]['kind'])
        row = {'kk': lab, 'rsl': rsl[best[1]], 'rank': best[0], 'p': round(best[2], 3), 'clip': best[3]}
        (matches if best[0] <= RANK else meaning_only).append(row)
    OUT.write_text(json.dumps({'rank_max': RANK, 'matches': matches, 'meaning_only': meaning_only}, ensure_ascii=False, indent=1))
    print('Kazakh words', len(labels), '· same meaning as a Slovo class', len(matches) + len(meaning_only),
          '· same meaning AND same form (top', RANK, ')', len(matches))
    for r in sorted(matches, key=lambda r: r['rank']):
        print('  MATCH', r)
    print('meaning only, form differs (examples):', [(r['kk'], r['rsl'], r['rank']) for r in meaning_only[:25]])


if __name__ == '__main__':
    main()

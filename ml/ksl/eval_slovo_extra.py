"""Does adding Slovo clips of the RSL-identical Kazakh words help on new people?
Same honest test as ksl_words_probe.py: train on SURDO.KZ (+ Slovo), test on the
two «Саусақтар сөйлейді» teachers. Recipe G: frozen RSL words-v5 ×3 + Kazakh head.
  ml/rsl/.venv/bin/python -I ml/ksl/eval_slovo_extra.py 0 10 20
→ docs/ksl-words-slovo-eval.json
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import train_ksl_words as K  # noqa: E402
from train_ksl_words import ROOT, T, resample, score  # noqa: E402
from ksl_words_probe import MEMBERS, AUG, embed_raw, features, fit_head  # noqa: E402
from slovo_extra import OVERLAP, load_slovo_extra  # noqa: E402


BAL = __import__('os').environ.get('BAL') == '1'


def main(ns):
    t0 = time.monotonic()
    clips, meta = K.load_data()
    labels = sorted({m['label'] for m in meta if m['source'] == 'surdo'})
    li = {l: i for i, l in enumerate(labels)}
    lessons = K.lessons_of(set(labels))
    matched = {m['kk'] for m in json.loads(OVERLAP.read_text())['matches']}
    tr = [i for i, m in enumerate(meta) if m['source'] == 'surdo']
    te = [i for i, m in enumerate(meta) if m['source'] == 'sausaq' and m['label'] in li]
    Xte, Yte = [clips[i] for i in te], np.array([li[meta[i]['label']] for i in te])
    sub = np.array([meta[i]['label'] in matched for i in te])
    print('test clips', len(te), 'of them RSL-identical words', int(sub.sum()), flush=True)
    base = {}
    for path in MEMBERS:
        K.BASE = path
        net, mean, std = K.base_model(len(labels))
        base[path] = (net, mean, std,
                      features(net, mean, std, [clips[i] for i in tr], np.random.default_rng(0), AUG),
                      embed_raw(net, np.stack([(resample(c, T) - mean) / std for c in Xte]).astype(np.float32)))
    Ytr0 = np.array([li[meta[i]['label']] for i in tr])
    res = []
    heads0 = {}
    for n in ns:
        sx, sm = load_slovo_extra(set(labels), n)
        Ys = np.array([li[m['label']] for m in sm], dtype=Ytr0.dtype)
        P = []
        for path in MEMBERS:
            net, mean, std, F, E = base[path]
            if sx:
                # fewer augmented copies of the Slovo clips: they are many people already
                Fs = features(net, mean, std, sx, np.random.default_rng(1), 4)
                x = torch.from_numpy(np.concatenate(F + Fs)).float()
                y = torch.from_numpy(np.concatenate([Ytr0] * len(F) + [Ys] * len(Fs)))
                from ksl_words_probe import fit_head_xy
                head = fit_head_xy(x, y, len(labels), balanced=BAL)
            else:
                head = fit_head(F, Ytr0, len(labels))
                heads0[path] = head
            if sx and path in heads0:
                # one linear head = average of the two heads' weights (= averaged logits)
                with torch.no_grad():
                    h0 = heads0[path]
                    head.weight.copy_((head.weight + h0.weight) / 2); head.bias.copy_((head.bias + h0.bias) / 2)
            with torch.no_grad():
                P.append(torch.softmax(head(torch.from_numpy(E)), 1).numpy())
        P = np.mean(P, 0)
        tag = ('averaged-with-baseline ' if heads0 and n else '') + ('balanced ' if BAL else '') + f'+ Slovo {n} people/word ({len(sx)} clips, {len({m["label"] for m in sm})} words)' if n else 'baseline (SURDO.KZ only)'
        res.append(score(P, Yte, labels, lessons, 'all words · ' + tag))
        res.append(score(P[sub], Yte[sub], labels, lessons, 'RSL-identical words · ' + tag))
        res.append(score(P[~sub], Yte[~sub], labels, lessons, 'other words · ' + tag))
        print('done', n, round(time.monotonic() - t0), flush=True)
    (ROOT / f"docs/ksl-words-slovo-eval{'-balanced' if BAL else ''}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main([int(a) for a in sys.argv[1:]] or [0, 10, 20])

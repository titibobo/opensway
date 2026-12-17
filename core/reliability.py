"""
Fiabilité des mesures répétées et changement avant / après.

Pas d'interface ici (testable sans tkinter). Utilisé par la fenêtre Comparaison.

- Fiabilité essai à essai sur une même séance (n sujets x k essais) :
    CCI de Shrout & Fleiss (1979) — (2,1) accord absolu, (2,k), (3,1) cohérence ;
    SEM = ET intra-sujet poolée = racine de la variance intra-sujet moyenne
          (inclut un éventuel effet d'apprentissage entre essais : choix prudent) ;
    MDC95 = 1,96 · SEM · √(1/k_avant + 1/k_après)
          (= 1,96 · √2 · SEM pour deux essais isolés ; divisé par √k
           quand on compare deux moyennes de k essais).
- Changement avant / après par sujet, jugé au regard du MDC95.

Ce MDC ne contient que la variabilité d'un essai à l'autre au cours d'une séance :
il sous-estime l'erreur d'un jour à l'autre (Weir 2005 ; Ruhe et al. 2010).
"""
import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

Z95 = 1.959964


def num(v) -> Optional[float]:
    """ float fini, sinon None (MeanSD, chaînes, NaN tolérés) """
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def trial_order(t) -> float:
    """ clé de tri des essais : numéro, sinon à la fin (ordre de la liste conservé) """
    try:
        return float(int(str(t).strip()))
    except (TypeError, ValueError):
        return math.inf


# ----------------------------------------------------------------- CCI / SEM
def icc_table(matrix: Sequence[Sequence[float]]) -> Dict[str, float]:
    """ CCI de Shrout & Fleiss sur une matrice complète n sujets x k essais (n, k >= 2) """
    x = np.asarray(matrix, dtype=float)
    n, k = x.shape
    out = {key: math.nan for key in ('icc11', 'icc21', 'icc31', 'icc1k', 'icc2k', 'icc3k')}
    if n < 2 or k < 2:
        return out

    gm  = x.mean()
    ssr = k * ((x.mean(axis=1) - gm) ** 2).sum()
    ssc = n * ((x.mean(axis=0) - gm) ** 2).sum()
    sst = ((x - gm) ** 2).sum()
    sse = sst - ssr - ssc

    msr = ssr / (n - 1)
    msc = ssc / (k - 1)
    mse = sse / ((n - 1) * (k - 1))
    msw = (ssc + sse) / (n * (k - 1))

    def div(a, b):
        return a / b if b != 0 else math.nan

    out['icc11'] = div(msr - msw, msr + (k - 1) * msw)
    out['icc21'] = div(msr - mse, msr + (k - 1) * mse + k * (msc - mse) / n)
    out['icc31'] = div(msr - mse, msr + (k - 1) * mse)
    out['icc1k'] = div(msr - msw, msr)
    out['icc2k'] = div(msr - mse, msr + (msc - mse) / n)
    out['icc3k'] = div(msr - mse, msr)
    return out


def reliability(trials: Dict[object, List[float]]) -> Dict[str, object]:
    """
    trials : sujet -> valeurs de ses essais, dans l'ordre (une même séance).
    Les sujets avec moins de 2 essais valides sont ignorés.
    CCI : sur les k premiers essais communs à tous (k = plus petit nombre d'essais).
    SEM : sur tous les essais valides (nombres d'essais inégaux acceptés).
    """
    vals = {s: [v for v in (num(x) for x in xs) if v is not None] for s, xs in trials.items()}
    vals = {s: v for s, v in vals.items() if len(v) >= 2}

    res = {'n': len(vals), 'k': 0, 'sem': math.nan, 'sem_pct': math.nan,
           'mean': math.nan, 'mdc1': math.nan, 'mdck': math.nan, 'trial_means': [],
           **icc_table([[0.0]])}
    if not vals:
        return res

    ss   = sum(((np.asarray(v) - np.mean(v)) ** 2).sum() for v in vals.values())
    dof  = sum(len(v) - 1 for v in vals.values())
    sem  = math.sqrt(ss / dof) if dof > 0 else math.nan
    mean = float(np.mean([x for v in vals.values() for x in v]))

    k = min(len(v) for v in vals.values())
    mat = [v[:k] for v in vals.values()]

    res.update(icc_table(mat))
    res.update({
        'k':           k,
        'sem':         sem,
        'mean':        mean,
        'sem_pct':     100 * sem / abs(mean) if mean else math.nan,
        'mdc1':        mdc(sem, 1, 1),
        'mdck':        mdc(sem, k, k),
        'trial_means': [float(np.mean([v[j] for v in vals.values() if len(v) > j]))
                        for j in range(max(len(v) for v in vals.values()))],
    })
    return res


def mdc(sem: float, k_pre: int, k_post: int) -> float:
    """ plus petit changement détectable (IC 95 %) entre une moyenne de k_pre essais
        et une moyenne de k_post essais """
    if not (k_pre and k_post) or sem != sem:
        return math.nan
    return Z95 * sem * math.sqrt(1 / k_pre + 1 / k_post)


# ------------------------------------------------------------- avant / après
def _mean_sd(v: List[float]) -> Tuple[float, float]:
    if not v:
        return math.nan, math.nan
    return float(np.mean(v)), (float(np.std(v, ddof=1)) if len(v) > 1 else math.nan)


def changes(pre: Dict[object, List[float]], post: Dict[object, List[float]],
            groups: Dict[object, str], sem: float) -> List[Dict[str, object]]:
    """
    Une ligne par sujet présent avant ou après.
    verdict : +1 / -1 si |Δ| > MDC95 (calculé avec ses propres nombres d'essais),
              0 sinon, None si Δ indisponible.
    """
    rows = []
    for s in list(dict.fromkeys(list(pre) + list(post))):
        a = [v for v in (num(x) for x in pre.get(s, [])) if v is not None]
        b = [v for v in (num(x) for x in post.get(s, [])) if v is not None]
        ma, sa = _mean_sd(a)
        mb, sb = _mean_sd(b)
        d   = mb - ma if a and b else math.nan
        lim = mdc(sem, len(a), len(b)) if a and b else math.nan
        verdict = None
        if d == d and lim == lim:
            verdict = 0 if abs(d) <= lim else (1 if d > 0 else -1)
        rows.append({
            'subject': s, 'group': groups.get(s, ""),
            'pre': a, 'post': b,
            'pre_mean': ma, 'pre_sd': sa, 'post_mean': mb, 'post_sd': sb,
            'delta': d,
            'delta_pct': 100 * d / abs(ma) if d == d and ma else math.nan,
            'mdc': lim, 'verdict': verdict,
        })
    return rows


def group_summary(rows: List[Dict[str, object]]) -> List[Dict[str, object]]:
    """ Par groupe (ordre d'apparition) : moyennes avant / après, Δ moyen ± ET,
        nombre de sujets au-delà du MDC """
    out = []
    for g in dict.fromkeys(r['group'] for r in rows):
        rs = [r for r in rows if r['group'] == g]
        ds = [r['delta'] for r in rs if r['delta'] == r['delta']]
        pa = [r['pre_mean'] for r in rs if r['pre_mean'] == r['pre_mean']]
        pb = [r['post_mean'] for r in rs if r['post_mean'] == r['post_mean']]
        dm, dsd = _mean_sd(ds)
        out.append({
            'group': g, 'n': len(ds),
            'pre_mean': _mean_sd(pa)[0], 'post_mean': _mean_sd(pb)[0],
            'delta_mean': dm, 'delta_sd': dsd,
            'delta_pct': 100 * dm / abs(_mean_sd(pa)[0]) if ds and _mean_sd(pa)[0] else math.nan,
            'n_up':   sum(r['verdict'] == 1 for r in rs),
            'n_down': sum(r['verdict'] == -1 for r in rs),
        })
    return out


def guess_pre_post(levels: List[str]) -> Tuple[str, str]:
    """ Devine les modalités « avant » et « après » d'après leur nom
        (PRE/POST, AV/AP, T0/T1, before/after...) ; sinon ordre d'apparition. """
    pre_words  = ('pre', 'avant', 'av', 'before', 'base', 't0', 'j0', 'd0', 'init')
    post_words = ('post', 'apres', 'après', 'ap', 'after', 't1', 'j1', 'd1', 'fin')
    low = [str(x).lower() for x in levels]

    def find(words):
        for w in words:
            for i, x in enumerate(low):
                if x == w or x.startswith(w):
                    return levels[i]
        return None

    pre, post = find(pre_words), find(post_words)
    if pre is not None and post is not None and pre != post:
        return pre, post
    if len(levels) >= 2:
        return levels[0], levels[1]
    return (levels[0], levels[0]) if levels else ("", "")

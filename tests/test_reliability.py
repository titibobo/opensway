"""Tests de core.reliability (sans tkinter)."""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.reliability import (icc_table, reliability, mdc, changes,   # noqa: E402
                              group_summary, guess_pre_post, Z95)

# Shrout & Fleiss (1979), tableau 2 : 6 cibles x 4 juges
SF = [[9, 2, 5, 8], [6, 1, 3, 2], [8, 4, 6, 8], [7, 1, 2, 6], [10, 5, 6, 9], [6, 2, 4, 7]]


def test_icc_shrout_fleiss():
    r = icc_table(SF)
    expected = {'icc11': .17, 'icc21': .29, 'icc31': .71, 'icc1k': .44, 'icc2k': .62, 'icc3k': .91}
    for key, v in expected.items():
        assert abs(r[key] - v) < 0.006, (key, r[key])


def test_sem_is_pooled_within_subject_sd():
    r = reliability({'a': [1, 2, 3], 'b': [10, 11, 12], 'c': [5, 5.5, 6, 6.5]})
    # variances intra : 1, 1, 0.41667 ; ddl 2, 2, 3
    ss = 2 + 2 + 1.25
    assert abs(r['sem'] - math.sqrt(ss / 7)) < 1e-12
    assert r['n'] == 3 and r['k'] == 3
    assert abs(r['mdc1'] - Z95 * math.sqrt(2) * r['sem']) < 1e-12
    assert abs(r['mdck'] - r['mdc1'] / math.sqrt(3)) < 1e-12
    assert len(r['trial_means']) == 4


def test_reliability_ignores_bad_values_and_single_trials():
    r = reliability({'a': [1, float('nan'), 2], 'b': [3], 'c': ['x', 4, 6]})
    assert r['n'] == 2 and r['k'] == 2


def test_changes_and_verdicts():
    sem = 1.0
    pre  = {'s1': [10, 10, 10], 's2': [10, 10, 10], 's3': [10, 10, 10]}
    post = {'s1': [14, 14, 14], 's2': [10.5, 10.5, 10.5], 's3': [7, 7, 7]}
    rows = changes(pre, post, {'s1': 'COH', 's2': 'COH', 's3': 'CTRL'}, sem)
    lim = mdc(sem, 3, 3)
    assert abs(lim - Z95 * math.sqrt(2 / 3)) < 1e-12
    assert [r['verdict'] for r in rows] == [1, 0, -1]
    g = group_summary(rows)
    assert [x['group'] for x in g] == ['COH', 'CTRL']
    assert g[0]['n'] == 2 and abs(g[0]['delta_mean'] - 2.25) < 1e-12 and g[0]['n_up'] == 1
    assert g[1]['n_down'] == 1


def test_missing_time_point():
    rows = changes({'s1': [1, 2]}, {'s2': [3, 4]}, {}, 1.0)
    assert all(r['verdict'] is None for r in rows)


def test_guess_pre_post():
    assert guess_pre_post(['POST', 'PRE']) == ('PRE', 'POST')
    assert guess_pre_post(['AP', 'AV']) == ('AV', 'AP')
    assert guess_pre_post(['T1', 'T0']) == ('T0', 'T1')
    assert guess_pre_post(['x', 'y']) == ('x', 'y')

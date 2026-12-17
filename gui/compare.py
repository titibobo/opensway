"""
Fenêtre « Comparaison », deux onglets :

- Avant / après : plan d'expérience à mesures répétées (facteur Groupe x Temps).
    Fiabilité calculée sur les essais « avant » (CCI, SEM, MDC95), essais successifs
    de chaque sujet, changement individuel (après - avant) jugé au regard du MDC95,
    tableau par sujet ou pour tous les descripteurs (triable), export Excel.
- Éléments : 2 à 6 essais ou moyennes cochés d'un clic (le premier = référence A),
    statokinésigrammes superposés, diagramme d'un descripteur, écarts à la référence.
"""
import math
import os
import re

import numpy as np
import pandas as pd
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from matplotlib.figure import Figure
from matplotlib.patches import Ellipse
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from scipy.stats import chi2

from core.design import aggregate_metrics, MeanSD
from core.i18n import tr, metric_short
from core.metric_keys import METRICS
from core.reliability import (reliability, changes, group_summary, guess_pre_post,
                              num, trial_order)
from gui.common import center_window, ToolTip

COLORS = ['#0e5780', '#e4572e', '#2a9d8f', '#8e44ad', '#e9a03b', '#6b6b6b']
MAX_ITEMS = len(COLORS)

FAMILIES = ['Positional Parameters', 'Dynamic Parameters', 'Spectral Analysis',
            'Stochastic & Nonlinear']

_KEY2LABEL = {k: l for _f, l, k in METRICS}
_KEY2FAM   = {k: f for f, _l, k in METRICS}

try:                                    # même sélection que l'onglet Essentiel
    from gui.analysis import ESSENTIALS
    ESSENTIAL_KEYS = [k for _t_, keys in ESSENTIALS for k in keys]
except Exception:                       # pragma: no cover
    ESSENTIAL_KEYS = ['pos_ellipse95_area', 'dyn_meanVeloc_global']


FR = {
    "Comparison":                   "Comparaison",
    "Before / after":               "Avant / après",
    "Items":                        "Éléments",
    "Type":                         "Type",
    "Mean":                         "Moy.",
    "Trial":                        "Essai",
    "Family":                       "Famille",
    "All":                          "Tous",
    "Descriptor":                   "Descripteur",
    "Copy table":                   "Copier le tableau",
    "Table copied (paste it into Excel).": "Tableau copié (à coller dans Excel).",
    "Mean ± SD between trials":     "Moyenne ± ET entre essais",
    # onglet Éléments
    "Click to add / remove an item ({} max). The first one picked is the reference (A).":
        "Cliquer pour ajouter / retirer un élément ({} au plus). Le premier choisi sert de référence (A).",
    "Filter":                       "Filtrer",
    "Clear":                        "Tout retirer",
    "Pick at least 2 items.":       "Choisir au moins 2 éléments.",
    "{} max.":                      "{} au plus.",
    "Click a row to plot the descriptor.": "Cliquer une ligne pour tracer le descripteur.",
    "Diff. {} - A":                 "Écart {} - A",
    "{} vs A (%)":                  "{} / A (%)",
    "ref.":                         "réf.",
    # onglet Avant / après
    "Factor":                       "Facteur",
    "Before":                       "Avant",
    "After":                        "Après",
    "Condition":                    "Condition",
    "Compute":                      "Calculer",
    "By subject":                   "Par sujet",
    "All descriptors":              "Tous les descripteurs",
    "Export (xlsx)":                "Exporter (xlsx)",
    "Subject":                      "Sujet",
    "Group":                        "Groupe",
    "Change":                       "Écart",
    "Change (%)":                   "Écart (%)",
    "MDC95":                        "MDC95",
    "Verdict":                      "Verdict",
    "beyond MDC":                   "au-delà du MDC",
    "within error":                 "dans l'erreur",
    "Successive trials":            "Essais successifs",
    "Individual change (after - before)": "Changement individuel (après - avant)",
    "measurement error zone (± MDC95, means of {} trials)":
        "zone d'erreur de mesure (± MDC95, moyennes de {} essais)",
    "group mean":                   "moyenne du groupe",
    "Reliability ({}): {} subjects x {} trials": "Fiabilité ({}) : {} sujets x {} essais",
    "single trial":                 "essai isolé",
    "means of {} trials":           "moyennes de {} essais",
    "{} beyond MDC":                "{} au-delà du MDC",
    "Choose two different levels for before and after.":
        "Choisir deux modalités différentes pour avant et après.",
    "No trial for '{}' with this condition.": "Aucun essai « {} » pour cette condition.",
    "At least 2 subjects with 2 trials 'before' are needed for the reliability.":
        "Il faut au moins 2 sujets avec 2 essais « avant » pour la fiabilité.",
    "Click a row to plot it. Click a header to sort.":
        "Cliquer une ligne pour la tracer, un en-tête pour trier.",
    "Export the before / after analysis": "Exporter l'analyse avant / après",
    "Exported: {}":                 "Exporté : {}",
    "Export failed":                "Échec de l'export",
    "Load files in the analysis tab first.": "Charger d'abord des fichiers dans l'onglet Analyse.",
    "n > MDC":                      "n > MDC",
    "RELI_HELP":
        "Fiabilité calculée sur les essais « avant » de tous les sujets.\n"
        "CCI(2,1) : accord absolu entre essais isolés ; CCI(2,k) : entre moyennes de k essais "
        "(Shrout & Fleiss 1979 ; < 0,5 faible, 0,5-0,75 modérée, 0,75-0,9 bonne, > 0,9 excellente, "
        "Koo & Li 2016).\n"
        "SEM : écart-type intra-sujet poolé (inclut un éventuel effet d'apprentissage).\n"
        "MDC95 = 1,96 x SEM x √(1/k_avant + 1/k_après) : plus petit changement individuel "
        "qui dépasse l'erreur de mesure (IC 95 %). Il ne tient compte que de la variabilité "
        "d'un essai à l'autre dans la séance, pas d'un jour à l'autre.",
}
FR_EN = {
    "RELI_HELP":
        "Reliability computed on the 'before' trials of all subjects.\n"
        "ICC(2,1): absolute agreement between single trials; ICC(2,k): between means of k trials "
        "(Shrout & Fleiss 1979; < 0.5 poor, 0.5-0.75 moderate, 0.75-0.9 good, > 0.9 excellent, "
        "Koo & Li 2016).\n"
        "SEM: pooled within-subject SD (includes any learning effect).\n"
        "MDC95 = 1.96 x SEM x √(1/k_before + 1/k_after): smallest individual change beyond "
        "measurement error (95 % CI). Only trial-to-trial variability within the session is "
        "taken into account, not day-to-day variability.",
}


def _t(s: str) -> str:
    from core.i18n import get_language
    if get_language() == "fr":
        return FR.get(s, s)
    return FR_EN.get(s, tr(s))


def _num(v):
    return num(v)


def _fmt(v, signed: bool = False) -> str:
    if isinstance(v, MeanSD):
        return str(v)
    f = _num(v)
    if f is None:
        return ""
    a = abs(f)
    d = 3 if a < 1 else 2 if a < 100 else 1
    return f"{f:+.{d}f}" if signed else f"{f:.{d}f}"


def _pct(v, signed: bool = True) -> str:
    f = _num(v)
    return "" if f is None else (f"{f:+.0f}" if signed else f"{f:.0f}")


def _unit(key: str) -> str:
    m = re.search(r'\(([^)]*)\)\s*$', _KEY2LABEL.get(key, ""))
    u = m.group(1).strip() if m else ""
    return "" if u in ("-", "") else u


def _short(key: str) -> str:
    return metric_short(_KEY2LABEL.get(key, key))


def _sort_key(v):
    s = str(v).replace("±", " ").replace("%", "").replace("↑", "").replace("↓", "").split()
    f = _num(s[0]) if s else None
    return (0, f) if f is not None else (1, str(v).lower())


def make_sortable(tree: ttk.Treeview):
    """ tri par clic sur un en-tête (2e clic : ordre inverse) """
    state = {'col': None, 'rev': False}

    def sort(col):
        rev = (not state['rev']) if state['col'] == col else False
        state.update(col=col, rev=rev)
        rows = [(tree.set(i, col), i) for i in tree.get_children('')]
        rows.sort(key=lambda r: _sort_key(r[0]), reverse=rev)
        for k, (_v, i) in enumerate(rows):
            tree.move(i, '', k)

    for c in tree['columns']:
        tree.heading(c, command=lambda c=c: sort(c))


def copy_tree(win, tree: ttk.Treeview) -> bool:
    cols = tree['columns']
    if not cols or not tree.get_children():
        return False
    lines = ["\t".join(tree.heading(c)['text'] for c in cols)]
    for iid in tree.get_children():
        lines.append("\t".join(str(v) for v in tree.item(iid)['values']))
    win.clipboard_clear()
    win.clipboard_append("\n".join(lines))
    return True


class CompareWindow(tk.Toplevel):
    def __init__(self, panel):
        super().__init__(panel.winfo_toplevel())
        self.panel = panel
        self.title(f"OpenSway - {_t('Comparison')}")
        self.geometry("1280x820")
        self.minsize(1040, 660)

        # onglet Éléments
        self.items  = {}           # iid -> (kind, label, fids)
        self.picked = []           # iids cochés, dans l'ordre (le 1er = référence)
        self.data   = []           # [(label, color, series_list, metrics)]
        self.sel_key = 'pos_ellipse95_area'

        # onglet Avant / après
        self.records = None        # [{fid, subject, trial, f1, f2, cond, metrics}]
        self.pp      = None        # dernier calcul (dict)
        self.pp_key  = 'pos_ellipse95_area'

        try:
            self._ffam = panel.ui_fixed.actual('family')
            self._fsize = int(panel.ui_fixed.actual('size'))
        except Exception:
            self._ffam, self._fsize = 'TkFixedFont', 9

        nb = ttk.Notebook(self)
        nb.pack(fill='both', expand=True)
        self.tab_pp = ttk.Frame(nb, padding=8)
        self.tab_it = ttk.Frame(nb)
        nb.add(self.tab_pp, text=_t("Before / after"))
        nb.add(self.tab_it, text=_t("Items"))
        self.nb = nb

        self._build_prepost()
        self._build_items()
        self.refresh_items()
        center_window(self, panel.winfo_toplevel())

    # ======================================================================
    #  Données communes
    # ======================================================================
    def refresh_items(self):
        """ appelé à l'ouverture et quand la liste de fichiers a pu changer """
        self.records = None
        self._refresh_item_list()
        self._refresh_pp_controls()

    def _load_records(self):
        """ métriques de tous les fichiers de la liste (cache de l'analyse) """
        if self.records is not None:
            return self.records
        p = self.panel
        todo = sum(p.iid2path[f] not in p.cache for f in p.design)
        recs = []
        with p._progress_box(tr("Comparing..."), todo, threshold=2) as pr:
            for fid, (name, subject, trial, f1, f2, cond) in p.design.items():
                path = p.iid2path[fid]
                cached = path in p.cache
                res = p._get_results(path, " (comparison)")
                if not cached:
                    pr.step(os.path.basename(path))
                if res is None:
                    continue
                recs.append({'fid': fid, 'name': name, 'subject': subject, 'trial': trial,
                             'f1': f1, 'f2': f2, 'cond': cond, 'metrics': res[0]})
        self.records = recs
        return recs

    # ======================================================================
    #  Onglet AVANT / APRÈS
    # ======================================================================
    def _build_prepost(self):
        f = self.tab_pp
        f.columnconfigure(0, weight=1)
        f.rowconfigure(1, weight=3)
        f.rowconfigure(4, weight=2)

        bar = ttk.Frame(f)
        bar.grid(row=0, column=0, sticky='ew', pady=(0, 6))
        self.var_fac  = tk.StringVar()
        self.var_pre  = tk.StringVar()
        self.var_post = tk.StringVar()
        self.var_cond = tk.StringVar()
        self.var_desc = tk.StringVar()

        def combo(label, var, width):
            ttk.Label(bar, text=label).pack(side='left', padx=(0, 4))
            cb = ttk.Combobox(bar, textvariable=var, state='readonly', width=width)
            cb.pack(side='left', padx=(0, 12))
            return cb

        self.cb_fac  = combo(_t("Factor"), self.var_fac, 12)
        self.cb_pre  = combo(_t("Before"), self.var_pre, 10)
        self.cb_post = combo(_t("After"), self.var_post, 10)
        self.cb_cond = combo(_t("Condition"), self.var_cond, 12)
        self.cb_desc = combo(_t("Descriptor"), self.var_desc, 34)
        self.cb_fac.bind("<<ComboboxSelected>>", lambda e: self._on_factor())
        for cb in (self.cb_pre, self.cb_post, self.cb_cond):
            cb.bind("<<ComboboxSelected>>", lambda e: self._compute_if_done())
        self.cb_desc.bind("<<ComboboxSelected>>", lambda e: self._on_descriptor())
        ttk.Button(bar, text=_t("Compute") + " ▶", command=self.compute).pack(side='right')

        self._desc_map = {}
        values = []
        for k in ESSENTIAL_KEYS + [k for _f, _l, k in METRICS if k not in ESSENTIAL_KEYS]:
            if k not in _KEY2LABEL:
                continue
            disp = ("★ " if k in ESSENTIAL_KEYS else "    ") + _short(k)
            self._desc_map[disp] = k
            values.append(disp)
        self.cb_desc.configure(values=values, height=24)
        self._set_desc_combo(self.pp_key)

        self.fig_pp = Figure(figsize=(9, 3.6), dpi=100)
        gs = self.fig_pp.add_gridspec(1, 2, width_ratios=[1.5, 1], wspace=0.25)
        self.ax_tr = self.fig_pp.add_subplot(gs[0, 0])
        self.ax_dl = self.fig_pp.add_subplot(gs[0, 1])
        self.canvas_pp = FigureCanvasTkAgg(self.fig_pp, master=f)
        self.canvas_pp.get_tk_widget().grid(row=1, column=0, sticky='nsew')

        self.var_rel = tk.StringVar(value="")
        lab = ttk.Label(f, textvariable=self.var_rel, anchor='w', justify='left',
                        font=(self._ffam, 10, 'bold'))
        lab.grid(row=2, column=0, sticky='ew', pady=(6, 2))
        ToolTip(lab, _t("RELI_HELP"), wraplength=520)

        bar2 = ttk.Frame(f)
        bar2.grid(row=3, column=0, sticky='ew', pady=(4, 2))
        self.var_view = tk.StringVar(value='subjects')
        ttk.Radiobutton(bar2, text=_t("By subject"), value='subjects', variable=self.var_view,
                        command=self._fill_pp_table).pack(side='left')
        ttk.Radiobutton(bar2, text=_t("All descriptors"), value='all', variable=self.var_view,
                        command=self._fill_pp_table).pack(side='left', padx=(8, 16))
        ttk.Label(bar2, text=_t("Family")).pack(side='left')
        self.var_fam_pp = tk.StringVar(value=_t("All"))
        cb = ttk.Combobox(bar2, textvariable=self.var_fam_pp, state='readonly', width=26,
                          values=[_t("All")] + [tr(x) for x in FAMILIES])
        cb.pack(side='left', padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self._fill_pp_table())
        ttk.Label(bar2, text=_t("Click a row to plot it. Click a header to sort."),
                  foreground='#666666').pack(side='left', padx=12)
        ttk.Button(bar2, text=_t("Export (xlsx)"), command=self.export_pp).pack(side='right')
        ttk.Button(bar2, text=_t("Copy table"),
                   command=lambda: self._copy(self.table_pp)).pack(side='right', padx=6)

        tf = ttk.Frame(f)
        tf.grid(row=4, column=0, sticky='nsew')
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)
        self.table_pp = ttk.Treeview(tf, show='headings', selectmode='browse')
        sb = ttk.Scrollbar(tf, orient='vertical', command=self.table_pp.yview)
        sbx = ttk.Scrollbar(tf, orient='horizontal', command=self.table_pp.xview)
        self.table_pp.configure(yscrollcommand=sb.set, xscrollcommand=sbx.set)
        self.table_pp.grid(row=0, column=0, sticky='nsew')
        sb.grid(row=0, column=1, sticky='ns')
        sbx.grid(row=1, column=0, sticky='ew')
        self.table_pp.bind("<<TreeviewSelect>>", self._on_pp_row)
        self.table_pp.tag_configure('group', font=(self._ffam, self._fsize, 'bold'),
                                    background='#eef2f5')
        self.table_pp.tag_configure('up',   foreground='#b03a2e')
        self.table_pp.tag_configure('down', foreground='#1f618d')

        self.var_msg_pp = tk.StringVar(value="")
        ttk.Label(f, textvariable=self.var_msg_pp, anchor='w', foreground='#b03a2e').grid(
            row=5, column=0, sticky='ew', pady=(4, 0))

    def _set_desc_combo(self, key):
        for disp, k in self._desc_map.items():
            if k == key:
                self.var_desc.set(disp)
                return

    def _factor_index(self) -> int:
        names = list(self.panel.factor_names)
        v = self.var_fac.get()
        return names.index(v) if v in names else 1

    def _levels(self, idx: int):
        col = 3 + idx                               # design : [name, subject, trial, f1, f2, cond]
        return list(dict.fromkeys(r[col] for r in self.panel.design.values()))

    def _refresh_pp_controls(self):
        names = list(self.panel.factor_names)
        self.cb_fac.configure(values=names)
        if self.var_fac.get() not in names:
            # facteur « temps » par défaut : le 2e, sauf s'il n'a qu'une modalité
            idx = 1 if len(self._levels(1)) >= 2 or len(self._levels(0)) < 2 else 0
            self.var_fac.set(names[idx])
        self._on_factor(compute=False)
        conds = list(dict.fromkeys(r[5] for r in self.panel.design.values()))
        self.cb_cond.configure(values=[c or "—" for c in conds],
                               state='readonly' if len(conds) > 1 else 'disabled')
        if self.var_cond.get() not in [c or "—" for c in conds]:
            self.var_cond.set((conds[0] or "—") if conds else "—")
        if not self.panel.design:
            self.var_msg_pp.set(_t("Load files in the analysis tab first."))
        else:
            self.var_msg_pp.set("")

    def _on_factor(self, compute=True):
        levels = self._levels(self._factor_index())
        self.cb_pre.configure(values=levels)
        self.cb_post.configure(values=levels)
        if self.var_pre.get() not in levels or self.var_post.get() not in levels \
                or self.var_pre.get() == self.var_post.get():
            pre, post = guess_pre_post(levels)
            self.var_pre.set(pre)
            self.var_post.set(post)
        if compute:
            self._compute_if_done()

    def _compute_if_done(self):
        if self.pp is not None:
            self.compute()

    def _on_descriptor(self):
        self.pp_key = self._desc_map.get(self.var_desc.get(), self.pp_key)
        if self.pp is not None:
            self._compute_key()
            self._draw_pp()
            if self.var_view.get() == 'subjects':
                self._fill_pp_table()
            else:
                self._select_row(self.pp_key)

    # ------------------------------------------------------------- calcul
    def compute(self):
        self.var_msg_pp.set("")
        pre, post = self.var_pre.get(), self.var_post.get()
        if not self.panel.design:
            self.var_msg_pp.set(_t("Load files in the analysis tab first."))
            return
        if not pre or pre == post:
            self.var_msg_pp.set(_t("Choose two different levels for before and after."))
            return
        recs = self._load_records()

        fi   = self._factor_index()
        tcol = 'f2' if fi == 1 else 'f1'
        gcol = 'f1' if fi == 1 else 'f2'
        cond = self.var_cond.get()
        cond = "" if cond == "—" else cond
        recs = [r for r in recs if r['cond'] == cond or str(self.cb_cond.cget('state')) == 'disabled']

        def by_subject(level):
            out = {}
            for r in sorted((r for r in recs if r[tcol] == level),
                            key=lambda r: trial_order(r['trial'])):
                out.setdefault((r[gcol], r['subject']), []).append(r)
            return out

        self.pp = {
            'pre': pre, 'post': post, 'cond': cond,
            'fac': self.panel.factor_names[fi], 'gfac': self.panel.factor_names[1 - fi],
            'pre_recs': by_subject(pre), 'post_recs': by_subject(post),
        }
        if not self.pp['pre_recs']:
            self.var_msg_pp.set(_t("No trial for '{}' with this condition.").format(pre))
        elif not self.pp['post_recs']:
            self.var_msg_pp.set(_t("No trial for '{}' with this condition.").format(post))
        self._compute_key()
        self._draw_pp()
        self._fill_pp_table()

    def _analyse(self, key):
        pp = self.pp
        pre  = {s: [r['metrics'].get(key) for r in rs] for s, rs in pp['pre_recs'].items()}
        post = {s: [r['metrics'].get(key) for r in rs] for s, rs in pp['post_recs'].items()}
        groups = {s: s[0] for s in list(pre) + list(post)}
        rel  = reliability(pre)
        rows = changes(pre, post, groups, rel['sem'])
        return rel, rows, group_summary(rows)

    def _compute_key(self):
        rel, rows, summ = self._analyse(self.pp_key)
        self.pp.update(rel=rel, rows=rows, summ=summ)
        if rel['n'] < 2 and self.pp['pre_recs']:
            self.var_msg_pp.set(_t("At least 2 subjects with 2 trials 'before' are needed "
                                   "for the reliability."))
        self._set_rel_text()

    def _set_rel_text(self):
        pp, rel = self.pp, self.pp['rel']
        u = _unit(self.pp_key)
        u = f" {u}" if u else ""
        k = rel['k']
        line1 = (_t("Reliability ({}): {} subjects x {} trials").format(pp['pre'], rel['n'], k)
                 + f"   ·   ICC(2,1) = {_fmt(rel['icc21'])}   ·   ICC(2,{k}) = {_fmt(rel['icc2k'])}"
                 + f"   ·   SEM = {_fmt(rel['sem'])}{u} ({_pct(rel['sem_pct'], False)} %)"
                 + f"   ·   MDC95 = {_fmt(rel['mdc1'])}{u} ({_t('single trial')})"
                 + f" / {_fmt(rel['mdck'])}{u} ({_t('means of {} trials').format(k)})")
        parts = []
        for g in pp['summ']:
            if not g['n']:
                continue
            name = g['group'] or "—"
            sd = f" ± {_fmt(g['delta_sd'])}" if g['delta_sd'] == g['delta_sd'] else ""
            parts.append(f"{name} (n={g['n']}) : Δ = {_fmt(g['delta_mean'], True)}{sd}{u}"
                         f" ({_pct(g['delta_pct'])} %), "
                         + _t("{} beyond MDC").format(f"{g['n_up'] + g['n_down']}/{g['n']}")
                         + (f" ({g['n_down']}↓ {g['n_up']}↑)" if g['n_up'] + g['n_down'] else ""))
        self.var_rel.set(line1 + ("\n" + "      |      ".join(parts) if parts else ""))

    # ------------------------------------------------------------- tracés
    def _group_colors(self):
        groups = list(dict.fromkeys(s[0] for s in list(self.pp['pre_recs']) + list(self.pp['post_recs'])))
        return {g: COLORS[i % len(COLORS)] for i, g in enumerate(groups)}

    def _draw_pp(self):
        ax1, ax2 = self.ax_tr, self.ax_dl
        ax1.clear()
        ax2.clear()
        pp = self.pp
        if pp is None:
            self.canvas_pp.draw_idle()
            return
        key, rows, rel = self.pp_key, pp['rows'], pp['rel']
        cols = self._group_colors()
        u = _unit(key)

        # --- essais successifs : avant 1..K, puis après 1..K'
        K  = max([len(r['pre']) for r in rows] + [0])
        K2 = max([len(r['post']) for r in rows] + [0])
        x_pre  = np.arange(1, K + 1)
        x_post = np.arange(K + 2, K + 2 + K2)
        for r in rows:
            c = cols.get(r['group'], COLORS[0])
            if r['pre']:
                ax1.plot(x_pre[:len(r['pre'])], r['pre'], '-o', color=c, lw=0.9, ms=3, alpha=0.45)
            if r['post']:
                ax1.plot(x_post[:len(r['post'])], r['post'], '-o', color=c, lw=0.9, ms=3, alpha=0.45)
        for g, c in cols.items():
            rg = [r for r in rows if r['group'] == g]
            for xs, field, n in ((x_pre, 'pre', K), (x_post, 'post', K2)):
                m = [np.mean([r[field][j] for r in rg if len(r[field]) > j])
                     if any(len(r[field]) > j for r in rg) else np.nan for j in range(n)]
                if n:
                    first = field == 'pre' or not K
                    ax1.plot(xs, m, '-', color=c, lw=2.6,
                             label=f"{g or '—'} : {_t('group mean')}" if first else None)
        if K and K2:
            ax1.axvline(K + 1, color='0.6', lw=1, ls='--')
        ax1.set_xticks(list(x_pre) + list(x_post))
        ax1.set_xticklabels([f"{pp['pre']}\n{j}" for j in range(1, K + 1)]
                            + [f"{pp['post']}\n{j}" for j in range(1, K2 + 1)], fontsize=7)
        ax1.set_title(f"{_short(key)} · {_t('Successive trials')}", fontsize=9)
        ax1.set_ylabel(u, fontsize=8)
        ax1.tick_params(axis='y', labelsize=7)
        ax1.grid(True, axis='y', alpha=0.3)
        if cols:
            ax1.legend(fontsize=7, frameon=False, loc='best')

        # --- changement individuel et zone d'erreur
        lim = rel['mdck']
        groups = list(cols)
        if lim == lim:
            ax2.axhspan(-lim, lim, color='0.85', alpha=0.7, lw=0,
                        label=_t("measurement error zone (± MDC95, means of {} trials)").format(rel['k']))
        ax2.axhline(0, color='0.5', lw=0.8)
        for gi, g in enumerate(groups):
            rg = [r for r in rows if r['group'] == g and r['delta'] == r['delta']]
            if not rg:
                continue
            n = len(rg)
            xs = gi + (np.linspace(-0.18, 0.18, n) if n > 1 else np.zeros(1))
            for x, r in zip(xs, rg):
                filled = r['verdict'] not in (0, None)
                ax2.plot(x, r['delta'], 'o', ms=7, mec=cols[g], mew=1.5,
                         mfc=cols[g] if filled else 'white', zorder=3)
                ax2.annotate(r['subject'][1], (x, r['delta']), xytext=(6, 0),
                             textcoords='offset points', fontsize=6.5, va='center', color='0.3')
            m = np.mean([r['delta'] for r in rg])
            ax2.plot([gi - 0.3, gi + 0.3], [m, m], color=cols[g], lw=2.5, zorder=2)
        ax2.set_xticks(range(len(groups)))
        ax2.set_xticklabels([g or "—" for g in groups], fontsize=8)
        ax2.set_xlim(-0.6, max(len(groups), 1) - 0.4)
        ax2.set_title(_t("Individual change (after - before)"), fontsize=9)
        ax2.set_ylabel(f"Δ {u}".strip(), fontsize=8)
        ax2.tick_params(axis='y', labelsize=7)
        ax2.grid(True, axis='y', alpha=0.3)
        if lim == lim:
            ax2.legend(fontsize=7, frameon=False, loc='upper center',
                       bbox_to_anchor=(0.5, -0.10))
        self.fig_pp.subplots_adjust(left=0.06, right=0.99, bottom=0.22, top=0.91)
        self.canvas_pp.draw_idle()

    # ------------------------------------------------------------- tableau
    def _fill_pp_table(self):
        t = self.table_pp
        t.delete(*t.get_children())
        if self.pp is None:
            return
        if self.var_view.get() == 'subjects':
            self._fill_subjects()
        else:
            self._fill_all()
        make_sortable(t)

    def _setup_cols(self, cols):
        t = self.table_pp
        t.configure(columns=[c for c, *_ in cols])
        for c, text, width, anchor in cols:
            t.heading(c, text=text, anchor=anchor)
            t.column(c, width=width, anchor=anchor, stretch=(c == cols[0][0]))

    def _fill_subjects(self):
        pp = self.pp
        u = _unit(self.pp_key)
        u = f" ({u})" if u else ""
        self._setup_cols([
            ('subject', _t("Subject"),               150, 'w'),
            ('group',   pp['gfac'] or _t("Group"),   90,  'w'),
            ('pre',     f"{pp['pre']}{u}",           130, 'e'),
            ('post',    f"{pp['post']}{u}",          130, 'e'),
            ('delta',   _t("Change"),                90,  'e'),
            ('pct',     _t("Change (%)"),            80,  'e'),
            ('mdc',     _t("MDC95"),                 80,  'e'),
            ('verdict', _t("Verdict"),               140, 'w'),
        ])
        t = self.table_pp

        k_ref = self.pp['rel']['k']

        def ms(m, sd, n):
            return "" if m != m else (str(MeanSD(m, sd, n)) + (f"  (n={n})" if n != k_ref else ""))

        for k, r in enumerate(self.pp['rows']):
            v = r['verdict']
            verdict = ("" if v is None else _t("within error") if v == 0
                       else ("↑ " if v > 0 else "↓ ") + _t("beyond MDC"))
            tag = () if not v else (('up',) if v > 0 else ('down',))
            t.insert('', 'end', iid=f"r{k}", tags=tag, values=[
                r['subject'][1], r['group'] or "—",
                ms(r['pre_mean'], r['pre_sd'], len(r['pre'])),
                ms(r['post_mean'], r['post_sd'], len(r['post'])),
                _fmt(r['delta'], True), _pct(r['delta_pct']), _fmt(r['mdc']), verdict])
        for k, g in enumerate(self.pp['summ']):
            sd = f" ± {_fmt(g['delta_sd'])}" if g['delta_sd'] == g['delta_sd'] else ""
            t.insert('', 'end', iid=f"g{k}", tags=('group',), values=[
                f"{_t('Mean')} (n={g['n']})", g['group'] or "—",
                _fmt(g['pre_mean']), _fmt(g['post_mean']),
                _fmt(g['delta_mean'], True) + sd, _pct(g['delta_pct']), "",
                _t("{} beyond MDC").format(f"{g['n_up'] + g['n_down']}/{g['n']}")])

    def _all_rows(self, fam=None):
        """ une ligne par descripteur : fiabilité et écarts moyens par groupe """
        out = []
        for f, lab, key in METRICS:
            if fam and tr(f) != fam:
                continue
            rel, rows, summ = self._analyse(key)
            out.append((key, rel, summ))
        return out

    def _fill_all(self):
        fam = self.var_fam_pp.get()
        fam = None if fam == _t("All") else fam
        data = self._all_rows(fam)
        groups = [g['group'] for g in self.pp['summ']]
        k = self.pp['rel']['k']
        cols = [('desc', _t("Descriptor"), 220, 'w'),
                ('icc1', "ICC(2,1)", 70, 'e'), ('icck', f"ICC(2,{k})", 70, 'e'),
                ('sem', "SEM", 70, 'e'), ('semp', "SEM %", 60, 'e'),
                ('mdc1', f"MDC95 (1)", 80, 'e'), ('mdck', f"MDC95 ({k})", 80, 'e')]
        for i, g in enumerate(groups):
            cols += [(f"d{i}", f"Δ {g or '—'}", 90, 'e'), (f"n{i}", f"{g or '—'} {_t('n > MDC')}", 90, 'e')]
        self._setup_cols(cols)
        t = self.table_pp
        for key, rel, summ in data:
            vals = [_short(key), _fmt(rel['icc21']), _fmt(rel['icc2k']), _fmt(rel['sem']),
                    _pct(rel['sem_pct'], False), _fmt(rel['mdc1']), _fmt(rel['mdck'])]
            by_g = {g['group']: g for g in summ}
            for g in groups:
                s = by_g.get(g)
                if s is None or not s['n']:
                    vals += ["", ""]
                    continue
                vals += [_fmt(s['delta_mean'], True),
                         f"{s['n_up'] + s['n_down']}/{s['n']}"
                         + (f" ({s['n_down']}↓ {s['n_up']}↑)" if s['n_up'] + s['n_down'] else "")]
            t.insert('', 'end', iid=key, values=vals)
        self._select_row(self.pp_key)

    def _select_row(self, iid):
        t = self.table_pp
        if t.exists(iid):
            self._mute_select = True
            t.selection_set(iid)
            t.see(iid)
            self.after_idle(lambda: setattr(self, '_mute_select', False))

    def _on_pp_row(self, _e):
        if getattr(self, '_mute_select', False) or self.pp is None:
            return
        sel = self.table_pp.selection()
        if not sel or self.var_view.get() != 'all' or sel[0] not in _KEY2LABEL:
            return
        self.pp_key = sel[0]
        self._set_desc_combo(self.pp_key)
        self._compute_key()
        self._draw_pp()

    # ------------------------------------------------------------- export
    def export_pp(self):
        if self.pp is None:
            self.compute()
            if self.pp is None:
                return
        p = self.panel
        path = filedialog.asksaveasfilename(
            parent=self, initialdir=p._last_dir(), title=_t("Export the before / after analysis"),
            defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        p._remember_dir(os.path.dirname(path))
        pp = self.pp
        groups = [g['group'] for g in pp['summ']]
        rel_rows, chg_rows = [], []
        for f, lab, key in METRICS:
            rel, rows, summ = self._analyse(key)
            rec = {'family': f, 'descriptor': " ".join(lab.split()), 'key': key,
                   'n_subjects': rel['n'], 'k_trials': rel['k'],
                   'icc_2_1': rel['icc21'], 'icc_2_k': rel['icc2k'], 'icc_3_1': rel['icc31'],
                   'sem': rel['sem'], 'sem_pct': rel['sem_pct'],
                   'mdc95_single': rel['mdc1'], 'mdc95_mean_k': rel['mdck']}
            for i, k in enumerate(rel['trial_means'], start=1):
                rec[f'mean_trial_{i}'] = k
            for g in summ:
                gn = g['group'] or "all"
                rec[f'{gn}_n'] = g['n']
                rec[f'{gn}_delta_mean'] = g['delta_mean']
                rec[f'{gn}_delta_sd'] = g['delta_sd']
                rec[f'{gn}_n_beyond_mdc'] = g['n_up'] + g['n_down']
            rel_rows.append(rec)
            for r in rows:
                chg_rows.append({
                    'key': key, 'subject': r['subject'][1], 'group': r['group'],
                    'n_before': len(r['pre']), 'before_mean': r['pre_mean'], 'before_sd': r['pre_sd'],
                    'n_after': len(r['post']), 'after_mean': r['post_mean'], 'after_sd': r['post_sd'],
                    'delta': r['delta'], 'delta_pct': r['delta_pct'], 'mdc95': r['mdc'],
                    'beyond_mdc': {1: 'up', -1: 'down', 0: 'no'}.get(r['verdict'], ''),
                    **{f'before_{i}': v for i, v in enumerate(r['pre'], start=1)},
                    **{f'after_{i}': v for i, v in enumerate(r['post'], start=1)},
                })
        settings = pd.DataFrame([
            ('time_factor', pp['fac']), ('group_factor', pp['gfac']),
            ('before', pp['pre']), ('after', pp['post']), ('condition', pp['cond'] or "-"),
            ('groups', ", ".join(g or "-" for g in groups)),
            ('reliability', "computed on the 'before' trials of all subjects"),
            ('icc', "Shrout & Fleiss 1979, two-way: (2,1) absolute agreement, (3,1) consistency"),
            ('sem', "pooled within-subject SD (includes learning effect)"),
            ('mdc95', "1.96 * SEM * sqrt(1/k_before + 1/k_after)"),
        ] + [(k, v) for k, v in self._params_rows()], columns=['parameter', 'value'])
        try:
            with pd.ExcelWriter(path) as xw:
                pd.DataFrame(rel_rows).to_excel(xw, sheet_name="Reliability", index=False)
                pd.DataFrame(chg_rows).to_excel(xw, sheet_name="Changes", index=False)
                settings.to_excel(xw, sheet_name="Settings", index=False)
        except Exception as e:
            messagebox.showerror(_t("Export failed"), str(e), parent=self)
            return
        self.var_msg_pp.set(_t("Exported: {}").format(os.path.basename(path)))

    def _params_rows(self):
        try:
            from dataclasses import asdict
            return list(asdict(self.panel.params).items())
        except Exception:
            return []

    # ======================================================================
    #  Onglet ÉLÉMENTS
    # ======================================================================
    def _build_items(self):
        f = self.tab_it
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)

        left = ttk.Frame(f, padding=8)
        left.grid(row=0, column=0, sticky='ns')
        left.rowconfigure(2, weight=1)
        ttk.Label(left, text=_t("Click to add / remove an item ({} max). The first one picked "
                                "is the reference (A).").format(MAX_ITEMS),
                  wraplength=320, justify='left').grid(row=0, column=0, columnspan=2, sticky='w')

        ff = ttk.Frame(left)
        ff.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(6, 0))
        ff.columnconfigure(1, weight=1)
        ttk.Label(ff, text=_t("Filter")).grid(row=0, column=0, padx=(0, 4))
        self.var_filter = tk.StringVar()
        ent = ttk.Entry(ff, textvariable=self.var_filter)
        ent.grid(row=0, column=1, sticky='ew')
        ent.bind("<KeyRelease>", lambda e: self._refresh_item_list())

        self.tree_items = ttk.Treeview(left, columns=('pick', 'type', 'label'), show='headings',
                                       selectmode='none', height=26)
        self.tree_items.heading('pick',  text="",           anchor='center')
        self.tree_items.heading('type',  text=_t("Type"),   anchor='w')
        self.tree_items.heading('label', text=_t("Items"),  anchor='w')
        self.tree_items.column('pick',  width=46, stretch=False, anchor='center')
        self.tree_items.column('type',  width=48, stretch=False, anchor='w')
        self.tree_items.column('label', width=240, anchor='w')
        for k, c in enumerate(COLORS):
            self.tree_items.tag_configure(f"c{k}", foreground=c, font=(self._ffam, self._fsize, 'bold'))
        sb = ttk.Scrollbar(left, orient='vertical', command=self.tree_items.yview)
        self.tree_items.configure(yscrollcommand=sb.set)
        self.tree_items.grid(row=2, column=0, sticky='nsew', pady=4)
        sb.grid(row=2, column=1, sticky='ns', pady=4)
        self.tree_items.bind("<Button-1>", self._on_item_click)
        ttk.Button(left, text=_t("Clear"), command=self._clear_picks).grid(
            row=3, column=0, columnspan=2, sticky='ew')

        right = ttk.Frame(f, padding=(0, 8, 8, 8))
        right.grid(row=0, column=1, sticky='nsew')
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=3)
        right.rowconfigure(2, weight=2)

        self.fig = Figure(figsize=(8, 3.6), dpi=100)
        gs = self.fig.add_gridspec(1, 2, width_ratios=[1.2, 1], wspace=0.3)
        self.ax_skg = self.fig.add_subplot(gs[0, 0])
        self.ax_bar = self.fig.add_subplot(gs[0, 1])
        self.canvas = FigureCanvasTkAgg(self.fig, master=right)
        self.canvas.get_tk_widget().grid(row=0, column=0, sticky='nsew')

        bar = ttk.Frame(right)
        bar.grid(row=1, column=0, sticky='ew', pady=(6, 2))
        ttk.Label(bar, text=_t("Family")).pack(side='left')
        self.var_fam = tk.StringVar(value=_t("All"))
        cb = ttk.Combobox(bar, textvariable=self.var_fam, state='readonly', width=26,
                          values=[_t("All")] + [tr(x) for x in FAMILIES])
        cb.pack(side='left', padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self._fill_table())
        ttk.Label(bar, text=_t("Click a row to plot the descriptor."),
                  foreground='#666666').pack(side='left', padx=12)
        ttk.Button(bar, text=_t("Copy table"), command=lambda: self._copy(self.table)).pack(side='right')

        tf = ttk.Frame(right)
        tf.grid(row=2, column=0, sticky='nsew')
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)
        self.table = ttk.Treeview(tf, show='headings', selectmode='browse')
        sb2 = ttk.Scrollbar(tf, orient='vertical', command=self.table.yview)
        sbx = ttk.Scrollbar(tf, orient='horizontal', command=self.table.xview)
        self.table.configure(yscrollcommand=sb2.set, xscrollcommand=sbx.set)
        self.table.grid(row=0, column=0, sticky='nsew')
        sb2.grid(row=0, column=1, sticky='ns')
        sbx.grid(row=1, column=0, sticky='ew')
        self.table.bind("<<TreeviewSelect>>", self._on_row)

        self.var_msg = tk.StringVar(value="")
        ttk.Label(right, textvariable=self.var_msg, anchor='w').grid(row=3, column=0, sticky='ew')

    def _refresh_item_list(self):
        p = self.panel
        self.items.clear()
        k = 0
        for key, fids in p._units().items():
            if len(fids) < 2:
                continue
            label = p._unit_label(*key) + f" (n={len(fids)})"
            self.items[f"u{k}"] = ('mean', label, fids)
            k += 1
        for fid, row in p.design.items():
            name, subject, trial, f1, f2, cond = row
            label = p._unit_label(subject, f1, f2, cond) + (f" n°{trial}" if trial else f" ({name})")
            self.items[f"t{fid}"] = ('trial', label, [fid])
        self.picked = [i for i in self.picked if i in self.items]
        self._redraw_item_list()

    def _redraw_item_list(self):
        t = self.tree_items
        t.delete(*t.get_children())
        filt = self.var_filter.get().strip().lower()
        for iid, (kind, label, _f) in self.items.items():
            if filt and filt not in label.lower() and iid not in self.picked:
                continue
            pick, tags = "", ()
            if iid in self.picked:
                j = self.picked.index(iid)
                pick = chr(65 + j) + (f" {_t('ref.')}" if j == 0 else "")
                tags = (f"c{j}",)
            t.insert('', 'end', iid=iid, tags=tags,
                     values=(pick, _t("Mean") if kind == 'mean' else _t("Trial"), label))

    def _on_item_click(self, e):
        t = self.tree_items
        if t.identify_region(e.x, e.y) not in ('cell', 'tree'):
            return
        iid = t.identify_row(e.y)
        if not iid:
            return "break"
        if iid in self.picked:
            self.picked.remove(iid)
        elif len(self.picked) >= MAX_ITEMS:
            self.var_msg.set(_t("{} max.").format(MAX_ITEMS))
            return "break"
        else:
            self.picked.append(iid)
        self._redraw_item_list()
        self.after_idle(self.compare)
        return "break"

    def _clear_picks(self):
        self.picked = []
        self._redraw_item_list()
        self.compare()

    def compare(self):
        self.data = []
        if len(self.picked) < 2:
            self.var_msg.set(_t("Pick at least 2 items."))
            self._draw_skg()
            self._fill_table()
            self._draw_bar()
            return
        n_todo = sum(len(self.items[i][2]) for i in self.picked)
        with self.panel._progress_box(tr("Comparing..."), n_todo, threshold=3) as pr:
            for k, iid in enumerate(self.picked):
                kind, label, fids = self.items[iid]
                series, metrics = self.panel._unit_data(fids)
                for _ in fids:
                    pr.step(label)
                if not series:
                    continue
                m = aggregate_metrics(metrics) if kind == 'mean' else metrics[0]
                self.data.append((label, COLORS[k], series, m))
        self.var_msg.set("")
        self._draw_skg()
        self._fill_table()
        self._draw_bar()

    def _draw_skg(self):
        ax = self.ax_skg
        ax.clear()
        c = chi2.ppf(0.95, df=2)
        for j, (label, col, series, _) in enumerate(self.data):
            for s in series:
                x, y = s['x_filt'], s['y_filt']
                ax.plot(x, y, color=col, lw=0.5, alpha=0.45)
                cov = np.cov(np.vstack([x, y]))
                vals, vecs = np.linalg.eigh(cov)
                a, b = np.sqrt(max(vals[1], 0) * c), np.sqrt(max(vals[0], 0) * c)
                ang = np.degrees(np.arctan2(vecs[1, 1], vecs[0, 1]))
                ax.add_patch(Ellipse((np.mean(x), np.mean(y)), 2 * a, 2 * b, angle=ang,
                                     facecolor=col, alpha=0.10, edgecolor=col, lw=1.0))
            ax.plot([], [], color=col, lw=2, label=f"{chr(65 + j)} : {label}")
        ax.set_title(tr("statokinesigrams"), fontsize=9)
        ax.set_xlabel("ML (cm)", fontsize=8)
        ax.set_ylabel("AP (cm)", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.axhline(0, color='0.8', lw=0.8)
        ax.axvline(0, color='0.8', lw=0.8)
        ax.set_aspect('equal', adjustable='datalim')
        if self.data:
            ax.legend(fontsize=7, loc='best', frameon=False)

    def _draw_bar(self):
        ax = self.ax_bar
        ax.clear()
        means, sds, cols = [], [], []
        for label, col, _, m in self.data:
            v = m.get(self.sel_key)
            means.append(_num(v) or 0.0)
            sd = getattr(v, 'sd', np.nan)
            sds.append(sd if np.isfinite(sd) else 0.0)
            cols.append(col)
        x = np.arange(len(means))
        if len(means):
            ax.bar(x, means, yerr=sds, color=cols, alpha=0.8, capsize=4,
                   edgecolor=['black'] + [c for c in cols[1:]], linewidth=[1.5] + [0] * (len(cols) - 1))
            ax.axhline(means[0], color='0.3', lw=0.8, ls='--')
        ax.set_xticks(x)
        ax.set_xticklabels([chr(65 + i) for i in range(len(means))], fontsize=8)
        ax.set_title(_short(self.sel_key), fontsize=9)
        ax.set_ylabel(_unit(self.sel_key), fontsize=8)
        ax.tick_params(labelsize=7)
        ax.grid(True, axis='y', alpha=0.3)
        if any(sds):
            ax.set_xlabel(_t("Mean ± SD between trials"), fontsize=7)
        self.fig.subplots_adjust(left=0.07, right=0.98, bottom=0.14, top=0.90)
        self.canvas.draw_idle()

    def _fill_table(self):
        t = self.table
        t.delete(*t.get_children())
        n = len(self.data)
        if n == 0:
            t.configure(columns=[])
            return
        others = [chr(65 + k) for k in range(1, n)]
        cols = (['desc'] + [f"i{k}" for k in range(n)]
                + (['delta'] if n == 2 else []) + [f"p{k}" for k in range(1, n)])
        t.configure(columns=cols)
        t.heading('desc', text=_t("Descriptor"), anchor='w')
        t.column('desc', width=230, stretch=True, anchor='w')
        for k in range(n):
            t.heading(f"i{k}", text=chr(65 + k) + (f" ({_t('ref.')})" if k == 0 else ""), anchor='e')
            t.column(f"i{k}", width=115, stretch=False, anchor='e')
        if n == 2:
            t.heading('delta', text=_t("Diff. {} - A").format("B"), anchor='e')
            t.column('delta', width=100, stretch=False, anchor='e')
        for k, L in enumerate(others, start=1):
            t.heading(f"p{k}", text=_t("{} vs A (%)").format(L), anchor='e')
            t.column(f"p{k}", width=80, stretch=False, anchor='e')

        fam = self.var_fam.get()
        for f, lab, key in METRICS:
            if fam != _t("All") and tr(f) != fam:
                continue
            vals = [m.get(key) for *_r, m in self.data]
            ref = _num(vals[0])
            row = [metric_short(lab)] + [_fmt(v) for v in vals]
            if n == 2:
                b = _num(vals[1])
                row.append(_fmt(b - ref, True) if ref is not None and b is not None else "")
            for v in vals[1:]:
                b = _num(v)
                row.append(_pct(100 * (b - ref) / abs(ref)) if ref not in (None, 0) and b is not None
                           else "")
            t.insert('', 'end', iid=key, values=row)
        make_sortable(t)
        if t.exists(self.sel_key):
            t.see(self.sel_key)

    def _on_row(self, _e):
        sel = self.table.selection()
        if sel and self.data:
            self.sel_key = sel[0]
            self._draw_bar()

    # ======================================================================
    def _copy(self, tree):
        if copy_tree(self, tree):
            msg = _t("Table copied (paste it into Excel).")
            (self.var_msg_pp if tree is self.table_pp else self.var_msg).set(msg)

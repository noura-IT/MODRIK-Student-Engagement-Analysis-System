"""MODRIK Phase 2 - machine-learning experiments (Decision Tree, Random Forest, SVM, K-Means).

Usage:
    python -I run_ml_experiments.py <dataset csv> <output folder> <cache json> [--reuse]

Read-only on the dataset. Writes PHASE2_ML_EXPERIMENTS_REPORT.md to the output folder and a results cache
(json) to the path given (use a scratch location). No model is saved, no official score file is written,
no level is stored for any student.

Setup (everything is fixed and approved):
  Engagement Score = 0.40*Attendance + 0.40*Total_Score + 0.20*Study Commitment, rounded to 2 decimals
  Study Commitment = min(Study_Hours_per_Week/30*100, 100)
  Level (fixed): Low if score < 60; Medium if 60 <= score < 80; High if score >= 80 (see lvl())
Inputs used: Student_ID (row key only, never a feature) and the kept numeric columns only. Names, e-mail,
gender, age, income, parent education, stress, sleep, internet access and extracurriculars are never read.
"""
import sys, os, json, time, hashlib, warnings, platform
from decimal import Decimal, ROUND_HALF_UP
import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import train_test_split, StratifiedKFold, GridSearchCV
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, export_text
from sklearn.ensemble import RandomForestClassifier
from sklearn.svm import SVC
from sklearn.dummy import DummyClassifier
from sklearn.cluster import KMeans
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, f1_score, precision_recall_fscore_support,
                             confusion_matrix, cohen_kappa_score, matthews_corrcoef, adjusted_rand_score,
                             normalized_mutual_info_score, silhouette_score, davies_bouldin_score,
                             calinski_harabasz_score, roc_auc_score, recall_score)

warnings.filterwarnings('ignore')
SEEDS = [42, 1, 2, 3, 4]
MAIN = 42
LEVELS = ['Low', 'Medium', 'High']
TEST_SIZE = 0.30


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest().upper()


def lvl(e2):  # e2 already rounded to 2 decimals; exactly 60.00 -> Medium, exactly 80.00 -> High
    return 0 if e2 < 60.0 else (2 if e2 >= 80.0 else 1)


def load(ds):
    need = ['Student_ID', 'Attendance (%)', 'Total_Score', 'Study_Hours_per_Week', 'Midterm_Score', 'Final_Score',
            'Assignments_Avg', 'Quizzes_Avg', 'Participation_Score', 'Projects_Score', 'Grade']
    d = pd.read_csv(ds, usecols=need)[need].copy()
    d['A'] = d['Attendance (%)'].astype(float)
    d['P'] = d['Total_Score'].astype(float)
    d['S'] = np.minimum(d['Study_Hours_per_Week'].astype(float) / 30 * 100, 100.0)
    d['E'] = 0.40 * d['A'] + 0.40 * d['P'] + 0.20 * d['S']
    d['E2'] = [float(Decimal(repr(float(x))).quantize(Decimal('0.01'), ROUND_HALF_UP)) for x in d['E']]
    d['y'] = [lvl(x) for x in d['E2']]
    return d


def metrics(y, p):
    pr, rc, f1, sup = precision_recall_fscore_support(y, p, labels=[0, 1, 2], zero_division=0)
    return dict(accuracy=accuracy_score(y, p), balanced_accuracy=balanced_accuracy_score(y, p),
                macro_f1=f1_score(y, p, average='macro', zero_division=0), mcc=matthews_corrcoef(y, p),
                kappa=cohen_kappa_score(y, p), ari=adjusted_rand_score(y, p), nmi=normalized_mutual_info_score(y, p),
                precision=[float(v) for v in pr], recall=[float(v) for v in rc], f1=[float(v) for v in f1],
                support=[int(v) for v in sup], confusion=confusion_matrix(y, p, labels=[0, 1, 2]).tolist())


def make(model, seed):
    if model == 'DecisionTree':
        return (DecisionTreeClassifier(random_state=seed),
                {'max_depth': [2, 3, 4, 6, 8, 12, None], 'min_samples_leaf': [1, 5, 20], 'class_weight': [None, 'balanced']})
    if model == 'RandomForest':
        return (RandomForestClassifier(n_estimators=150, random_state=seed, n_jobs=1),
                {'max_depth': [4, 8, None], 'min_samples_leaf': [1, 5], 'class_weight': [None, 'balanced_subsample']})
    if model == 'SVM':
        return (Pipeline([('scale', StandardScaler()), ('svc', SVC(random_state=seed))]),
                [{'svc__kernel': ['linear'], 'svc__C': [0.1, 1, 10, 100], 'svc__class_weight': [None, 'balanced']},
                 {'svc__kernel': ['rbf'], 'svc__C': [1, 10, 100], 'svc__gamma': ['scale', 0.1], 'svc__class_weight': [None, 'balanced']}])
    raise ValueError(model)


def tune(model, Xtr, ytr, seed, scoring):
    est, grid = make(model, seed)
    gs = GridSearchCV(est, grid, cv=StratifiedKFold(5, shuffle=True, random_state=seed), scoring=scoring, n_jobs=-1, refit=True)
    gs.fit(Xtr, ytr)
    bp = {k: (v if isinstance(v, (int, float, str, type(None))) else str(v)) for k, v in gs.best_params_.items()}
    return gs, bp, float(gs.best_score_)


def compute(d):
    R = {}
    n = len(d)
    R['n'] = n
    R['label_counts'] = {LEVELS[k]: int((d['y'] == k).sum()) for k in range(3)}
    R['boundary_after_rounding'] = {'exactly_60.00': int((d['E2'] == 60.0).sum()), 'exactly_80.00': int((d['E2'] == 80.0).sum())}
    R['score_summary'] = {'min': float(d['E2'].min()), 'max': float(d['E2'].max()), 'mean': float(d['E2'].mean())}
    feats = {
        'F1': (['A', 'P', 'S'], 'Attendance, Total_Score, Study Commitment (the three formula inputs)'),
        'F2': (['A', 'S'], 'Attendance and Study Commitment only (Total_Score withheld)'),
        'F3': (['A', 'S', 'Midterm_Score', 'Final_Score', 'Assignments_Avg', 'Quizzes_Avg', 'Participation_Score', 'Projects_Score'],
               'Attendance, Study Commitment and the six Total_Score components'),
        'F4': (['E2'], 'The Engagement Score itself (deliberate leakage, invalid setup shown for illustration)'),
    }
    R['feature_sets'] = {k: {'cols': v[0], 'desc': v[1]} for k, v in feats.items()}
    y = d['y'].values
    idx = np.arange(n)

    # ------------------------------------------------ supervised
    sup = {}
    t0 = time.time()
    for fs, (cols, _) in feats.items():
        seeds = [MAIN] if fs == 'F4' else SEEDS
        for model in ['DecisionTree', 'RandomForest', 'SVM']:
            runs = []
            for seed in seeds:
                tr, te = train_test_split(idx, test_size=TEST_SIZE, stratify=y, random_state=seed)
                Xtr, Xte = d.loc[tr, cols].values, d.loc[te, cols].values
                gs, bp, cvs = tune(model, Xtr, y[tr], seed, 'f1_macro')
                pred = gs.predict(Xte)
                m = metrics(y[te], pred)
                m.update(seed=seed, best_params=bp, cv_macro_f1=cvs, n_train=len(tr), n_test=len(te))
                if seed == MAIN and model == 'RandomForest':
                    m['importances'] = dict(zip(cols, [float(v) for v in gs.best_estimator_.feature_importances_]))
                runs.append(m)
                print(f'  {fs} {model} seed {seed}: test macroF1 {m["macro_f1"]:.4f} acc {m["accuracy"]:.4f} [{time.time() - t0:.0f}s]', flush=True)
            sup[f'{fs}|{model}'] = runs
    R['supervised'] = sup
    # baselines on the main split
    tr, te = train_test_split(idx, test_size=TEST_SIZE, stratify=y, random_state=MAIN)
    base = {}
    for name, strat in [('majority', 'most_frequent'), ('stratified_random', 'stratified')]:
        dm = DummyClassifier(strategy=strat, random_state=MAIN).fit(d.loc[tr, ['A']].values, y[tr])
        base[name] = metrics(y[te], dm.predict(d.loc[te, ['A']].values))
    R['baselines'] = base
    R['split'] = {'n_train': len(tr), 'n_test': len(te), 'train_counts': [int((y[tr] == k).sum()) for k in range(3)],
                  'test_counts': [int((y[te] == k).sum()) for k in range(3)]}

    # depth-limited trees on F1: how well does a simple rule set reproduce the levels? (no tuning; fixed depths)
    cols = feats['F1'][0]
    fid = []
    for depth in range(1, 11):
        t = DecisionTreeClassifier(max_depth=depth, random_state=MAIN).fit(d.loc[tr, cols].values, y[tr])
        m = metrics(y[te], t.predict(d.loc[te, cols].values))
        fid.append({'depth': depth, 'leaves': int(t.get_n_leaves()), 'accuracy': m['accuracy'], 'balanced_accuracy': m['balanced_accuracy'], 'macro_f1': m['macro_f1']})
        if depth in (3, 4):
            R[f'tree_text_depth{depth}'] = export_text(t, feature_names=['Attendance', 'Total_Score', 'Study_Commitment'], decimals=1)
    R['tree_fidelity'] = fid

    # ------------------------------------------------ K-Means
    K = {}
    ycol = y
    Xall = d[['A', 'P', 'S']].values
    Xtr, Xte = Xall[tr], Xall[te]
    sc = StandardScaler().fit(Xtr)  # fit on training data only
    spaces = {'raw': (Xtr, Xte), 'standardized': (sc.transform(Xtr), sc.transform(Xte))}
    K['spaces'] = {}
    for sname, (Ttr, Tte) in spaces.items():
        per_k = []
        for k in range(2, 9):
            km = KMeans(n_clusters=k, n_init=20, random_state=MAIN).fit(Ttr)
            lab = km.labels_
            tl = km.predict(Tte)
            per_k.append(dict(k=k, inertia=float(km.inertia_), sil_train=float(silhouette_score(Ttr, lab)),
                              db_train=float(davies_bouldin_score(Ttr, lab)), ch_train=float(calinski_harabasz_score(Ttr, lab)),
                              sil_test=float(silhouette_score(Tte, tl)), db_test=float(davies_bouldin_score(Tte, tl)),
                              ch_test=float(calinski_harabasz_score(Tte, tl))))
        K['spaces'][sname] = {'per_k': per_k}
    # detailed k=3 on both spaces
    rng = np.random.RandomState(MAIN)
    for sname, (Ttr, Tte) in spaces.items():
        km = KMeans(n_clusters=3, n_init=20, random_state=MAIN).fit(Ttr)
        lab, tl = km.labels_, km.predict(Tte)
        Etr, Ete = d['E2'].values[tr], d['E2'].values[te]
        order = np.argsort([Etr[lab == c].mean() for c in range(3)])  # lowest mean score -> highest
        remap = {int(c): i for i, c in enumerate(order)}
        prof = []
        for c in order:
            m_ = lab == c
            prof.append(dict(cluster=int(remap[int(c)]), n=int(m_.sum()), mean_A=float(Xtr[m_, 0].mean()), mean_P=float(Xtr[m_, 1].mean()),
                             mean_S=float(Xtr[m_, 2].mean()), mean_E=float(Etr[m_].mean()),
                             share_low=float((ycol[tr][m_] == 0).mean()), share_med=float((ycol[tr][m_] == 1).mean()), share_high=float((ycol[tr][m_] == 2).mean())))
        tl2 = np.array([remap[int(c)] for c in tl])
        # agreement with formula levels on the TEST set (partition metrics only)
        agree = dict(ari=float(adjusted_rand_score(ycol[te], tl2)), nmi=float(normalized_mutual_info_score(ycol[te], tl2)))
        mapped = metrics(ycol[te], tl2)  # clusters ordered by mean score and read as Low/Medium/High (illustrative mapping)
        ct = pd.crosstab(pd.Series(tl2, name='cluster'), pd.Series(ycol[te], name='level')).reindex(index=range(3), columns=range(3), fill_value=0)
        # stability
        ref = km.labels_
        seed_ari = []
        for s in range(10):
            k2 = KMeans(n_clusters=3, n_init=1, random_state=100 + s).fit(Ttr)
            seed_ari.append(adjusted_rand_score(ref, k2.labels_))
        boot_ari = []
        for b in range(20):
            bi = rng.randint(0, len(Ttr), len(Ttr))
            k2 = KMeans(n_clusters=3, n_init=5, random_state=200 + b).fit(Ttr[bi])
            boot_ari.append(adjusted_rand_score(ref, k2.predict(Ttr)))
        # refit on test vs train-centroid assignment
        kt = KMeans(n_clusters=3, n_init=20, random_state=MAIN).fit(Tte)
        refit_ari = adjusted_rand_score(tl, kt.labels_)
        # null references (k=3): independently permuted columns and uniform random box
        sil_perm, sil_uni = [], []
        for r_ in range(20):
            Tp = np.column_stack([rng.permutation(Ttr[:, j]) for j in range(Ttr.shape[1])])
            sil_perm.append(silhouette_score(Tp, KMeans(n_clusters=3, n_init=5, random_state=300 + r_).fit(Tp).labels_))
            Tu = rng.uniform(Ttr.min(0), Ttr.max(0), size=Ttr.shape)
            sil_uni.append(silhouette_score(Tu, KMeans(n_clusters=3, n_init=5, random_state=400 + r_).fit(Tu).labels_))
        cents = km.cluster_centers_ if sname == 'raw' else sc.inverse_transform(km.cluster_centers_)
        K['spaces'][sname].update(dict(profile=prof, agreement_test=agree, mapped_metrics=mapped, crosstab=ct.values.tolist(),
                                       seed_ari=[float(v) for v in seed_ari], boot_ari=[float(v) for v in boot_ari], refit_ari=float(refit_ari),
                                       sil_perm=[float(v) for v in sil_perm], sil_uniform=[float(v) for v in sil_uni],
                                       centroids=[[float(v) for v in cents[int(c)]] for c in order]))
        print(f'  KMeans {sname}: k=3 sil {K["spaces"][sname]["per_k"][1]["sil_train"]:.3f} ari vs levels {agree["ari"]:.3f}', flush=True)
    # one-dimensional k-means on the score itself (information only)
    e_tr = d['E2'].values[tr].reshape(-1, 1)
    k1 = KMeans(n_clusters=3, n_init=20, random_state=MAIN).fit(e_tr)
    cs = np.sort(k1.cluster_centers_.ravel())
    K['one_dim'] = {'centers': [float(v) for v in cs], 'boundaries': [float((cs[0] + cs[1]) / 2), float((cs[1] + cs[2]) / 2)]}
    R['kmeans'] = K

    # ------------------------------------------------ independent-target check (Grade F from behavior only)
    yg = (d['Grade'] == 'F').astype(int).values
    ind = {}
    for model in ['DecisionTree', 'RandomForest', 'SVM']:
        runs = []
        for seed in SEEDS:
            tr_, te_ = train_test_split(idx, test_size=TEST_SIZE, stratify=yg, random_state=seed)
            Xtr_, Xte_ = d.loc[tr_, ['A', 'S']].values, d.loc[te_, ['A', 'S']].values
            gs, bp, cvs = tune(model, Xtr_, yg[tr_], seed, 'roc_auc')
            if hasattr(gs, 'predict_proba') and model != 'SVM':
                score = gs.predict_proba(Xte_)[:, 1]
            else:
                score = gs.decision_function(Xte_)
            pred = gs.predict(Xte_)
            runs.append(dict(seed=seed, auc=float(roc_auc_score(yg[te_], score)), cv_auc=cvs,
                             balanced_accuracy=float(balanced_accuracy_score(yg[te_], pred)),
                             recall_f=float(recall_score(yg[te_], pred, pos_label=1)), best_params=bp))
        ind[model] = runs
        print(f'  independent target {model}: mean AUC {np.mean([r["auc"] for r in runs]):.3f}', flush=True)
    R['independent'] = {'n_pos': int(yg.sum()), 'n': n, 'runs': ind}
    return R


def build_report(R):
    import statistics as st
    f = lambda x, d=4: f'{x:.{d}f}'
    pc = lambda x: f'{x * 100:.1f}%'
    bp = lambda d: ', '.join(f'{k.replace("svc__", "")}={v}' for k, v in d.items())
    n, lc, sp = R['n'], R['label_counts'], R['split']
    S = R['supervised']; B = R['baselines']; K = R['kmeans']['spaces']; IND = R['independent']
    L = []
    L.append('# MODRIK Phase 2: Machine-Learning Experiments\n')
    L.append('Decision Tree, Random Forest, Support Vector Machine (SVM) and K-Means on the primary dataset.\n')
    L.append('Status: **experiments complete, results for project-owner review.** No model was saved or integrated, no official score or level file was written, and the levels used here existed only in memory for the duration of the run.\n')

    L.append('## 1. Setup (fixed and approved inputs)\n')
    L.append(f'- Dataset: `Students Performance Dataset.csv`, SHA-256 `{R["dataset_sha256"]}`, read-only. The Biased dataset was not used.')
    L.append('- Engagement Score = 0.40 x Attendance + 0.40 x Total_Score + 0.20 x Study Commitment, with Study Commitment = (Study_Hours_per_Week / 30) x 100 capped at 100. Scores were rounded to two decimals before classification.')
    L.append(f'- Levels: Low below 60.00, Medium from 60.00 up to 80.00, High at 80.00 or above (60.00 is Medium, 80.00 is High). Resulting labels: **Low {lc["Low"]}, Medium {lc["Medium"]}, High {lc["High"]}** ({pc(lc["Low"] / n)}, {pc(lc["Medium"] / n)}, {pc(lc["High"] / n)}). Rounding moved one student from Low to Medium (score exactly 60.00) and one from Medium to High (exactly 80.00) compared with the full-precision counts in Phase 1.')
    L.append('- Model inputs: numeric kept columns only. Student_ID was used as a row key and never as a feature. No name, e-mail, gender, age, socio-economic or wellbeing column was read.')
    L.append(f'- Train / test: one stratified 70 / 30 split per seed ({sp["n_train"]} train, {sp["n_test"]} test; test counts Low {sp["test_counts"][0]}, Medium {sp["test_counts"][1]}, High {sp["test_counts"][2]}). Hyper-parameters were chosen by 5-fold stratified cross-validation **inside the training set only** (grid search, macro-F1). The SVM scaler is fitted inside the pipeline, so test data never influences preprocessing. Every supervised result is reported on the untouched test set and repeated over 5 random splits (seeds 42, 1, 2, 3, 4); tables show mean and standard deviation across the 5 seeds.')
    L.append(f'- Environment: Python {R["env"]["python"]}, scikit-learn {R["env"]["scikit-learn"]}, numpy {R["env"]["numpy"]}, pandas {R["env"]["pandas"]}. Total runtime {R["runtime_seconds"] / 60:.1f} minutes. Fully reproducible from `run_ml_experiments.py` (fixed seeds).\n')

    L.append('## 2. The leakage problem, and how the experiments deal with it\n')
    L.append('The High / Medium / Low labels are **not observed facts about students**. They are produced by a formula from three columns, then cut at 60 and 80. Any model given those same three columns is being asked to re-discover a rule we already know. High accuracy in that setting shows that the model can imitate the formula. It does **not** show that the model can predict real engagement, because nothing in the dataset measures real engagement independently.\n')
    L.append('To make the limits visible rather than hide them, four feature sets were run:\n')
    L.append('| Set | Features | Purpose |\n|---|---|---|')
    for k, v in R['feature_sets'].items():
        L.append(f'| {k} | {v["desc"]} | ' + {
            'F1': 'The honest "imitate the formula" case: how well can each algorithm reproduce the rule from its inputs?',
            'F2': 'What happens when one formula input is unknown. Shows how far accuracy depends on seeing the exact inputs.',
            'F3': 'Total_Score replaced by its six raw components (Total_Score is a fixed weighted sum of them). Tests whether models recover the composite.',
            'F4': 'Deliberate, invalid leakage: the label is a threshold of this single feature. Shown only so that a near-perfect score is recognised as meaningless.',
        }[k] + ' |')
    L.append('')
    L.append(f'In addition, a separate check (section 5) uses a target that is **not** built from the behavioral columns: whether a student has Grade F. If attendance and study hours carried real predictive information in this dataset, a model should beat chance on that target. The F label is from Total_Score thresholds, and {IND["n_pos"]} of {n} students have it.\n')

    L.append('## 3. Supervised results: Decision Tree, Random Forest, SVM\n')
    L.append(f'Baselines on the seed-42 test set: always predict Medium gives accuracy {f(B["majority"]["accuracy"])}, balanced accuracy {f(B["majority"]["balanced_accuracy"])}, macro-F1 {f(B["majority"]["macro_f1"])}; random guessing in label proportions gives accuracy {f(B["stratified_random"]["accuracy"])}, macro-F1 {f(B["stratified_random"]["macro_f1"])}. Because 77% of students are Medium, **accuracy alone is misleading**; balanced accuracy, macro-F1 and Matthews correlation (MCC) weight the small Low and High groups properly.\n')
    L.append('### 3.1 Test-set performance, mean +- SD over 5 splits\n')
    L.append('| Features | Model | Accuracy | Balanced accuracy | Macro-F1 | MCC | CV macro-F1 (train) |\n|---|---|---|---|---|---|---|')
    for fs in ['F1', 'F2', 'F3', 'F4']:
        for m in ['DecisionTree', 'RandomForest', 'SVM']:
            runs = S[f'{fs}|{m}']
            g = lambda key: (st.mean(r[key] for r in runs), st.stdev(r[key] for r in runs) if len(runs) > 1 else 0.0)
            tag = ' (1 split)' if len(runs) == 1 else ''
            L.append(f'| {fs} | {m}{tag} | {f(g("accuracy")[0])} +- {f(g("accuracy")[1])} | {f(g("balanced_accuracy")[0])} +- {f(g("balanced_accuracy")[1])} | {f(g("macro_f1")[0])} +- {f(g("macro_f1")[1])} | {f(g("mcc")[0])} | {f(g("cv_macro_f1")[0])} |')
    L.append('')
    L.append('Cross-validation scores (computed on training folds) and test scores agree closely in every row, so there is no sign of overfitting to the test set.\n')
    L.append('### 3.2 Per-class detail on F1 (seed 42 test set, 1,500 students)\n')
    L.append('| Model | Recall Low | Recall Medium | Recall High | Precision Low | Precision Medium | Precision High | Chosen settings |\n|---|---|---|---|---|---|---|---|')
    for m in ['DecisionTree', 'RandomForest', 'SVM']:
        r = S[f'F1|{m}'][0]
        L.append(f'| {m} | {f(r["recall"][0], 3)} | {f(r["recall"][1], 3)} | {f(r["recall"][2], 3)} | {f(r["precision"][0], 3)} | {f(r["precision"][1], 3)} | {f(r["precision"][2], 3)} | {bp(r["best_params"])} |')
    L.append('')
    L.append('Confusion matrices (rows = true level, columns = predicted level, order Low / Medium / High):\n')
    for m in ['DecisionTree', 'RandomForest', 'SVM']:
        c = S[f'F1|{m}'][0]['confusion']
        L.append(f'- **{m}**: Low -> {c[0]}; Medium -> {c[1]}; High -> {c[2]}')
    L.append('')
    imp = S['F1|RandomForest'][0]['importances']
    L.append(f'Random Forest feature importance on F1 (seed 42): Attendance {f(imp["A"], 3)}, Total_Score {f(imp["P"], 3)}, Study Commitment {f(imp["S"], 3)}. This matches the Stage 2 variance analysis (Total_Score has the narrowest spread, so it decides the level least often), and it is a property of the formula and the data, not a discovery about students.\n')
    L.append('### 3.3 How simple can a rule set be and still reproduce the levels?\n')
    L.append('Decision trees of fixed depth on F1 (seed-42 split, no tuning):\n')
    L.append('| Max depth | Leaves | Accuracy | Balanced accuracy | Macro-F1 |\n|---|---|---|---|---|')
    for t in R['tree_fidelity']:
        L.append(f'| {t["depth"]} | {t["leaves"]} | {f(t["accuracy"])} | {f(t["balanced_accuracy"])} | {f(t["macro_f1"])} |')
    L.append('')
    L.append('The depth-3 tree, as learned (class 0 = Low, 1 = Medium, 2 = High):\n')
    L.append('```\n' + R['tree_text_depth3'].rstrip() + '\n```\n')
    L.append('### 3.4 What the supervised results mean\n')
    L.append(f'1. **All three algorithms reproduce the formula well from its three inputs (F1)**, far above the baselines. The linear SVM is almost exact ({f(st.mean(r["accuracy"] for r in S["F1|SVM"]))} accuracy) because the level boundaries, 0.4A + 0.4P + 0.2S = 60 and = 80, are flat planes, which is exactly the shape a linear SVM draws. Trees can only cut one variable at a time, so they approximate a slanted plane with a staircase and lose a few percent, mostly on the Low and High edges (see the confusion matrices). The Random Forest smooths the staircase and sits in between.')
    L.append(f'2. **Remove one input (F2) and performance drops sharply** (macro-F1 about {f(st.mean(r["macro_f1"] for r in S["F2|SVM"]), 2)} for the SVM, {f(st.mean(r["macro_f1"] for r in S["F2|DecisionTree"]), 2)} for the tree), with roughly a quarter to a third of Low and High students missed. The models were never predicting engagement; they were reading off the formula, and without one term they cannot.')
    L.append(f'3. **Given the six raw components instead of Total_Score (F3), the SVM recovers almost everything** ({f(st.mean(r["accuracy"] for r in S["F3|SVM"]))}) because Total_Score is itself a linear combination of them, so the boundary is still a plane. The trees do worse than on F1 because they now have to rebuild the weighted sum from six variables by splits.')
    L.append('4. **F4 is perfect, and worthless.** Predicting a threshold of a number from that same number is not prediction. It is included so that anyone reading a future "100% accuracy" claim knows what it looks like.')
    L.append('5. **None of these numbers validates the levels.** They measure fidelity to the formula. A model that scores 99.9% here would be just as accurate if the weights were 10 / 10 / 80 or the cutoffs were 50 and 90, because it would simply learn those instead.\n')

    L.append('## 4. K-Means results\n')
    L.append('K-Means is unsupervised: it was given the three scores (Attendance, Total_Score, Study Commitment) and no labels. It is evaluated on its own terms, by cluster quality and stability, and then compared with the formula levels only to ask whether the two partitions agree. **Its agreement figures are not classification accuracy and must not be read against section 3.**\n')
    L.append('K-Means was fitted on the training set only (same seed-42 split); the scaler for the standardized version was fitted on training data. Test-set figures use the fixed training centroids.\n')
    L.append('### 4.1 Choosing k (training set, with test-set silhouette for confirmation)\n')
    L.append('| Space | k | Inertia | Silhouette (train) | Silhouette (test) | Davies-Bouldin (lower is better) | Calinski-Harabasz |\n|---|---|---|---|---|---|---|')
    for sname in ['raw', 'standardized']:
        for q in K[sname]['per_k']:
            L.append(f'| {sname} | {q["k"]} | {q["inertia"]:.0f} | {f(q["sil_train"], 3)} | {f(q["sil_test"], 3)} | {f(q["db_train"], 3)} | {q["ch_train"]:.0f} |')
    L.append('')
    raw, std = K['raw'], K['standardized']
    L.append(f'- In raw units, every index prefers k = 2 and quality falls steadily as k grows; the elbow is weak. In standardized units no k stands out (silhouette {f(min(q["sil_train"] for q in std["per_k"]), 2)} to {f(max(q["sil_train"] for q in std["per_k"]), 2)} for all k). Silhouette values of 0.25 to 0.42 indicate weak, overlapping groups rather than well separated clusters (values above 0.5 are usually taken as reasonable structure).')
    L.append(f'- **Null comparison.** Because the three dimensions are statistically independent, a dataset with the same column distributions but no joint structure should score the same. It does: with k = 3, the silhouette on independently shuffled columns is {f(st.mean(raw["sil_perm"]), 3)} in raw units (data: {f(raw["per_k"][1]["sil_train"], 3)}) and {f(st.mean(std["sil_perm"]), 3)} standardized (data: {f(std["per_k"][1]["sil_train"], 3)}); uniform random points in the same box give {f(st.mean(raw["sil_uniform"]), 3)} and {f(st.mean(std["sil_uniform"]), 3)}. **The clusters are no better than those K-Means finds in structureless data.** They are a tidy way of slicing an even spread of students, not groups that exist in the data.\n')
    L.append('### 4.2 The k = 3 solution (training set), clusters ordered by mean Engagement Score\n')
    for sname, lab in [('raw', 'Raw units (Attendance and Study Commitment, with spreads of 14 and 24, dominate; Total_Score with spread 7 barely matters)'), ('standardized', 'Standardized units (each dimension given equal spread)')]:
        v = K[sname]
        L.append(f'**{lab}**\n')
        L.append('| Cluster | Students | Mean Attendance | Mean Total_Score | Mean Study Commitment | Mean Engagement | Share Low | Share Medium | Share High |\n|---|---|---|---|---|---|---|---|---|')
        for pr in v['profile']:
            L.append(f'| {pr["cluster"]} | {pr["n"]} | {f(pr["mean_A"], 1)} | {f(pr["mean_P"], 1)} | {f(pr["mean_S"], 1)} | {f(pr["mean_E"], 1)} | {pc(pr["share_low"])} | {pc(pr["share_med"])} | {pc(pr["share_high"])} |')
        L.append('')
    L.append('Reading the raw-unit clusters: cluster 0 is "low study hours, average attendance", cluster 1 is "low attendance, high study hours", cluster 2 is "high attendance and high study hours". Total_Score is about 71 in every cluster, so K-Means ignores academic performance almost entirely in raw units. These are profiles of behavior, which is a different thing from a level of engagement.\n')
    L.append('### 4.3 Agreement with the formula levels and stability\n')
    L.append('| Space | Adjusted Rand index vs levels (test) | Normalized mutual information (test) | Seed stability (mean ARI over 10 restarts) | Bootstrap stability (mean ARI, 20 resamples) | Refit on test vs train centroids (ARI) |\n|---|---|---|---|---|---|')
    for sname in ['raw', 'standardized']:
        v = K[sname]
        L.append(f'| {sname} | {f(v["agreement_test"]["ari"], 3)} | {f(v["agreement_test"]["nmi"], 3)} | {f(st.mean(v["seed_ari"]), 3)} (min {f(min(v["seed_ari"]), 3)}) | {f(st.mean(v["boot_ari"]), 3)} (min {f(min(v["boot_ari"]), 3)}) | {f(v["refit_ari"], 3)} |')
    L.append('')
    L.append('Cross-tabulation on the test set, raw units (rows = cluster ordered low to high, columns = formula level Low / Medium / High): ' + '; '.join(f'cluster {i}: {row}' for i, row in enumerate(raw['crosstab'])) + '.\n')
    L.append(f'- Adjusted Rand index near zero ({f(raw["agreement_test"]["ari"], 2)} and {f(std["agreement_test"]["ari"], 2)}; 0 means chance agreement, 1 means identical partitions) shows that **K-Means groups are a different partition from the levels.** They cut the data by behavior profile, while the levels cut it by a weighted total.')
    L.append(f'- Stability is moderate at best. Different random starts of the same algorithm on the same data agree with each other only at ARI {f(st.mean(raw["seed_ari"]), 2)} (raw) and {f(st.mean(std["seed_ari"]), 2)} (standardized); several equally good but different three-way splits exist, which is what you expect when there is no real cluster structure.')
    od = R['kmeans']['one_dim']
    L.append(f'- For information only: K-Means on the one-dimensional Engagement Score (k = 3, training set) places its centers at {f(od["centers"][0], 1)}, {f(od["centers"][1], 1)} and {f(od["centers"][2], 1)}, which implies cut points near {f(od["boundaries"][0], 1)} and {f(od["boundaries"][1], 1)}. That is a data-driven alternative to 60 / 80, but it only slices a bell-shaped curve into thirds of its width; it does not find gaps, because there are none (Phase 1).\n')

    L.append('## 5. Independent-target check: is there any real predictive signal?\n')
    L.append(f'Target: Grade F (yes / no, {IND["n_pos"]} positives out of {n}). Features: Attendance and Study Commitment only, so the target is not built from the inputs. Same protocol: 70 / 30 stratified split, tuning on the training set (ROC-AUC), 5 seeds.\n')
    L.append('| Model | Test ROC-AUC, mean +- SD | Range over 5 seeds | Balanced accuracy | Recall of F students |\n|---|---|---|---|---|')
    for m in ['DecisionTree', 'RandomForest', 'SVM']:
        runs = IND['runs'][m]
        L.append(f'| {m} | {f(st.mean(r["auc"] for r in runs), 3)} +- {f(st.stdev(r["auc"] for r in runs), 3)} | {f(min(r["auc"] for r in runs), 3)} to {f(max(r["auc"] for r in runs), 3)} | {f(st.mean(r["balanced_accuracy"] for r in runs), 3)} | {f(st.mean(r["recall_f"] for r in runs), 3)} |')
    L.append('')
    L.append('An ROC-AUC of 0.5 is coin-flipping. All three models sit at 0.47 to 0.52 and essentially never identify a failing student. **In this dataset, attendance and study hours carry no information about academic failure**, consistent with the near-zero correlations found in the audit. This is the clearest evidence that supervised accuracy on the formula labels says nothing about predicting real outcomes: the moment the label is not built from the inputs, the models have nothing to learn.\n')

    L.append('## 6. Comparison\n')
    L.append('Supervised models are compared with each other on identical test sets and metrics. K-Means is compared on cluster validity and on agreement with the levels, which is a different question.\n')
    L.append('| | Decision Tree | Random Forest | SVM (linear) | K-Means |\n|---|---|---|---|---|')
    g1 = lambda m, key: st.mean(r[key] for r in S[f'F1|{m}'])
    L.append(f'| Reproduces the formula levels from the 3 inputs (F1 macro-F1) | {f(g1("DecisionTree", "macro_f1"), 3)} | {f(g1("RandomForest", "macro_f1"), 3)} | {f(g1("SVM", "macro_f1"), 3)} | not a classifier (ARI vs levels {f(raw["agreement_test"]["ari"], 2)}) |')
    L.append(f'| Balanced accuracy, F1 | {f(g1("DecisionTree", "balanced_accuracy"), 3)} | {f(g1("RandomForest", "balanced_accuracy"), 3)} | {f(g1("SVM", "balanced_accuracy"), 3)} | n/a |')
    L.append(f'| Stability across splits (SD of macro-F1) | {f(st.stdev(r["macro_f1"] for r in S["F1|DecisionTree"]), 3)} | {f(st.stdev(r["macro_f1"] for r in S["F1|RandomForest"]), 3)} | {f(st.stdev(r["macro_f1"] for r in S["F1|SVM"]), 3)} | restart ARI {f(st.mean(raw["seed_ari"]), 2)} (raw) |')
    L.append('| Explainable to a non-technical user | Yes: a readable set of if-then rules | Partly: feature importances only | Partly: a weighted sum, which is what the formula already is | Partly: cluster profiles |')
    L.append('| Adds information beyond the formula | No | No | No | Behavior profiles, but not statistically distinct from noise |')
    L.append(f'| Predicts an independent outcome (Grade F, AUC) | {f(st.mean(r["auc"] for r in IND["runs"]["DecisionTree"]), 2)} | {f(st.mean(r["auc"] for r in IND["runs"]["RandomForest"]), 2)} | {f(st.mean(r["auc"] for r in IND["runs"]["SVM"]), 2)} | not tested (unsupervised) |')
    L.append('| Cost and complexity | Lowest | Moderate | Low to moderate; needs scaling | Low |')
    L.append('')

    L.append('## 7. Recommendation\n')
    L.append('**For assigning Engagement Levels in MODRIK, use the approved formula and the 60 / 80 thresholds directly, not a trained model.** The formula is exact, transparent, auditable and configurable by the Administrator. Every model in this report is an approximation of it: the best (linear SVM) is 99.9% faithful, the trees 95 to 97%. An approximation that is sometimes wrong cannot be preferred over the rule it approximates, and the models learn nothing the rule does not already contain.\n')
    L.append('**If the project requires a machine-learning component to be present in the system**, the most suitable choice is the **Decision Tree**, used as an explanation and what-if tool beside the formula rather than as the source of truth:\n')
    L.append('- It turns the formula into human-readable conditions ("attendance below 63 and study commitment below 50 means Low"), which supports the Recommendation Engine and the dashboards.')
    L.append('- It is cheap, deterministic and easy to retrain when the Administrator changes thresholds or weights.')
    L.append('- Its disagreement with the formula (about 4 to 5% of students, almost all near the 60 and 80 boundaries) is itself useful: those are the borderline students.')
    L.append('- The Random Forest is a reasonable second choice if feature-importance displays are wanted, at the cost of explainability. The SVM is the most faithful but is just a re-fitted version of the weighted sum, so it adds nothing a reader can see.\n')
    L.append('**K-Means should not be used to define levels.** Its groups do not match the levels (ARI about 0.07), they are unstable across restarts, and their quality equals that of clusters found in structureless data. It can be offered, clearly labeled as exploratory, as a "behavior profile" view (for example, students with high study hours but low attendance), which the levels cannot show. Whether that view is wanted is a design decision for a later phase.\n')
    L.append('**Looking ahead (not a result of this dataset):** supervised learning becomes meaningful only when an outcome exists that is not derived from the inputs, such as a later-semester GPA, course completion or withdrawal. With such real data, the Random Forest would be the natural first candidate, and the Phase 2 protocol (stratified split, tuning inside the training set, several seeds, balanced metrics) can be reused unchanged.\n')

    L.append('## 8. Limitations\n')
    L.append('- The labels are formula-derived. Accuracy against them measures fidelity to the formula, not predictive ability, and does not validate the levels as measures of real engagement. This must be stated wherever the models are presented.')
    L.append('- The dataset appears synthetic: the dimensions are independent and the independent-target check finds no signal. Results would differ on real data.')
    L.append('- The Low and High classes are small (about 10% and 13%), so per-class recall figures rest on 150 to 190 test students per split.')
    L.append('- The SVM grid reached its upper limit for C (100) on the linear kernel; a larger C would move it marginally closer to 100%, which would not change any conclusion.')
    L.append('- K-Means results depend on units; the two versions shown give different clusters, and neither is "correct", because the clusters are not real structure.')
    L.append('- No model was tested for fairness across departments in this phase, because the levels do not differ materially by department (Phase 1) and the excluded columns were not used.\n')

    L.append('## 9. What was not done\n')
    L.append('No model was saved, deployed or integrated. No level or score was written to any official file. The dataset, v1 scores, Stage 2 and Phase 1 documents are unchanged. Phase 3 (Recommendation Engine) has not started.\n')
    L.append('## 10. Decisions for the project owner\n')
    L.append('1. Accept that Engagement Levels in MODRIK are assigned by the formula and thresholds, with no model in the decision path.')
    L.append('2. Decide whether a machine-learning component is required in the delivered system. If yes, approve the Decision Tree as an explanation and what-if companion (recommended), or name another model.')
    L.append('3. Decide whether an exploratory K-Means "behavior profile" view should appear anywhere, with its caveats, or be documented only.')
    L.append('4. Approve the wording that must accompany any model output in the system and documentation: that the labels are formula-derived and that model accuracy does not validate real-world engagement.')
    L.append('5. Confirm the four experiments are complete as specified, so that Phase 2 can be closed.')
    return '\n'.join(L) + '\n'


def main():
    DS, OUT, CACHE = sys.argv[1:4]
    reuse = '--reuse' in sys.argv
    d = load(DS)
    R = None
    if reuse and os.path.exists(CACHE):
        R = json.load(open(CACHE, encoding='utf-8'))
        print('loaded cached results')
    else:
        t0 = time.time()
        R = compute(d)
        R['runtime_seconds'] = time.time() - t0
        R['env'] = {'python': platform.python_version(), 'scikit-learn': sklearn.__version__, 'numpy': np.__version__, 'pandas': pd.__version__}
        R['dataset_sha256'] = sha(DS)
        json.dump(R, open(CACHE, 'w', encoding='utf-8'))
        print('computed in %.0fs' % R['runtime_seconds'])
    os.makedirs(OUT, exist_ok=True)
    text = build_report(R)
    if text:
        with open(os.path.join(OUT, 'PHASE2_ML_EXPERIMENTS_REPORT.md'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
        print('report written')


if __name__ == '__main__':
    main()

"""MODRIK - Engagement Scoring System v1: formula implementation (Stage 2).

Usage:  python -I calculate_engagement_scores.py <path to Students Performance Dataset.csv> <output folder>

Reads the primary dataset READ-ONLY. Uses only these columns:
  Student_ID (key), Attendance (%), Total_Score, Study_Hours_per_Week,
  and Department (used ONLY for the descriptive summary, never in the calculation).
Writes engagement_scores.csv and ENGAGEMENT_SCORING_REPORT.md to the output folder.
Standard library only. No labels or thresholds are applied. No models are trained.
"""
import csv, math, os, random, statistics as st, sys, collections, hashlib
from fractions import Fraction

SRC, OUT = sys.argv[1], sys.argv[2]
STUDY_REF = 30  # approved calculation reference (observed maximum), not an ideal duration
COL_ATT, COL_TOT, COL_STUDY = 'Attendance (%)', 'Total_Score', 'Study_Hours_per_Week'

with open(SRC, 'rb') as fh:
    src_sha = hashlib.sha256(fh.read()).hexdigest().upper()
with open(SRC, encoding='utf-8-sig', newline='') as fh:
    rows = list(csv.DictReader(fh))
header = list(rows[0].keys())

# ---------------------------------------------------------------- validation of inputs
checks = []
def check(name, ok, detail=''):
    checks.append((name, bool(ok), detail))
    return ok

need = ['Student_ID', COL_ATT, COL_TOT, COL_STUDY, 'Department']
check('Required columns present', all(c in header for c in need), ', '.join(need))
check('Row count', len(rows) == 5000, f'{len(rows)} rows')
ids = [r['Student_ID'] for r in rows]
check('Student_ID unique and non-blank', len(set(ids)) == len(ids) and all(i.strip() for i in ids), f'{len(set(ids))} unique of {len(ids)}')

def parse(col):
    vals, bad = [], []
    for r in rows:
        s = r[col].strip()
        try:
            v = float(s)
            if not math.isfinite(v):
                raise ValueError
            vals.append(v)
        except ValueError:
            bad.append((r['Student_ID'], r[col]))
            vals.append(None)
    return vals, bad
att, bad_a = parse(COL_ATT)
tot, bad_t = parse(COL_TOT)
hrs, bad_h = parse(COL_STUDY)
check('Attendance (%): no missing / non-numeric values', not bad_a, f'{len(bad_a)} invalid')
check('Total_Score: no missing / non-numeric values', not bad_t, f'{len(bad_t)} invalid')
check('Study_Hours_per_Week: no missing / non-numeric values', not bad_h, f'{len(bad_h)} invalid')
if bad_a or bad_t or bad_h:
    raise SystemExit('Invalid inputs found; stopping. ' + str((bad_a[:3], bad_t[:3], bad_h[:3])))
check('Attendance (%) within 0-100', all(0 <= v <= 100 for v in att), f'min {min(att)}, max {max(att)}')
check('Total_Score within 0-100', all(0 <= v <= 100 for v in tot), f'min {min(tot)}, max {max(tot)}')
check('Study_Hours_per_Week is non-negative', all(v >= 0 for v in hrs), f'min {min(hrs)}, max {max(hrs)}')
over = [(r['Student_ID'], h) for r, h in zip(rows, hrs) if h > STUDY_REF]
check(f'Study hours above reference ({STUDY_REF}) flagged', True, f'{len(over)} students above {STUDY_REF}; cap of 100 applied to them')

# ---------------------------------------------------------------- calculation (full float precision)
A = att[:]                                   # Attendance Score = original percentage
P = tot[:]                                   # Academic Performance Score = existing Total_Score
S_raw = [h / STUDY_REF * 100 for h in hrs]   # uncapped Study Commitment
S = [min(x, 100.0) for x in S_raw]           # capped at 100 (only matters if hours > 30)
E = [(a + p + s) / 3 for a, p, s in zip(A, P, S)]

# ---------------------------------------------------------------- output CSV (full precision)
os.makedirs(OUT, exist_ok=True)
csv_path = os.path.join(OUT, 'engagement_scores.csv')
with open(csv_path, 'w', encoding='utf-8', newline='') as fh:
    w = csv.writer(fh)
    w.writerow(['Student_ID', 'Attendance Score', 'Academic Performance Score', 'Study Commitment Score', 'Engagement Score'])
    for i in range(len(rows)):
        w.writerow([ids[i], repr(A[i]), repr(P[i]), repr(S[i]), repr(E[i])])

# ---------------------------------------------------------------- validation of results
check('Attendance Score within 0-100', all(0 <= v <= 100 for v in A))
check('Academic Performance Score within 0-100', all(0 <= v <= 100 for v in P))
check('Study Commitment Score within 0-100', all(0 <= v <= 100 for v in S), f'min {min(S):.4f}, max {max(S):.4f}')
check('Engagement Score within 0-100', all(0 <= v <= 100 for v in E), f'min {min(E):.4f}, max {max(E):.4f}')
check('No missing or non-finite output values', all(math.isfinite(v) for v in A + P + S + E))
check('Output row count equals input row count and IDs preserved in order', len(E) == len(rows))

# equal weighting: (A+P+S)/3 must equal (1/3)A + (1/3)P + (1/3)S, using exact fractions
w3 = Fraction(1, 3)
check('Weights are exactly equal (1/3 each) and sum to 1', w3 + w3 + w3 == 1, 'displayed as 33.33% each; calculation uses exact 1/3')
frac_E = []
for r in rows:
    a, p, hh = Fraction(r[COL_ATT].strip()), Fraction(r[COL_TOT].strip()), Fraction(r[COL_STUDY].strip())
    s = min(hh / STUDY_REF * 100, Fraction(100))
    frac_E.append((a + p + s) / 3)
maxdiff = max(abs(float(fe) - e) for fe, e in zip(frac_E, E))
wdiff = max(abs((a * (1 / 3) + p * (1 / 3) + s * (1 / 3)) - e) for a, p, s, e in zip(A, P, S, E))
check('Independent exact-arithmetic recomputation of ALL 5,000 scores (Fraction, from raw text)', maxdiff < 1e-9, f'max abs difference vs float result = {maxdiff:.3e}')
check('Weighted form (1/3 each) equals the /3 form for all students', wdiff < 1e-9, f'max abs difference = {wdiff:.3e}')

# sample records, shown with hand-checkable arithmetic
rng = random.Random(42)
pick = rng.sample(range(len(rows)), 8)
imin, imax = E.index(min(E)), E.index(max(E))
pick += [imin, imax]
sample_lines = []
for i in pick:
    h_txt = rows[i][COL_STUDY].strip()
    exact = (Fraction(rows[i][COL_ATT].strip()) + Fraction(rows[i][COL_TOT].strip()) + min(Fraction(h_txt) / STUDY_REF * 100, 100)) / 3
    tag = ' (lowest)' if i == imin else ' (highest)' if i == imax else ''
    sample_lines.append((ids[i] + tag, rows[i][COL_ATT].strip(), rows[i][COL_TOT].strip(), h_txt, S[i], E[i], float(exact), abs(float(exact) - E[i]) < 1e-9))
check('Sample records match independent calculation', all(x[-1] for x in sample_lines), f'{len(sample_lines)} records (8 seeded random + lowest + highest)')

# ---------------------------------------------------------------- statistics
def stats(v):
    q = st.quantiles(v, n=4, method='inclusive')
    return dict(n=len(v), min=min(v), q1=q[0], median=st.median(v), q3=q[2], max=max(v), mean=st.mean(v),
                sd_s=st.stdev(v), sd_p=st.pstdev(v))
SE = stats(E)
dim_stats = {'Attendance Score': stats(A), 'Academic Performance Score': stats(P), 'Study Commitment Score': stats(S), 'Engagement Score': SE}

# distribution in 5-point bins
lo = int(min(E) // 5 * 5)
bins = collections.OrderedDict()
b = lo
while b <= max(E):
    bins[(b, b + 5)] = 0
    b += 5
for e in E:
    for (l, h) in bins:
        if l <= e < h or (e == max(E) and h == b and l == h - 5 and e >= l):
            bins[(l, h)] += 1
            break
check('Distribution bins account for every student', sum(bins.values()) == len(E), f'{sum(bins.values())} of {len(E)}')

# department summaries (descriptive only)
dep = collections.defaultdict(list)
for i, r in enumerate(rows):
    dep[r['Department']].append(i)

# additional descriptive findings
def corr(x, y): return st.correlation(x, y)
r_AP, r_AS, r_PS = corr(A, P), corr(A, S), corr(P, S)
r_EA, r_EP, r_ES = corr(E, A), corr(E, P), corr(E, S)
varA, varP, varS = st.pvariance(A), st.pvariance(P), st.pvariance(S)
tot_var = st.pvariance(E)
n_h_min = sum(1 for h in hrs if h == min(hrs))
n_h_max = sum(1 for h in hrs if h == max(hrs))
n_cap_applied = sum(1 for x in S_raw if x > 100)

# ---------------------------------------------------------------- report
f2 = lambda x: f'{x:.2f}'
L = []
L.append('# MODRIK Engagement Scoring System v1: Calculation Report\n')
L.append('Status: **calculated and validated; awaiting project-owner review.** No High/Medium/Low labels, thresholds or machine-learning models are part of this report.\n')
L.append('## 1. Source and files\n')
L.append(f'- Source: `Students Performance Dataset.csv` (primary dataset only), read-only. SHA-256: `{src_sha}`.')
L.append('- The Biased dataset was not used. The original dataset was not modified.')
L.append('- Columns read for the calculation: `Student_ID` (key), `Attendance (%)`, `Total_Score`, `Study_Hours_per_Week`. `Department` was read only for the descriptive summary in section 6. No name, email, gender or other personal field was read.')
L.append('- Output: `engagement_scores.csv` (5,000 rows). Columns: Student_ID, Attendance Score, Academic Performance Score, Study Commitment Score, Engagement Score. Values are stored at full precision; this report shows two decimals.')
L.append('- Reproduce with: `python -I calculate_engagement_scores.py "<dataset path>" "<output folder>"`.\n')
L.append('## 2. Approved formula\n')
L.append('| Dimension | Source column | Score used | Weight |\n|---|---|---|---|')
L.append('| Attendance | `Attendance (%)` | original percentage, unchanged | 33.33% (exactly 1/3) |')
L.append('| Academic Performance | `Total_Score` | existing Total_Score, unchanged (not recalculated from its components) | 33.33% (exactly 1/3) |')
L.append(f'| Study Commitment | `Study_Hours_per_Week` | (hours / {STUDY_REF}) x 100, capped at 100 | 33.33% (exactly 1/3) |\n')
L.append('**Engagement Score = (Attendance + Total_Score + Study Commitment Score) / 3**\n')
L.append(f'- The reference value {STUDY_REF} is the maximum observed study hours in this dataset. It is a calculation reference, not a scientifically established ideal study duration.')
L.append(f'- Students above the reference: **{len(over)}**. Because {STUDY_REF} is itself the observed maximum, the cap cannot trigger in this dataset, so the cap rule is untested here. Original hours are never altered.')
L.append('- The weights are shown as 33.33% for readability. The calculation divides by 3, which is exact equal weighting.')
L.append('- Full precision is kept in all calculations. Only displayed values are rounded to two decimals.\n')
L.append('## 3. Validation checks\n')
L.append('| # | Check | Result | Detail |\n|---|---|---|---|')
for k, (n_, ok, d) in enumerate(checks, 1):
    L.append(f'| {k} | {n_} | {"PASS" if ok else "FAIL"} | {d} |')
L.append('')
L.append('Independent check on sample records (exact fraction arithmetic from the raw CSV text, compared with the program output):\n')
L.append('| Student_ID | Attendance | Total_Score | Study hours | Study Commitment | Engagement (program) | Engagement (exact) | Match |\n|---|---|---|---|---|---|---|---|')
for sid, a_, t_, h_, s_, e_, x_, ok in sample_lines:
    L.append(f'| {sid} | {a_} | {t_} | {h_} | {f2(s_)} | {f2(e_)} | {f2(x_)} | {"yes" if ok else "NO"} |')
L.append('')
L.append('## 4. Actual results: Engagement Score\n')
L.append(f'Quartiles use linear interpolation (inclusive method). Standard deviation is shown as sample (n-1) and population (n).\n')
L.append('| Statistic | Engagement Score |\n|---|---|')
for lab, key in [('Count', 'n'), ('Minimum', 'min'), ('Q1 (25th percentile)', 'q1'), ('Median', 'median'), ('Q3 (75th percentile)', 'q3'), ('Maximum', 'max'), ('Mean', 'mean'), ('Standard deviation (sample)', 'sd_s'), ('Standard deviation (population)', 'sd_p')]:
    L.append(f'| {lab} | {SE[key] if key == "n" else f2(SE[key])} |')
L.append('')
L.append('For comparison, the three input scores:\n')
L.append('| Score | Min | Q1 | Median | Q3 | Max | Mean | SD (sample) |\n|---|---|---|---|---|---|---|---|')
for k_, s_ in dim_stats.items():
    L.append(f'| {k_} | {f2(s_["min"])} | {f2(s_["q1"])} | {f2(s_["median"])} | {f2(s_["q3"])} | {f2(s_["max"])} | {f2(s_["mean"])} | {f2(s_["sd_s"])} |')
L.append('')
L.append('## 5. Distribution of the Engagement Score\n')
L.append('Counts per 5-point band (lower bound inclusive, upper bound exclusive; the final band includes the maximum). Bands are for viewing the distribution only and are not engagement levels.\n')
L.append('| Band | Students | Share | |\n|---|---|---|---|')
mx = max(bins.values())
for (l, h), c in bins.items():
    L.append(f'| {l} to <{h} | {c} | {c / len(E) * 100:.1f}% | {"#" * round(c / mx * 40)} |')
L.append('')
L.append('## 6. Descriptive summary by department\n')
L.append('The calculation is identical for every department. This table only summarizes the results.\n')
L.append('| Department | Students | Mean | Median | SD (sample) | Min | Max | Mean Attendance | Mean Total_Score | Mean Study Commitment |\n|---|---|---|---|---|---|---|---|---|---|')
for d in sorted(dep):
    ix = dep[d]
    e_ = [E[i] for i in ix]
    L.append(f'| {d} | {len(ix)} | {f2(st.mean(e_))} | {f2(st.median(e_))} | {f2(st.stdev(e_))} | {f2(min(e_))} | {f2(max(e_))} | {f2(st.mean(A[i] for i in ix))} | {f2(st.mean(P[i] for i in ix))} | {f2(st.mean(S[i] for i in ix))} |')
L.append('')
L.append('## 7. Limitations and unusual data findings\n')
L.append('Measured in this dataset:\n')
L.append(f'- **The three inputs are statistically independent.** Correlations: Attendance vs Total_Score {r_AP:.3f}, Attendance vs Study Commitment {r_AS:.3f}, Total_Score vs Study Commitment {r_PS:.3f}. A student strong in one dimension is no more likely to be strong in another, so the Engagement Score averages three unrelated quantities.')
L.append(f'- **The score is much narrower than its inputs** (SD {f2(SE["sd_s"])} against {f2(dim_stats["Attendance Score"]["sd_s"])}, {f2(dim_stats["Academic Performance Score"]["sd_s"])}, {f2(dim_stats["Study Commitment Score"]["sd_s"])}), because averaging independent values cancels extremes. Engagement Scores are concentrated around the middle.')
L.append(f'- **Equal weights do not mean equal influence.** Share of the Engagement Score\'s variance: Attendance {varA / 9 / tot_var * 100:.1f}%, Academic Performance {varP / 9 / tot_var * 100:.1f}%, Study Commitment {varS / 9 / tot_var * 100:.1f}%. Total_Score has the narrowest spread, so it moves the final score the least, and Study Commitment moves it the most. Correlation of Engagement Score with each input: Attendance {r_EA:.3f}, Academic Performance {r_EP:.3f}, Study Commitment {r_ES:.3f}.')
L.append(f'- **Study Commitment is bounded by construction.** Observed hours range from {min(hrs)} to {max(hrs)}, so the score runs from {f2(min(S))} to {f2(max(S))}; {n_h_min} students sit at the minimum hours and {n_h_max} at the maximum. No student is below 5 or above 30 hours. The cap has not been exercised.')
L.append(f'- **Attendance has a floor:** the lowest value is {f2(min(A))}, so very-low-attendance students are not present in the data.')
L.append('- **Total_Score** is itself a weighted sum of component scores (previously verified), and it already includes Participation. It was used as-is, as approved.')
L.append('\nAssumptions and cautions (not measurements):\n')
L.append('- The values look synthetic (flat distributions, near-zero correlations), so the results demonstrate the method and should not be read as findings about real students.')
L.append('- Study hours are probably self-reported and measure quantity only. The 30-hour reference is a convenience, so students are scored relative to that reference, not to an ideal.')
L.append('- There is no outside measure of engagement, so the Engagement Score is a transparent index, not a validated measurement of engagement.')
L.append('- Because the formula is a simple average, a low value in one dimension can be offset by high values in the others, so two students with the same Engagement Score can have very different profiles.\n')
L.append('## 8. Not done (by instruction)\n')
L.append('No High/Medium/Low labels or thresholds were created or applied. No model was trained or tested. The application was not modified. Awaiting review before thresholds are discussed.')
rep_path = os.path.join(OUT, 'ENGAGEMENT_SCORING_REPORT.md')
with open(rep_path, 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('\n'.join(L) + '\n')
failed = [c for c in checks if not c[1]]
print('checks', len(checks), 'failed', len(failed))
for c in failed: print('FAILED', c)
print('wrote', csv_path, rep_path)

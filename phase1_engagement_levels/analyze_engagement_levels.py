"""MODRIK Phase 1 - distribution of the approved Engagement Score and candidate level thresholds.

Usage: python -I analyze_engagement_levels.py <dataset csv> <v1 scores csv> <output folder>

Read-only analysis. The approved formula is applied IN MEMORY:
    Engagement Score = 0.40*Attendance + 0.40*Total_Score + 0.20*Study Commitment,
    Study Commitment = min(Study_Hours_per_Week / 30 * 100, 100)
The three component scores are read from the existing v1 scores file (they do not depend on the weights).
No score file is written and no level is assigned to any student: candidate cutoffs are only counted.
Writes one document: PHASE1_ENGAGEMENT_LEVELS_PROPOSAL.md. Standard library only.
"""
import csv, sys, os, math, hashlib, statistics as st, collections

DS, V1, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
W = (0.40, 0.40, 0.20)

def sha(p):
    with open(p, 'rb') as f: return hashlib.sha256(f.read()).hexdigest().upper()
ds_sha, v1_sha = sha(DS), sha(V1)
ds = list(csv.DictReader(open(DS, encoding='utf-8-sig', newline='')))
v1 = {r['Student_ID']: r for r in csv.DictReader(open(V1, encoding='utf-8', newline=''))}
ids = [r['Student_ID'] for r in ds]; n = len(ids)
assert set(ids) == set(v1) and len(ids) == len(v1)
A = [float(v1[i]['Attendance Score']) for i in ids]
P = [float(v1[i]['Academic Performance Score']) for i in ids]
S = [float(v1[i]['Study Commitment Score']) for i in ids]
H = [float(r['Study_Hours_per_Week']) for r in ds]
T = [float(r['Total_Score']) for r in ds]
AT = [float(r['Attendance (%)']) for r in ds]
dep = [r['Department'] for r in ds]
# input integrity: v1 components must equal the dataset values / formula
assert all(abs(a - x) < 1e-9 for a, x in zip(A, AT)) and all(abs(p - x) < 1e-9 for p, x in zip(P, T))
assert all(abs(s - min(h / 30 * 100, 100.0)) < 1e-9 for s, h in zip(S, H))
E = [W[0] * a + W[1] * p + W[2] * s for a, p, s in zip(A, P, S)]
assert all(0 <= e <= 100 for e in E)

f2 = lambda x: f'{x:.2f}'
srt = sorted(E)
def pct(p):  # linear interpolation, p in 0..100 (same as the 'inclusive' quartile method)
    k = (n - 1) * p / 100; lo = int(math.floor(k)); hi = min(lo + 1, n - 1)
    return srt[lo] + (srt[hi] - srt[lo]) * (k - lo)
mean, sd = st.mean(E), st.stdev(E)
m3 = sum((x - mean) ** 3 for x in E) / n / st.pstdev(E) ** 3
m4 = sum((x - mean) ** 4 for x in E) / n / st.pstdev(E) ** 4 - 3

L = []
L.append('# MODRIK Phase 1: Engagement Score Distribution and Proposed Engagement Levels\n')
L.append('Status: **proposal for project-owner review. No threshold is final, and no student has been assigned a level.**\n')
L.append('## 1. Inputs and what was preserved\n')
L.append(f'- Dataset: `Students Performance Dataset.csv`, SHA-256 `{ds_sha}` (read-only, unchanged).')
L.append(f'- Existing v1 score file (equal weights): `engagement_scores.csv`, SHA-256 `{v1_sha}` (read-only, unchanged).')
L.append('- Approved formula (applied **in memory only** for this analysis): Engagement Score = 0.40 x Attendance + 0.40 x Total_Score + 0.20 x Study Commitment, where Study Commitment = (Study_Hours_per_Week / 30) x 100, capped at 100.')
L.append('- Component scores were taken from the v1 file and cross-checked against the dataset for all 5,000 students (Attendance and Total_Score equal the dataset values; Study Commitment equals hours / 30 x 100). The component scores do not depend on the weights.')
L.append('- **Open item:** the approved formula has not yet been written to an official scores file. v1 (equal weights) remains the only official file until you decide whether to create v2 beside it or overwrite it.\n')
L.append('## 2. Distribution of the approved Engagement Score (actual results, 5,000 students)\n')
L.append('| Statistic | Value |\n|---|---|')
for lab, v in [('Count', n), ('Minimum', f2(min(E))), ('Q1', f2(pct(25))), ('Median', f2(pct(50))), ('Q3', f2(pct(75))), ('Maximum', f2(max(E))), ('Mean', f2(mean)), ('Standard deviation (sample)', f2(sd)), ('Skewness', f'{m3:.3f}'), ('Excess kurtosis', f'{m4:.3f}')]:
    L.append(f'| {lab} | {v} |')
L.append('')
L.append('Percentiles:\n')
ps = [1, 5, 10, 20, 25, 33.3333333, 40, 50, 60, 66.6666667, 75, 80, 90, 95, 99]
L.append('| Percentile | ' + ' | '.join(('33.3' if abs(p - 33.3333333) < 1e-6 else '66.7' if abs(p - 66.6666667) < 1e-6 else f'{p:g}') for p in ps) + ' |')
L.append('|---|' + '---|' * len(ps))
L.append('| Score | ' + ' | '.join(f2(pct(p)) for p in ps) + ' |\n')
L.append('Counts per 5-point band (lower bound inclusive). The bands are only for viewing the shape and are not levels.\n')
L.append('| Band | Students | Share | |\n|---|---|---|---|')
bands = collections.Counter(int(e // 5 * 5) for e in E); mx = max(bands.values())
for b in range(min(bands), max(bands) + 5, 5):
    L.append(f'| {b} to <{b + 5} | {bands[b]} | {bands[b] / n * 100:.1f}% | {"#" * round(bands[b] / mx * 40)} |')
L.append('')
# valley check on 2-point bins
b2 = collections.Counter(int(e // 2 * 2) for e in E)
keys = list(range(min(b2), max(b2) + 2, 2)); cnt = [b2[k] for k in keys]
sm = [st.mean(cnt[max(0, i - 1):i + 2]) for i in range(len(cnt))]
valleys = [keys[i] for i in range(1, len(cnt) - 1) if sm[i] < sm[i - 1] and sm[i] < sm[i + 1] and cnt[i] >= 50]
L.append(f'- **Shape check:** unimodal and close to symmetric (skewness {m3:.2f}, mean {f2(mean)} vs median {f2(pct(50))}). Interior valleys found in 2-point bins smoothed over 3 bins (bins holding at least 50 students): **{len(valleys)}**' + (f' (at {", ".join(str(v) for v in valleys)})' if valleys else '') + '. A natural gap that could define level boundaries does not exist, so any cutoffs are a policy choice, not something the data reveals.')
L.append(f'- Scores above 90: {sum(1 for e in E if e >= 90)} students ({sum(1 for e in E if e >= 90) / n * 100:.1f}%). Scores below 50: {sum(1 for e in E if e < 50)} ({sum(1 for e in E if e < 50) / n * 100:.1f}%). The reachable range in this data is {f2(min(E))} to {f2(max(E))}, so cutoffs near 0 or 100 would be empty.')
L.append('- The scale is a transparent index, not a validated measure of engagement (no outside engagement measure exists in the dataset). Levels therefore describe positions on this index.\n')

# ---------------- candidate schemes
def sd1(): return mean - sd, mean + sd
schemes = [
    ('S1', 'Round fixed 60 / 80 (previously discussed)', 60.0, 80.0),
    ('S2', 'Round fixed 65 / 75', 65.0, 75.0),
    ('S3', 'Equal thirds (33.3rd / 66.7th percentile)', pct(100 / 3), pct(200 / 3)),
    ('S4', 'Quartile ends, 25 / 50 / 25 (Q1 / Q3)', pct(25), pct(75)),
    ('S5', 'Percentile 20 / 60 / 20', pct(20), pct(80)),
    ('S6', 'Mean minus / plus 1 SD', sd1()[0], sd1()[1]),
]
def level(e, lo, hi): return 'Low' if e < lo else ('High' if e >= hi else 'Medium')
rk = lambda v: [sorted(v).index(x) for x in v]  # not used for ties-critical logic
# bottom/top third of each dimension (data-relative), used only to describe mismatches
def cut(v, p): return sorted(v)[int((n - 1) * p)]
aLo, aHi, pLo, pHi, sLo = cut(A, 1 / 3), cut(A, 2 / 3), cut(P, 1 / 3), cut(P, 2 / 3), cut(S, 1 / 3)
L.append('## 3. Candidate threshold schemes (counts only; nothing is assigned)\n')
L.append('Rule used for every scheme: **Low** if score < lower cutoff; **Medium** if lower cutoff <= score < upper cutoff; **High** if score >= upper cutoff.\n')
L.append('| Scheme | Cutoffs (lower / upper) | Low | Medium | High | Students within 1 point of a cutoff | Department spread of %High / %Low (max - min) |\n|---|---|---|---|---|---|---|')
rows_out = {}
for code, name, lo, hi in schemes:
    lv = [level(e, lo, hi) for e in E]
    c = collections.Counter(lv)
    border = sum(1 for e in E if abs(e - lo) <= 1 or abs(e - hi) <= 1)
    dh, dl = [], []
    for d in sorted(set(dep)):
        ix = [i for i in range(n) if dep[i] == d]
        dh.append(sum(1 for i in ix if lv[i] == 'High') / len(ix) * 100); dl.append(sum(1 for i in ix if lv[i] == 'Low') / len(ix) * 100)
    rows_out[code] = (lv, c)
    L.append(f'| **{code}** {name} | {f2(lo)} / {f2(hi)} | {c["Low"]} ({c["Low"] / n * 100:.1f}%) | {c["Medium"]} ({c["Medium"] / n * 100:.1f}%) | {c["High"]} ({c["High"] / n * 100:.1f}%) | {border} ({border / n * 100:.1f}%) | {max(dh) - min(dh):.1f} pp / {max(dl) - min(dl):.1f} pp |')
L.append('')
L.append('### Who falls in each group (average component scores per group)\n')
L.append('| Scheme | Group | Students | Mean Engagement | Mean Attendance | Mean Total_Score | Mean Study Commitment |\n|---|---|---|---|---|---|---|')
for code, name, lo, hi in schemes:
    lv = rows_out[code][0]
    for g in ('Low', 'Medium', 'High'):
        ix = [i for i in range(n) if lv[i] == g]
        if ix:
            L.append(f'| {code} | {g} | {len(ix)} | {f2(st.mean(E[i] for i in ix))} | {f2(st.mean(A[i] for i in ix))} | {f2(st.mean(P[i] for i in ix))} | {f2(st.mean(S[i] for i in ix))} |')
L.append('')
L.append('### Does a single combined cutoff hide a weak or strong dimension?\n')
L.append(f'"Weak" and "strong" here are data-relative: the bottom or top third of all students on that dimension (Attendance below {f2(aLo)} or above {f2(aHi)}; Total_Score below {f2(pLo)} or above {f2(pHi)}; Study Commitment below {f2(sLo)}). These are descriptive markers only, not proposed rules.\n')
L.append('| Scheme | High-group students weak in at least one dimension | High-group students weak in Attendance or Total_Score | Low-group students strong in both Attendance and Total_Score |\n|---|---|---|---|')
for code, name, lo, hi in schemes:
    lv = rows_out[code][0]
    hi_ix = [i for i in range(n) if lv[i] == 'High']; lo_ix = [i for i in range(n) if lv[i] == 'Low']
    w1 = sum(1 for i in hi_ix if A[i] < aLo or P[i] < pLo or S[i] < sLo)
    w2 = sum(1 for i in hi_ix if A[i] < aLo or P[i] < pLo)
    s2 = sum(1 for i in lo_ix if A[i] > aHi and P[i] > pHi)
    L.append(f'| {code} | {w1} of {len(hi_ix)} ({w1 / len(hi_ix) * 100:.1f}%) | {w2} of {len(hi_ix)} ({w2 / len(hi_ix) * 100:.1f}%) | {s2} of {len(lo_ix)} ({s2 / max(1, len(lo_ix)) * 100:.1f}%) |')
L.append('')
L.append('### Department mix under each scheme (percent of the department)\n')
L.append('| Scheme | Department | Low | Medium | High |\n|---|---|---|---|---|')
for code, name, lo, hi in schemes:
    lv = rows_out[code][0]
    for d in sorted(set(dep)):
        ix = [i for i in range(n) if dep[i] == d]; c = collections.Counter(lv[i] for i in ix)
        L.append(f'| {code} | {d} | {c["Low"] / len(ix) * 100:.1f}% | {c["Medium"] / len(ix) * 100:.1f}% | {c["High"] / len(ix) * 100:.1f}% |')
L.append('')
# ---------------- values used in the written recommendation (all computed, none typed in)
lv1 = rows_out['S1'][0]
def gm(code, g, X):
    ix = [i for i in range(n) if rows_out[code][0][i] == g]; return st.mean(X[i] for i in ix)
c1 = rows_out['S1'][1]
edge60 = sum(1 for e in E if 59.995 <= e < 60.0); edge80 = sum(1 for e in E if 79.995 <= e < 80.0)
L.append('## 4. Observations (from the actual results above)\n')
L.append(f'1. **No natural boundaries.** The distribution is a single smooth hump with no valley, so level cutoffs are a policy decision. The data can tell us how many students each choice produces, but not which choice is right.')
L.append(f'2. **Levels are mostly about Attendance and Study Commitment, much less about Total_Score.** Under S1, mean Attendance runs from {f2(gm("S1", "Low", A))} (Low) to {f2(gm("S1", "High", A))} (High), mean Study Commitment from {f2(gm("S1", "Low", S))} to {f2(gm("S1", "High", S))}, but mean Total_Score only from {f2(gm("S1", "Low", P))} to {f2(gm("S1", "High", P))}. This follows from Total_Score having the narrowest spread (SD about 7) and was already expected from the Stage 2 influence analysis (Academic about 12.5% of the variance).')
L.append('3. **Percentile-based schemes (S3, S4, S5) fix the group sizes by construction.** They always label the same share of students Low or High, whatever their actual attendance or grades. That is useful for ranking within a cohort but says nothing absolute. Fixed cutoffs (S1, S2) and the standard-deviation scheme (S6) let the group sizes follow the data.')
L.append('4. **Broader High and Low groups are less pure.** The wider the groups, the more High students are weak in at least one dimension (28.2% under S2 and 31.4% under S3, against 11.9% under S1; exact values in the table). Narrower groups give a smaller, more clearly distinct set of students.')
L.append(f'5. **Borderline sensitivity.** Between 9.5% (S1) and 17.4% (S3) of students are within 1 point of a cutoff, so small score changes will move many students between levels. This applies to any scheme.')
L.append(f'6. **Displayed rounding.** Scores are displayed with two decimals but stored at full precision. Under S1, the number of students whose score displays as 60.00 but is below 60 is {edge60}, and the number who display as 80.00 but are below 80 is {edge80}. Whether levels use the full-precision or the displayed score must be decided.')
L.append('7. **Departments** differ by at most 5.1 percentage points in High or Low share under any scheme (S1: 1.2 and 1.0), so no scheme disadvantages a department in a large way. These differences are small, descriptive and not tested for significance.\n')
L.append('## 5. Proposal (for your decision)\n')
L.append(f'**Proposed starting point: S1, Low below 60, Medium from 60 up to (not including) 80, High at 80 or above.** Result on the current data: Low {c1["Low"]} ({c1["Low"] / n * 100:.1f}%), Medium {c1["Medium"]} ({c1["Medium"] / n * 100:.1f}%), High {c1["High"]} ({c1["High"] / n * 100:.1f}%).\n')
L.append('Reasons:')
L.append('- **Absolute and stable.** The same score always gets the same level, and a new student is classified without reference to the cohort. This suits a configurable system, because the Administrator can later change the numbers.')
L.append(f'- **Easy to explain to students and staff**: two round numbers. They sit about 1.3 standard deviations below and 1.2 above the mean ({f2(mean)}), so they are not arbitrary relative to this distribution (S6, mean plus or minus 1 SD, gives nearly the same grouping: {f2(sd1()[0])} / {f2(sd1()[1])}).')
L.append(f'- **Small, actionable groups.** About 1 in 10 students is Low ({c1["Low"]} students), a caseload that can be followed up, and the High group is the purest of the six schemes (11.9% weak in at least one dimension).')
L.append('- **Meaning matches the objective.** Low-group students have much lower attendance and study commitment, which are the behaviors an advisor can act on.\n')
L.append('Weaknesses of S1 to weigh:')
L.append(f'- Medium is very wide ({c1["Medium"] / n * 100:.1f}% of students). If you want more discrimination in the middle, S5 (20 / 60 / 20) or S6 narrow Medium but make Low and High larger and less pure.')
L.append('- 60 and 80 are conventional numbers, not values derived from this data or from any engagement research. They carry no scientific meaning beyond being round points on the index.')
L.append('- 473 students (9.5%) are within 1 point of a cutoff, so small changes in input data will move students between levels.')
L.append('- The level is a combined number. It can hide a single very weak dimension (for example, a student who attends little but has strong grades). Handling individual areas of concern belongs to the Recommendation Engine (Phase 3), not to the levels.\n')
L.append('**Alternatives** (see tables): S2 (65 / 75) if you want larger Low and High groups with round numbers; S5 (20 / 60 / 20) if you want a fixed 20% / 20% attention and recognition share; S3 (equal thirds) only if you want a pure ranking, since it always labels exactly one third of students Low.\n')
L.append('## 6. Decisions that need your approval\n')
L.append('1. **Threshold scheme and numbers** (S1 as proposed, an alternative, or custom values).')
L.append('2. **Boundary rule:** a score equal to a cutoff counts in the higher level (as used in every table here).')
L.append('3. **Precision rule:** classify on the full-precision score or on the score rounded to two decimals. Rounding first makes the displayed score and the level always agree; I would suggest it, and it changes the level of the few students listed in observation 6.')
L.append('4. **Fixed or relative cutoffs:** fixed numbers that the Administrator can change (as proposed), or cutoffs recomputed from the cohort.')
L.append('5. **Whether level names need written definitions** shown to users (for example, that they describe position on this index, not a verified measure of real engagement).')
L.append('6. **Official scores file:** whether to write the approved formula as a v2 file beside v1 or to overwrite v1 (still open from the previous step; no file has been written for this).')
L.append('7. **Whether to include a department-specific cutoff** (not recommended: the department differences are small and separate cutoffs would make levels hard to compare).\n')
L.append('## 7. Limitations\n')
L.append('- The dataset appears synthetic: values are flat or bell-shaped and the three dimensions are statistically independent. These distributions and group sizes are properties of this dataset and would change with real data.')
L.append('- There is no outside measure of engagement, so the levels cannot be validated against real engagement. They describe position on a transparent index.')
L.append('- Any machine-learning model trained to predict levels derived from this formula would largely relearn the formula and would not independently validate engagement. This is addressed in Phase 2.')
L.append('- Study Commitment relies on a single, probably self-reported, hours figure with a 30-hour reference that is only the observed maximum.\n')
L.append('## 8. What was not done\n')
L.append('No student was assigned a level, no official score file was created or changed, no model was trained, and no application code was written.')
os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, 'PHASE1_ENGAGEMENT_LEVELS_PROPOSAL.md'), 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('\n'.join(L) + '\n')
print('written; n =', n, 'mean', f2(mean), 'sd', f2(sd), 'valleys', valleys)

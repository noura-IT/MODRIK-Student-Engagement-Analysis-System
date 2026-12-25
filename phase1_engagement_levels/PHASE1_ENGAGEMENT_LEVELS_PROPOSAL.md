# MODRIK Phase 1: Engagement Score Distribution and Proposed Engagement Levels

Status: **proposal for project-owner review. No threshold is final, and no student has been assigned a level.**

## 1. Inputs and what was preserved

- Dataset: `Students Performance Dataset.csv`, SHA-256 `2AE5CDD58DAF9193B6E649044EB3642A25A69E64C032BB28CF11BB9EA48EB76E` (read-only, unchanged).
- Existing v1 score file (equal weights): `engagement_scores.csv`, SHA-256 `AF72F719FEC9FCE5862C7B4FA61F20C9EEF4FA0731E0736C2847B740AD1EF450` (read-only, unchanged).
- Approved formula (applied **in memory only** for this analysis): Engagement Score = 0.40 x Attendance + 0.40 x Total_Score + 0.20 x Study Commitment, where Study Commitment = (Study_Hours_per_Week / 30) x 100, capped at 100.
- Component scores were taken from the v1 file and cross-checked against the dataset for all 5,000 students (Attendance and Total_Score equal the dataset values; Study Commitment equals hours / 30 x 100). The component scores do not depend on the weights.
- **Open item:** the approved formula has not yet been written to an official scores file. v1 (equal weights) remains the only official file until you decide whether to create v2 beside it or overwrite it.

## 2. Distribution of the approved Engagement Score (actual results, 5,000 students)

| Statistic | Value |
|---|---|
| Count | 5000 |
| Minimum | 45.80 |
| Q1 | 64.86 |
| Median | 70.36 |
| Q3 | 76.19 |
| Maximum | 93.10 |
| Mean | 70.48 |
| Standard deviation (sample) | 8.03 |
| Skewness | 0.039 |
| Excess kurtosis | -0.409 |

Percentiles:

| Percentile | 1 | 5 | 10 | 20 | 25 | 33.3 | 40 | 50 | 60 | 66.7 | 75 | 80 | 90 | 95 | 99 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Score | 53.01 | 57.32 | 59.97 | 63.42 | 64.86 | 66.88 | 68.24 | 70.36 | 72.47 | 74.01 | 76.19 | 77.53 | 81.24 | 83.85 | 88.32 |

Counts per 5-point band (lower bound inclusive). The bands are only for viewing the shape and are not levels.

| Band | Students | Share | |
|---|---|---|---|
| 45 to <50 | 3 | 0.1% |  |
| 50 to <55 | 120 | 2.4% | #### |
| 55 to <60 | 380 | 7.6% | ############# |
| 60 to <65 | 776 | 15.5% | ########################### |
| 65 to <70 | 1142 | 22.8% | ######################################## |
| 70 to <75 | 1109 | 22.2% | ####################################### |
| 75 to <80 | 831 | 16.6% | ############################# |
| 80 to <85 | 463 | 9.3% | ################ |
| 85 to <90 | 158 | 3.2% | ###### |
| 90 to <95 | 18 | 0.4% | # |

- **Shape check:** unimodal and close to symmetric (skewness 0.04, mean 70.48 vs median 70.36). Interior valleys found in 2-point bins smoothed over 3 bins (bins holding at least 50 students): **0**. A natural gap that could define level boundaries does not exist, so any cutoffs are a policy choice, not something the data reveals.
- Scores above 90: 18 students (0.4%). Scores below 50: 3 (0.1%). The reachable range in this data is 45.80 to 93.10, so cutoffs near 0 or 100 would be empty.
- The scale is a transparent index, not a validated measure of engagement (no outside engagement measure exists in the dataset). Levels therefore describe positions on this index.

## 3. Candidate threshold schemes (counts only; nothing is assigned)

Rule used for every scheme: **Low** if score < lower cutoff; **Medium** if lower cutoff <= score < upper cutoff; **High** if score >= upper cutoff.

| Scheme | Cutoffs (lower / upper) | Low | Medium | High | Students within 1 point of a cutoff | Department spread of %High / %Low (max - min) |
|---|---|---|---|---|---|---|
| **S1** Round fixed 60 / 80 (previously discussed) | 60.00 / 80.00 | 503 (10.1%) | 3858 (77.2%) | 639 (12.8%) | 473 (9.5%) | 1.2 pp / 1.0 pp |
| **S2** Round fixed 65 / 75 | 65.00 / 75.00 | 1279 (25.6%) | 2251 (45.0%) | 1470 (29.4%) | 758 (15.2%) | 3.9 pp / 2.6 pp |
| **S3** Equal thirds (33.3rd / 66.7th percentile) | 66.88 / 74.01 | 1667 (33.3%) | 1666 (33.3%) | 1667 (33.3%) | 868 (17.4%) | 5.1 pp / 3.2 pp |
| **S4** Quartile ends, 25 / 50 / 25 (Q1 / Q3) | 64.86 / 76.19 | 1250 (25.0%) | 2500 (50.0%) | 1250 (25.0%) | 727 (14.5%) | 3.3 pp / 2.5 pp |
| **S5** Percentile 20 / 60 / 20 | 63.42 / 77.53 | 1000 (20.0%) | 3000 (60.0%) | 1000 (20.0%) | 681 (13.6%) | 2.6 pp / 3.3 pp |
| **S6** Mean minus / plus 1 SD | 62.45 / 78.51 | 830 (16.6%) | 3323 (66.5%) | 847 (16.9%) | 619 (12.4%) | 2.3 pp / 2.3 pp |

### Who falls in each group (average component scores per group)

| Scheme | Group | Students | Mean Engagement | Mean Attendance | Mean Total_Score | Mean Study Commitment |
|---|---|---|---|---|---|---|
| S1 | Low | 503 | 56.71 | 58.44 | 67.29 | 32.08 |
| S1 | Medium | 3858 | 70.10 | 74.93 | 71.49 | 57.65 |
| S1 | High | 639 | 83.67 | 91.27 | 76.07 | 83.68 |
| S2 | Low | 1279 | 60.35 | 61.98 | 68.59 | 40.61 |
| S2 | Medium | 2251 | 69.97 | 74.75 | 71.58 | 57.18 |
| S2 | High | 1470 | 80.09 | 87.92 | 74.42 | 75.77 |
| S3 | Low | 1667 | 61.66 | 63.52 | 69.13 | 42.99 |
| S3 | Medium | 1666 | 70.37 | 75.34 | 71.61 | 57.93 |
| S3 | High | 1667 | 79.43 | 87.21 | 74.21 | 74.29 |
| S4 | Low | 1250 | 60.24 | 61.86 | 68.56 | 40.36 |
| S4 | Medium | 2500 | 70.41 | 75.48 | 71.60 | 57.88 |
| S4 | High | 1250 | 80.88 | 88.61 | 74.84 | 77.50 |
| S5 | Low | 1000 | 59.26 | 60.75 | 68.18 | 38.44 |
| S5 | Medium | 3000 | 70.43 | 75.48 | 71.62 | 57.93 |
| S5 | High | 1000 | 81.88 | 89.59 | 75.23 | 79.78 |
| S6 | Low | 830 | 58.50 | 60.05 | 67.95 | 36.51 |
| S6 | Medium | 3323 | 70.39 | 75.39 | 71.60 | 57.98 |
| S6 | High | 847 | 82.58 | 90.22 | 75.47 | 81.53 |

### Does a single combined cutoff hide a weak or strong dimension?

"Weak" and "strong" here are data-relative: the bottom or top third of all students on that dimension (Attendance below 67.44 or above 83.94; Total_Score below 68.47 or above 74.84; Study Commitment below 44.33). These are descriptive markers only, not proposed rules.

| Scheme | High-group students weak in at least one dimension | High-group students weak in Attendance or Total_Score | Low-group students strong in both Attendance and Total_Score |
|---|---|---|---|
| S1 | 76 of 639 (11.9%) | 74 of 639 (11.6%) | 0 of 503 (0.0%) |
| S2 | 414 of 1470 (28.2%) | 314 of 1470 (21.4%) | 0 of 1279 (0.0%) |
| S3 | 524 of 1667 (31.4%) | 387 of 1667 (23.2%) | 0 of 1667 (0.0%) |
| S4 | 291 of 1250 (23.3%) | 228 of 1250 (18.2%) | 0 of 1250 (0.0%) |
| S5 | 192 of 1000 (19.2%) | 158 of 1000 (15.8%) | 0 of 1000 (0.0%) |
| S6 | 140 of 847 (16.5%) | 129 of 847 (15.2%) | 0 of 830 (0.0%) |

### Department mix under each scheme (percent of the department)

| Scheme | Department | Low | Medium | High |
|---|---|---|---|---|
| S1 | Business | 9.5% | 77.5% | 13.1% |
| S1 | CS | 10.5% | 77.6% | 11.9% |
| S1 | Engineering | 9.8% | 77.1% | 13.1% |
| S1 | Mathematics | 10.5% | 76.5% | 13.0% |
| S2 | Business | 24.4% | 44.9% | 30.8% |
| S2 | CS | 27.0% | 46.2% | 26.9% |
| S2 | Engineering | 24.7% | 45.1% | 30.1% |
| S2 | Mathematics | 26.3% | 43.9% | 29.8% |
| S3 | Business | 32.2% | 33.1% | 34.7% |
| S3 | CS | 35.4% | 34.7% | 29.9% |
| S3 | Engineering | 32.3% | 32.6% | 35.1% |
| S3 | Mathematics | 33.5% | 32.9% | 33.6% |
| S4 | Business | 23.9% | 50.2% | 25.9% |
| S4 | CS | 26.4% | 50.8% | 22.8% |
| S4 | Engineering | 23.9% | 50.9% | 25.2% |
| S4 | Mathematics | 25.9% | 48.0% | 26.1% |
| S5 | Business | 18.6% | 61.7% | 19.7% |
| S5 | CS | 21.9% | 59.6% | 18.6% |
| S5 | Engineering | 19.4% | 60.0% | 20.6% |
| S5 | Mathematics | 20.2% | 58.6% | 21.2% |
| S6 | Business | 15.8% | 67.3% | 16.9% |
| S6 | CS | 18.1% | 66.2% | 15.7% |
| S6 | Engineering | 15.9% | 66.0% | 18.1% |
| S6 | Mathematics | 16.6% | 66.3% | 17.1% |

## 4. Observations (from the actual results above)

1. **No natural boundaries.** The distribution is a single smooth hump with no valley, so level cutoffs are a policy decision. The data can tell us how many students each choice produces, but not which choice is right.
2. **Levels are mostly about Attendance and Study Commitment, much less about Total_Score.** Under S1, mean Attendance runs from 58.44 (Low) to 91.27 (High), mean Study Commitment from 32.08 to 83.68, but mean Total_Score only from 67.29 to 76.07. This follows from Total_Score having the narrowest spread (SD about 7) and was already expected from the Stage 2 influence analysis (Academic about 12.5% of the variance).
3. **Percentile-based schemes (S3, S4, S5) fix the group sizes by construction.** They always label the same share of students Low or High, whatever their actual attendance or grades. That is useful for ranking within a cohort but says nothing absolute. Fixed cutoffs (S1, S2) and the standard-deviation scheme (S6) let the group sizes follow the data.
4. **Broader High and Low groups are less pure.** The wider the groups, the more High students are weak in at least one dimension (28.2% under S2 and 31.4% under S3, against 11.9% under S1; exact values in the table). Narrower groups give a smaller, more clearly distinct set of students.
5. **Borderline sensitivity.** Between 9.5% (S1) and 17.4% (S3) of students are within 1 point of a cutoff, so small score changes will move many students between levels. This applies to any scheme.
6. **Displayed rounding.** Scores are displayed with two decimals but stored at full precision. Under S1, the number of students whose score displays as 60.00 but is below 60 is 1, and the number who display as 80.00 but are below 80 is 1. Whether levels use the full-precision or the displayed score must be decided.
7. **Departments** differ by at most 5.1 percentage points in High or Low share under any scheme (S1: 1.2 and 1.0), so no scheme disadvantages a department in a large way. These differences are small, descriptive and not tested for significance.

## 5. Proposal (for your decision)

**Proposed starting point: S1, Low below 60, Medium from 60 up to (not including) 80, High at 80 or above.** Result on the current data: Low 503 (10.1%), Medium 3858 (77.2%), High 639 (12.8%).

Reasons:
- **Absolute and stable.** The same score always gets the same level, and a new student is classified without reference to the cohort. This suits a configurable system, because the Administrator can later change the numbers.
- **Easy to explain to students and staff**: two round numbers. They sit about 1.3 standard deviations below and 1.2 above the mean (70.48), so they are not arbitrary relative to this distribution (S6, mean plus or minus 1 SD, gives nearly the same grouping: 62.45 / 78.51).
- **Small, actionable groups.** About 1 in 10 students is Low (503 students), a caseload that can be followed up, and the High group is the purest of the six schemes (11.9% weak in at least one dimension).
- **Meaning matches the objective.** Low-group students have much lower attendance and study commitment, which are the behaviors an advisor can act on.

Weaknesses of S1 to weigh:
- Medium is very wide (77.2% of students). If you want more discrimination in the middle, S5 (20 / 60 / 20) or S6 narrow Medium but make Low and High larger and less pure.
- 60 and 80 are conventional numbers, not values derived from this data or from any engagement research. They carry no scientific meaning beyond being round points on the index.
- 473 students (9.5%) are within 1 point of a cutoff, so small changes in input data will move students between levels.
- The level is a combined number. It can hide a single very weak dimension (for example, a student who attends little but has strong grades). Handling individual areas of concern belongs to the Recommendation Engine (Phase 3), not to the levels.

**Alternatives** (see tables): S2 (65 / 75) if you want larger Low and High groups with round numbers; S5 (20 / 60 / 20) if you want a fixed 20% / 20% attention and recognition share; S3 (equal thirds) only if you want a pure ranking, since it always labels exactly one third of students Low.

## 6. Decisions that need your approval

1. **Threshold scheme and numbers** (S1 as proposed, an alternative, or custom values).
2. **Boundary rule:** a score equal to a cutoff counts in the higher level (as used in every table here).
3. **Precision rule:** classify on the full-precision score or on the score rounded to two decimals. Rounding first makes the displayed score and the level always agree; I would suggest it, and it changes the level of the few students listed in observation 6.
4. **Fixed or relative cutoffs:** fixed numbers that the Administrator can change (as proposed), or cutoffs recomputed from the cohort.
5. **Whether level names need written definitions** shown to users (for example, that they describe position on this index, not a verified measure of real engagement).
6. **Official scores file:** whether to write the approved formula as a v2 file beside v1 or to overwrite v1 (still open from the previous step; no file has been written for this).
7. **Whether to include a department-specific cutoff** (not recommended: the department differences are small and separate cutoffs would make levels hard to compare).

## 7. Limitations

- The dataset appears synthetic: values are flat or bell-shaped and the three dimensions are statistically independent. These distributions and group sizes are properties of this dataset and would change with real data.
- There is no outside measure of engagement, so the levels cannot be validated against real engagement. They describe position on a transparent index.
- Any machine-learning model trained to predict levels derived from this formula would largely relearn the formula and would not independently validate engagement. This is addressed in Phase 2.
- Study Commitment relies on a single, probably self-reported, hours figure with a 30-hour reference that is only the observed maximum.

## 8. What was not done

No student was assigned a level, no official score file was created or changed, no model was trained, and no application code was written.

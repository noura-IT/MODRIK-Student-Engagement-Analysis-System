# MODRIK Engagement Scoring System v1: Calculation Report

Status: **calculated and validated; awaiting project-owner review.** No High/Medium/Low labels, thresholds or machine-learning models are part of this report.

## 1. Source and files

- Source: `Students Performance Dataset.csv` (primary dataset only), read-only. SHA-256: `2AE5CDD58DAF9193B6E649044EB3642A25A69E64C032BB28CF11BB9EA48EB76E`.
- The Biased dataset was not used. The original dataset was not modified.
- Columns read for the calculation: `Student_ID` (key), `Attendance (%)`, `Total_Score`, `Study_Hours_per_Week`. `Department` was read only for the descriptive summary in section 6. No name, email, gender or other personal field was read.
- Output: `engagement_scores.csv` (5,000 rows). Columns: Student_ID, Attendance Score, Academic Performance Score, Study Commitment Score, Engagement Score. Values are stored at full precision; this report shows two decimals.
- Reproduce with: `python -I calculate_engagement_scores.py "<dataset path>" "<output folder>"`.

## 2. Approved formula

| Dimension | Source column | Score used | Weight |
|---|---|---|---|
| Attendance | `Attendance (%)` | original percentage, unchanged | 33.33% (exactly 1/3) |
| Academic Performance | `Total_Score` | existing Total_Score, unchanged (not recalculated from its components) | 33.33% (exactly 1/3) |
| Study Commitment | `Study_Hours_per_Week` | (hours / 30) x 100, capped at 100 | 33.33% (exactly 1/3) |

**Engagement Score = (Attendance + Total_Score + Study Commitment Score) / 3**

- The reference value 30 is the maximum observed study hours in this dataset. It is a calculation reference, not a scientifically established ideal study duration.
- Students above the reference: **0**. Because 30 is itself the observed maximum, the cap cannot trigger in this dataset, so the cap rule is untested here. Original hours are never altered.
- The weights are shown as 33.33% for readability. The calculation divides by 3, which is exact equal weighting.
- Full precision is kept in all calculations. Only displayed values are rounded to two decimals.

## 3. Validation checks

| # | Check | Result | Detail |
|---|---|---|---|
| 1 | Required columns present | PASS | Student_ID, Attendance (%), Total_Score, Study_Hours_per_Week, Department |
| 2 | Row count | PASS | 5000 rows |
| 3 | Student_ID unique and non-blank | PASS | 5000 unique of 5000 |
| 4 | Attendance (%): no missing / non-numeric values | PASS | 0 invalid |
| 5 | Total_Score: no missing / non-numeric values | PASS | 0 invalid |
| 6 | Study_Hours_per_Week: no missing / non-numeric values | PASS | 0 invalid |
| 7 | Attendance (%) within 0-100 | PASS | min 50.01, max 100.0 |
| 8 | Total_Score within 0-100 | PASS | min 50.602000000000004, max 95.09150000000001 |
| 9 | Study_Hours_per_Week is non-negative | PASS | min 5.0, max 30.0 |
| 10 | Study hours above reference (30) flagged | PASS | 0 students above 30; cap of 100 applied to them |
| 11 | Attendance Score within 0-100 | PASS |  |
| 12 | Academic Performance Score within 0-100 | PASS |  |
| 13 | Study Commitment Score within 0-100 | PASS | min 16.6667, max 100.0000 |
| 14 | Engagement Score within 0-100 | PASS | min 41.7226, max 93.8026 |
| 15 | No missing or non-finite output values | PASS |  |
| 16 | Output row count equals input row count and IDs preserved in order | PASS |  |
| 17 | Weights are exactly equal (1/3 each) and sum to 1 | PASS | displayed as 33.33% each; calculation uses exact 1/3 |
| 18 | Independent exact-arithmetic recomputation of ALL 5,000 scores (Fraction, from raw text) | PASS | max abs difference vs float result = 2.842e-14 |
| 19 | Weighted form (1/3 each) equals the /3 form for all students | PASS | max abs difference = 2.842e-14 |
| 20 | Sample records match independent calculation | PASS | 10 records (8 seeded random + lowest + highest) |
| 21 | Distribution bins account for every student | PASS | 5000 of 5000 |

Independent check on sample records (exact fraction arithmetic from the raw CSV text, compared with the program output):

| Student_ID | Attendance | Total_Score | Study hours | Study Commitment | Engagement (program) | Engagement (exact) | Match |
|---|---|---|---|---|---|---|---|
| S1912 | 63.66 | 65.03549999999998 | 23.6 | 78.67 | 69.12 | 69.12 | yes |
| S1204 | 91.58 | 60.660999999999994 | 14.2 | 47.33 | 66.52 | 66.52 | yes |
| S3253 | 91.75 | 82.799 | 23.0 | 76.67 | 83.74 | 83.74 | yes |
| S3006 | 87.95 | 72.16749999999999 | 16.6 | 55.33 | 71.82 | 71.82 | yes |
| S2828 | 55.1 | 67.23400000000001 | 20.6 | 68.67 | 63.67 | 63.67 | yes |
| S2143 | 70.73 | 77.012 | 17.5 | 58.33 | 68.69 | 68.69 | yes |
| S1839 | 91.38 | 78.4095 | 29.2 | 97.33 | 89.04 | 89.04 | yes |
| S5467 | 83.53 | 67.9785 | 11.9 | 39.67 | 63.73 | 63.73 | yes |
| S4448 (lowest) | 50.21 | 53.6245 | 6.4 | 21.33 | 41.72 | 41.72 | yes |
| S4463 (highest) | 99.59 | 84.4845 | 29.2 | 97.33 | 93.80 | 93.80 | yes |

## 4. Actual results: Engagement Score

Quartiles use linear interpolation (inclusive method). Standard deviation is shown as sample (n-1) and population (n).

| Statistic | Engagement Score |
|---|---|
| Count | 5000 |
| Minimum | 41.72 |
| Q1 (25th percentile) | 61.55 |
| Median | 68.41 |
| Q3 (75th percentile) | 75.45 |
| Maximum | 93.80 |
| Mean | 68.47 |
| Standard deviation (sample) | 9.64 |
| Standard deviation (population) | 9.64 |

For comparison, the three input scores:

| Score | Min | Q1 | Median | Q3 | Max | Mean | SD (sample) |
|---|---|---|---|---|---|---|---|
| Attendance Score | 50.01 | 62.95 | 75.67 | 87.86 | 100.00 | 75.36 | 14.39 |
| Academic Performance Score | 50.60 | 66.53 | 71.70 | 76.71 | 95.09 | 71.65 | 7.23 |
| Study Commitment Score | 16.67 | 38.33 | 58.00 | 79.00 | 100.00 | 58.40 | 23.98 |
| Engagement Score | 41.72 | 61.55 | 68.41 | 75.45 | 93.80 | 68.47 | 9.64 |

## 5. Distribution of the Engagement Score

Counts per 5-point band (lower bound inclusive, upper bound exclusive; the final band includes the maximum). Bands are for viewing the distribution only and are not engagement levels.

| Band | Students | Share | |
|---|---|---|---|
| 40 to <45 | 3 | 0.1% |  |
| 45 to <50 | 108 | 2.2% | ##### |
| 50 to <55 | 332 | 6.6% | ############### |
| 55 to <60 | 581 | 11.6% | ########################## |
| 60 to <65 | 885 | 17.7% | ####################################### |
| 65 to <70 | 878 | 17.6% | ####################################### |
| 70 to <75 | 898 | 18.0% | ######################################## |
| 75 to <80 | 662 | 13.2% | ############################# |
| 80 to <85 | 434 | 8.7% | ################### |
| 85 to <90 | 184 | 3.7% | ######## |
| 90 to <95 | 35 | 0.7% | ## |

## 6. Descriptive summary by department

The calculation is identical for every department. This table only summarizes the results.

| Department | Students | Mean | Median | SD (sample) | Min | Max | Mean Attendance | Mean Total_Score | Mean Study Commitment |
|---|---|---|---|---|---|---|---|---|---|
| Business | 1264 | 68.69 | 68.74 | 9.55 | 45.65 | 93.80 | 75.76 | 71.92 | 58.40 |
| CS | 1239 | 67.86 | 67.15 | 9.67 | 41.72 | 92.31 | 74.75 | 71.43 | 57.40 |
| Engineering | 1274 | 68.78 | 68.90 | 9.71 | 42.73 | 93.72 | 75.46 | 71.69 | 59.20 |
| Mathematics | 1223 | 68.54 | 68.42 | 9.63 | 42.40 | 92.79 | 75.45 | 71.55 | 58.61 |

## 7. Limitations and unusual data findings

Measured in this dataset:

- **The three inputs are statistically independent.** Correlations: Attendance vs Total_Score -0.014, Attendance vs Study Commitment 0.011, Total_Score vs Study Commitment -0.007. A student strong in one dimension is no more likely to be strong in another, so the Engagement Score averages three unrelated quantities.
- **The score is much narrower than its inputs** (SD 9.64 against 14.39, 7.23, 23.98), because averaging independent values cancels extremes. Engagement Scores are concentrated around the middle.
- **Equal weights do not mean equal influence.** Share of the Engagement Score's variance: Attendance 24.8%, Academic Performance 6.2%, Study Commitment 68.7%. Total_Score has the narrowest spread, so it moves the final score the least, and Study Commitment moves it the most. Correlation of Engagement Score with each input: Attendance 0.503, Academic Performance 0.237, Study Commitment 0.833.
- **Study Commitment is bounded by construction.** Observed hours range from 5.0 to 30.0, so the score runs from 16.67 to 100.00; 8 students sit at the minimum hours and 9 at the maximum. No student is below 5 or above 30 hours. The cap has not been exercised.
- **Attendance has a floor:** the lowest value is 50.01, so very-low-attendance students are not present in the data.
- **Total_Score** is itself a weighted sum of component scores (previously verified), and it already includes Participation. It was used as-is, as approved.

Assumptions and cautions (not measurements):

- The values look synthetic (flat distributions, near-zero correlations), so the results demonstrate the method and should not be read as findings about real students.
- Study hours are probably self-reported and measure quantity only. The 30-hour reference is a convenience, so students are scored relative to that reference, not to an ideal.
- There is no outside measure of engagement, so the Engagement Score is a transparent index, not a validated measurement of engagement.
- Because the formula is a simple average, a low value in one dimension can be offset by high values in the others, so two students with the same Engagement Score can have very different profiles.

## 8. Not done (by instruction)

No High/Medium/Low labels or thresholds were created or applied. No model was trained or tested. The application was not modified. Awaiting review before thresholds are discussed.

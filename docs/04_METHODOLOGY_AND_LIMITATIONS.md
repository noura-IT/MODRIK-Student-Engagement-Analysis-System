# MODRIK: methodology, evidence and limitations

This document explains how MODRIK's scoring was designed, what the evidence was at each step, and what the system cannot claim. All numbers are results actually measured on the project's dataset; where something is an assumption or an interpretation, it says so. The full working records are in the project folders `stage2_engagement_scores`, `phase1_engagement_levels`, `phase2_ml_experiments`, `phase3_recommendation_engine`.

## 1. The dataset

**Source.** The Kaggle dataset "students-grading-dataset", file `Students Performance Dataset.csv`: 5,000 students, 23 columns, SHA-256 `2AE5CDD5…EB76E`. A second file in the same download (`Students_Grading_Dataset_Biased.csv`) was examined and **excluded**: its Total_Score and Grade are statistically unrelated to the grade components (R² of 0.0015), it has about 10% blanks in three columns, and its department and income groups are deliberately skewed. The original data is never modified; MODRIK reads it once.

**What was verified in the primary file:**
- No missing values, no duplicate rows or IDs, no values outside their allowed ranges.
- `Total_Score` is an **exact weighted sum** of six component scores: 0.15 midterm + 0.25 final + 0.15 assignments + 0.10 quizzes + 0.05 participation + 0.30 projects (maximum error 2×10⁻¹³); attendance has weight 0. `Grade` is a pure threshold of Total_Score (A ≥ 90, B 80–90, C 70–80, D 60–70, F below 60).
- Almost every numeric column is evenly spread (flat) between its limits, and the non-derived columns are statistically independent of each other (|r| ≤ 0.035). Department averages differ by less than 0.5 points.
- First names and last names are drawn from only 8 and 6 values, every first name occurs with both genders, and e-mails follow a mechanical pattern.
- `Participation_Score` runs 0–100 in the data, while the supplied data dictionary says 0–10. The data was kept as stored (0–100), as decided by the project owner.

**Interpretation (an inference, not documented in the file):** these patterns indicate that the data is **synthetic**, generated column by column. Therefore results show how the method behaves, not how real students behave.

**Column decisions.**

| Group | Columns | Reason |
|---|---|---|
| Used in analysis | Student_ID, Department, Attendance (%), Midterm, Final, Assignments, Quizzes, Participation, Projects, Total_Score, Grade, Study_Hours_per_Week | Relevant to the three dimensions |
| Display only (never in analysis, scoring or models) | First_Name, Last_Name, Email, Internet_Access_at_Home | Identification and profile display |
| Excluded entirely (not even stored) | Gender, Age, Extracurricular_Activities, Parent_Education_Level, Family_Income_Level, Stress_Level, Sleep_Hours_per_Night | Sensitive or socio-economic attributes with no measured effect on any outcome; excluding them also prevents unfair use |

## 2. The three dimensions and their reliability

| Dimension | Source column | What it is | Concerns |
|---|---|---|---|
| Attendance | Attendance (%) | The attendance percentage | One figure per student, no dates or sessions, values from 50.01 to 100 (nobody below 50), so the real low tail is absent |
| Academic performance | Total_Score | The existing weighted total, used as is | It is formula-derived and already contains participation; its spread is narrow (SD 7.2) because it averages six independent scores |
| Study Commitment | Study_Hours_per_Week | Weekly hours ÷ 30 × 100, capped at 100 | Probably self-reported, a single number about quantity only (not regularity or quality); 30 is simply the highest value observed, not an ideal. **It cannot represent study behaviour fully and is treated as a partial indicator** |

The three are not equally reliable, and the data cannot show which is more reliable, because the dimensions do not correlate with each other (|r| < 0.015).

## 3. How the Engagement Percentage was chosen

1. **First calculation (v1):** equal weights (one third each), kept as a historical record in `stage2_engagement_scores`. Measured effect: because Study Commitment (spread 24) and Attendance (spread 14) vary much more than Total_Score (spread 7), the "equal" weights gave Study Commitment **69%** of the score's variation, Attendance 25% and Academic performance 6%.
2. **Comparison of three formulas** on the real data: the equal-weight formula, a standardized Study Commitment matched to attendance's spread ("Alt-A"), and the owner's proposal of 40 / 40 / 20. Under 40 / 40 / 20, the variation comes from Attendance 51.5%, Study Commitment 36.0% and Academic performance 12.5%; students who rank in the top third on both attendance and grades but land in the bottom half of the score fell from 18.4% (equal weights) to 2.3%. Ranking-based percentile scores were rejected by the owner.
3. **Approved:** 40% attendance, 40% academic performance, 20% study commitment, with Study Commitment = hours ÷ 30 × 100 (cap 100). Academic performance still has less *effective* influence than its weight suggests (12.5%); this is a property of the data, documented rather than hidden.

**Resulting distribution (5,000 students):** minimum 45.80, quartiles 64.86 / 70.36 / 76.19, maximum 93.10, mean 70.48, SD 8.03. The shape is one smooth, nearly symmetric hump with no gap or valley.

## 4. Engagement levels

Six cutoff schemes were counted on the real distribution (fixed 60/80, fixed 65/75, equal thirds, quartile ends, 20/60/20 and mean ± 1 SD). Because the distribution has no natural boundary, the cutoffs are a **policy choice**. The owner approved **Low below 60.00, Medium from 60.00 up to 80.00, High at 80.00 or above**, classified on the score rounded to two decimals, fixed but changeable by an Administrator. Result: Low 502 (10.0%), Medium 3,858 (77.2%), High 640 (12.8%). About 9.5% of students lie within one point of a cutoff, so small input changes can move students between levels. Department shares differ by about one percentage point.

## 5. Machine-learning experiments (Phase 2)

Decision Tree, Random Forest, linear/RBF Support Vector Machine and K-Means were tested with separate training and test data (70/30 stratified, five random splits), hyper-parameters chosen by cross-validation **inside the training set only**, scaling fitted inside the pipeline, and balanced metrics (accuracy is misleading because 77% of students are Medium).

| Experiment | Result |
|---|---|
| Re-learn the levels from the three formula inputs | macro-F1: Decision Tree 0.92, Random Forest 0.95, SVM 0.998. Withholding one input dropped all to 0.78–0.80 |
| Same task given the six raw components instead of Total_Score | SVM 0.997; trees lower |
| Deliberate leakage (the score itself as the only feature) | about 1.00, shown only to illustrate what a meaningless perfect score looks like |
| Predict an **independent** outcome (Grade F from attendance and study hours) | ROC-AUC 0.52, 0.52 and 0.47 across models: chance level |
| K-Means on the three dimensions | silhouette 0.36 (raw) and 0.25 (standardized), equal to shuffled-column data (0.35 and 0.25); agreement with the levels adjusted Rand index 0.08; unstable across restarts |

**Conclusion:** the levels come from a formula, so models trained on them measure fidelity to that formula and not any ability to predict real engagement; where a target is *not* built from the inputs, nothing is predictable from this data. Therefore **levels are assigned directly by the formula and thresholds, and no model is part of the running system.** Machine learning becomes meaningful only with real data that includes an independent outcome (for example later grades, completion or withdrawal).

## 6. Recommendation rules

The rules turn the three dimension scores into suggestions with a stated reason (section 5 of 03_TECHNICAL_DOCUMENTATION.md). They are transparent thresholds, not statistical findings. The approved defaults use one threshold, 60, for every dimension. On the real data this produces recommendations for about 64% of students, mostly because the study threshold (60, equal to 18 hours a week) flags 52% of students; the Administrator can change this. Role visibility follows the data a role may see, which is why Instructors see only attendance and academic recommendations and Advisors only academic ones.

## 7. Limitations (what MODRIK cannot claim)

1. **The score is not a validated measure of engagement.** There is no outside measure of engagement in the data to test it against. Levels are positions on MODRIK's own index.
2. **The data is probably synthetic.** The independence of the dimensions and the flat distributions are not what real student data looks like. The percentages in this document describe the sample, not any university.
3. **Single snapshot.** No time dimension, so no trends and no prediction of future outcomes.
4. **Study hours are weak evidence** (self-reported, one number, quantity only).
5. **Weights are a policy choice.** They were reasoned and compared, but nothing in the data shows the right weights; and equal importance on paper is not equal influence in practice (section 3).
6. **Cutoffs are a policy choice**, and levels near a cutoff are fragile.
7. **The recommended actions are untested.** There is no evidence in the data that any suggested action improves outcomes.
8. **Excluded attributes may still matter in reality.** They were excluded for fairness and relevance, which means MODRIK cannot show whether some groups are disadvantaged. That would need a deliberate, separate analysis with real data and ethical review.

## 8. Responsible use

- Use scores and levels to prompt a **human conversation**, never to decide a student's outcome automatically.
- Keep a person responsible for every follow-up; MODRIK records who did what.
- Give students and staff the explanation in "About" and this document.
- Before any use with real students: obtain the approvals your institution requires, replace the sample data, re-examine the distributions and relationships, have the weights, cutoffs and recommendation wording reviewed by the people who work with students, and measure whether follow-ups help.
- Collect only what is needed. MODRIK deliberately stores neither gender, age nor family background.

# MODRIK Phase 2: Machine-Learning Experiments

Decision Tree, Random Forest, Support Vector Machine (SVM) and K-Means on the primary dataset.

Status: **experiments complete, results for project-owner review.** No model was saved or integrated, no official score or level file was written, and the levels used here existed only in memory for the duration of the run.

## 1. Setup (fixed and approved inputs)

- Dataset: `Students Performance Dataset.csv`, SHA-256 `2AE5CDD58DAF9193B6E649044EB3642A25A69E64C032BB28CF11BB9EA48EB76E`, read-only. The Biased dataset was not used.
- Engagement Score = 0.40 x Attendance + 0.40 x Total_Score + 0.20 x Study Commitment, with Study Commitment = (Study_Hours_per_Week / 30) x 100 capped at 100. Scores were rounded to two decimals before classification.
- Levels: Low below 60.00, Medium from 60.00 up to 80.00, High at 80.00 or above (60.00 is Medium, 80.00 is High). Resulting labels: **Low 502, Medium 3858, High 640** (10.0%, 77.2%, 12.8%). Rounding moved one student from Low to Medium (score exactly 60.00) and one from Medium to High (exactly 80.00) compared with the full-precision counts in Phase 1.
- Model inputs: numeric kept columns only. Student_ID was used as a row key and never as a feature. No name, e-mail, gender, age, socio-economic or wellbeing column was read.
- Train / test: one stratified 70 / 30 split per seed (3500 train, 1500 test; test counts Low 151, Medium 1157, High 192). Hyper-parameters were chosen by 5-fold stratified cross-validation **inside the training set only** (grid search, macro-F1). The SVM scaler is fitted inside the pipeline, so test data never influences preprocessing. Every supervised result is reported on the untouched test set and repeated over 5 random splits (seeds 42, 1, 2, 3, 4); tables show mean and standard deviation across the 5 seeds.
- Environment: Python 3.15.2, scikit-learn 1.9.1, numpy 2.5.5, pandas 3.1.1. Total runtime 11.3 minutes. Fully reproducible from `run_ml_experiments.py` (fixed seeds).

## 2. The leakage problem, and how the experiments deal with it

The High / Medium / Low labels are **not observed facts about students**. They are produced by a formula from three columns, then cut at 60 and 80. Any model given those same three columns is being asked to re-discover a rule we already know. High accuracy in that setting shows that the model can imitate the formula. It does **not** show that the model can predict real engagement, because nothing in the dataset measures real engagement independently.

To make the limits visible rather than hide them, four feature sets were run:

| Set | Features | Purpose |
|---|---|---|
| F1 | Attendance, Total_Score, Study Commitment (the three formula inputs) | The honest "imitate the formula" case: how well can each algorithm reproduce the rule from its inputs? |
| F2 | Attendance and Study Commitment only (Total_Score withheld) | What happens when one formula input is unknown. Shows how far accuracy depends on seeing the exact inputs. |
| F3 | Attendance, Study Commitment and the six Total_Score components | Total_Score replaced by its six raw components (Total_Score is a fixed weighted sum of them). Tests whether models recover the composite. |
| F4 | The Engagement Score itself (deliberate leakage, invalid setup shown for illustration) | Deliberate, invalid leakage: the label is a threshold of this single feature. Shown only so that a near-perfect score is recognised as meaningless. |

In addition, a separate check (section 5) uses a target that is **not** built from the behavioral columns: whether a student has Grade F. If attendance and study hours carried real predictive information in this dataset, a model should beat chance on that target. The F label is from Total_Score thresholds, and 279 of 5000 students have it.

## 3. Supervised results: Decision Tree, Random Forest, SVM

Baselines on the seed-42 test set: always predict Medium gives accuracy 0.7713, balanced accuracy 0.3333, macro-F1 0.2903; random guessing in label proportions gives accuracy 0.6187, macro-F1 0.3360. Because 77% of students are Medium, **accuracy alone is misleading**; balanced accuracy, macro-F1 and Matthews correlation (MCC) weight the small Low and High groups properly.

### 3.1 Test-set performance, mean +- SD over 5 splits

| Features | Model | Accuracy | Balanced accuracy | Macro-F1 | MCC | CV macro-F1 (train) |
|---|---|---|---|---|---|---|
| F1 | DecisionTree | 0.9540 +- 0.0017 | 0.9167 +- 0.0043 | 0.9222 +- 0.0029 | 0.8776 | 0.9162 |
| F1 | RandomForest | 0.9691 +- 0.0042 | 0.9245 +- 0.0113 | 0.9464 +- 0.0076 | 0.9167 | 0.9422 |
| F1 | SVM | 0.9989 +- 0.0017 | 0.9984 +- 0.0033 | 0.9981 +- 0.0031 | 0.9972 | 0.9955 |
| F2 | DecisionTree | 0.8741 +- 0.0071 | 0.7561 +- 0.0311 | 0.7775 +- 0.0172 | 0.6551 | 0.7874 |
| F2 | RandomForest | 0.8712 +- 0.0213 | 0.7776 +- 0.0276 | 0.7835 +- 0.0164 | 0.6623 | 0.7974 |
| F2 | SVM | 0.8835 +- 0.0039 | 0.7851 +- 0.0114 | 0.7989 +- 0.0061 | 0.6843 | 0.8085 |
| F3 | DecisionTree | 0.8899 +- 0.0111 | 0.8248 +- 0.0197 | 0.8176 +- 0.0111 | 0.7150 | 0.8163 |
| F3 | RandomForest | 0.9357 +- 0.0109 | 0.8985 +- 0.0122 | 0.8928 +- 0.0171 | 0.8323 | 0.8880 |
| F3 | SVM | 0.9984 +- 0.0008 | 0.9985 +- 0.0012 | 0.9972 +- 0.0013 | 0.9958 | 0.9940 |
| F4 | DecisionTree (1 split) | 0.9993 +- 0.0000 | 0.9983 +- 0.0000 | 0.9990 +- 0.0000 | 0.9982 | 1.0000 |
| F4 | RandomForest (1 split) | 0.9993 +- 0.0000 | 0.9983 +- 0.0000 | 0.9990 +- 0.0000 | 0.9982 | 1.0000 |
| F4 | SVM (1 split) | 1.0000 +- 0.0000 | 1.0000 +- 0.0000 | 1.0000 +- 0.0000 | 1.0000 | 0.9990 |

Cross-validation scores (computed on training folds) and test scores agree closely in every row, so there is no sign of overfitting to the test set.

### 3.2 Per-class detail on F1 (seed 42 test set, 1,500 students)

| Model | Recall Low | Recall Medium | Recall High | Precision Low | Precision Medium | Precision High | Chosen settings |
|---|---|---|---|---|---|---|---|
| DecisionTree | 0.907 | 0.975 | 0.880 | 0.938 | 0.968 | 0.894 | class_weight=balanced, max_depth=None, min_samples_leaf=1 |
| RandomForest | 0.874 | 0.991 | 0.865 | 0.978 | 0.962 | 0.960 | class_weight=None, max_depth=None, min_samples_leaf=1 |
| SVM | 1.000 | 0.999 | 1.000 | 1.000 | 1.000 | 0.995 | C=100, class_weight=None, kernel=linear |

Confusion matrices (rows = true level, columns = predicted level, order Low / Medium / High):

- **DecisionTree**: Low -> [137, 14, 0]; Medium -> [9, 1128, 20]; High -> [0, 23, 169]
- **RandomForest**: Low -> [132, 19, 0]; Medium -> [3, 1147, 7]; High -> [0, 26, 166]
- **SVM**: Low -> [151, 0, 0]; Medium -> [0, 1156, 1]; High -> [0, 0, 192]

Random Forest feature importance on F1 (seed 42): Attendance 0.435, Total_Score 0.187, Study Commitment 0.378. This matches the Stage 2 variance analysis (Total_Score has the narrowest spread, so it decides the level least often), and it is a property of the formula and the data, not a discovery about students.

### 3.3 How simple can a rule set be and still reproduce the levels?

Decision trees of fixed depth on F1 (seed-42 split, no tuning):

| Max depth | Leaves | Accuracy | Balanced accuracy | Macro-F1 |
|---|---|---|---|---|
| 1 | 2 | 0.7713 | 0.3333 | 0.2903 |
| 2 | 4 | 0.8133 | 0.4977 | 0.4997 |
| 3 | 8 | 0.8560 | 0.7051 | 0.7333 |
| 4 | 16 | 0.8813 | 0.7190 | 0.7623 |
| 5 | 30 | 0.9160 | 0.8199 | 0.8482 |
| 6 | 50 | 0.9240 | 0.8445 | 0.8648 |
| 7 | 76 | 0.9367 | 0.8630 | 0.8863 |
| 8 | 101 | 0.9447 | 0.8910 | 0.9036 |
| 9 | 115 | 0.9420 | 0.8850 | 0.8986 |
| 10 | 124 | 0.9440 | 0.8989 | 0.9040 |

The depth-3 tree, as learned (class 0 = Low, 1 = Medium, 2 = High):

```
|--- Attendance <= 91.0
|   |--- Attendance <= 63.4
|   |   |--- Study_Commitment <= 50.5
|   |   |   |--- class: 0
|   |   |--- Study_Commitment >  50.5
|   |   |   |--- class: 1
|   |--- Attendance >  63.4
|   |   |--- Study_Commitment <= 83.5
|   |   |   |--- class: 1
|   |   |--- Study_Commitment >  83.5
|   |   |   |--- class: 1
|--- Attendance >  91.0
|   |--- Study_Commitment <= 61.5
|   |   |--- Total_Score <= 78.3
|   |   |   |--- class: 1
|   |   |--- Total_Score >  78.3
|   |   |   |--- class: 1
|   |--- Study_Commitment >  61.5
|   |   |--- Total_Score <= 65.2
|   |   |   |--- class: 1
|   |   |--- Total_Score >  65.2
|   |   |   |--- class: 2
```

### 3.4 What the supervised results mean

1. **All three algorithms reproduce the formula well from its three inputs (F1)**, far above the baselines. The linear SVM is almost exact (0.9989 accuracy) because the level boundaries, 0.4A + 0.4P + 0.2S = 60 and = 80, are flat planes, which is exactly the shape a linear SVM draws. Trees can only cut one variable at a time, so they approximate a slanted plane with a staircase and lose a few percent, mostly on the Low and High edges (see the confusion matrices). The Random Forest smooths the staircase and sits in between.
2. **Remove one input (F2) and performance drops sharply** (macro-F1 about 0.80 for the SVM, 0.78 for the tree), with roughly a quarter to a third of Low and High students missed. The models were never predicting engagement; they were reading off the formula, and without one term they cannot.
3. **Given the six raw components instead of Total_Score (F3), the SVM recovers almost everything** (0.9984) because Total_Score is itself a linear combination of them, so the boundary is still a plane. The trees do worse than on F1 because they now have to rebuild the weighted sum from six variables by splits.
4. **F4 is perfect, and worthless.** Predicting a threshold of a number from that same number is not prediction. It is included so that anyone reading a future "100% accuracy" claim knows what it looks like.
5. **None of these numbers validates the levels.** They measure fidelity to the formula. A model that scores 99.9% here would be just as accurate if the weights were 10 / 10 / 80 or the cutoffs were 50 and 90, because it would simply learn those instead.

## 4. K-Means results

K-Means is unsupervised: it was given the three scores (Attendance, Total_Score, Study Commitment) and no labels. It is evaluated on its own terms, by cluster quality and stability, and then compared with the formula levels only to ask whether the two partitions agree. **Its agreement figures are not classification accuracy and must not be read against section 3.**

K-Means was fitted on the training set only (same seed-42 split); the scaler for the standardized version was fitted on training data. Test-set figures use the fixed training centroids.

### 4.1 Choosing k (training set, with test-set silhouette for confirmation)

| Space | k | Inertia | Silhouette (train) | Silhouette (test) | Davies-Bouldin (lower is better) | Calinski-Harabasz |
|---|---|---|---|---|---|---|
| raw | 2 | 1407268 | 0.423 | 0.424 | 0.918 | 3741 |
| raw | 3 | 1113581 | 0.356 | 0.357 | 1.085 | 2824 |
| raw | 4 | 864790 | 0.315 | 0.313 | 1.167 | 2759 |
| raw | 5 | 701704 | 0.319 | 0.324 | 1.005 | 2753 |
| raw | 6 | 590111 | 0.312 | 0.305 | 0.988 | 2750 |
| raw | 7 | 533782 | 0.298 | 0.293 | 1.015 | 2594 |
| raw | 8 | 486221 | 0.280 | 0.270 | 1.076 | 2489 |
| standardized | 2 | 7880 | 0.246 | 0.243 | 1.624 | 1163 |
| standardized | 3 | 6234 | 0.247 | 0.242 | 1.296 | 1197 |
| standardized | 4 | 5077 | 0.260 | 0.257 | 1.170 | 1245 |
| standardized | 5 | 4301 | 0.258 | 0.243 | 1.108 | 1259 |
| standardized | 6 | 3617 | 0.276 | 0.257 | 1.006 | 1330 |
| standardized | 7 | 3266 | 0.261 | 0.250 | 1.043 | 1290 |
| standardized | 8 | 2941 | 0.254 | 0.242 | 1.066 | 1282 |

- In raw units, every index prefers k = 2 and quality falls steadily as k grows; the elbow is weak. In standardized units no k stands out (silhouette 0.25 to 0.28 for all k). Silhouette values of 0.25 to 0.42 indicate weak, overlapping groups rather than well separated clusters (values above 0.5 are usually taken as reasonable structure).
- **Null comparison.** Because the three dimensions are statistically independent, a dataset with the same column distributions but no joint structure should score the same. It does: with k = 3, the silhouette on independently shuffled columns is 0.354 in raw units (data: 0.356) and 0.245 standardized (data: 0.247); uniform random points in the same box give 0.301 and 0.252. **The clusters are no better than those K-Means finds in structureless data.** They are a tidy way of slicing an even spread of students, not groups that exist in the data.

### 4.2 The k = 3 solution (training set), clusters ordered by mean Engagement Score

**Raw units (Attendance and Study Commitment, with spreads of 14 and 24, dominate; Total_Score with spread 7 barely matters)**

| Cluster | Students | Mean Attendance | Mean Total_Score | Mean Study Commitment | Mean Engagement | Share Low | Share Medium | Share High |
|---|---|---|---|---|---|---|---|---|
| 0 | 1606 | 76.3 | 71.7 | 36.0 | 66.4 | 20.0% | 79.0% | 1.1% |
| 1 | 949 | 62.0 | 71.7 | 74.7 | 68.4 | 3.2% | 96.0% | 0.8% |
| 2 | 945 | 87.5 | 71.3 | 79.8 | 79.4 | 0.0% | 55.2% | 44.8% |

**Standardized units (each dimension given equal spread)**

| Cluster | Students | Mean Attendance | Mean Total_Score | Mean Study Commitment | Mean Engagement | Share Low | Share Medium | Share High |
|---|---|---|---|---|---|---|---|---|
| 0 | 1291 | 60.2 | 71.4 | 57.4 | 64.1 | 24.3% | 75.7% | 0.0% |
| 1 | 1129 | 84.7 | 72.3 | 37.0 | 70.2 | 3.3% | 93.5% | 3.2% |
| 2 | 1080 | 84.0 | 71.2 | 81.7 | 78.4 | 0.0% | 61.9% | 38.1% |

Reading the raw-unit clusters: cluster 0 is "low study hours, average attendance", cluster 1 is "low attendance, high study hours", cluster 2 is "high attendance and high study hours". Total_Score is about 71 in every cluster, so K-Means ignores academic performance almost entirely in raw units. These are profiles of behavior, which is a different thing from a level of engagement.

### 4.3 Agreement with the formula levels and stability

| Space | Adjusted Rand index vs levels (test) | Normalized mutual information (test) | Seed stability (mean ARI over 10 restarts) | Bootstrap stability (mean ARI, 20 resamples) | Refit on test vs train centroids (ARI) |
|---|---|---|---|---|---|
| raw | 0.076 | 0.239 | 0.380 (min 0.366) | 0.760 (min 0.368) | 0.847 |
| standardized | 0.061 | 0.206 | 0.511 (min 0.244) | 0.673 (min 0.265) | 0.406 |

Cross-tabulation on the test set, raw units (rows = cluster ordered low to high, columns = formula level Low / Medium / High): cluster 0: [141, 533, 6]; cluster 1: [10, 382, 1]; cluster 2: [0, 242, 185].

- Adjusted Rand index near zero (0.08 and 0.06; 0 means chance agreement, 1 means identical partitions) shows that **K-Means groups are a different partition from the levels.** They cut the data by behavior profile, while the levels cut it by a weighted total.
- Stability is moderate at best. Different random starts of the same algorithm on the same data agree with each other only at ARI 0.38 (raw) and 0.51 (standardized); several equally good but different three-way splits exist, which is what you expect when there is no real cluster structure.
- For information only: K-Means on the one-dimensional Engagement Score (k = 3, training set) places its centers at 60.7, 70.5 and 80.4, which implies cut points near 65.6 and 75.4. That is a data-driven alternative to 60 / 80, but it only slices a bell-shaped curve into thirds of its width; it does not find gaps, because there are none (Phase 1).

## 5. Independent-target check: is there any real predictive signal?

Target: Grade F (yes / no, 279 positives out of 5000). Features: Attendance and Study Commitment only, so the target is not built from the inputs. Same protocol: 70 / 30 stratified split, tuning on the training set (ROC-AUC), 5 seeds.

| Model | Test ROC-AUC, mean +- SD | Range over 5 seeds | Balanced accuracy | Recall of F students |
|---|---|---|---|---|
| DecisionTree | 0.518 +- 0.027 | 0.481 to 0.541 | 0.500 | 0.002 |
| RandomForest | 0.520 +- 0.019 | 0.501 to 0.542 | 0.502 | 0.007 |
| SVM | 0.475 +- 0.029 | 0.443 to 0.518 | 0.498 | 0.090 |

An ROC-AUC of 0.5 is coin-flipping. All three models sit at 0.47 to 0.52 and essentially never identify a failing student. **In this dataset, attendance and study hours carry no information about academic failure**, consistent with the near-zero correlations found in the audit. This is the clearest evidence that supervised accuracy on the formula labels says nothing about predicting real outcomes: the moment the label is not built from the inputs, the models have nothing to learn.

## 6. Comparison

Supervised models are compared with each other on identical test sets and metrics. K-Means is compared on cluster validity and on agreement with the levels, which is a different question.

| | Decision Tree | Random Forest | SVM (linear) | K-Means |
|---|---|---|---|---|
| Reproduces the formula levels from the 3 inputs (F1 macro-F1) | 0.922 | 0.946 | 0.998 | not a classifier (ARI vs levels 0.08) |
| Balanced accuracy, F1 | 0.917 | 0.924 | 0.998 | n/a |
| Stability across splits (SD of macro-F1) | 0.003 | 0.008 | 0.003 | restart ARI 0.38 (raw) |
| Explainable to a non-technical user | Yes: a readable set of if-then rules | Partly: feature importances only | Partly: a weighted sum, which is what the formula already is | Partly: cluster profiles |
| Adds information beyond the formula | No | No | No | Behavior profiles, but not statistically distinct from noise |
| Predicts an independent outcome (Grade F, AUC) | 0.52 | 0.52 | 0.47 | not tested (unsupervised) |
| Cost and complexity | Lowest | Moderate | Low to moderate; needs scaling | Low |

## 7. Recommendation

**For assigning Engagement Levels in MODRIK, use the approved formula and the 60 / 80 thresholds directly, not a trained model.** The formula is exact, transparent, auditable and configurable by the Administrator. Every model in this report is an approximation of it: the best (linear SVM) is 99.9% faithful, the trees 95 to 97%. An approximation that is sometimes wrong cannot be preferred over the rule it approximates, and the models learn nothing the rule does not already contain.

**If the project requires a machine-learning component to be present in the system**, the most suitable choice is the **Decision Tree**, used as an explanation and what-if tool beside the formula rather than as the source of truth:

- It turns the formula into human-readable conditions ("attendance below 63 and study commitment below 50 means Low"), which supports the Recommendation Engine and the dashboards.
- It is cheap, deterministic and easy to retrain when the Administrator changes thresholds or weights.
- Its disagreement with the formula (about 4 to 5% of students, almost all near the 60 and 80 boundaries) is itself useful: those are the borderline students.
- The Random Forest is a reasonable second choice if feature-importance displays are wanted, at the cost of explainability. The SVM is the most faithful but is just a re-fitted version of the weighted sum, so it adds nothing a reader can see.

**K-Means should not be used to define levels.** Its groups do not match the levels (ARI about 0.07), they are unstable across restarts, and their quality equals that of clusters found in structureless data. It can be offered, clearly labeled as exploratory, as a "behavior profile" view (for example, students with high study hours but low attendance), which the levels cannot show. Whether that view is wanted is a design decision for a later phase.

**Looking ahead (not a result of this dataset):** supervised learning becomes meaningful only when an outcome exists that is not derived from the inputs, such as a later-semester GPA, course completion or withdrawal. With such real data, the Random Forest would be the natural first candidate, and the Phase 2 protocol (stratified split, tuning inside the training set, several seeds, balanced metrics) can be reused unchanged.

## 8. Limitations

- The labels are formula-derived. Accuracy against them measures fidelity to the formula, not predictive ability, and does not validate the levels as measures of real engagement. This must be stated wherever the models are presented.
- The dataset appears synthetic: the dimensions are independent and the independent-target check finds no signal. Results would differ on real data.
- The Low and High classes are small (about 10% and 13%), so per-class recall figures rest on 150 to 190 test students per split.
- The SVM grid reached its upper limit for C (100) on the linear kernel; a larger C would move it marginally closer to 100%, which would not change any conclusion.
- K-Means results depend on units; the two versions shown give different clusters, and neither is "correct", because the clusters are not real structure.
- No model was tested for fairness across departments in this phase, because the levels do not differ materially by department (Phase 1) and the excluded columns were not used.

## 9. What was not done

No model was saved, deployed or integrated. No level or score was written to any official file. The dataset, v1 scores, Stage 2 and Phase 1 documents are unchanged. Phase 3 (Recommendation Engine) has not started.

## 10. Decisions for the project owner

1. Accept that Engagement Levels in MODRIK are assigned by the formula and thresholds, with no model in the decision path.
2. Decide whether a machine-learning component is required in the delivered system. If yes, approve the Decision Tree as an explanation and what-if companion (recommended), or name another model.
3. Decide whether an exploratory K-Means "behavior profile" view should appear anywhere, with its caveats, or be documented only.
4. Approve the wording that must accompany any model output in the system and documentation: that the labels are formula-derived and that model accuracy does not validate real-world engagement.
5. Confirm the four experiments are complete as specified, so that Phase 2 can be closed.

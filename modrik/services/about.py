"""Content of the About screen. The numbers that define scores and levels are read from the ACTIVE
configuration, so the explanation cannot drift from what the system actually does. The limitations and the
machine-learning summary are fixed statements with the recorded results of the Phase 2 experiments."""
from sqlalchemy.orm import Session
from .configuration import active

LIMITATIONS = [
    "The Engagement Percentage is MODRIK's own index. Levels (Low, Medium, High) are positions on that index. They are not scientifically validated measurements of real-world engagement, and no outside measure of engagement exists in the data to check them against.",
    "The sample data behind this system appears synthetic: the three dimensions are statistically independent of each other (correlations below 0.02), so results describe the method, not real students.",
    "Study Commitment rests on a single figure, reported weekly study hours, which is probably self-reported and measures only the quantity of study. The reference value of 30 hours is the highest value in the sample data, not an established ideal.",
    "The Total Grade is itself a weighted sum of six component scores (midterm, final, assignments, quizzes, participation, projects), so those components are already inside the academic dimension.",
    "Equal importance on paper is not equal influence in practice. With the original weights of 40 / 40 / 20 on the sample data, the variation of the score comes about 52% from attendance, 36% from study commitment and 13% from academic performance, because academic scores vary least between students.",
    "The cutoffs between levels are policy choices. The score distribution is a single smooth hump with no natural gaps, so the data cannot say where the boundaries should be. About one student in ten sits within one point of a cutoff, so small changes in the inputs can move students between levels.",
    "The data is a single snapshot with no time dimension, so MODRIK cannot show trends or predict future outcomes.",
    "Recommendations are transparent rules, not predictions. They suggest where staff may wish to look; they do not diagnose and they do not decide.",
]

MACHINE_LEARNING = {
    "decision": "No machine-learning model is part of the running system. Engagement Levels are always assigned directly from the Engagement Percentage and the cutoffs above.",
    "why": "The levels are produced by a formula, so any model trained to predict them from the same inputs mostly re-learns that formula. Its accuracy shows fidelity to the formula, not an ability to predict real engagement, and it can never be more reliable than the rule it imitates.",
    "experiments": "Decision Tree, Random Forest, Support Vector Machine and K-Means were tested on the sample data in Phase 2 with separate training and test data, tuning inside the training set, and repeated random splits.",
    "results": [
        "Imitating the level formula from its three inputs (macro-F1 on held-out data): Decision Tree 0.92, Random Forest 0.95, linear SVM 0.998. Withholding one input dropped all three to about 0.78 to 0.80, which shows they were reading the formula, not learning about students.",
        "Predicting an outcome not built from the inputs (whether a student has Grade F, from attendance and study hours): ROC-AUC 0.52, 0.52 and 0.47, which is chance level. In this data, attendance and study hours carry no information about academic failure.",
        "K-Means grouping of the three dimensions: silhouette 0.36, the same as on randomly shuffled data (0.35). The groups are not real structure, are unstable across restarts, and agree with the levels no better than chance (adjusted Rand index 0.08).",
    ],
    "conclusion": "Use the formula and thresholds directly. A machine-learning model becomes meaningful only with real data that includes an independent outcome, such as later grades, course completion or withdrawal.",
    "source": "Recorded in phase2_ml_experiments/PHASE2_ML_EXPERIMENTS_REPORT.md",
}


def about(db: Session) -> dict:
    cfg = active(db)
    sc = cfg.settings["scoring"]
    return {
        "configuration": {"id": cfg.id, "created_at": cfg.created_at, "note": cfg.note},
        "scoring": {
            "weights": sc["weights"],
            "study_reference_hours": sc["study_reference_hours"],
            "level_low_below": sc["level_low_below"],
            "level_high_at_or_above": sc["level_high_at_or_above"],
            "rounding": "The score is rounded to two decimals (half up) before its level is decided.",
            "boundary_rule": "A score exactly on a cutoff belongs to the higher level (for example 60.00 is Medium).",
        },
        "limitations": LIMITATIONS,
        "machine_learning": MACHINE_LEARNING,
    }

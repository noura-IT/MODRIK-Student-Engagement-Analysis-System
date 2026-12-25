"""Compatibility re-export. The implementation moved to modrik/core/scoring.py in Phase 4 (unchanged logic),
so that the application and the Phase 3 record share one implementation of the approved formula."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modrik.core.scoring import *  # noqa: F401,F403
from modrik.core.scoring import DEFAULT_SCORING, LEVELS, round2, study_commitment, engagement_level, score_student  # noqa: F401

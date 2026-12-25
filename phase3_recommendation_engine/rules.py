"""Compatibility re-export. The implementation moved to modrik/core/rules.py in Phase 4 (unchanged logic)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modrik.core.rules import *  # noqa: F401,F403
from modrik.core.rules import DEFAULT_RULES, TARGET_ROLES, ACTIONS, PRIORITY_LABEL, merged, concerns, student_priority, evaluate, for_role  # noqa: F401

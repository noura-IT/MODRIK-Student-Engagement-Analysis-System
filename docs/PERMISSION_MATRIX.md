# MODRIK permission matrix (default policy)

Generated from `modrik/security/permissions.py` by `tools/generate_reference_docs.py`. A dash means denied. Anything not listed is denied.

**The Administrator is not in the matrix.** Administrator access is fixed in code: `effective_scope` returns full access for every permission to an Administrator *before* it looks at any table row or per-user grant, so it cannot be removed, restricted or misconfigured from the Roles and permissions screen. The last active administrator also cannot be demoted or deactivated.

Only three roles are configurable: **Instructor, Academic Advisor, Coordinator** (one Coordinator for the whole university). The Administrator edits their cells in the application and can give one person an extra permission (an *individual grant*), but never beyond the fixed role limits.

| Permission | Instructor | Academic Advisor | Department Coordinator |
|---|---|---|---|
| `student.access` | assigned students | assigned students | **never** |
| `student.view_identity` | assigned students | assigned students | **never** |
| `student.view_academic` | assigned students | assigned students | **never** |
| `student.view_attendance` | assigned students | **never** | **never** |
| `student.view_study` | assigned students | **never** | **never** |
| `student.view_score` | assigned students | **never** | **never** |
| `student.edit` | **never** | **never** | **never** |
| `recommendation.view` | assigned students | assigned students | **never** |
| `stats.department` | – | – | all |
| `stats.compare_departments` | – | – | all |
| `stats.university` | – | – | all |
| `users.manage` | **never** | **never** | **never** |
| `assignments.manage` | **never** | **never** | **never** |
| `config.manage` | **never** | **never** | **never** |
| `permissions.manage` | **never** | **never** | **never** |
| `audit.view` | **never** | **never** | **never** |
| `data.import` | **never** | **never** | **never** |
| `data.export` | **never** | **never** | **never** |

**never** = a fixed role limit (`FORBIDDEN` in `permissions.py`): the matrix and individual grants cannot lift it, the Roles and permissions screen shows it as "Not allowed", and the API refuses attempts to set it. "Assigned students" means the staff member only sees the students the Administrator assigned to them (their "My Students"); nobody is assigned automatically.

## Who receives which recommendation

| Concern | Rule | Goes to | Needs |
|---|---|---|---|
| Low attendance | `ATT_LOW` | Instructor | `student.view_attendance` |
| Low academic grades | `ACA_LOW` | Academic Advisor | `student.view_academic` |
| Low study commitment | `STUDY_LOW` | Instructor | `student.view_study` |
| Low Engagement Percentage | `LEVEL_LOW` | Instructor | `student.view_score` |

Routing is fixed by the role responsibilities (a configuration that tries to change it is rejected). A staff member sees a recommendation only for a student assigned to them, only when it is routed to their role, and only when they may view the data behind it. The Administrator sees all. `MULTI`, `WATCH` and `POSITIVE` are outputs of the Phase 3 rule engine that are not concerns of their own, so they are not stored.

## Default engagement configuration (version 1)

```
{
  "scoring": {
    "weights": {
      "attendance": 0.4,
      "academic": 0.4,
      "study": 0.2
    },
    "study_reference_hours": 30.0,
    "level_low_below": 60.0,
    "level_high_at_or_above": 80.0
  },
  "rules": {
    "thresholds": {
      "attendance": 60.0,
      "academic": 60.0,
      "study": 60.0
    },
    "escalate_at_concerns": 2,
    "watch_margin": 5.0,
    "positive_feedback": true,
    "include_component_detail": true,
    "follow_up_days": 14
  },
  "routing": {
    "ATT_LOW": [
      "instructor"
    ],
    "ACA_LOW": [
      "academic_advisor"
    ],
    "STUDY_LOW": [
      "instructor"
    ],
    "LEVEL_LOW": [
      "instructor"
    ],
    "MULTI": [
      "instructor"
    ],
    "WATCH": [
      "instructor"
    ],
    "POSITIVE": [
      "instructor"
    ]
  }
}
```


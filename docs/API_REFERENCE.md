# MODRIK API reference

Generated from the code by `tools/generate_reference_docs.py`. Base path `/api/v1`. All endpoints except `/health` and `/auth/login` need a signed-in session (cookie `modrik_session`). Every state-changing request must carry the header `X-Requested-With: modrik`. Which role may call what is enforced by the backend; see PERMISSION_MATRIX.md. Errors are JSON: `{"error", "detail", "request_id"}`; common codes: 401 not signed in, 403 not allowed, 404 not found (also used for records outside your scope), 409 conflict, 413 body too large, 422 invalid input, 429 too many login attempts.

The interactive documentation (`/api/docs`) is available only when `MODRIK_ENV` is `development` or `test`.

## Authentication

| Method | Path | Parameters | Notes |
|---|---|---|---|
| POST | `/auth/change-password` | – | JSON body |
| POST | `/auth/login` | – | JSON body |
| POST | `/auth/logout` | – |  |
| GET | `/me` | – |  |
| POST | `/users/{user_id}/reset-password` | – |  |

## About

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/about` | – |  |

## Students

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/students` | search, department_id, level, has_concern, include_inactive, sort, order, page, page_size |  |
| GET | `/students/search` | q, limit |  |
| GET | `/students/{student_id}` | – |  |
| PATCH | `/students/{student_id}` | – | JSON body |
| GET | `/students/{student_id}/history` | – |  |
| GET | `/students/{student_id}/peers` | – |  |
| GET | `/students/{student_id}/staff` | – |  |

## Recommendations

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/recommendations` | rule_id, search, department_id, page, page_size |  |
| GET | `/recommendations/{rec_id}` | – |  |
| GET | `/recommendations/{rec_id}/report.pdf` | – |  |
| GET | `/students/{student_id}/recommendations` | – |  |

## Statistics

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/departments` | – |  |
| GET | `/departments/{department_id}/statistics` | – |  |
| GET | `/statistics/departments` | – |  |
| GET | `/statistics/university` | – |  |

## Configuration

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/configurations` | – |  |
| POST | `/configurations` | – | JSON body |
| GET | `/configurations/active` | – |  |
| POST | `/configurations/preview` | – | JSON body |
| POST | `/configurations/{version_id}/activate` | – |  |
| POST | `/recompute` | – |  |

## Users and assignments

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/users` | – |  |
| POST | `/users` | – | JSON body |
| GET | `/users/{user_id}` | – |  |
| PATCH | `/users/{user_id}` | – | JSON body |
| DELETE | `/users/{user_id}/students` | – | JSON body |
| GET | `/users/{user_id}/students` | – |  |
| POST | `/users/{user_id}/students` | – | JSON body |

## Permissions

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/permissions/grants/{user_id}` | – |  |
| PUT | `/permissions/grants/{user_id}` | – | JSON body |
| DELETE | `/permissions/grants/{user_id}/{permission}` | – |  |
| GET | `/permissions/matrix` | – |  |
| PUT | `/permissions/matrix` | – | JSON body |

## Audit

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/audit` | action, entity, page, page_size |  |

## Data

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/export/scores.csv` | – |  |
| POST | `/import/dataset` | – | JSON body |

## Health

| Method | Path | Parameters | Notes |
|---|---|---|---|
| GET | `/health` | – |  |


# MODRIK — Student Engagement Analysis System

MODRIK is a graduation project that turns attendance, academic performance, and weekly study commitment into an explainable student engagement index. It classifies students as Low, Medium, or High engagement and gives university staff role-specific dashboards and rule-based recommendations.

## What it includes

- Data import and validation for a 5,000-record sample student dataset
- Configurable engagement scoring (40% attendance, 40% academic performance, 20% study commitment)
- Explainable recommendations based on configurable rules
- Staff dashboards with role-based data access
- REST API and browser-based interface
- SQLite persistence, database migrations, and verified backup/restore workflows
- Automated tests for scoring, permissions, API flows, backup/restore, and security behavior

## Technology

Python, FastAPI, SQLAlchemy, SQLite, Alembic, HTML, CSS, JavaScript, and pytest/unittest.

## Important data note

The sample dataset appears synthetic. MODRIK's engagement index is a project-defined score, not a validated measure of real-world student engagement. The repository does not include the database or student dataset; provide a permitted local CSV when initializing the app.

## Run locally (Windows)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m modrik.cli init-db
.venv\Scripts\python.exe -m modrik.cli import-dataset "C:\path\to\permitted_students.csv"
.venv\Scripts\python.exe -m modrik.cli create-user admin administrator "First Administrator"
.venv\Scripts\python.exe -m modrik.cli serve
```

Then open `http://127.0.0.1:8000/app/`.

## Documentation

- [Project overview](docs/00_PROJECT_OVERVIEW.md)
- [Installation and operation](docs/01_INSTALLATION_AND_OPERATION.md)
- [User guide](docs/02_USER_GUIDE.md)
- [Technical documentation](docs/03_TECHNICAL_DOCUMENTATION.md)
- [Methodology and limitations](docs/04_METHODOLOGY_AND_LIMITATIONS.md)
- [Security](docs/05_SECURITY.md)
- [Deployment](docs/07_DEPLOYMENT.md)

## Tests

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

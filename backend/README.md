# Backend

From the repository root, activate a Python 3.12 virtual environment and run
`python -m pip install -r requirements-dev.txt`. Start the API alone with
`python -m uvicorn backend.main:app --no-access-log`. No provider or database access is needed for liveness.

For migrations against a disposable local database, export POSTGRES_HOST,
POSTGRES_DB, POSTGRES_USER and POSTGRES_PASSWORD (optional POSTGRES_PORT defaults
to 5432). Run `alembic upgrade head`. Native commands do not load .env.
Create a revision with `alembic revision -m "description"` and implement both directions.

Regenerate the pinned files after editing the inputs with Python 3.12 and uv.

```sh
uv pip compile --universal --no-header --no-annotate requirements-dev.in -o requirements-dev.txt
uv pip compile --universal --no-header --no-annotate requirements.in -c requirements-dev.txt -o requirements.txt
```

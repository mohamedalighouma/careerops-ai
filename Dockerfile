FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ backend/
COPY alembic.ini .
COPY migrations/ migrations/
USER 10001:10001
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--no-access-log"]

FROM runtime AS checks
USER root
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY tests/ tests/
USER 10001:10001
ENV RUFF_NO_CACHE=true
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

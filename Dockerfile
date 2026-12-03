# Production container. The Python version is pinned by tag; every library is
# pinned by exact version in requirements.lock. Nothing is resolved at run time.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY requirements.lock ./
RUN pip install --no-cache-dir --no-deps -r requirements.lock

COPY pyproject.toml README.md ./
COPY src ./src
COPY data ./data
COPY tests ./tests

# Fail the build, not the evaluation, if the engine cannot price.
RUN python -m bondengine verify

ENTRYPOINT ["python", "-m", "bondengine"]
CMD ["demo"]

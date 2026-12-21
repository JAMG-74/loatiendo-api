FROM python:3.13-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_VIRTUALENVS_CREATE=false

RUN pip install --no-cache-dir --upgrade pip poetry

COPY pyproject.toml poetry.lock* README.md* ./
RUN poetry install --only main --no-interaction --no-ansi --no-root

COPY loatiendo_api ./loatiendo_api
RUN poetry install --only main --no-interaction --no-ansi

EXPOSE 8000

CMD ["uvicorn", "loatiendo_api.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
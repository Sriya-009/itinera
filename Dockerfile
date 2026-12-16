FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt requirements-dev.txt ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir -r requirements.txt \
    && groupadd --system itinera && useradd --system --gid itinera --home-dir /app itinera \
    && mkdir -p /app/user_documents /app/user_indexes \
    && chown -R itinera:itinera /app
COPY --chown=itinera:itinera . .
RUN mkdir -p /app/user_documents /app/user_indexes && chown -R itinera:itinera /app/user_documents /app/user_indexes
USER itinera
EXPOSE 8000 8501
CMD ["sh", "-c", "alembic upgrade head && uvicorn backend.main:app --host 0.0.0.0 --port 8000"]

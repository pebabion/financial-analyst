FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] sqlalchemy alembic \
    psycopg2-binary pydantic pydantic-settings \
    clerk-backend-api httpx arq redis \
    deepagents langchain-anthropic sqlparse \
    langgraph-checkpoint-postgres "psycopg[binary]"

COPY . .

ENV PYTHONPATH=/app

COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

ENTRYPOINT ["./entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

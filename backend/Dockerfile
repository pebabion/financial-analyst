FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml .
RUN pip install --no-cache-dir \
    fastapi uvicorn[standard] 'sqlalchemy>=2.0,<2.1' alembic \
    psycopg2-binary pydantic pydantic-settings \
    clerk-backend-api httpx \
    'plaid-python>=40.1.0,<41' 'cryptography>=43' 'pyjwt[crypto]>=2.8,<3'

COPY . .

ENV PYTHONPATH=/app

COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

ENTRYPOINT ["./entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

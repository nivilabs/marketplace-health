# Marketplace Health Plan Finder — Backend
# Build: docker build -t planfinder-api .
# Run:   docker run -p 8000:8000 planfinder-api

FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

RUN useradd --create-home --shell /bin/bash appuser
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WORKERS:-1} --log-level info"]

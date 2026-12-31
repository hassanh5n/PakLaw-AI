FROM python:3.11-slim

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY core/ ./core/
COPY tools/manage_users.py ./tools/
COPY indexes/public/ ./indexes/public/
COPY data/public/ ./data/public/

ENV PYTHONPATH=/app/backend:/app/core:/app

EXPOSE 7860

CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "7860"]
FROM python:3.11-slim

WORKDIR /app

# Сначала зависимости (кэшируется), потом код
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY run.py .

# Данные (SQLite) — внутри контейнера; для сохранения между перезапусками
# пробросьте volume в docker-compose (см. compose-файл).
ENV POKER_DATA_DIR=/app/data
ENV PORT=8000
ENV HOST=0.0.0.0
RUN mkdir -p /app/data

EXPOSE 8000

CMD ["python", "run.py"]

FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py answer_check.py evaluate.py prompts.py record_examples.py sql_guard.py ./
COPY static ./static

ENV PYTHONUNBUFFERED=1
RUN useradd --create-home assistant
USER assistant

EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]

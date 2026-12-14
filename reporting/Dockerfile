FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY weekly_report.py scheduler.py ./

ENV PYTHONUNBUFFERED=1 \
    REPORT_OUTPUT_DIR=/reports

RUN useradd --create-home reporter && mkdir -p /reports && chown reporter /reports
USER reporter

CMD ["python", "scheduler.py"]

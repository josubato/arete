FROM python:3.12-slim

# tzdata: harmonogram demona (7:30, 21:00) liczy sie w czasie lokalnym (TZ)
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /code
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./

ENV PYTHONUNBUFFERED=1
CMD ["python", "sync_daemon.py"]

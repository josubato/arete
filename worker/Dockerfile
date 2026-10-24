FROM python:3.12-slim

# tzdata: harmonogram demona (7:30, 21:00) liczy sie w czasie lokalnym (TZ)
RUN apt-get update \
 && apt-get install -y --no-install-recommends tzdata \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /code
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt
COPY *.py ./

# bez roota; tokeny sesji Garmina w /home/app/.garth (wolumen / dysk danych)
RUN useradd --uid 10001 --create-home --home-dir /home/app app \
 && mkdir -p /home/app/.garth /code/logs \
 && chown -R app:app /home/app /code
USER app

ENV PYTHONUNBUFFERED=1
CMD ["python", "sync_daemon.py"]

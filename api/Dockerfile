FROM python:3.15-slim
WORKDIR /code
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt
COPY app ./app
# bez roota w kontenerze
RUN useradd --system --uid 10001 --no-create-home app
USER app
EXPOSE 8000
# produkcyjnie bez --reload; docker compose w dev nadpisuje komende (hot-reload)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git unzip zip ca-certificates && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# set WITH_BROWSER=1 and BROWSER_TEST=1 to test apps in a real browser (needs a bigger server)
ARG WITH_BROWSER=0
RUN if [ "$WITH_BROWSER" = "1" ]; then pip install --no-cache-dir playwright==1.* && playwright install --with-deps chromium; fi
COPY . .
RUN mkdir -p /app/data /app/backups
CMD ["python", "main.py"]

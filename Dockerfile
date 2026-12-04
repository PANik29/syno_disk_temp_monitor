FROM python:3.12-alpine
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DISKTEMP_CONFIG=/data/config.json DISKTEMP_HTTP_PORT=8787
WORKDIR /app
COPY app.py /app/app.py
COPY web/index.html /app/web/index.html
RUN mkdir -p /data && chmod 0777 /data
EXPOSE 8787
CMD ["python3", "/app/app.py"]

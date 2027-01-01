FROM python:3.13-slim
WORKDIR /app
COPY app/app.py app/claims.py app/index.html app/catalog.json ./
RUN mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENV BACKLOG_BIND=0.0.0.0 BACKLOG_PORT=8097 BACKLOG_DATA=/data PYTHONDONTWRITEBYTECODE=1
EXPOSE 8097
CMD ["python","app.py"]

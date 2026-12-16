FROM python:3.12-slim
WORKDIR /app
COPY . .
ENV TAAHADO_DATA=/app/data TAAHADO_PORT=8080
VOLUME /app/data
EXPOSE 8080
CMD ["python", "server.py"]

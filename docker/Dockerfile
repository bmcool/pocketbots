# Nanobot Gateway - Python + nanobot-ai（版本見 requirements.txt）
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

RUN mkdir -p /root/.nanobot

EXPOSE 18790

CMD ["nanobot", "gateway"]

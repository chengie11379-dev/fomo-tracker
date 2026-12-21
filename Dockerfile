# Render 部署用 Dockerfile（版本与 requirements.txt 的 playwright 对齐）
FROM mcr.microsoft.com/playwright/python:v1.66.1-jammy

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

EXPOSE 10000

CMD ["python", "serve.py"]

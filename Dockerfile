# Render 部署用 Dockerfile
FROM mcr.microsoft.com/playwright/python:v1.40.0-jammy

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Playwright 浏览器已在基础镜像预装，无需额外 install

EXPOSE 7799

CMD ["python", "serve.py"]

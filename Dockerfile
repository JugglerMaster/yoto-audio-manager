# Frontend build
FROM node:22-alpine AS frontend-build
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm install
COPY frontend ./
RUN npm run build

# Backend runtime
FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg curl && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml ./
COPY backend ./backend
RUN pip install --no-cache-dir -e .
COPY --from=frontend-build /ui/dist ./backend/static
EXPOSE 8000
ENV PYTHONUNBUFFERED=1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "backend"]

# Stage 1: Build Angular production bundle
FROM node:20-alpine AS frontend-builder
WORKDIR /build/frontend-angular
COPY frontend-angular/package.json frontend-angular/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend-angular/ ./
RUN npx ng build --configuration production

# Stage 2: Runtime Python + FastAPI serving API & Angular SPA
FROM python:3.13-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SOP_PORT=8000

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY api/ ./api/
COPY app/ ./app/
COPY data/ ./data/
COPY --from=frontend-builder /build/frontend-angular/dist/frontend-angular/browser ./frontend-angular/dist/frontend-angular/browser

EXPOSE 8000

CMD ["sh", "-c", "uvicorn api.main:app --host 0.0.0.0 --port ${SOP_PORT:-8000}"]

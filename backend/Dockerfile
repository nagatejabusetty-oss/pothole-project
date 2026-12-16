# Built from the REPO ROOT (see docker-compose.prod.yml): it needs ai/ for the model.
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Only what predict_window() needs (no data/, no training code)
COPY ai/predict.py ai/features.py ai/
COPY ai/models/rf_nospeed.joblib ai/models/
COPY ai/reports/severity_levels.json ai/reports/

COPY backend/ backend/
WORKDIR /app/backend
EXPOSE 4000
CMD ["sh", "-c", "python -m db.migrate && uvicorn main:app --host 0.0.0.0 --port 4000"]

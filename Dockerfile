FROM python:3.9-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Copiamos el modelo desde la carpeta notebooks (según estructura del repo)
COPY notebooks/ada_model_final.pkl /app/ada_model_final.pkl
COPY app.py /app/app.py

RUN pip install --no-cache-dir \
    fastapi \
    uvicorn[standard] \
    scikit-learn \
    pandas \
    joblib

EXPOSE 8000

ENV MODEL_PATH=/app/ada_model_final.pkl

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]

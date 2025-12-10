import os
from pathlib import Path
from typing import List

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, create_model, validator

DEFAULT_MODEL_PATH = Path(__file__).parent / "ada_model_final.pkl"
MODEL_PATH = os.environ.get("MODEL_PATH", str(DEFAULT_MODEL_PATH))

try:
    MODEL_BUNDLE = joblib.load(MODEL_PATH)
except Exception as exc:  # pragma: no cover - load happens at startup
    raise RuntimeError(f"No se pudo cargar el modelo desde {MODEL_PATH}: {exc}") from exc

FEATURE_COLS = MODEL_BUNDLE["feature_cols"]
THRESHOLD = float(MODEL_BUNDLE["threshold"])
PREPROCESS = MODEL_BUNDLE["preprocess"]
MODEL = MODEL_BUNDLE["model"]

# Creamos el modelo de entrada dinámicamente para validar todas las columnas esperadas
FeatureRow = create_model(
    "FeatureRow",
    **{col: (float, ...) for col in FEATURE_COLS},
)


class PredictRequest(BaseModel):
    data: List[FeatureRow]

    @validator("data")
    def validate_non_empty(cls, v: List[FeatureRow]):  # noqa: N805
        if not v:
            raise ValueError("El payload 'data' no puede estar vacío.")
        return v


app = FastAPI(title="AdaBoost Trading API", version="1.0.0")


@app.post("/predict")
def predict(request: PredictRequest):
    try:
        df = pd.DataFrame([row.dict() for row in request.data], columns=FEATURE_COLS)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Error construyendo DataFrame: {exc}")

    try:
        X = PREPROCESS.transform(df)
        proba = MODEL.predict_proba(X)[:, 1]
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error durante la inferencia: {exc}")

    predictions = (proba >= THRESHOLD).astype(int)
    return {
        "probability": proba.tolist(),
        "threshold": THRESHOLD,
        "prediction": predictions.tolist(),
    }


@app.get("/health")
def health():
    return {"status": "ok"}

# Proyecto 6 — Trading Pipeline (DM)

Pipeline completo para ingesta, transformación y generación de features diarios para tres tickers financieros usando Docker, Postgres, Jupyter y un feature-builder en Python.

---

## 📦 1. Requisitos

- Docker + Docker Compose
- Python 3 (solo si se prueba fuera de Docker)
- Jupyter Notebook (corre dentro de Docker)

---

## ⚙️ 2. Variables de entorno

Crear `.env` basado en `.env.example`:

```
PG_HOST=postgres
PG_PORT=5432
PG_DB=dm_trading_db
PG_USER=dm_admin
PG_PASSWORD=<contraseña_generada>

TICKERS=AAPL,MSFT,GOOG
START_DATE=2020-01-01
END_DATE=2025-01-01
DATA_PROVIDER=yfinance
RUN_ID=initial_load
```

---

## 🚀 3. Levantar los servicios

```bash
docker compose up -d
```

Servicios incluidos:

- Postgres
- Jupyter Notebook
- Feature Builder CLI
- Model API (FastAPI)

Acceder a Jupyter:

http://localhost:8888/?token=admin

---

## 📘 4. Ingesta de datos (RAW)

Abrir el notebook:

`notebooks/01_ingesta_prices_raw.ipynb`

Este notebook:

- Lee parámetros del .env
- Descarga precios OHLCV desde Yahoo Finance
- Estandariza columnas
- Inserta en raw.prices_daily_clean
- Valida fechas y conteos

---

## 🛠️ 5. Construir analytics.daily_features

El CLI se ejecuta así:

```bash
docker compose run --rm feature-builder \
  --mode full \
  --ticker AAPL \
  --run-id fixed_source \
  --overwrite
```

Modos disponibles:

- full            # Recrea todo el dataset del ticker
- by-date-range   # Procesa solo un rango de fechas

Tablas generadas:

- analytics.daily_features

Columnas generadas incluyen:

- date, ticker
- year, month, day_of_week
- open, high, low, close, volume
- return_close_open
- return_prev_close
- volatility_n_days
- tweet_count_lag1, sentiment_avg_lag1
- is_monday, is_friday, is_earnings_day
- run_id, ingested_at_utc

---

## ✔️ 6. Validaciones requeridas para aprobar el Proyecto 6

RAW:

- raw.prices_daily_clean contiene la cobertura completa (2020–2024)
- ~1258 filas por ticker

ANALYTICS:

- analytics.daily_features lleno usando solo el feature-builder
- Mismos conteos que RAW
- Sin duplicados (ticker + date)
- run_id consistente

CLI:

- Corre en modo full y por rango

---

## 🧹 7. Borrar containers (opcional)

```bash
docker compose down -v
```

---

## 👤 Autor

Paulo Cantos — Universidad San Francisco de Quito (Data Mining)

## Despliegue de API y Predicción
- Levantar la API del modelo: `docker-compose up -d --build model-api`
- La API expone `/predict` en el puerto 8000; requiere todas las columnas de `feature_cols` del modelo.
- Ejemplo de llamada:
```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{
    "data": [{
      "year": 2024, "month": 12, "day_of_week": 4, "is_monday": 0, "is_friday": 1,
      "return_prev_close_lag1": 0.001, "volatility_n_days_lag1": 0.02,
      "open_lag1": 185.1, "high_lag1": 187.0, "low_lag1": 184.2, "close_lag1": 186.5, "volume_lag1": 81000000,
      "return_close_open_lag1": 0.004, "return_3d_lag1": 0.006, "return_5d_lag1": 0.010, "return_10d_lag1": 0.020,
      "ma_return_5_lag1": 0.003, "ma_5": 184.9, "ma_10": 183.7, "ma_20": 182.1, "ma_ratio_10_5": 0.994,
      "range_lag1": 2.8, "body_lag1": 1.4, "upper_shadow_lag1": 0.5, "lower_shadow_lag1": 0.6,
      "vol_3d_lag1": 0.008, "vol_5d_lag1": 0.009, "vol_10d_lag1": 0.011
    }]
  }'
```
- Respuesta: JSON con `probability`, `threshold` y `prediction` aplicando el umbral 0.725 del modelo.

## Simulación y Notebook de ML
- Abrir y ejecutar de arriba a abajo `notebooks/ml_trading_classifier.ipynb` en Jupyter (servicio `jupyter`).
- El notebook entrena múltiples modelos, selecciona AdaBoost, evalúa en test 2025 (precision/recall/ROC-AUC), ajusta umbral 0.725 y ejecuta la simulación de inversión con capital inicial USD 10,000, mostrando capital final y curva de equity.

## Despliegue de API y Predicción
- Levantar la API del modelo: `docker-compose up -d --build model-api`
- La API expone `/predict` en el puerto 8000; requiere todas las columnas de `feature_cols` del modelo.
- Ejemplo de llamada:
```bash
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{
    "data": [{
      "year": 2024, "month": 12, "day_of_week": 4, "is_monday": 0, "is_friday": 1,
      "return_prev_close_lag1": 0.001, "volatility_n_days_lag1": 0.02,
      "open_lag1": 185.1, "high_lag1": 187.0, "low_lag1": 184.2, "close_lag1": 186.5, "volume_lag1": 81000000,
      "return_close_open_lag1": 0.004, "return_3d_lag1": 0.006, "return_5d_lag1": 0.010, "return_10d_lag1": 0.020,
      "ma_return_5_lag1": 0.003, "ma_5": 184.9, "ma_10": 183.7, "ma_20": 182.1, "ma_ratio_10_5": 0.994,
      "range_lag1": 2.8, "body_lag1": 1.4, "upper_shadow_lag1": 0.5, "lower_shadow_lag1": 0.6,
      "vol_3d_lag1": 0.008, "vol_5d_lag1": 0.009, "vol_10d_lag1": 0.011
    }]
  }'
```
- Respuesta: JSON con `probability`, `threshold` y `prediction` aplicando el umbral 0.725 del modelo.

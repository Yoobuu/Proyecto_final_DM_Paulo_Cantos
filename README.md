# Proyecto Final — Trading Pipeline (Data Mining)

Este repositorio contiene un **pipeline completo de trading cuantitativo**, desde la ingesta de datos financieros en bruto hasta la construcción de features, entrenamiento de modelos supervisados, selección del mejor clasificador y simulación de una estrategia basada en umbral. Todo el flujo está encapsulado en **Docker**, con servicios de Postgres, Jupyter y un Feature‑Builder modular.

---

## 1. Arquitectura del Proyecto

El proyecto se organiza en cuatro componentes principales:

### **1.1. Ingesta (RAW Layer)**
- Descarga de precios OHLCV desde Yahoo Finance vía `yfinance`.
- Limpieza, estandarización y validación temporal.
- Inserción en `raw.prices_daily_clean`.
- Notebook asociado:  
  `notebooks/01_ingesta_prices_raw.ipynb`

### **1.2. Feature Engineering (Analytics Layer)**
- Construcción de todos los features del modelo exclusivamente con *lags*, evitando leakage.
- Ejecución vía CLI dentro de Docker:
  - Modos: **full**, **by-date-range**.
- Output: `analytics.daily_features`.

Incluye:
- Retornos laggeados.
- Volatilidad.
- Medias móviles.
- Señales de precio derivadas (range, body, shadows) todas corregidas con lag para evitar mirar datos futuros.
- Señales temporales: día de la semana, is_monday, is_friday, etc.

### **1.3. Modelado (Machine Learning)**
Notebook principal de modelado:

`notebooks/ml_trading_classifier.ipynb`

Incluye:
- Definición del target: `target_up = close > open`.
- Validación y balance de clases.
- Split temporal:  
  - Train ≤ 2023  
  - Val = 2024  
  - Test = 2025
- Entrenamiento de 8 modelos:
  - Logistic Regression  
  - SVM  
  - KNN  
  - Decision Tree  
  - Random Forest  
  - Gradient Boosting  
  - AdaBoost  
  - XGBoost (si disponible)

### **Modelo ganador**
Tras comparar Accuracy, Precision, Recall, F1 y ROC‑AUC:

**El modelo ganador es: _AdaBoost_**

Razones:
- Mayor **F1** en validación.
- Comportamiento estable.
- Mejor capacidad de discriminación (ROC‑AUC).

### **Umbral óptimo**
El modelo base usa threshold = **0.50**, que da Recall=1.0.  
Para mejorar precisión sin destruir el recall, se recalibra el threshold usando validación:

Umbral final seleccionado: **0.725**

---

## 2. Simulación de Estrategia

Se simula una estrategia de trading tipo **long-only condicionado por probabilidad**:

- Capital inicial: **USD 10,000**.
- Se entra long solo si `prob ≥ 0.725`.
- Se sale al día siguiente evaluando retorno real del mercado.

Curva de capital final se genera en el notebook.

Resultados:
- Subida agresiva en abril (racha positiva).
- Meses posteriores con variaciones moderadas.
- Cierre del año ≈ **11,300 – 11,400 USD**.

---

## 3. API de Predicción (FastAPI)

El modelo productivo se expone mediante un servicio Docker:

```
docker-compose up -d --build model-api
```

Endpoint:  
`POST /predict`

Requiere todas las columnas definidas en `feature_cols`.

La API devuelve:
- `probability`
- `threshold` (=0.725)
- `prediction` final

---

## 4. Cómo ejecutar todo el pipeline

### **4.1. Levantar todos los servicios**
```
docker compose up -d
```

Incluye:
- Postgres
- Jupyter
- Feature Builder
- Model API

### **4.2. Construir features**
```
docker compose run --rm feature-builder --mode full --ticker AAPL --run-id prod
```

### **4.3. Abrir Jupyter**
http://localhost:8888/?token=admin

Ejecutar:
- `01_ingesta_prices_raw.ipynb`
- `ml_trading_classifier.ipynb`

---

## 5. Estructura del repositorio

```
dm-trading-pipeline/
│
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── README.md
│
├── notebooks/
│   ├── 01_ingesta_prices_raw.ipynb
│   └── ml_trading_classifier.ipynb
│
├── src/
│   └── feature_builder/
│       ├── build_features.py
│       └── requirements.txt
│
└── model-api/
    ├── app.py
    └── model.pkl
```

---

## 6. Validaciones requeridas

### RAW:
- Cobertura temporal completa.
- Sin duplicados.
- Tickers consistentes.

### Analytics:
- Features construidos sin leakage.
- Coincidencia 1:1 con RAW.

### ML:
- Comparación exhaustiva de modelos.
- Justificación del modelo ganador.
- Evaluación en test.
- Simulación de estrategia.
- Documentación del proceso.

---

## 7. Autor
Paulo Cantos — Universidad San Francisco de Quito  
Proyecto Final de Data Mining — 2025

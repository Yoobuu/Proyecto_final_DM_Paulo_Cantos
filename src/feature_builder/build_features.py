import os
import argparse
from datetime import datetime, timezone

import pandas as pd
import psycopg2
from psycopg2.extras import execute_values


def parse_args():
    parser = argparse.ArgumentParser(
        description="Construye la tabla analytics.daily_features a partir de raw.prices_daily"
    )

    parser.add_argument(
        "--mode", "-mode",
        choices=["full", "by-date-range"],
        required=True,
        help="full = recrear todo el dataset del ticker; by-date-range = solo un rango de fechas",
    )
    parser.add_argument(
        "--ticker", "-ticker",
        required=True,
        help="Ticker a procesar (ej: AAPL)",
    )
    parser.add_argument(
        "--start-date", "-start-date",
        help="Fecha inicio (YYYY-MM-DD) para by-date-range",
    )
    parser.add_argument(
        "--end-date", "-end-date",
        help="Fecha fin (YYYY-MM-DD) para by-date-range",
    )
    parser.add_argument(
        "--run-id", "-run-id",
        required=True,
        help="Identificador de la corrida (ej: features_v1)",
    )
    parser.add_argument(
        "--overwrite", "-overwrite",
        action="store_true",
        help="Si se pasa, borra y recrea filas del rango/ticker (idempotencia)",
    )

    return parser.parse_args()


def get_connection():
    conn = psycopg2.connect(
        host=os.environ["PG_HOST"],
        port=os.environ["PG_PORT"],
        dbname=os.environ["PG_DB"],
        user=os.environ["PG_USER"],
        password=os.environ["PG_PASSWORD"],
    )
    return conn


def ensure_daily_features_table(conn, schema_raw: str, schema_analytics: str):
    """
    Crea el schema analytics y la tabla daily_features si no existen.
    Incluye PRIMARY KEY (date, ticker) para poder hacer upsert/borrar por rango.
    """

    create_sql = f"""
    CREATE SCHEMA IF NOT EXISTS {schema_analytics};

    CREATE TABLE IF NOT EXISTS {schema_analytics}.daily_features (
        date                DATE        NOT NULL,
        ticker              TEXT        NOT NULL,
        year                INTEGER,
        month               INTEGER,
        day_of_week         INTEGER,
        open                DOUBLE PRECISION,
        high                DOUBLE PRECISION,
        low                 DOUBLE PRECISION,
        close               DOUBLE PRECISION,
        volume              BIGINT,
        return_close_open   DOUBLE PRECISION,
        return_prev_close   DOUBLE PRECISION,
        volatility_n_days   DOUBLE PRECISION,
        tweet_count_lag1    BIGINT,
        sentiment_avg_lag1  DOUBLE PRECISION,
        is_monday           BOOLEAN,
        is_friday           BOOLEAN,
        is_earnings_day     BOOLEAN,
        run_id              TEXT        NOT NULL,
        ingested_at_utc     TIMESTAMPTZ NOT NULL,
        PRIMARY KEY (date, ticker)
    );
    """

    cur = conn.cursor()
    cur.execute(create_sql)
    conn.commit()
    cur.close()


def get_date_range_for_full(conn, schema_raw: str, ticker: str):
    """
    Si mode = full, tomamos min/max date desde raw.prices_daily para ese ticker.
    """
    sql = f"""
    SELECT MIN(date), MAX(date)
    FROM {schema_raw}.prices_daily
    WHERE ticker = %s;
    """

    cur = conn.cursor()
    cur.execute(sql, (ticker,))
    min_date, max_date = cur.fetchone()
    cur.close()
    return min_date, max_date


def load_raw_prices(conn, schema_raw: str, ticker: str, start_date, end_date):
    """
    Carga los datos de raw.prices_daily en un DataFrame ordenado por fecha.
    """
    sql = f"""
    SELECT date, ticker, open, high, low, close, adj_close, volume
    FROM {schema_raw}.prices_daily_clean
    WHERE ticker = %s
      AND date BETWEEN %s AND %s
    ORDER BY date;
    """

    df = pd.read_sql(
        sql,
        conn,
        params=(ticker, start_date or "1900-01-01", end_date or "2100-01-01"),
    )
    return df


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Construye las columnas requeridas para analytics.daily_features.
    - year, month, day_of_week
    - return_close_open
    - return_prev_close
    - volatility_n_days (ej: 5 días)
    - is_monday, is_friday, is_earnings_day
    - tweet_count_lag1, sentiment_avg_lag1 (por ahora vacías / NaN)
    """

    if df.empty:
        return df

    # Asegurar que date sea datetime para usar dt.*
    df["date"] = pd.to_datetime(df["date"])

    # Identificación del día
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["day_of_week"] = df["date"].dt.dayofweek  # 0 = lunes, 4 = viernes, etc.

    # Mercado
    df["return_close_open"] = (df["close"] - df["open"]) / df["open"]
    df["return_prev_close"] = df["close"].pct_change()

    # Volatilidad n días (tomamos 5 días como n)
    df["volatility_n_days"] = df["return_prev_close"].rolling(window=5).std()

    # Flags de día
    df["is_monday"] = df["day_of_week"] == 0
    df["is_friday"] = df["day_of_week"] == 4

    # Por ahora no tenemos calendario de earnings → dejamos False
    df["is_earnings_day"] = False

    # Derivadas de Twitter: aún no tenemos tweets, dejamos NaN / None
    df["tweet_count_lag1"] = None
    df["sentiment_avg_lag1"] = None

    return df


def delete_existing_rows(conn, schema_analytics: str, ticker: str, start_date, end_date):
    """
    Para idempotencia: borra filas existentes del rango (ticker, date_range)
    antes de insertar de nuevo.
    """
    sql = f"""
    DELETE FROM {schema_analytics}.daily_features
    WHERE ticker = %s
      AND date BETWEEN %s AND %s;
    """
    cur = conn.cursor()
    cur.execute(sql, (ticker, start_date, end_date))
    deleted = cur.rowcount
    conn.commit()
    cur.close()
    return deleted


def insert_features(conn, schema_analytics: str, df: pd.DataFrame, run_id: str):
    """
    Inserta los registros ya transformados en analytics.daily_features.
    """

    if df.empty:
        print("No hay filas para insertar (DataFrame vacío).")
        return 0

    # Asegurar tipos Python nativos para evitar problemas con psycopg2
    df = df.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df["open"] = df["open"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)
    df["close"] = df["close"].astype(float)
    df["volume"] = df["volume"].fillna(0).astype(int)
    df["return_close_open"] = df["return_close_open"].astype(float)
    df["return_prev_close"] = df["return_prev_close"].astype(float)
    df["volatility_n_days"] = df["volatility_n_days"].astype(float)

    # ingested_at_utc → mismo timestamp para toda la corrida
    ingested_at = datetime.now(timezone.utc)

    records = []
    for _, row in df.iterrows():
        records.append(
            (
                row["date"],
                row["ticker"],
                int(row["year"]),
                int(row["month"]),
                int(row["day_of_week"]),
                float(row["open"]),
                float(row["high"]),
                float(row["low"]),
                float(row["close"]),
                int(row["volume"]),
                float(row["return_close_open"]),
                float(row["return_prev_close"]) if pd.notnull(row["return_prev_close"]) else None,
                float(row["volatility_n_days"]) if pd.notnull(row["volatility_n_days"]) else None,
                row["tweet_count_lag1"],
                row["sentiment_avg_lag1"],
                bool(row["is_monday"]),
                bool(row["is_friday"]),
                bool(row["is_earnings_day"]),
                run_id,
                ingested_at,
            )
        )

    insert_sql = f"""
    INSERT INTO {schema_analytics}.daily_features (
        date, ticker, year, month, day_of_week,
        open, high, low, close, volume,
        return_close_open, return_prev_close, volatility_n_days,
        tweet_count_lag1, sentiment_avg_lag1,
        is_monday, is_friday, is_earnings_day,
        run_id, ingested_at_utc
    ) VALUES %s;
    """

    cur = conn.cursor()
    execute_values(cur, insert_sql, records)
    conn.commit()
    inserted = len(records)
    cur.close()
    return inserted


def main():
    args = parse_args()

    ticker = args.ticker.upper()
    mode = args.mode
    run_id = args.run_id
    overwrite = args.overwrite

    schema_raw = os.environ.get("PG_SCHEMA_RAW", "raw")
    schema_analytics = os.environ.get("PG_SCHEMA_ANALYTICS", "analytics")

    conn = get_connection()
    ensure_daily_features_table(conn, schema_raw, schema_analytics)

    # Determinar rango de fechas
    if mode == "full":
        start_date = os.environ.get("START_DATE", "1900-01-01")
        end_date = os.environ.get("END_DATE", "2100-01-01")
    else:  # by-date-range
        if not args.start_date or not args.end_date:
            raise ValueError("Para mode=by-date-range debes pasar --start-date y --end-date")
        start_date = args.start_date
        end_date = args.end_date

    print(f"Procesando ticker={ticker}, rango={start_date} → {end_date}, mode={mode}, run_id={run_id}")

    # Cargar datos de raw
    print("DEBUG → start_date:", start_date)
    print("DEBUG → end_date:", end_date)
    df_raw = load_raw_prices(conn, schema_raw, ticker, start_date, end_date)
    if df_raw.empty:
        print("No se encontraron datos en raw.prices_daily para ese rango/ticker.")
        conn.close()
        return

    # Calcular features
    df_feat = compute_features(df_raw)
    print("DEBUG → df_feat shape:", df_feat.shape)
    print(df_feat.head())
    print(df_feat.tail())

    dups = df_feat[df_feat.duplicated(subset=["date", "ticker"], keep=False)]
    print("DEBUG → duplicates in df_feat:", dups.shape)
    print(dups.head(20))

    # Idempotencia: borrar antes si overwrite
    deleted = 0
    if overwrite:
        deleted = delete_existing_rows(conn, schema_analytics, ticker, start_date, end_date)
        print(f"Filas previas borradas en analytics.daily_features: {deleted}")

    # Insertar nuevas filas
    inserted = insert_features(conn, schema_analytics, df_feat, run_id)

    # Logs finales
    min_date = df_feat["date"].min()
    max_date = df_feat["date"].max()
    print(f"Filas insertadas: {inserted}")
    print(f"Rango final en analytics.daily_features para {ticker}: {min_date} → {max_date}")

    conn.close()


if __name__ == "__main__":
    main()

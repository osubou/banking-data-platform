import sys
from datetime import datetime, timezone

import awswrangler as wr
import pandas as pd
from awsglue.utils import getResolvedOptions

ENTITY_CONTRACTS = {
    "customers_kyc": {
        "source_system": "KYC_COMPLIANCE_HUB",
        "timestamp_cols": ["updated_at"],
        "dtype": {
            "customer_id": "string",
            "full_name": "string",
            "nationality": "string",
            "emirate": "string",
            "segment": "string",
            "aml_risk_rating": "string",
            "kyc_status": "string",
            "onboarding_date": "string",
            "updated_at": "timestamp",
            "_ingested_at": "timestamp",
            "_source_system": "string",
            "_source_file": "string",
            "_batch_date": "string",
        },
    },
    "accounts": {
        "source_system": "CORE_BANKING_T24",
        "timestamp_cols": ["updated_at"],
        "dtype": {
            "account_id": "string",
            "customer_id": "string",
            "iban": "string",
            "account_type": "string",
            "currency": "string",
            "account_status": "string",
            "current_balance": "double",
            "opened_at": "string",
            "updated_at": "timestamp",
            "_ingested_at": "timestamp",
            "_source_system": "string",
            "_source_file": "string",
            "_batch_date": "string",
        },
    },
    "transactions": {
        "source_system": "CORE_BANKING_T24",
        "timestamp_cols": ["transaction_ts"],
        "dtype": {
            "transaction_id": "string",
            "account_id": "string",
            "customer_id": "string",
            "transaction_type": "string",
            "channel": "string",
            "direction": "string",
            "amount": "double",
            "fee_amount": "double",
            "currency": "string",
            "status": "string",
            "merchant_category": "string",
            "transaction_ts": "timestamp",
            "_ingested_at": "timestamp",
            "_source_system": "string",
            "_source_file": "string",
            "_batch_date": "string",
        },
    },
    "fx_rates": {
        "source_system": "TREASURY_FX_FEED",
        "timestamp_cols": ["updated_at"],
        "dtype": {
            "rate_date": "string",
            "base_currency": "string",
            "quote_currency": "string",
            "rate_to_aed": "double",
            "rate_to_usd": "double",
            "updated_at": "timestamp",
            "_ingested_at": "timestamp",
            "_source_system": "string",
            "_source_file": "string",
            "_batch_date": "string",
        },
    },
}


def ingest_entity(bucket: str, bronze_db: str, batch_date: str, entity: str, contract: dict):
    landing_path = f"s3://{bucket}/landing/{entity}/batch_date={batch_date}/"
    bronze_path = f"s3://{bucket}/raw/{entity}/"

    print(f"[{entity}] Leyendo CSV desde {landing_path} ...")
    df = wr.s3.read_csv(path=landing_path, dtype=str)

    if df.empty:
        raise ValueError(f"Contrato violado: el archivo en {landing_path} está vacío.")

    expected_business_cols = [c for c in contract["dtype"].keys() if not c.startswith("_")]
    missing_cols = set(expected_business_cols) - set(df.columns)
    if missing_cols:
        raise ValueError(f"Contrato violado en {entity}: faltan columnas {missing_cols}")

    # Cast numérico y timestamps en UTC naive (estándar Athena Parquet)
    for col, col_type in contract["dtype"].items():
        if col.startswith("_"):
            continue
        if col_type == "double":
            df[col] = pd.to_numeric(df[col], errors="raise")
        elif col in contract["timestamp_cols"]:
            df[col] = pd.to_datetime(df[col], utc=True).dt.tz_localize(None)

    # Columnas técnicas de auditoría y linaje
    ingested_ts = datetime.now(timezone.utc).replace(tzinfo=None)
    df["_ingested_at"] = pd.Timestamp(ingested_ts)
    df["_source_system"] = contract["source_system"]
    df["_source_file"] = landing_path
    df["_batch_date"] = batch_date

    # Escritura idempotente: overwrite_partitions solo reemplaza el batch_date actual
    wr.s3.to_parquet(
        df=df,
        path=bronze_path,
        dataset=True,
        partition_cols=["_batch_date"],
        mode="overwrite_partitions",
        compression="snappy",
        database=bronze_db,
        table=entity,
        dtype=contract["dtype"],
    )
    print(f"[{entity}] OK -> {len(df):,} filas escritas en {bronze_db}.{entity} (partición _batch_date={batch_date})")


def main():
    args = getResolvedOptions(sys.argv, ["BUCKET_NAME", "BRONZE_DB", "BATCH_DATE"])
    bucket = args["BUCKET_NAME"]
    bronze_db = args["BRONZE_DB"]
    batch_date = args["BATCH_DATE"]

    print(f"Iniciando Glue Job Landing -> Bronze | batch_date={batch_date} | db={bronze_db}")
    for entity, contract in ENTITY_CONTRACTS.items():
        ingest_entity(bucket, bronze_db, batch_date, entity, contract)
    print("Glue Job finalizado con éxito.")


if __name__ == "__main__":
    main()
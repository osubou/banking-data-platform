import argparse
import io
import random
from datetime import datetime, timedelta, timezone

import boto3
import pandas as pd
from faker import Faker

# Tipo de cambio oficial fijo del Banco Central de EAU (CBUAE)
CBUAE_USD_TO_AED = 3.6725

EMIRATES = [
    "Dubai", "Abu Dhabi", "Sharjah", "Ajman",
    "Ras Al Khaimah", "Fujairah", "Umm Al Quwain"
]
EMIRATE_WEIGHTS = [0.45, 0.30, 0.13, 0.05, 0.04, 0.02, 0.01]

NATIONALITIES = ["AE", "IN", "PK", "GB", "EG", "PH", "SA", "LB", "FR", "US"]
SEGMENTS = ["RETAIL_MASS", "RETAIL_AFFLUENT", "PRIVATE_WEALTH", "SME"]
SEGMENT_WEIGHTS = [0.55, 0.25, 0.07, 0.13]

ACCOUNT_TYPES = [
    "CONVENTIONAL_CURRENT",
    "SAVINGS",
    "ISLAMIC_MUDARABAH",
    "CRYPTO_WALLET",
]
CURRENCIES = ["AED", "USD", "EUR"]
CURRENCY_WEIGHTS = [0.70, 0.20, 0.10]

CHANNELS = [
    "MOBILE_APP", "WEB_BANKING", "POS_TERMINAL",
    "ATM", "BRANCH", "API_OPEN_BANKING"
]
MERCHANT_CATEGORIES = [
    "RETAIL", "GROCERIES", "TRAVEL", "REAL_ESTATE",
    "CRYPTO_EXCHANGE", "UTILITIES", "TRANSFER", "TELECOM"
]


def make_uae_iban(rng: random.Random, acc_num: int) -> str:
    """Genera un IBAN de EAU válido de 23 caracteres: AE + 2 dígitos control + 3 banco + 16 cuenta."""
    check_digits = f"{rng.randint(10, 99)}"
    bank_code = "033"  # Código bancario ficticio EAU
    account_part = f"{acc_num:016d}"
    return f"AE{check_digits}{bank_code}{account_part}"


def build_base_customers_and_accounts(batch_date: datetime):
    """Genera de forma determinista la cartera base de clientes y cuentas (Día 1)."""
    rng = random.Random(42)
    fake = Faker()
    Faker.seed(42)

    batch_ts = batch_date.replace(hour=18, minute=0, second=0, tzinfo=timezone.utc)
    customers = []

    for i in range(1, 1001):
        cid = f"CUST_{i:05d}"
        segment = rng.choices(SEGMENTS, weights=SEGMENT_WEIGHTS, k=1)[0]
        aml_risk = rng.choices(["LOW", "MEDIUM", "HIGH"], weights=[0.75, 0.20, 0.05], k=1)[0]
        kyc_status = (
            "ENHANCED_DUE_DILIGENCE" if aml_risk == "HIGH" and rng.random() < 0.5
            else rng.choices(["VERIFIED", "PENDING_REVIEW"], weights=[0.94, 0.06], k=1)[0]
        )
        onboarding_days_ago = rng.randint(30, 1500)
        onboarding_dt = (batch_date - timedelta(days=onboarding_days_ago)).strftime("%Y-%m-%d")

        customers.append({
            "customer_id": cid,
            "full_name": fake.name(),
            "nationality": rng.choice(NATIONALITIES),
            "emirate": rng.choices(EMIRATES, weights=EMIRATE_WEIGHTS, k=1)[0],
            "segment": segment,
            "aml_risk_rating": aml_risk,
            "kyc_status": kyc_status,
            "onboarding_date": onboarding_dt,
            "updated_at": (batch_ts - timedelta(minutes=rng.randint(1, 300))).strftime("%Y-%m-%d %H:%M:%S"),
        })

    accounts = []
    acc_counter = 1
    for cust in customers:
        # Cada cliente tiene entre 1 y 3 cuentas
        num_accounts = rng.choices([1, 2, 3], weights=[0.35, 0.45, 0.20], k=1)[0]
        chosen_types = rng.sample(ACCOUNT_TYPES, k=num_accounts)

        for acc_type in chosen_types:
            aid = f"ACC_{acc_counter:06d}"
            currency = (
                "USD" if acc_type == "CRYPTO_WALLET" and rng.random() < 0.6
                else rng.choices(CURRENCIES, weights=CURRENCY_WEIGHTS, k=1)[0]
            )
            iban = None if acc_type == "CRYPTO_WALLET" else make_uae_iban(rng, acc_counter)
            base_bal = {
                "RETAIL_MASS": rng.uniform(2_000, 85_000),
                "RETAIL_AFFLUENT": rng.uniform(50_000, 450_000),
                "PRIVATE_WEALTH": rng.uniform(500_000, 5_000_000),
                "SME": rng.uniform(100_000, 2_500_000),
            }[cust["segment"]]

            # Ajustar magnitud si la divisa es USD/EUR
            divisor = 1.0 if currency == "AED" else (CBUAE_USD_TO_AED if currency == "USD" else 4.0)
            balance = round(base_bal / divisor, 2)

            accounts.append({
                "account_id": aid,
                "customer_id": cust["customer_id"],
                "iban": iban,
                "account_type": acc_type,
                "currency": currency,
                "account_status": rng.choices(["ACTIVE", "DORMANT", "FROZEN"], weights=[0.93, 0.05, 0.02], k=1)[0],
                "current_balance": balance,
                "opened_at": cust["onboarding_date"],
                "updated_at": cust["updated_at"],
            })
            acc_counter += 1

    return customers, accounts


def generate_fx_rates(batch_date: datetime, days_back: int) -> pd.DataFrame:
    rng = random.Random(101)
    rows = []
    batch_ts = batch_date.replace(hour=17, minute=0, second=0, tzinfo=timezone.utc)

    for d in range(days_back, -1, -1):
        dt = (batch_date - timedelta(days=d)).strftime("%Y-%m-%d")
        eur_to_aed = round(3.96 + rng.uniform(-0.06, 0.08), 6)

        for cur, rate in [("AED", 1.0), ("USD", CBUAE_USD_TO_AED), ("EUR", eur_to_aed)]:
            rows.append({
                "rate_date": dt,
                "base_currency": cur,
                "quote_currency": "AED",
                "rate_to_aed": rate,
                "rate_to_usd": round(rate / CBUAE_USD_TO_AED, 6),
                "updated_at": batch_ts.strftime("%Y-%m-%d %H:%M:%S"),
            })
    return pd.DataFrame(rows)


def generate_transactions(
    accounts: list[dict],
    customers: list[dict],
    batch_date: datetime,
    n_txns: int,
    days_window: int,
    seed: int,
    txn_start_idx: int = 1,
) -> pd.DataFrame:
    rng = random.Random(seed)
    cust_risk = {c["customer_id"]: c["aml_risk_rating"] for c in customers}
    active_accounts = [a for a in accounts if a["account_status"] == "ACTIVE"]

    rows = []
    txn_id = txn_start_idx

    for _ in range(n_txns):
        acc = rng.choice(active_accounts)
        acc_type = acc["account_type"]

        if acc_type == "CRYPTO_WALLET":
            txn_type = rng.choice(["CRYPTO_BUY", "CRYPTO_SELL"])
            channel = rng.choice(["MOBILE_APP", "WEB_BANKING", "API_OPEN_BANKING"])
            merchant = "CRYPTO_EXCHANGE"
        elif acc_type == "ISLAMIC_MUDARABAH":
            txn_type = rng.choices(
                ["LOCAL_TRANSFER_UAEFTS", "CARD_PAYMENT", "ISLAMIC_PROFIT_CREDIT", "SALARY_CREDIT"],
                weights=[0.40, 0.35, 0.15, 0.10],
                k=1,
            )[0]
            channel = rng.choice(CHANNELS)
            merchant = rng.choice(MERCHANT_CATEGORIES)
        else:
            txn_type = rng.choices(
                ["LOCAL_TRANSFER_UAEFTS", "INTL_WIRE_SWIFT", "CARD_PAYMENT", "SALARY_CREDIT", "ATM_WITHDRAWAL"],
                weights=[0.35, 0.12, 0.35, 0.10, 0.08],
                k=1,
            )[0]
            channel = rng.choice(CHANNELS)
            merchant = rng.choice(MERCHANT_CATEGORIES)

        direction = (
            "CREDIT" if txn_type in ("SALARY_CREDIT", "ISLAMIC_PROFIT_CREDIT", "CRYPTO_SELL")
            else "DEBIT"
        )

        # Importe realista en divisa de la cuenta
        raw_amount = round(rng.lognormvariate(7.0, 1.15), 2)
        amount = min(max(raw_amount, 25.0), 42_000.0)
        if acc["currency"] != "AED":
            amount = round(amount / CBUAE_USD_TO_AED, 2)

        # Comisión / Ujrah (en banca islámica nunca hay interés, solo comisión por servicio)
        fee_rate = {
            "INTL_WIRE_SWIFT": 0.008,
            "CRYPTO_BUY": 0.012,
            "CRYPTO_SELL": 0.012,
            "LOCAL_TRANSFER_UAEFTS": 0.001,
        }.get(txn_type, 0.0)
        fee_amount = round(amount * fee_rate, 2)

        delta_seconds = rng.randint(0, max(days_window, 1) * 86400 - 1)
        ts = batch_date.replace(hour=23, minute=59, second=0, tzinfo=timezone.utc) - timedelta(seconds=delta_seconds)

        rows.append({
            "transaction_id": f"TXN_{txn_id:08d}",
            "account_id": acc["account_id"],
            "customer_id": acc["customer_id"],
            "transaction_type": txn_type,
            "channel": channel,
            "direction": direction,
            "amount": amount,
            "fee_amount": fee_amount,
            "currency": acc["currency"],
            "status": rng.choices(["POSTED", "PENDING", "FAILED"], weights=[0.95, 0.03, 0.02], k=1)[0],
            "merchant_category": merchant,
            "transaction_ts": ts.strftime("%Y-%m-%d %H:%M:%S"),
        })
        txn_id += 1

    # --- ESCENARIO AML 1: Smurfing / Structuring (4-5 txns cerca del umbral 55k AED en < 24h) ---
    aed_accounts = [a for a in active_accounts if a["currency"] == "AED"]
    smurf_accounts = rng.sample(aed_accounts, k=5)
    for acc in smurf_accounts:
        base_ts = batch_date.replace(hour=10, minute=0, second=0, tzinfo=timezone.utc)
        for k in range(5):
            rows.append({
                "transaction_id": f"TXN_{txn_id:08d}",
                "account_id": acc["account_id"],
                "customer_id": acc["customer_id"],
                "transaction_type": "LOCAL_TRANSFER_UAEFTS",
                "channel": "MOBILE_APP",
                "direction": "DEBIT",
                "amount": round(rng.uniform(47_000.0, 54_500.0), 2),
                "fee_amount": 5.00,
                "currency": "AED",
                "status": "POSTED",
                "merchant_category": "TRANSFER",
                "transaction_ts": (base_ts + timedelta(hours=k * 2, minutes=rng.randint(5, 45))).strftime("%Y-%m-%d %H:%M:%S"),
            })
            txn_id += 1

    # --- ESCENARIO AML 2: Movimientos inusuales de clientes HIGH risk (> 120,000 AED) ---
    high_risk_accounts = [a for a in active_accounts if cust_risk.get(a["customer_id"]) == "HIGH"]
    for acc in rng.sample(high_risk_accounts, k=min(4, len(high_risk_accounts))):
        amount_in_cur = 150_000.0 if acc["currency"] == "AED" else round(150_000.0 / CBUAE_USD_TO_AED, 2)
        rows.append({
            "transaction_id": f"TXN_{txn_id:08d}",
            "account_id": acc["account_id"],
            "customer_id": acc["customer_id"],
            "transaction_type": "INTL_WIRE_SWIFT",
            "channel": "WEB_BANKING",
            "direction": "DEBIT",
            "amount": amount_in_cur,
            "fee_amount": round(amount_in_cur * 0.008, 2),
            "currency": acc["currency"],
            "status": "POSTED",
            "merchant_category": "TRANSFER",
            "transaction_ts": batch_date.replace(hour=15, minute=30, second=0, tzinfo=timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        })
        txn_id += 1

    # --- INYECCIÓN DE DUPLICADOS INTENCIONADOS (para validar deduplicación en Silver) ---
    duplicates = [dict(r) for r in rows[:20]]
    rows.extend(duplicates)

    return pd.DataFrame(rows)


def upload_df_to_s3(s3_client, bucket: str, entity: str, batch_date_str: str, df: pd.DataFrame):
    key = f"landing/{entity}/batch_date={batch_date_str}/{entity}_{batch_date_str}.csv"
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    s3_client.put_object(Bucket=bucket, Key=key, Body=buf.getvalue().encode("utf-8"))
    print(f"  [OK] s3://{bucket}/{key} ({len(df):,} filas)")


def main():
    parser = argparse.ArgumentParser(description="Generador sintético UAE Banking -> S3 Landing")
    parser.add_argument("--bucket", required=True, help="Nombre del bucket S3 Data Lake")
    parser.add_argument("--batch-date", required=True, help="Fecha del lote (YYYY-MM-DD)")
    parser.add_argument("--mode", choices=["day1", "day2"], default="day1")
    args = parser.parse_args()

    batch_date = datetime.strptime(args.batch_date, "%Y-%m-%d")
    s3 = boto3.client("s3")

    print(f"Generando lote [{args.mode.upper()}] para fecha {args.batch_date}...")

    base_date_day1 = batch_date if args.mode == "day1" else (batch_date - timedelta(days=1))
    customers, accounts = build_base_customers_and_accounts(base_date_day1)

    if args.mode == "day1":
        # Inyectar 10 duplicados de clientes con timestamp 5 min posterior para probar deduplicación
        dups = []
        for c in customers[:10]:
            c_copy = dict(c)
            ts = datetime.strptime(c_copy["updated_at"], "%Y-%m-%d %H:%M:%S") + timedelta(minutes=5)
            c_copy["updated_at"] = ts.strftime("%Y-%m-%d %H:%M:%S")
            dups.append(c_copy)

        df_customers = pd.DataFrame(customers + dups)
        df_accounts = pd.DataFrame(accounts)
        df_txns = generate_transactions(
            accounts, customers, batch_date, n_txns=20_000, days_window=30, seed=42, txn_start_idx=1
        )
        df_fx = generate_fx_rates(batch_date, days_back=35)
    else:
        # Día 2: Mutaciones de riesgo AML/KYC (para SCD Type 2 en dbt snapshots) + altas nuevas
        rng = random.Random(99)
        fake = Faker()
        Faker.seed(99)
        batch_ts_str = batch_date.replace(hour=18, minute=15, second=0, tzinfo=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        mutated_customers = []
        for c in customers[:15]:
            c_mod = dict(c)
            c_mod["aml_risk_rating"] = "HIGH"
            c_mod["kyc_status"] = "ENHANCED_DUE_DILIGENCE"
            c_mod["updated_at"] = batch_ts_str
            mutated_customers.append(c_mod)

        # 30 clientes nuevos en Día 2
        new_customers = []
        new_accounts = []
        acc_idx = len(accounts) + 1
        for i in range(1001, 1031):
            cid = f"CUST_{i:05d}"
            new_customers.append({
                "customer_id": cid,
                "full_name": fake.name(),
                "nationality": rng.choice(NATIONALITIES),
                "emirate": rng.choices(EMIRATES, weights=EMIRATE_WEIGHTS, k=1)[0],
                "segment": rng.choices(SEGMENTS, weights=SEGMENT_WEIGHTS, k=1)[0],
                "aml_risk_rating": "LOW",
                "kyc_status": "VERIFIED",
                "onboarding_date": args.batch_date,
                "updated_at": batch_ts_str,
            })
            acc_type = rng.choice(ACCOUNT_TYPES)
            new_accounts.append({
                "account_id": f"ACC_{acc_idx:06d}",
                "customer_id": cid,
                "iban": None if acc_type == "CRYPTO_WALLET" else make_uae_iban(rng, acc_idx),
                "account_type": acc_type,
                "currency": "AED",
                "account_status": "ACTIVE",
                "current_balance": round(rng.uniform(10_000, 150_000), 2),
                "opened_at": args.batch_date,
                "updated_at": batch_ts_str,
            })
            acc_idx += 1

        df_customers = pd.DataFrame(mutated_customers + new_customers)
        df_accounts = pd.DataFrame(new_accounts)
        all_accounts = accounts + new_accounts
        all_customers = customers + new_customers
        df_txns = generate_transactions(
            all_accounts, all_customers, batch_date, n_txns=2_500, days_window=1, seed=99, txn_start_idx=50_001
        )
        df_fx = generate_fx_rates(batch_date, days_back=0)

    upload_df_to_s3(s3, args.bucket, "customers_kyc", args.batch_date, df_customers)
    upload_df_to_s3(s3, args.bucket, "accounts", args.batch_date, df_accounts)
    upload_df_to_s3(s3, args.bucket, "transactions", args.batch_date, df_txns)
    upload_df_to_s3(s3, args.bucket, "fx_rates", args.batch_date, df_fx)
    print("Ingesta a landing/ completada.")


if __name__ == "__main__":
    main()
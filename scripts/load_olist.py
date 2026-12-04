from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text

RAW = Path("data/raw")
engine = create_engine("postgresql+psycopg://ops:ops@localhost:5432/olist")

TABLES = {
    "olist_customers_dataset.csv": "customers",
    "olist_orders_dataset.csv": "orders",
    "olist_order_items_dataset.csv": "order_items",
    "olist_order_payments_dataset.csv": "payments",
    "olist_order_reviews_dataset.csv": "reviews",
    "olist_products_dataset.csv": "products",
    "olist_sellers_dataset.csv": "sellers",
    "product_category_name_translation.csv": "category_translation",
}
# geolocation file skipped: 1M rows, not needed yet

for file, table in TABLES.items():
    df = pd.read_csv(RAW / file)
    for col in df.columns:  # turn date strings into real timestamps
        if col.endswith(("_date", "_timestamp", "_at")):
            df[col] = pd.to_datetime(df[col], errors="coerce")
    df.to_sql(table, engine, if_exists="replace", index=False, chunksize=5000)
    print(f"{table}: {len(df):,} rows")

with engine.connect() as c:
    late = c.execute(text("""
        SELECT COUNT(*) FROM orders
        WHERE order_delivered_customer_date > order_estimated_delivery_date
    """)).scalar()
    print(f"Late deliveries: {late:,}")
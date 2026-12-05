from pathlib import Path
import pandas as pd
from sqlalchemy import create_engine, text
import os
from dotenv import load_dotenv

load_dotenv()

RAW = Path("data/raw")
engine = create_engine(os.environ["DATABASE_URL"])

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
    
with engine.begin() as c:
    c.execute(text("ALTER TABLE orders ADD PRIMARY KEY (order_id)"))
    c.execute(text("CREATE INDEX ON order_items (order_id)"))
    c.execute(text("CREATE INDEX ON order_items (seller_id)"))
    c.execute(text("CREATE INDEX ON reviews (order_id)"))
    c.execute(text("ALTER TABLE customers ADD PRIMARY KEY (customer_id)"))
    c.execute(text("CREATE INDEX ON orders (customer_id)"))
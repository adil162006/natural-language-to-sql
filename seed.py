"""Insert repeatable sample data into every table in db_reference.dbml."""

import asyncio
import selectors
from datetime import datetime, timedelta

from sqlalchemy import text

from database.db import close_engine, get_engine


BASE_DATE = datetime(2025, 1, 1, 9, 0, 0)

CATEGORIES = [
    "Electronics", "Books", "Home & Kitchen", "Clothing", "Sports",
    "Beauty", "Toys", "Garden", "Automotive", "Office Supplies",
    "Pet Supplies", "Groceries", "Footwear", "Jewelry", "Music",
    "Outdoor", "Baby", "Health", "Travel", "Arts & Crafts",
]
PRODUCTS = [
    ("Wireless Headphones", 1, 79.99, 45), ("Python Programming Guide", 2, 39.50, 80),
    ("Ceramic Coffee Mug", 3, 12.00, 120), ("Cotton T-Shirt", 4, 19.99, 65),
    ("Yoga Mat", 5, 29.95, 38), ("Moisturizing Cream", 6, 24.00, 52),
    ("Building Blocks Set", 7, 34.99, 27), ("Garden Shears", 8, 18.75, 31),
    ("Car Phone Mount", 9, 15.49, 74), ("Desk Organizer", 10, 22.00, 43),
    ("Pet Feeding Bowl", 11, 14.25, 56), ("Organic Green Tea", 12, 8.99, 100),
    ("Running Shoes", 13, 89.00, 24), ("Silver Pendant", 14, 59.95, 13),
    ("Acoustic Guitar Strings", 15, 11.50, 90), ("Camping Lantern", 16, 32.00, 29),
    ("Baby Blanket", 17, 26.00, 34), ("Digital Thermometer", 18, 17.99, 47),
    ("Travel Backpack", 19, 64.50, 21), ("Watercolor Set", 20, 21.75, 39),
]
FIRST_NAMES = [
    "Aarav", "Maya", "Noah", "Aisha", "Liam", "Isha", "Ethan", "Zara",
    "Leo", "Priya", "Arjun", "Sofia", "Kabir", "Anaya", "Milan", "Nina",
    "Rohan", "Elena", "Dev", "Sara",
]
LAST_NAMES = [
    "Shah", "Patel", "Brown", "Khan", "Wilson", "Mehta", "Garcia", "Singh",
    "Martin", "Rao", "Lewis", "Joshi", "Clark", "Das", "Young", "Iyer",
    "Hall", "Kapoor", "Scott", "Thomas",
]
CITIES = [
    "Mumbai", "Delhi", "Bengaluru", "Hyderabad", "Chennai", "Pune", "Kolkata",
    "Ahmedabad", "Jaipur", "Surat", "London", "Toronto", "Austin", "Seattle",
    "Dublin", "Singapore", "Dubai", "Berlin", "Sydney", "Tokyo",
]


def _rows():
    users = [
        {
            "id": i,
            "name": f"{FIRST_NAMES[i - 1]} {LAST_NAMES[i - 1]}",
            "email": f"{FIRST_NAMES[i - 1].lower()}.{LAST_NAMES[i - 1].lower()}@example.com",
            "city": CITIES[i - 1],
            "created_at": BASE_DATE + timedelta(days=i * 3),
        }
        for i in range(1, 21)
    ]
    categories = [{"id": i, "name": name} for i, name in enumerate(CATEGORIES, 1)]
    products = [
        {
            "id": i,
            "name": name,
            "category_id": category_id,
            "price": price,
            "stock_quantity": stock,
            "created_at": BASE_DATE + timedelta(days=i * 2),
        }
        for i, (name, category_id, price, stock) in enumerate(PRODUCTS, 1)
    ]
    orders = []
    order_items = []
    payments = []
    addresses = []
    shipments = []
    reviews = []
    wishlists = []
    coupons = []
    product_coupons = []

    for i in range(1, 21):
        first_product_id = i
        second_product_id = i % 20 + 1
        first_product = PRODUCTS[first_product_id - 1]
        second_product = PRODUCTS[second_product_id - 1]
        first_quantity = i % 3 + 1
        second_quantity = (i + 1) % 2 + 1
        amount = round(first_product[2] * first_quantity + second_product[2] * second_quantity, 2)
        ordered_at = BASE_DATE + timedelta(days=i * 4)
        status = ["delivered", "shipped", "processing", "delivered", "cancelled"][i % 5]

        orders.append({
            "id": i, "user_id": i, "order_date": ordered_at,
            "status": status, "total_amount": amount,
        })
        order_items.extend([
            {"id": 2 * i - 1, "order_id": i, "product_id": first_product_id,
             "quantity": first_quantity, "unit_price": first_product[2]},
            {"id": 2 * i, "order_id": i, "product_id": second_product_id,
             "quantity": second_quantity, "unit_price": second_product[2]},
        ])
        payments.append({
            "id": i, "order_id": i,
            "payment_method": ["card", "UPI", "wallet", "bank transfer"][i % 4],
            "payment_status": "refunded" if status == "cancelled" else "paid",
            "paid_at": ordered_at + timedelta(hours=1),
        })

        addresses.append({
            "id": i, "user_id": i,
            "address_line": f"{100 + i} Sample Street, Apartment {i}",
            "city": CITIES[i - 1], "state": f"State {i}",
            "pincode": f"{10000 + i:05d}",
            "address_type": "billing" if i % 2 == 0 else "shipping",
        })
        shipments.append({
            "id": i, "order_id": i, "address_id": i,
            "courier_name": ["BlueDart", "Delhivery", "DHL", "FedEx"][i % 4],
            "tracking_number": f"TRK{2025}{i:06d}",
            "shipment_status": status,
            "shipped_at": ordered_at + timedelta(days=1),
            "delivered_at": ordered_at + timedelta(days=4) if status == "delivered" else None,
        })
        reviews.append({
            "id": i, "user_id": i, "product_id": i,
            "rating": i % 5 + 1,
            "review_text": f"Review {i}: {PRODUCTS[i - 1][0]} is "
                           f"{'excellent' if i % 2 else 'good'} for the price.",
            "created_at": ordered_at + timedelta(days=7),
        })
        wishlists.append({
            "id": i, "user_id": i, "product_id": second_product_id,
            "added_at": BASE_DATE + timedelta(days=i * 2),
        })
        coupons.append({
            "id": i, "code": f"WELCOME{i:02d}",
            "discount_type": "percentage" if i % 2 else "fixed",
            "discount_value": 5 + i,
            "min_order_amount": 25 + i * 5,
            "expires_at": BASE_DATE + timedelta(days=365 + i),
            "is_active": i % 4 != 0,
        })
        product_coupons.append({
            "id": i, "product_id": i, "coupon_id": i,
        })

    return {
        "users": users,
        "categories": categories,
        "products": products,
        "orders": orders,
        "order_items": order_items,
        "payments": payments,
        "addresses": addresses,
        "shipments": shipments,
        "reviews": reviews,
        "wishlists": wishlists,
        "coupons": coupons,
        "product_coupons": product_coupons,
    }


INSERTS = {
    "users": "INSERT INTO users (id, name, email, city, created_at) VALUES (:id, :name, :email, :city, :created_at)",
    "categories": "INSERT INTO categories (id, name) VALUES (:id, :name)",
    "products": "INSERT INTO products (id, name, category_id, price, stock_quantity, created_at) VALUES (:id, :name, :category_id, :price, :stock_quantity, :created_at)",
    "orders": "INSERT INTO orders (id, user_id, order_date, status, total_amount) VALUES (:id, :user_id, :order_date, :status, :total_amount)",
    "order_items": "INSERT INTO order_items (id, order_id, product_id, quantity, unit_price) VALUES (:id, :order_id, :product_id, :quantity, :unit_price)",
    "payments": "INSERT INTO payments (id, order_id, payment_method, payment_status, paid_at) VALUES (:id, :order_id, :payment_method, :payment_status, :paid_at)",
    "addresses": "INSERT INTO addresses (id, user_id, address_line, city, state, pincode, address_type) VALUES (:id, :user_id, :address_line, :city, :state, :pincode, :address_type)",
    "shipments": "INSERT INTO shipments (id, order_id, address_id, courier_name, tracking_number, shipment_status, shipped_at, delivered_at) VALUES (:id, :order_id, :address_id, :courier_name, :tracking_number, :shipment_status, :shipped_at, :delivered_at)",
    "reviews": "INSERT INTO reviews (id, user_id, product_id, rating, review_text, created_at) VALUES (:id, :user_id, :product_id, :rating, :review_text, :created_at)",
    "wishlists": "INSERT INTO wishlists (id, user_id, product_id, added_at) VALUES (:id, :user_id, :product_id, :added_at)",
    "coupons": "INSERT INTO coupons (id, code, discount_type, discount_value, min_order_amount, expires_at, is_active) VALUES (:id, :code, :discount_type, :discount_value, :min_order_amount, :expires_at, :is_active)",
    "product_coupons": "INSERT INTO product_coupons (id, product_id, coupon_id) VALUES (:id, :product_id, :coupon_id)",
}


async def seed_database() -> None:
    engine = get_engine()
    dialect = engine.dialect.name
    if dialect not in {"postgresql", "mysql"}:
        raise RuntimeError(f"Seed script does not support database dialect: {dialect}")

    conflict_clause = (
        " ON CONFLICT (id) DO NOTHING"
        if dialect == "postgresql"
        else " ON DUPLICATE KEY UPDATE id = id"
    )
    rows_by_table = _rows()

    async with engine.begin() as connection:
        for table, statement in INSERTS.items():
            await connection.execute(text(statement + conflict_clause), rows_by_table[table])

        # Explicit identity values are used for repeatable foreign keys; move
        # PostgreSQL sequences forward so later application inserts do not collide.
        if dialect == "postgresql":
            for table in INSERTS:
                await connection.execute(text(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table}), 1), true)"
                ))

    print("Seed complete: 20 sample records per table, 40 order_items records.")


async def main() -> None:
    try:
        await seed_database()
    finally:
        await close_engine()


if __name__ == "__main__":
    # Psycopg's async driver requires a selector-based loop on Windows.
    asyncio.run(
        main(),
        loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()),
    )

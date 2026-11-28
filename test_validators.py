from backend.models import Donation
from datetime import datetime, timedelta
import pydantic

print("--- Testing Pydantic Validators ---")

# 1. Test Negative Quantity
try:
    Donation(
        food_name="Milk",
        food_category="Dairy",
        quantity_kg=-10.0,  # Invalid
        expiry_time=datetime.now() + timedelta(days=1),
        latitude=3.1,
        longitude=101.6
    )
except pydantic.ValidationError as e:
    print("✅ Caught expected error (Negative Quantity):", e.errors()[0]['msg'])

# 2. Test Past Expiry Time
try:
    Donation(
        food_name="Bread",
        food_category="Bakery",
        quantity_kg=5.0,
        expiry_time=datetime.now() - timedelta(hours=1),  # Invalid (Past)
        latitude=3.1,
        longitude=101.6
    )
except pydantic.ValidationError as e:
    print("✅ Caught expected error (Past Expiry):", e.errors()[0]['msg'])

# 3. Test Invalid Category
try:
    Donation(
        food_name="Soda",
        food_category="Junk Food",  # Invalid
        quantity_kg=5.0,
        expiry_time=datetime.now() + timedelta(days=1),
        latitude=3.1,
        longitude=101.6
    )
except pydantic.ValidationError as e:
    print("✅ Caught expected error (Invalid Category):", e.errors()[0]['msg'])

# 4. Test Valid Donation
try:
    valid = Donation(
        food_name="Apples",
        food_category="Produce",
        quantity_kg=20.0,
        expiry_time=datetime.now() + timedelta(days=5),
        latitude=3.1,
        longitude=101.6
    )
    print("✅ Valid donation created successfully!")
except pydantic.ValidationError as e:
    print("❌ Unexpected error for valid donation:", e)

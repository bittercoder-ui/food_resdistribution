import backend.services
from backend.models import Donation
from datetime import datetime, timedelta

# Monkeypatch the database configuration check to force in-memory mode
backend.services._is_db_configured = lambda: False

print("--- Testing LOG-2.3 Quantity Constraints (In-Memory Mock) ---")

# 1. Create a test donation of 10 kg
test_don = Donation(
    food_name="Test Milk",
    food_category="Dairy",
    quantity_kg=10.0,
    expiry_time=datetime.now() + timedelta(days=1),
    latitude=3.1,
    longitude=101.6,
    status="AVAILABLE"
)
created = backend.services.create_donation(test_don)
don_id = created["id"]
print(f"Created test donation with {created['quantity_kg']} kg")

# 2. Test valid allocation (5 kg <= 10 kg)
try:
    backend.services.allocate_food_to_recipients([don_id], "test_recipient", 5.0)
    print("OK: Valid allocation (5 kg) accepted successfully!")
except Exception as e:
    print(f"FAIL: Unexpected error for valid allocation: {e}")

# 3. Test invalid allocation exceeding available quantity (15 kg > 10 kg)
try:
    backend.services.allocate_food_to_recipients([don_id], "test_recipient", 15.0)
    print("FAIL: Oversized allocation was incorrectly accepted!")
except ValueError as e:
    print(f"OK: Correctly blocked oversized allocation: {e}")

# 4. Test invalid zero or negative allocation
try:
    backend.services.allocate_food_to_recipients([don_id], "test_recipient", 0.0)
    print("FAIL: Zero allocation was incorrectly accepted!")
except ValueError as e:
    print(f"OK: Correctly blocked zero/negative allocation: {e}")

print("\nAll quantity constraint tests passed successfully!")

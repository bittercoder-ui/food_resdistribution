from backend.services import create_donation, create_user
from backend.models import Donation, User
from datetime import datetime, timedelta

def seed_database():
    """Seeds sample data (Users & Donations) into DB or in-memory fallback."""

    # 1. Create Users first (let DB generate IDs)
    donor_1 = User(name="City Bakery", role="DONOR", address="Jalan Sultan Ismail, KL", latitude=3.1390, longitude=101.6869, contact_email="bakery@city.com")
    donor_2 = User(name="Fresh Supermarket", role="DONOR", address="Bukit Bintang, KL", latitude=3.1410, longitude=101.6900, contact_email="contact@freshmarket.com")
    recipient_1 = User(name="Hope Food Bank", role="RECIPIENT", address="Brickfields, KL", latitude=3.1300, longitude=101.6840, contact_email="info@hopefoodbank.org")

    # Insert users and capture their real UUIDs
    u1 = create_user(donor_1)
    u2 = create_user(donor_2)
    create_user(recipient_1)

    # 2. Sample Donations using real donor IDs from DB
    donations = [
        Donation(
            donor_id=u1["id"],
            donor_name=u1["name"],
            food_name="Fresh Baguettes & Pastries",
            food_category="Bakery",
            quantity_kg=15.0,
            expiry_time=datetime.now() + timedelta(hours=2),
            storage_type="Room Temp",
            latitude=3.1390,
            longitude=101.6869
        ),
        Donation(
            donor_id=u2["id"],
            donor_name=u2["name"],
            food_name="Assorted Fresh Vegetables",
            food_category="Produce",
            quantity_kg=50.0,
            expiry_time=datetime.now() + timedelta(hours=8),
            storage_type="Refrigerated",
            latitude=3.1410,
            longitude=101.6900
        )
    ]
    for d in donations:
        create_donation(d)

if __name__ == "__main__":
    seed_database()
    print("Database seeding completed.")


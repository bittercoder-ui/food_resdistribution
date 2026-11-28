from backend.services import get_all_donations, claim_donation, allocate_food_to_recipients
from utils.mock_data import seed_database
from utils.geo import haversine_distance
from datetime import datetime, timedelta

def test_allocation_functionality():
    """Test the new allocation functionality."""

    # Seed database with test data
    seed_database()

    # Get available donations
    donations = get_all_donations(status_filter="AVAILABLE")
    assert len(donations) > 0, "Need at least one available donation for testing"

    # Get a recipient
    from backend.services import get_users_by_role
    recipients = get_users_by_role("RECIPIENT")
    assert len(recipients) > 0, "Need at least one recipient for testing"
    recipient_id = recipients[0]["id"]

    # Test allocation with one donation
    donation_id = donations[0]["id"]
    result = allocate_food_to_recipients([donation_id], recipient_id, 1.0)
    assert result is not None
    assert result.get("status") == "PENDING"

    # Verify donation status changed to MATCHED
    updated_donations = get_all_donations()
    matched_donation = next((d for d in updated_donations if d["id"] == donation_id), None)
    assert matched_donation is not None
    assert matched_donation["status"] == "MATCHED"

    # Test multi-donation scenario (simulate multiple donations selected)
    # For now, we only support first donation in the list (simplified)
    # But we can test that the function doesn't crash with a list
    result2 = allocate_food_to_recipients([donation_id], recipient_id, 1.0)
    assert result2 is not None

    print("Allocation tests passed!")

def test_batch_allocation_simulation():
    """Simulate what batch allocation should look like."""
    # This demonstrates how the current implementation could be extended

    # Seed database
    seed_database()

    # Get available donations (multiple)
    donations = get_all_donations(status_filter="AVAILABLE")
    assert len(donations) >= 2, "Need at least 2 donations for batch test"

    # Get a recipient
    from backend.services import get_users_by_role
    recipients = get_users_by_role("RECIPIENT")
    assert len(recipients) > 0, "Need at least one recipient for testing"
    recipient_id = recipients[0]["id"]

    # Simulate selecting multiple donations (first donation only in current implementation)
    selected_donation_ids = [donations[0]["id"], donations[1]["id"]]
    quantity_kg = 5.0

    # Current implementation limitation: only uses first donation
    result = allocate_food_to_recipients(selected_donation_ids, recipient_id, quantity_kg)
    assert result is not None
    assert result.get("status") == "PENDING"

    # Check that first donation is matched
    matched_donation = next((d for d in get_all_donations() if d["id"] == selected_donation_ids[0]), None)
    assert matched_donation is not None
    assert matched_donation["status"] == "MATCHED"

    print("Batch allocation simulation test passed!")

if __name__ == "__main__":
    test_allocation_functionality()
    test_batch_allocation_simulation()
    print("\nAll allocation tests completed successfully!")
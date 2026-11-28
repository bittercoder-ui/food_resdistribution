from backend.services import get_all_donations, get_users_by_role, claim_donation

# 1. Get an available donation
donations = get_all_donations(status_filter="AVAILABLE")
if not donations:
    print("No available donations to claim.")
    exit()

target_donation = donations[0]
print(f"Targeting donation: {target_donation['food_name']} (ID: {target_donation['id']})")

# 2. Get a recipient user
recipients = get_users_by_role("RECIPIENT")
if not recipients:
    print("No recipients found in database.")
    exit()

target_recipient = recipients[0]
print(f"Claiming as: {target_recipient['name']} (ID: {target_recipient['id']})")

# 3. Execute the claim
try:
    result = claim_donation(
        donation_id=target_donation['id'],
        recipient_id=target_recipient['id'],
        quantity_kg=target_donation['quantity_kg']
    )
    print("\n✅ Claim successful!")
    print(f"Claim ID: {result.get('id')}")

    # 4. Verify donation status changed
    updated_donations = get_all_donations()
    for d in updated_donations:
        if d['id'] == target_donation['id']:
            print(f"Updated status in DB: {d['status']} (Expected: MATCHED)")
            break
except Exception as e:
    print(f"❌ Claim failed: {e}")

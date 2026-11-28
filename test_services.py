from backend.services import get_all_donations, get_analytics_summary, get_users_by_role

donations = get_all_donations()
print("Donations count:", len(donations))
for d in donations:
    print(f"  - {d['food_name']} ({d['status']})")

print("Analytics:", get_analytics_summary())

donors = get_users_by_role("DONOR")
recipients = get_users_by_role("RECIPIENT")
logistics = get_users_by_role("LOGISTICS")
print(f"Users: {len(donors)} donors, {len(recipients)} recipients, {len(logistics)} logistics")
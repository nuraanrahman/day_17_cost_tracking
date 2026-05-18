"""
Day 17 — Cost Tracking Verification Script

What this does:
  1. Registers 2 users (alice and bob) — skips registration if they already exist
  2. Logs both users in to get JWT tokens
  3. Sends 10 chat requests as alice and 10 as bob (20 total)
  4. Hits /admin/dashboard and prints the cost breakdown per tenant

Run from the project root:
  cd C:\\ai_engineering\\day_17_cost_tracking
  python scripts/test_costs.py

Make sure the server is running first:
  uvicorn app.main:app --reload
"""

import time

import requests

BASE_URL = "http://localhost:8000"
ADMIN_TOKEN = "supersecret-admin-token-day17"

# The two test users we'll create
USERS = [
    {"email": "alice@test.com", "password": "alice123"},
    {"email": "bob@test.com",   "password": "bob123"},
]

# Simple messages to send — mix of different questions to vary token counts
MESSAGES = [
    "What is a Python list comprehension?",
    "Explain async/await in one sentence.",
    "What does the 'yield' keyword do?",
    "How do I reverse a string in Python?",
    "What is a decorator?",
    "Explain the GIL briefly.",
    "What is the difference between a list and a tuple?",
    "How does dict.get() differ from dict[]?",
    "What is a context manager?",
    "Explain f-strings in Python.",
]


def register_user(email: str, password: str) -> None:
    """Register a new user. Prints a message but doesn't crash if they already exist."""
    resp = requests.post(f"{BASE_URL}/auth/register", json={"email": email, "password": password})
    if resp.status_code == 201:
        print(f"  Registered {email}")
    elif resp.status_code == 400:
        print(f"  {email} already exists — skipping registration")
    else:
        print(f"  Register failed for {email}: {resp.status_code} {resp.text}")


def login_user(email: str, password: str) -> str:
    """Log in and return the Bearer token."""
    resp = requests.post(
        f"{BASE_URL}/auth/login",
        data={"username": email, "password": password},  # OAuth2 form format
    )
    resp.raise_for_status()
    token = resp.json()["access_token"]
    print(f"  Logged in as {email}")
    return token


def send_chat(token: str, message: str, request_number: int) -> dict:
    """Send one chat request with the given JWT token. Returns the response JSON."""
    headers = {"Authorization": f"Bearer {token}"}
    body = {
        "provider": "openai",
        "prompt_name": "coding_assistant",
        "user_message": message,
    }
    resp = requests.post(f"{BASE_URL}/v1/chat-cached", json=body, headers=headers)
    if resp.status_code == 200:
        data = resp.json()
        print(f"    Request {request_number:2d}: tokens={data['total_tokens']:4d}  "
              f"cached={data['cached_tokens']:4d}  "
              f"cache_rate={data['cache_hit_rate']:.0%}")
        return data
    else:
        print(f"    Request {request_number:2d}: FAILED {resp.status_code} — {resp.text[:100]}")
        return {}


def show_dashboard() -> None:
    """Fetch and print the admin dashboard."""
    headers = {"X-Admin-Token": ADMIN_TOKEN}
    resp = requests.get(f"{BASE_URL}/admin/dashboard", headers=headers)

    if resp.status_code != 200:
        print(f"Dashboard error: {resp.status_code} — {resp.text}")
        return

    data = resp.json()
    today = data["today"]

    print("\n" + "=" * 60)
    print("  ADMIN DASHBOARD — Today's Summary")
    print("=" * 60)
    print(f"  Total requests : {today['total_requests']}")
    print(f"  Total cost     : ${today['total_cost_usd']:.6f}")
    print(f"  Unique tenants : {today['unique_tenants']}")
    print(f"  Cache hit rate : {today['cache_hit_rate']:.0%}")

    print("\n  Top tenants by cost:")
    for t in data["top_tenants"]:
        print(f"    {t['tenant_id'][:8]}...  {t['requests']:3d} requests  ${t['cost_usd']:.6f}")

    print("\n  Top models by cost:")
    for m in data["top_models"]:
        print(f"    {m['model']:<30s}  ${m['cost_usd']:.6f}")

    print("=" * 60)


def main():
    print("\n" + "=" * 60)
    print("  Day 17 — Cost Tracking Test")
    print("=" * 60)

    # Step 1: register both users
    print("\n[1] Registering users...")
    for user in USERS:
        register_user(user["email"], user["password"])

    # Step 2: log in and get tokens
    print("\n[2] Logging in...")
    tokens = {}
    for user in USERS:
        tokens[user["email"]] = login_user(user["email"], user["password"])

    # Step 3: send 10 requests per user (20 total)
    print("\n[3] Sending 20 requests (10 per user)...")
    request_number = 1

    for user in USERS:
        print(f"\n  --- {user['email']} ---")
        token = tokens[user["email"]]
        for i, message in enumerate(MESSAGES):
            send_chat(token, message, request_number)
            request_number += 1
            # Small pause so we don't hammer the server
            time.sleep(0.3)

    # Step 4: wait a moment for background tasks to finish writing to DB,
    # then show the dashboard
    print("\n[4] Waiting for background DB writes to complete...")
    time.sleep(2)

    print("\n[5] Fetching /admin/dashboard...")
    show_dashboard()

    print("\nDone! You can also query the database directly:")
    print('  sqlite3 data.db "SELECT tenant_id, COUNT(*), SUM(cost_micro_usd)/1e6 FROM requests GROUP BY tenant_id;"')


if __name__ == "__main__":
    main()

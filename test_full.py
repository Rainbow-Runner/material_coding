#!/usr/bin/env python3
import requests, json

BASE = "http://localhost:8001"

# Login
r = requests.post(f"{BASE}/auth/login", json={"username": "admin", "password": "admin123"})
token = r.json()["access_token"]
headers = {"Authorization": f"Bearer {token}"}

# Get category
r = requests.get(f"{BASE}/categories", headers=headers)
cat_id = r.json()[0]["id"]
print(f"Category ID: {cat_id}")

# Preview
preview_data = {
    "category_id": cat_id,
    "attributes": [
        {"attr_key": "法兰类型", "attr_value": "对焊法兰"},
        {"attr_key": "公称通径(DN)", "attr_value": "40"},
        {"attr_key": "压力等级", "attr_value": "25"},
        {"attr_key": "密封面", "attr_value": "突面"},
        {"attr_key": "材料", "attr_value": "A350 LF2 CL.1"},
    ]
}
r = requests.post(f"{BASE}/items/preview-code", headers=headers, json=preview_data)
print(f"Preview Code: {r.json().get('item_code', 'ERROR')}")

# Create item
r = requests.post(f"{BASE}/items", headers=headers, json={
    "category_id": cat_id,
    "description": "法兰WN25-150 RF Sch160 ASME B16.5 A350 LF2 CL.1",
    "attributes": [
        {"attr_key": "法兰类型", "attr_value": "对焊法兰"},
        {"attr_key": "公称通径(DN)", "attr_value": "40"},
        {"attr_key": "压力等级", "attr_value": "25"},
        {"attr_key": "密封面", "attr_value": "突面"},
        {"attr_key": "材料", "attr_value": "A350 LF2 CL.1"},
    ]
})
item = r.json()
print(f"Created: {item['item_code']} (ID: {item['id']}, Status: {item['status']})")
item_id = item['id']

# Workflow transitions
for user, pwd in [("eng1","123456"), ("qc1","123456"), ("wh1","123456"), ("pur1","123456"), ("fin1","123456")]:
    r = requests.post(f"{BASE}/auth/login", json={"username": user, "password": pwd})
    user_token = r.json()["access_token"]
    r = requests.post(f"{BASE}/items/{item_id}/transition", 
        headers={"Authorization": f"Bearer {user_token}"},
        json={"comment": f"{user} confirmed"})
    status = r.json().get("status", "FAIL")
    print(f"  {user:10s} -> {status}")

# Final state
r = requests.get(f"{BASE}/items/{item_id}", headers=headers)
final = r.json()
print(f"\nFinal Code: {final['item_code']}")
print(f"Final Status: {final['status']}")
print("History:")
for h in final['history']:
    print(f"  [{h['created_at'][:19]}] {h['operator']:10s}: {h['action']:15s} -> {h.get('to_status',''):20s} {h.get('comment','')}")

#!/usr/bin/env python3
"""End-to-end smoke test for the configurable item workflow."""

import json
import os
import urllib.error
import urllib.request


BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000/api")


def request(method, path, data=None, token=None, expect=200):
    body = None if data is None else json.dumps(data).encode()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(BASE + path, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode()
            result = json.loads(raw) if raw else {}
            if resp.status != expect:
                raise AssertionError(f"{method} {path}: expected {expect}, got {resp.status}: {result}")
            return result
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        result = json.loads(raw) if raw else {}
        if exc.code != expect:
            raise AssertionError(f"{method} {path}: expected {expect}, got {exc.code}: {result}") from exc
        return result


def login(username, password):
    return request("POST", "/auth/login", {"username": username, "password": password})["access_token"]


def active_task(workflow, node_key):
    return next(t for t in workflow["tasks"] if t["node_key"] == node_key and t["status"] == "active")


def main():
    admin = login("admin", "admin123")
    eng = login("eng1", "123456")
    qc = login("qc1", "123456")
    warehouse = login("wh1", "123456")
    purchase = login("pur1", "123456")
    finance = login("fin1", "123456")
    project = login("proj1", "123456")

    category = next(c for c in request("GET", "/categories", token=admin) if c["code"] == "GF")
    coding_attrs = {
        "flange_type": "对焊法兰",
        "dn": "40",
        "pressure": "25",
        "seal_face": "突面",
        "material": "A350 LF2 CL.1",
    }
    preview = request("POST", "/items/preview-code", {
        "category_id": category["id"],
        "coding_attributes": coding_attrs,
    }, token=admin)
    assert preview["item_code"], preview
    item = request("POST", "/items", {
        "category_id": category["id"],
        "coding_attributes": coding_attrs,
    }, token=admin)
    assert item["status"] == "in_progress"
    assert item["attributes"] == {}, item["attributes"]
    assert item["code_generation_snapshot"]["inputs"] == coding_attrs
    assert item["code_generation_snapshot"]["generated"]["item_code"] == item["item_code"]
    print(f"Created {item['item_code']} as item #{item['id']}")

    workflow = request("GET", f"/workflow/items/{item['id']}", token=admin)
    engineering = active_task(workflow, "engineering")
    request("POST", f"/workflow/tasks/{engineering['id']}/complete", {"comment": "engineering ok"}, token=eng)

    workflow = request("GET", f"/workflow/items/{item['id']}", token=admin)
    active_nodes = sorted(t["node_key"] for t in workflow["tasks"] if t["status"] == "active")
    assert active_nodes == ["purchase", "qc", "warehouse"], active_nodes

    qc_task = active_task(workflow, "qc")
    warehouse_task = active_task(workflow, "warehouse")
    purchase_task = active_task(workflow, "purchase")
    business_fields = {
        "qc_inspection_result", "storage_location", "purchase_material",
        "valuation_class", "project_code",
    }
    for task in [qc_task, warehouse_task, purchase_task]:
        assert business_fields <= set(task["visible_attrs"]), task
    assert "qc_inspection_result" in qc_task["editable_attrs"]
    assert "purchase_material" not in qc_task["editable_attrs"]
    assert "storage_location" in warehouse_task["editable_attrs"]
    assert "qc_inspection_result" not in warehouse_task["editable_attrs"]
    assert "purchase_material" in purchase_task["editable_attrs"]
    assert "valuation_class" not in purchase_task["editable_attrs"]

    request("PUT", f"/workflow/tasks/{qc_task['id']}/attributes", {"attributes": {"qc_inspection_result": "OK"}}, token=qc)
    request("POST", f"/workflow/tasks/{qc_task['id']}/complete", {"comment": "qc ok"}, token=qc)

    request("PUT", f"/workflow/tasks/{warehouse_task['id']}/attributes", {"attributes": {"storage_location": "A01"}}, token=warehouse)
    request("POST", f"/workflow/tasks/{warehouse_task['id']}/complete", {"comment": "warehouse ok"}, token=warehouse)

    finance_tasks = request("GET", "/tasks/my", token=finance)
    assert not any(t["item_id"] == item["id"] and t["node_key"] == "finance" for t in finance_tasks)

    request("PUT", f"/workflow/tasks/{purchase_task['id']}/attributes", {"attributes": {"purchase_material": "A350 LF2 CL.1"}}, token=purchase)
    request("POST", f"/workflow/tasks/{purchase_task['id']}/complete", {"comment": "purchase ok"}, token=purchase)

    finance_task = next(
        t for t in request("GET", "/tasks/my", token=finance)
        if t["item_id"] == item["id"] and t["node_key"] == "finance"
    )
    locked = request("PUT", f"/tasks/{finance_task['id']}/attributes", {
        "attributes": {"purchase_material": "SHOULD_FAIL"},
    }, token=finance, expect=403)
    print(f"Locked-field check: {locked['detail']}")

    targets = request("GET", f"/tasks/{finance_task['id']}/return-targets", token=finance)
    purchase_target = next(t for t in targets if t["node_key"] == "purchase")
    request("POST", f"/tasks/{finance_task['id']}/return", {
        "target_task_id": purchase_target["id"],
        "reason": "采购属性需修正",
    }, token=finance)
    purchase_task = next(
        t for t in request("GET", "/tasks/my", token=purchase)
        if t["item_id"] == item["id"] and t["node_key"] == "purchase"
    )
    request("PUT", f"/workflow/tasks/{purchase_task['id']}/attributes", {"attributes": {"purchase_material": "A350 LF2 CL.1"}}, token=purchase)
    request("POST", f"/workflow/tasks/{purchase_task['id']}/complete", {"comment": "purchase corrected"}, token=purchase)
    finance_task = next(
        t for t in request("GET", "/tasks/my", token=finance)
        if t["item_id"] == item["id"] and t["node_key"] == "finance"
    )

    request("PUT", f"/workflow/tasks/{finance_task['id']}/attributes", {"attributes": {"valuation_class": "VC01"}}, token=finance)
    request("POST", f"/workflow/tasks/{finance_task['id']}/complete", {"comment": "finance ok"}, token=finance)

    workflow = request("GET", f"/workflow/items/{item['id']}", token=admin)
    project_task = active_task(workflow, "project")
    project_targets = request("GET", f"/tasks/{project_task['id']}/return-targets", token=project)
    finance_target = next(t for t in project_targets if t["node_key"] == "finance")
    request("POST", f"/tasks/{project_task['id']}/return", {
        "target_task_id": finance_target["id"],
        "reason": "项目复核要求财务重审",
    }, token=project)
    finance_task = next(
        t for t in request("GET", "/tasks/my", token=finance)
        if t["item_id"] == item["id"] and t["node_key"] == "finance"
    )
    request("PUT", f"/tasks/{finance_task['id']}/attributes", {"attributes": {"valuation_class": "VC01"}}, token=finance)
    request("POST", f"/tasks/{finance_task['id']}/complete", {"comment": "finance rechecked"}, token=finance)
    workflow = request("GET", f"/workflow/items/{item['id']}", token=admin)
    project_task = active_task(workflow, "project")
    request("PUT", f"/workflow/tasks/{project_task['id']}/attributes", {"attributes": {"project_code": "P01"}}, token=project)
    request("POST", f"/workflow/tasks/{project_task['id']}/complete", {"comment": "project ok"}, token=project)

    final = request("GET", f"/items/{item['id']}", token=admin)
    assert final["status"] == "approved"
    alias_workflow = request("GET", f"/items/{item['id']}/workflow", token=admin)
    assert alias_workflow["item_id"] == item["id"]
    restarted = request("POST", f"/items/{item['id']}/workflow/start", token=admin)
    assert restarted["item_id"] == item["id"]
    for key in [
        "qc_inspection_result", "storage_location", "purchase_material",
        "valuation_class", "project_code",
    ]:
        assert key in final["locked_attrs"], key
    for key in coding_attrs:
        assert key not in final["attributes"], key
    assert final["code_generation_snapshot"]["inputs"] == coding_attrs

    batch = request("POST", "/items/batch", {
        "items": [
            {
                "category_id": category["id"],
                "coding_attributes": {
                    "flange_type": "对焊法兰",
                    "dn": str(100 + i),
                    "pressure": "25",
                    "seal_face": "突面",
                    "material": "A350 LF2 CL.1",
                },
            }
            for i in range(100)
        ],
    }, token=admin)
    assert batch["created"] == 100, batch
    assert len(set(batch["item_ids"])) == 100, batch

    templates = request("GET", "/workflow/templates", token=admin)
    published = next(t for t in templates if t["status"] == "published")
    request("POST", "/workflow/templates", {"name": "No Permission"}, token=eng, expect=403)
    node_reject = request("POST", f"/workflow/templates/{published['id']}/nodes", {
        "node_key": "should_fail",
        "name": "Should Fail",
        "node_type": "task",
        "role_ids": [],
        "field_permissions": [],
    }, token=admin, expect=400)
    assert "已发布流程不能直接修改" in node_reject["detail"]
    clone = request("POST", f"/workflow/templates/{published['id']}/clone", token=admin)
    assert clone["status"] == "draft"
    added = request("POST", f"/workflow/templates/{clone['id']}/nodes", {
        "node_key": "extra_review",
        "name": "额外复核",
        "node_type": "task",
        "role_ids": [],
        "field_permissions": [],
    }, token=admin)
    updated = request("PUT", f"/workflow/nodes/{added['id']}", {
        "name": "额外复核更新",
        "position_x": 300,
        "position_y": 120,
    }, token=admin)
    assert updated["name"] == "额外复核更新"
    assert updated["position_x"] == 300
    comparison = request("GET", f"/workflow/templates/{published['id']}/compare/{clone['id']}", token=admin)
    assert "extra_review" in comparison["nodes_added"], comparison
    request("DELETE", f"/workflow/nodes/{added['id']}", token=admin)
    print("workflow-e2e-ok")


if __name__ == "__main__":
    main()

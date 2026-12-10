def test_pending_products(client, mod_headers):
    response = client.get("/api/v1/moderator/products/pending", headers=mod_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_lock_and_unlock_user(client, mod_headers):
    """user_id 4 = user2."""
    lock = client.post(
        "/api/v1/moderator/users/4/lock-unlock", json={"action": "lock", "reason": "Vi phạm"}, headers=mod_headers
    )
    assert lock.status_code == 200
    assert lock.json()["user"]["is_active"] is False

    unlock = client.post(
        "/api/v1/moderator/users/4/lock-unlock", json={"action": "unlock", "reason": "Đã xử lý"}, headers=mod_headers
    )
    assert unlock.status_code == 200
    assert unlock.json()["user"]["is_active"] is True


def test_cannot_lock_staff_account(client, mod_headers):
    response = client.post(
        "/api/v1/moderator/users/1/lock-unlock", json={"action": "lock", "reason": "x"}, headers=mod_headers
    )
    assert response.status_code == 400


def test_product_report_workflow(client, mod_headers, login):
    buyer = login("user6@gmail.com")
    created = client.post(
        "/api/v1/products/6/reports",
        json={"reason": "Mô tả sai sự thật", "description": "Ảnh không khớp thực tế"},
        headers=buyer,
    )
    assert created.status_code == 201
    report_id = created.json()["report_id"]

    reports = client.get("/api/v1/moderator/reports?status_filter=0", headers=mod_headers)
    assert reports.status_code == 200
    assert any(r["report_id"] == report_id for r in reports.json())

    handled = client.post(f"/api/v1/moderator/reports/{report_id}/handle?dismiss=true", headers=mod_headers)
    assert handled.status_code == 200
    assert handled.json()["status"] == 2


def test_moderator_routes_require_role(client, login):
    assert client.get("/api/v1/moderator/products/pending").status_code == 401
    assert client.get("/api/v1/moderator/products/pending", headers=login("user1@gmail.com")).status_code == 403

from __future__ import annotations


async def test_employee_endpoints_are_not_registered(client, admin_headers):
    """Verify Employee endpoints have been intentionally removed."""
    # Employee CRUD endpoint should return 404 (not registered)
    created = await client.post(
        "/api/v1/employees",
        headers=admin_headers,
        json={
            "employee_code": "EMP-100",
            "full_name": "Jane Host",
            "department": "HR",
        },
    )
    assert created.status_code == 404

    # Employee detail endpoint should return 404 (not registered)
    fetched = await client.get(
        "/api/v1/employees/00000000-0000-0000-0000-000000000000",
        headers=admin_headers,
    )
    assert fetched.status_code == 404


async def test_viewer_cannot_manage_employees(client, viewer_headers):
    """Verify Employee endpoints return 404 for viewers (endpoints not registered)."""
    listed = await client.get("/api/v1/employees", headers=viewer_headers)
    assert listed.status_code == 404
    created = await client.post(
        "/api/v1/employees",
        headers=viewer_headers,
        json={"employee_code": "EMP-X", "full_name": "Nope"},
    )
    assert created.status_code == 404

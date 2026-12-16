from __future__ import annotations

import uuid


async def test_get_kiosk_settings_requires_kiosk_manage(client, viewer_headers, kiosk):
    response = await client.get(f"/api/v1/kiosks/{kiosk['id']}/settings", headers=viewer_headers)
    assert response.status_code == 403


async def test_get_kiosk_settings_returns_defaults(client, admin_headers, kiosk):
    response = await client.get(f"/api/v1/kiosks/{kiosk['id']}/settings", headers=admin_headers)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["match_threshold"] == 0.60
    assert data["liveness_enabled"] is True
    assert data["auto_reset_seconds"] == 30


async def test_update_kiosk_settings(client, admin_headers, kiosk):
    url = f"/api/v1/kiosks/{kiosk['id']}/settings"
    update = await client.put(
        url,
        headers=admin_headers,
        json={"match_threshold": 0.5, "auto_reset_seconds": 60, "liveness_enabled": False},
    )
    assert update.status_code == 200, update.text
    data = update.json()["data"]
    assert data["match_threshold"] == 0.5
    assert data["auto_reset_seconds"] == 60
    assert data["liveness_enabled"] is False

    # Verify persistence
    fetched = await client.get(url, headers=admin_headers)
    assert fetched.status_code == 200, fetched.text
    persisted = fetched.json()["data"]
    assert persisted["match_threshold"] == 0.5
    assert persisted["auto_reset_seconds"] == 60
    assert persisted["liveness_enabled"] is False


async def test_update_invalid_match_threshold(client, admin_headers, kiosk):
    url = f"/api/v1/kiosks/{kiosk['id']}/settings"
    response = await client.put(url, headers=admin_headers, json={"match_threshold": 1.5})
    assert response.status_code == 422


async def test_update_invalid_match_threshold_type(client, admin_headers, kiosk):
    url = f"/api/v1/kiosks/{kiosk['id']}/settings"
    response = await client.put(url, headers=admin_headers, json={"match_threshold": "high"})
    assert response.status_code == 422


async def test_update_invalid_auto_reset_seconds(client, admin_headers, kiosk):
    url = f"/api/v1/kiosks/{kiosk['id']}/settings"
    response = await client.put(url, headers=admin_headers, json={"auto_reset_seconds": 0})
    assert response.status_code == 422


async def test_update_invalid_liveness_enabled(client, admin_headers, kiosk):
    url = f"/api/v1/kiosks/{kiosk['id']}/settings"
    response = await client.put(url, headers=admin_headers, json={"liveness_enabled": "yes"})
    assert response.status_code == 422


async def test_missing_kiosk_settings_404(client, admin_headers):
    missing = uuid.uuid4()
    response = await client.get(f"/api/v1/kiosks/{missing}/settings", headers=admin_headers)
    assert response.status_code == 404
    response = await client.put(
        f"/api/v1/kiosks/{missing}/settings",
        headers=admin_headers,
        json={"match_threshold": 0.5},
    )
    assert response.status_code == 404


async def test_kiosk_list_includes_device_metadata_and_settings(client, admin_headers, kiosk):
    response = await client.get("/api/v1/kiosks", headers=admin_headers)
    assert response.status_code == 200, response.text
    rows = response.json()["data"]
    assert len(rows) >= 1
    row = next(r for r in rows if r["id"] == kiosk["id"])
    assert "device_type" in row
    assert "match_threshold" in row
    assert "liveness_enabled" in row
    assert "auto_reset_seconds" in row
    # Defaults for a newly created kiosk
    assert row["device_type"] is None
    assert row["match_threshold"] == 0.60
    assert row["liveness_enabled"] is True
    assert row["auto_reset_seconds"] == 30

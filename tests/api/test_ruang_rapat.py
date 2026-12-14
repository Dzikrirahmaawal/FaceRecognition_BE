from __future__ import annotations

import uuid


def _payload(**overrides):
    data = {
        "RuangRapatPTPNVIIIId": str(uuid.uuid4()),
        "BagianId": str(uuid.uuid4()),
        "NamaBagian": "SDM dan Sekretariat",
        "TanggalMulai": "2026-12-01 14:00:00",
        "TanggalSelesai": "2026-12-01 17:00:00",
        "JenisRuangRapat": "Ruang Rapat Rancabali",
        "JumlahPeserta": 12,
        "PermintaanSnack": 1,
        "PermintaanMakan": 0,
        "Verifikasi": "Disetujui",
        "Catatan": "Catatan uji",
        "NamaKegiatan": "Rapat dan Pembukaan Audit",
        "DihadiriOleh": "Kabag",
        "ReferensiNoSuratUndangan": "001/TEST",
        "FasilitasRapat": "Proyektor",
        "PermintaanSnackSore": 0,
        "PermintaanMakanSiang": 0,
        "PermintaanMakanMalam": 1,
        "NamaPengaju": "Indra Setia Sundara",
    }
    data.update(overrides)
    return data


async def test_upsert_is_idempotent(client, admin_headers):
    payload = _payload()
    first = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=admin_headers,
        json=payload,
    )
    assert first.status_code == 200, first.text
    assert first.json()["data"]["created"] is True

    second = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=admin_headers,
        json=payload,
    )
    assert second.status_code == 200, second.text
    assert second.json()["data"]["created"] is False
    assert second.json()["data"]["updated"] is True

    listed = await client.get(
        "/api/v1/ruang-rapat",
        headers=admin_headers,
        params={"bulan": 12, "tahun": 2026},
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    matches = [row for row in rows if row["RuangRapatPTPNVIIIId"] == payload["RuangRapatPTPNVIIIId"]]
    assert len(matches) == 1
    assert matches[0]["NamaKegiatan"] == payload["NamaKegiatan"]
    assert matches[0]["NamaPengaju"] == payload["NamaPengaju"]
    assert matches[0]["NamaBagian"] == payload["NamaBagian"]
    assert matches[0]["JenisRuangRapat"] == payload["JenisRuangRapat"]


async def test_unapproved_booking_is_rejected(client, admin_headers):
    payload = _payload(Verifikasi="")
    response = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=admin_headers,
        json=payload,
    )
    assert response.status_code == 422

    rejected = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=admin_headers,
        json=_payload(Verifikasi="Ditolak"),
    )
    assert rejected.status_code == 422

    listed = await client.get("/api/v1/ruang-rapat", headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()["data"] == []


async def test_viewer_cannot_write_but_can_read(client, admin_headers, viewer_headers):
    payload = _payload()
    denied = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=viewer_headers,
        json=payload,
    )
    assert denied.status_code == 403

    created = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=admin_headers,
        json=payload,
    )
    assert created.status_code == 200, created.text

    readable = await client.get(
        "/api/v1/ruang-rapat",
        headers=viewer_headers,
        params={"bulan": 12, "tahun": 2026, "search": "Audit"},
    )
    assert readable.status_code == 200, readable.text
    assert len(readable.json()["data"]) == 1


async def test_deactivate_hides_booking(client, admin_headers):
    payload = _payload()
    created = await client.post(
        "/api/v1/integrations/portal/ruang-rapat",
        headers=admin_headers,
        json=payload,
    )
    assert created.status_code == 200, created.text

    deleted = await client.delete(
        f"/api/v1/integrations/portal/ruang-rapat/{payload['RuangRapatPTPNVIIIId']}",
        headers=admin_headers,
    )
    assert deleted.status_code == 200, deleted.text

    listed = await client.get(
        "/api/v1/ruang-rapat",
        headers=admin_headers,
        params={"bulan": 12, "tahun": 2026},
    )
    assert listed.json()["data"] == []

    detail = await client.get(
        f"/api/v1/ruang-rapat/{payload['RuangRapatPTPNVIIIId']}",
        headers=admin_headers,
    )
    assert detail.status_code == 404

    missing = await client.delete(
        f"/api/v1/integrations/portal/ruang-rapat/{payload['RuangRapatPTPNVIIIId']}",
        headers=admin_headers,
    )
    assert missing.status_code == 404

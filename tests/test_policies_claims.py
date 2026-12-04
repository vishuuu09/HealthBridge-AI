"""Tests for policy ingestion and claims endpoints."""

import pytest

pytestmark = pytest.mark.asyncio


POLICY_PAYLOAD = {
    "name": "Cardiology Policy",
    "version": "1.1",
    "content": (
        "Section 1: Echocardiogram Coverage.\n\n"
        "Echocardiograms are covered twice per year when medically necessary. "
        "Prior authorization required for stress echocardiograms.\n\n"
        "Section 2: Exclusions.\n\n"
        "Routine screening echocardiograms without symptoms are excluded."
    ),
}


async def _make_patient(client):
    resp = await client.post(
        "/patients/", json={"name": "Claim Patient", "dob": "1975-09-12"}
    )
    return resp.json()["id"]


# ===== Policies =====

async def test_ingest_policy(client):
    resp = await client.post("/policies/ingest", json=POLICY_PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Cardiology Policy"
    assert body["id"]


async def test_ingest_duplicate_policy(client):
    resp1 = await client.post("/policies/ingest", json=POLICY_PAYLOAD)
    assert resp1.status_code == 201
    resp2 = await client.post("/policies/ingest", json=POLICY_PAYLOAD)
    assert resp2.status_code == 409


async def test_list_policies(client):
    await client.post("/policies/ingest", json=POLICY_PAYLOAD)
    resp = await client.get("/policies/")
    assert resp.status_code == 200
    names = [p["name"] for p in resp.json()]
    assert "Cardiology Policy" in names


async def test_get_policy(client):
    created = (await client.post("/policies/ingest", json=POLICY_PAYLOAD)).json()
    resp = await client.get(f"/policies/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["version"] == "1.1"


async def test_get_policy_not_found(client):
    resp = await client.get("/policies/424242")
    assert resp.status_code == 404


# ===== Claims =====

async def test_create_claim(client):
    patient_id = await _make_patient(client)
    resp = await client.post(
        "/claims/",
        json={
            "claim_id": "EXT-CLM-001",
            "patient_id": patient_id,
            "service_date": "2026-01-15",
            "diagnosis_codes": ["M17.11"],
            "procedure_codes": ["29881"],
            "billed_amount": 4500.00,
            "allowed_amount": 3200.00,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["claim_id"].startswith("CLM-")
    assert body["status"] == "pending"


async def test_create_claim_unknown_patient(client):
    resp = await client.post(
        "/claims/",
        json={"claim_id": "EXT-CLM-404", "patient_id": 999999},
    )
    assert resp.status_code == 404


async def test_get_claim(client):
    patient_id = await _make_patient(client)
    created = (
        await client.post(
            "/claims/",
            json={
                "claim_id": "EXT-CLM-GET",
                "patient_id": patient_id,
                "diagnosis_codes": ["E11.9"],
                "billed_amount": 250.0,
            },
        )
    ).json()
    resp = await client.get(f"/claims/{created['claim_id']}")
    assert resp.status_code == 200
    assert resp.json()["claim_id"] == created["claim_id"]


async def test_get_claim_not_found(client):
    resp = await client.get("/claims/NOPE-CLM")
    assert resp.status_code == 404


async def test_analyze_claim(client):
    patient_id = await _make_patient(client)
    created = (
        await client.post(
            "/claims/",
            json={
                "claim_id": "EXT-CLM-ANALYZE",
                "patient_id": patient_id,
                "diagnosis_codes": ["M25.561"],
                "procedure_codes": ["29881"],
                "billed_amount": 5100.0,
            },
        )
    ).json()
    resp = await client.post(f"/claims/{created['claim_id']}/analyze")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"]["claim_id"] == created["claim_id"]

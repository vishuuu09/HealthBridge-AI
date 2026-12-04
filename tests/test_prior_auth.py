"""Tests for prior authorization endpoints (RAG + multi-agent workflow)."""

import pytest

pytestmark = pytest.mark.asyncio


async def _make_patient(client):
    resp = await client.post(
        "/patients/",
        json={"name": "Auth Patient", "dob": "1960-05-05", "gender": "male"},
    )
    assert resp.status_code == 201
    return resp.json()["id"]


async def _make_policy(client):
    resp = await client.post(
        "/policies/ingest",
        json={
            "name": "MRI Coverage Policy v2",
            "version": "2.0",
            "content": (
                "Section 1: Magnetic Resonance Imaging (MRI) Coverage.\n\n"
                "MRI scans are covered when medical necessity is documented by the "
                "ordering provider. Prior authorization is required for all "
                "non-emergent MRI procedures.\n\n"
                "Section 2: Documentation Requirements.\n\n"
                "Requests must include recent clinical notes, conservative treatment "
                "history of at least six weeks, and supporting diagnostic imaging. "
                "Requests lacking provider signature will be denied.\n\n"
                "Section 3: Exclusions.\n\n"
                "Experimental procedures and screening MRI for asymptomatic patients "
                "are excluded from coverage under this plan."
            ),
        },
    )
    assert resp.status_code == 201
    return resp.json()["id"]


async def test_create_auth_request_without_policy(client):
    patient_id = await _make_patient(client)
    resp = await client.post(
        "/prior-auth/requests",
        json={
            "request_id": "EXT-REQ-001",
            "patient_id": patient_id,
            "request_type": "procedure",
            "requested_service": "Knee MRI",
            "clinical_indication": "Chronic knee pain",
            "urgency_level": "routine",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "submitted"
    assert body["request_id"].startswith("HBA-")


async def test_create_auth_request_with_policy_triggers_workflow(client):
    patient_id = await _make_patient(client)
    policy_id = await _make_policy(client)
    resp = await client.post(
        "/prior-auth/requests",
        json={
            "request_id": "EXT-REQ-002",
            "patient_id": patient_id,
            "policy_id": policy_id,
            "request_type": "procedure",
            "requested_service": "Knee MRI",
            "clinical_indication": "Chronic knee pain after 8 weeks of physical therapy",
            "urgency_level": "routine",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    # Workflow ran: coverage analysis and decision support should be populated
    assert body["coverage_analysis"] is not None
    assert body["decision_support"] is not None
    assert "recommended_action" in body["decision_support"]
    assert body["status"] in {"approved", "under_review", "denied"}


async def test_create_auth_request_unknown_patient(client):
    resp = await client.post(
        "/prior-auth/requests",
        json={
            "request_id": "EXT-REQ-404",
            "patient_id": 999999,
            "request_type": "procedure",
            "requested_service": "Knee MRI",
        },
    )
    assert resp.status_code == 404


async def test_get_authorization_request(client):
    patient_id = await _make_patient(client)
    created = (
        await client.post(
            "/prior-auth/requests",
            json={
                "request_id": "EXT-REQ-GET",
                "patient_id": patient_id,
                "request_type": "medication",
                "requested_service": "Tier 3 biologic",
            },
        )
    ).json()
    resp = await client.get(f"/prior-auth/requests/{created['request_id']}")
    assert resp.status_code == 200
    assert resp.json()["request_id"] == created["request_id"]


async def test_get_authorization_request_not_found(client):
    resp = await client.get("/prior-auth/requests/NOPE-123")
    assert resp.status_code == 404


async def test_update_request_status(client):
    patient_id = await _make_patient(client)
    created = (
        await client.post(
            "/prior-auth/requests",
            json={
                "request_id": "EXT-REQ-STATUS",
                "patient_id": patient_id,
                "request_type": "procedure",
                "requested_service": "CT scan",
            },
        )
    ).json()
    resp = await client.put(
        f"/prior-auth/requests/{created['request_id']}/status",
        json={
            "status": "approved",
            "reviewed_by": "dr.house",
            "notes": "Medically necessary",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "approved"
    assert body["reviewed_by"] == "dr.house"


async def test_analyze_request(client):
    patient_id = await _make_patient(client)
    policy_id = await _make_policy(client)
    created = (
        await client.post(
            "/prior-auth/requests",
            json={
                "request_id": "EXT-REQ-ANALYZE",
                "patient_id": patient_id,
                "policy_id": policy_id,
                "request_type": "procedure",
                "requested_service": "Shoulder MRI",
                "clinical_indication": "Rotator cuff tear suspicion",
                "urgency_level": "urgent",
            },
        )
    ).json()
    resp = await client.post(f"/prior-auth/requests/{created['request_id']}/analyze")
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["data"] is not None

"""Tests for patient management and FHIR endpoints."""

import pytest

pytestmark = pytest.mark.asyncio


PATIENT_PAYLOAD = {
    "fhir_id": "fhir-pt-001",
    "name": "Jane Doe",
    "dob": "1985-03-15",
    "gender": "female",
    "insurance_id": "INS-98765",
}


async def test_create_patient(client):
    resp = await client.post("/patients/", json=PATIENT_PAYLOAD)
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Jane Doe"
    assert body["dob"] == "1985-03-15"
    assert body["fhir_id"] == "fhir-pt-001"
    assert body["id"]


async def test_create_patient_duplicate_fhir_id(client):
    resp1 = await client.post("/patients/", json=PATIENT_PAYLOAD)
    assert resp1.status_code == 201
    resp2 = await client.post("/patients/", json=PATIENT_PAYLOAD)
    assert resp2.status_code == 409


async def test_create_patient_invalid_dob(client):
    resp = await client.post(
        "/patients/",
        json={"name": "Bad DOB", "dob": "15/03/1985"},
    )
    assert resp.status_code == 422


async def test_list_patients(client):
    await client.post("/patients/", json=PATIENT_PAYLOAD)
    await client.post(
        "/patients/",
        json={"name": "Bob Smith", "dob": "1970-01-01", "gender": "male"},
    )
    resp = await client.get("/patients/")
    assert resp.status_code == 200
    names = [p["name"] for p in resp.json()]
    assert "Jane Doe" in names
    assert "Bob Smith" in names


async def test_get_patient(client):
    created = (await client.post("/patients/", json=PATIENT_PAYLOAD)).json()
    resp = await client.get(f"/patients/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Jane Doe"


async def test_get_patient_not_found(client):
    resp = await client.get("/patients/99999")
    assert resp.status_code == 404


async def test_update_patient(client):
    created = (await client.post("/patients/", json=PATIENT_PAYLOAD)).json()
    resp = await client.put(
        f"/patients/{created['id']}",
        json={
            "fhir_id": "fhir-pt-001",
            "name": "Jane Smith",
            "dob": "1985-03-15",
            "gender": "female",
            "insurance_id": "INS-11111",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Jane Smith"
    assert body["insurance_id"] == "INS-11111"


async def test_fhir_create_patient(client):
    fhir_payload = {
        "resourceType": "Patient",
        "id": "fhir-123",
        "name": [{"family": "Doe", "given": ["Jane"]}],
        "gender": "female",
        "birthDate": "1990-07-20",
    }
    resp = await client.post("/fhir/patient", json=fhir_payload)
    assert resp.status_code == 201
    body = resp.json()
    assert body["resourceType"] == "Patient"
    assert body["id"] == "fhir-123"
    assert body["birthDate"] == "1990-07-20"

    # Post again with updated name - should update, not duplicate
    fhir_payload["name"] = [{"family": "Smith", "given": ["Jane"]}]
    resp2 = await client.post("/fhir/patient", json=fhir_payload)
    assert resp2.status_code == 201
    assert resp2.json()["name"][0]["text"] == "Jane Smith"


async def test_fhir_get_patient(client):
    fhir_payload = {
        "resourceType": "Patient",
        "id": "fhir-get-1",
        "name": [{"text": "Alice Test"}],
        "gender": "female",
        "birthDate": "1988-11-02",
    }
    await client.post("/fhir/patient", json=fhir_payload)
    # Find the internal patient via list endpoint
    patients = (await client.get("/patients/")).json()
    target = next(p for p in patients if p["fhir_id"] == "fhir-get-1")
    resp = await client.get(f"/fhir/patient/{target['id']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["resourceType"] == "Patient"
    assert body["name"][0]["text"] == "Alice Test"


async def test_fhir_get_coverage(client):
    created = (await client.post("/patients/", json=PATIENT_PAYLOAD)).json()
    resp = await client.get(f"/fhir/coverage/{created['id']}")
    assert resp.status_code == 200
    body = resp.json()
    assert body["resourceType"] == "Coverage"
    assert body["beneficiary"]["reference"] == f"Patient/{created['id']}"


async def test_fhir_coverage_patient_not_found(client):
    resp = await client.get("/fhir/coverage/424242")
    assert resp.status_code == 404

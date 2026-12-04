"""Tests for authentication endpoints."""

import pytest

pytestmark = pytest.mark.asyncio


async def test_register_user(client):
    resp = await client.post(
        "/auth/register",
        json={
            "email": "newuser@healthbridge.ai",
            "password": "SecurePass123!",
            "role": "clinician",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["access_token"]
    assert body["token_type"] == "bearer"


async def test_register_duplicate_email(client):
    payload = {
        "email": "dupe@healthbridge.ai",
        "password": "SecurePass123!",
        "role": "clinician",
    }
    resp1 = await client.post("/auth/register", json=payload)
    assert resp1.status_code == 201
    resp2 = await client.post("/auth/register", json=payload)
    assert resp2.status_code == 400


async def test_register_short_password(client):
    resp = await client.post(
        "/auth/register",
        json={"email": "short@healthbridge.ai", "password": "abc"},
    )
    assert resp.status_code == 422


async def test_login_success(client, test_user):
    resp = await client.post(
        "/auth/login",
        data={"username": "test@healthbridge.ai", "password": "TestPass123!"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"]
    assert body["token_type"] == "bearer"


async def test_login_wrong_password(client, test_user):
    resp = await client.post(
        "/auth/login",
        data={"username": "test@healthbridge.ai", "password": "WrongPass!"},
    )
    assert resp.status_code == 401


async def test_login_unknown_user(client):
    resp = await client.post(
        "/auth/login",
        data={"username": "ghost@healthbridge.ai", "password": "Whatever123!"},
    )
    assert resp.status_code == 401

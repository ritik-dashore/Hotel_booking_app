import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.routes.auth import require_roles
from app.main import app
from app.models.user import User, UserRole

client = TestClient(app)


def test_register_login_and_role_authorization() -> None:
    registration = client.post(
        "/api/auth/register",
        json={
            "email": "jwt-owner@example.com",
            "password": "securepassword",
            "full_name": "JWT Owner",
            "role": "hotel_owner",
        },
    )

    assert registration.status_code in (201, 409)

    login = client.post(
        "/api/auth/login",
        json={"email": "jwt-owner@example.com", "password": "securepassword"},
    )

    assert login.status_code == 200
    token = login.json()["access_token"]
    assert token

    protected = client.get(
        "/api/health",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert protected.status_code == 200


def test_role_authorization_accepts_owner_and_rejects_customer() -> None:
    owner_dependency = require_roles(UserRole.HOTEL_OWNER)
    owner = User(
        email="role-owner@example.com",
        password_hash="hash",
        full_name="Owner",
        role=UserRole.HOTEL_OWNER,
    )
    customer = User(
        email="role-customer@example.com",
        password_hash="hash",
        full_name="Customer",
        role=UserRole.CUSTOMER,
    )

    assert owner_dependency(owner) is owner

    with pytest.raises(HTTPException) as error:
        owner_dependency(customer)

    assert error.value.status_code == 403


def test_login_rejects_invalid_password() -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": "jwt-owner@example.com", "password": "wrong-password"},
    )

    assert response.status_code == 401

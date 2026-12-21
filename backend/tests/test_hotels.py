from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.routes.auth import get_current_user
from app.database import get_db
from app.database.session import Base
from app.main import app
from app.models import Amenity, Hotel, Room, User, UserRole

engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base.metadata.create_all(bind=engine)

owner = User(email="hotel-owner@example.com", password_hash="hash", full_name="Owner", role=UserRole.HOTEL_OWNER)
customer = User(email="hotel-customer@example.com", password_hash="hash", full_name="Customer", role=UserRole.CUSTOMER)
other_owner = User(email="other-owner@example.com", password_hash="hash", full_name="Other Owner", role=UserRole.HOTEL_OWNER)
with TestingSessionLocal() as setup_db:
    setup_db.add_all([owner, customer, other_owner])
    setup_db.commit()
    setup_db.refresh(owner)
    setup_db.refresh(customer)
    setup_db.refresh(other_owner)


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_db



def test_owner_crud_and_authorization():
    client = TestClient(app)

    app.dependency_overrides[get_current_user] = lambda: owner

    create_response = client.post(
        "/api/hotels",
        json={"name": "Test Hotel", "location": "Goa", "description": "Beach hotel"},
    )
    assert create_response.status_code == 201
    hotel_id = create_response.json()["id"]

    update_response = client.put(
        f"/api/hotels/{hotel_id}",
        json={"name": "Updated Hotel", "description": "Updated description"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["name"] == "Updated Hotel"

    app.dependency_overrides[get_current_user] = lambda: customer
    forbidden_create = client.post(
        "/api/hotels",
        json={"name": "Customer Hotel", "location": "Pune"},
    )
    assert forbidden_create.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: other_owner
    forbidden_update = client.put(f"/api/hotels/{hotel_id}", json={"name": "Stolen Hotel"})
    assert forbidden_update.status_code == 403

    app.dependency_overrides[get_current_user] = lambda: owner
    delete_response = client.delete(f"/api/hotels/{hotel_id}")
    assert delete_response.status_code == 204


def test_public_list_and_detail():
    client = TestClient(app)
    app.dependency_overrides[get_current_user] = lambda: owner

    create_response = client.post(
        "/api/hotels",
        json={"name": "Public Hotel", "location": "Mumbai"},
    )
    hotel_id = create_response.json()["id"]

    app.dependency_overrides.pop(get_current_user, None)

    list_response = client.get("/api/hotels")
    detail_response = client.get(f"/api/hotels/{hotel_id}")

    assert list_response.status_code == 200
    assert detail_response.status_code == 200
    assert detail_response.json()["name"] == "Public Hotel"

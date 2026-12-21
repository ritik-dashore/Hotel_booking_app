from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import Base
from app.models import Amenity, Hotel, Room, User, UserRole


def test_user_hotel_room_and_amenity_relationships() -> None:
    engine = create_engine("sqlite:///:memory:")
    test_session = sessionmaker(bind=engine)
    Base.metadata.create_all(bind=engine)

    with test_session() as session:
        owner = User(
            email="owner@example.com",
            password_hash="test_hash",
            full_name="Hotel Owner",
            role=UserRole.HOTEL_OWNER,
        )
        wifi = Amenity(name="Wi-Fi")
        pool = Amenity(name="Swimming Pool")
        hotel = Hotel(
            name="Learning Hotel",
            location="Goa",
            description="A test hotel",
            owner=owner,
            amenities=[wifi, pool],
        )
        room = Room(
            name="Deluxe 101",
            category="Deluxe",
            capacity=2,
            quantity=3,
            price_per_night=4500,
            hotel=hotel,
        )

        session.add(room)
        session.commit()

        assert len(owner.hotels) == 1
        assert owner.hotels[0].name == "Learning Hotel"
        assert hotel.rooms[0].name == "Deluxe 101"
        assert room.hotel is hotel
        assert {amenity.name for amenity in hotel.amenities} == {"Wi-Fi", "Swimming Pool"}
        assert hotel in wifi.hotels

        session.delete(hotel)
        session.commit()

        assert session.get(Hotel, hotel.id) is None
        assert session.query(Room).count() == 0

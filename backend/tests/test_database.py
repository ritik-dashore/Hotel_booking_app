from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import Base
from app.models.connectivity_test import DatabaseConnectivityTest


def test_database_connectivity() -> None:
    engine = create_engine("sqlite:///:memory:")
    test_session = sessionmaker(bind=engine)

    Base.metadata.create_all(bind=engine)

    with test_session() as session:
        session.add(DatabaseConnectivityTest(name="SQLite connection test"))
        session.commit()

        record = session.query(DatabaseConnectivityTest).one()

    assert record.name == "SQLite connection test"

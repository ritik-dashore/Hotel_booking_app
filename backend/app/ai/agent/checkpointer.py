import sqlite3
from threading import Lock

from langgraph.checkpoint.sqlite import SqliteSaver

from app.database.session import engine

_checkpointer: SqliteSaver | None = None
_checkpointer_lock = Lock()


class CheckpointerConfigurationError(RuntimeError):
    pass


def get_checkpointer() -> SqliteSaver:
    global _checkpointer
    if _checkpointer is not None:
        return _checkpointer

    with _checkpointer_lock:
        if _checkpointer is not None:
            return _checkpointer
        if engine.dialect.name != "sqlite":
            raise CheckpointerConfigurationError("Agent conversation storage requires a SQLite database")
        database_path = engine.url.database
        if not database_path:
            raise CheckpointerConfigurationError("Could not determine the configured SQLite database path")

        connection = sqlite3.connect(database_path, check_same_thread=False)
        checkpointer = SqliteSaver(connection)
        try:
            checkpointer.setup()
        except Exception:
            connection.close()
            raise
        _checkpointer = checkpointer
        return checkpointer


def close_checkpointer() -> None:
    global _checkpointer
    with _checkpointer_lock:
        if _checkpointer is not None:
            _checkpointer.conn.close()
            _checkpointer = None

"""One writer at a time for a mock sitting, whichever page or device it comes from."""

from models import MockExamSession, db


def begin_write():
    """Take the writer slot before reading what the write depends on.

    SQLite in this project uses legacy transactions: a SELECT opens none, so two requests could
    otherwise both read the sitting before either of them changes it.
    """
    connection = db.session.connection()
    if (
        connection.dialect.name == "sqlite"
        and not connection.connection.driver_connection.in_transaction
    ):
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    db.session.expire_all()


def locked(row):
    """The same sitting as it stands now, held until this transaction ends."""
    row_id = row.id
    begin_write()
    return db.session.get(MockExamSession, row_id, with_for_update=True)

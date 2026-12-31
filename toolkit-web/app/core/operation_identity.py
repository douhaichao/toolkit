"""Store opaque operation IDs without MySQL's linguistic equality rules."""
from sqlalchemy import String
from sqlalchemy.dialects.mysql import VARBINARY
from sqlalchemy.types import TypeDecorator


class OperationId(TypeDecorator):
    """A Python string, encoded as at most 128 UTF-8 characters on MySQL.

    VARBINARY compares every byte, including trailing spaces. A text `_bin`
    collation can still ignore trailing spaces on supported MySQL versions.
    SQLite fixtures retain their native, exact string comparison.
    """

    impl = String(128)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(VARBINARY(512) if dialect.name == 'mysql' else String(128))

    def process_bind_param(self, value, dialect):
        if value is not None and dialect.name == 'mysql':
            return value.encode('utf-8')
        return value

    def process_result_value(self, value, dialect):
        # A pre-migration VARCHAR returns str; keep it readable so service
        # guards can reject a collation collision instead of replaying it.
        if isinstance(value, bytes):
            return value.decode('utf-8')
        return value

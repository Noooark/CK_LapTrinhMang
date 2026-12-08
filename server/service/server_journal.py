import logging
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import uuid4

from pymysql import MySQLError

from server.database import DatabaseConnection


logger = logging.getLogger(__name__)
PAGE_SIZE = 50
LOCAL_TIMEZONE = timezone(timedelta(hours=7))


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class ServerJournal:
    """Persist operational events and track authenticated visits to this server."""

    def __init__(self):
        self.run_id = uuid4().hex
        self._active = {}
        self._pending_exits = []
        self._lock = Lock()
        self._closed = False
        self._warned = False

    def _write(self, operation, *args):
        try:
            with DatabaseConnection() as db, db.cursor() as cursor:
                result = operation(cursor, *args)
        except MySQLError:
            if not self._warned:
                logger.warning("Could not save server journal. Check MySQL and add_server_journal.sql.", exc_info=True)
                self._warned = True
            return None
        self._warned = False
        return result

    @staticmethod
    def _event(cursor, stamp, event_type, address=None, user=None):
        cursor.execute(
            "INSERT INTO server_journal_events "
            "(occurred_at_utc, event_type, username, role, address) VALUES (%s,%s,%s,%s,%s)",
            (stamp, event_type, user["username"] if user else None, user["role"] if user else None, address),
        )

    def event(self, event_type, address=None):
        with self._lock:
            stamp = utc_now()
            if not self._closed:
                self._write(self._event, stamp, event_type, address)

    def _open_visit(self, cursor, user, address, stamp, login):
        cursor.execute(
            "INSERT INTO server_account_connections (run_id, username, role, address, entered_at_utc) "
            "VALUES (%s,%s,%s,%s,%s)",
            (self.run_id, user["username"], user["role"], address, stamp),
        )
        visit_id = cursor.lastrowid
        self._event(cursor, stamp, "LOGIN" if login else "RECONNECT", address, user)
        return visit_id

    def seen(self, connection_id, token, user, address, *, login=False):
        key = (connection_id, token)
        with self._lock:
            stamp = utc_now()
            if key in self._active or self._closed:
                return
            visit_id = self._write(self._open_visit, user, address, stamp, login)
            if visit_id:
                self._active[key] = visit_id, address, user

    def _persist_exits(self, cursor):
        for visit, stamp, reason in self._pending_exits:
            visit_id, address, user = visit
            cursor.execute(
                "UPDATE server_account_connections SET exited_at_utc=%s, exit_reason=%s "
                "WHERE id=%s AND exited_at_utc IS NULL",
                (stamp, reason, visit_id),
            )
            if cursor.rowcount:
                self._event(cursor, stamp, reason, address, user)
        return True

    def _flush_exits(self):
        if self._pending_exits and self._write(self._persist_exits):
            self._pending_exits.clear()

    def _end(self, keys, stamp, reason):
        for key in keys:
            self._pending_exits.append((self._active.pop(key), stamp, reason))
        self._flush_exits()

    def logout(self, token):
        with self._lock:
            stamp = utc_now()
            self._end([key for key in self._active if key[1] == token], stamp, "LOGOUT")

    def disconnect(self, connection_id, address):
        with self._lock:
            stamp = utc_now()
            if self._closed:
                return
            self._end([key for key in self._active if key[0] == connection_id], stamp, "DISCONNECT")
            self._write(self._event, stamp, "SOCKET_CLOSED", address)

    def stop(self):
        with self._lock:
            stamp = utc_now()
            if self._closed:
                return
            self._closed = True
            self._end(list(self._active), stamp, "SERVER_STOP")
            self._write(self._event, stamp, "SERVER_STOP")

    def read(self, data, admin_id):
        view = data.get("view")
        before = data.get("before_id")
        search = data.get("search", "")
        if (view not in ("events", "accounts") or not isinstance(search, str) or len(search) > 64
                or (before is not None and (type(before) is not int or not 0 < before < 2**63))):
            return False, "Bộ lọc nhật ký không hợp lệ.", None
        table = "server_account_connections" if view == "accounts" else "server_journal_events"
        with self._lock:
            self._flush_exits()
        with DatabaseConnection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM users WHERE id = %s AND role = 'ADMIN' AND is_active = TRUE", (admin_id,))
            if not cursor.fetchone():
                return False, "Bạn không có quyền xem nhật ký máy chủ.", None
            cursor.execute(
                f"SELECT * FROM {table} WHERE (%s IS NULL OR id < %s) "
                "AND (%s = '' OR LOCATE(%s, username) > 0 OR LOCATE(%s, address) > 0) "
                "ORDER BY id DESC LIMIT %s",
                (before, before, search, search, search, PAGE_SIZE + 1),
            )
            rows = list(cursor.fetchall())
        next_before = rows[PAGE_SIZE - 1]["id"] if len(rows) > PAGE_SIZE else None
        for row in rows[:PAGE_SIZE]:
            if view == "accounts":
                run_id = row.pop("run_id")
                if not row["exit_reason"]:
                    row["exit_reason"] = "CONNECTED" if run_id == self.run_id else "SERVER_INTERRUPTED"
            for key in ("entered_at_utc", "exited_at_utc", "occurred_at_utc"):
                if key in row:
                    stamp = row.pop(key)
                    row[key.removesuffix("_utc")] = (
                        stamp.replace(tzinfo=timezone.utc).astimezone(LOCAL_TIMEZONE).strftime("%d/%m/%Y %H:%M:%S")
                        if stamp else None
                    )
        return True, "", {"rows": rows[:PAGE_SIZE], "next_before": next_before}

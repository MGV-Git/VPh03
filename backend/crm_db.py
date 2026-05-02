import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from models import INDEXES, TABLE_SCHEMAS


class CRMDatabase:
    NULLABLE_CLIENT_KEYS = frozenset({"email", "phone", "notes"})
    NULLABLE_DEAL_KEYS = frozenset({"description", "client_id"})
    NULLABLE_ORDER_KEYS = frozenset({"notes", "client_id", "deal_id"})
    NULLABLE_TASK_KEYS = frozenset({"description", "due_date", "client_id", "deal_id"})

    def __init__(self, db_path: str = "crm.sqlite3") -> None:
        self.db_path = str(Path(db_path))
        self._ensure_database()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _ensure_database(self) -> None:
        with self._connect() as conn:
            for ddl in TABLE_SCHEMAS.values():
                conn.execute(ddl)
            for ddl in INDEXES:
                conn.execute(ddl)
            conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _rows(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
        return [dict(r) for r in rows]

    @staticmethod
    def _row(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        return dict(row) if row else None

    def _record_exists(self, table: str, record_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT id FROM {table} WHERE id = ?;",
                (record_id,),
            ).fetchone()
            return bool(row)

    def _validate_relations(
        self,
        client_id: Optional[int] = None,
        deal_id: Optional[int] = None,
    ) -> None:
        if client_id is not None and not self._record_exists("clients", client_id):
            raise ValueError(f"Client with id={client_id} does not exist.")
        if deal_id is not None and not self._record_exists("deals", deal_id):
            raise ValueError(f"Deal with id={deal_id} does not exist.")

    @staticmethod
    def _build_update_payload(
        payload: Dict[str, Any],
        *,
        nullable_keys: frozenset[str] | None = None,
    ) -> tuple[list[str], list[Any]]:
        nullable_keys = nullable_keys or frozenset()
        fields: list[str] = []
        values: list[Any] = []
        for key, value in payload.items():
            if key in nullable_keys:
                fields.append(f"{key} = ?")
                values.append(value)
            elif value is not None:
                fields.append(f"{key} = ?")
                values.append(value)
        return fields, values

    # CLIENTS CRUD
    def create_client(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO clients (full_name, email, phone, status, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    payload["full_name"],
                    payload.get("email"),
                    payload.get("phone"),
                    payload.get("status", "active"),
                    payload.get("notes"),
                    now,
                    now,
                ),
            )
            conn.commit()
            return self.get_client(cur.lastrowid)

    def list_clients(self, include_archived: bool = False) -> List[Dict[str, Any]]:
        query = "SELECT * FROM clients"
        params: tuple[Any, ...] = ()
        if not include_archived:
            query += " WHERE status != ?"
            params = ("archived",)
        query += " ORDER BY id DESC;"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return self._rows(rows)

    def get_client(self, client_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM clients WHERE id = ?;",
                (client_id,),
            ).fetchone()
            return self._row(row)

    def update_client(self, client_id: int, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        payload["updated_at"] = self._now()
        fields, values = self._build_update_payload(
            payload, nullable_keys=self.NULLABLE_CLIENT_KEYS
        )
        if not fields:
            return self.get_client(client_id)
        values.append(client_id)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE clients SET {', '.join(fields)} WHERE id = ?;",
                values,
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
            return self.get_client(client_id)

    def delete_client(self, client_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM clients WHERE id = ?;",
                (client_id,),
            )
            conn.commit()
            return cur.rowcount > 0

    def archive_client(self, client_id: int) -> Optional[Dict[str, Any]]:
        return self.update_client(client_id, {"status": "archived"})

    def search_clients(self, query_text: str, include_archived: bool = True) -> List[Dict[str, Any]]:
        q = f"%{query_text.lower()}%"
        query = """
            SELECT *
            FROM clients
            WHERE (
                LOWER(full_name) LIKE ?
                OR LOWER(COALESCE(email, '')) LIKE ?
                OR LOWER(COALESCE(phone, '')) LIKE ?
                OR LOWER(COALESCE(notes, '')) LIKE ?
            )
        """
        params: list[Any] = [q, q, q, q]
        if not include_archived:
            query += " AND status != ?"
            params.append("archived")
        query += " ORDER BY id DESC;"
        with self._connect() as conn:
            rows = conn.execute(query, tuple(params)).fetchall()
            return self._rows(rows)

    # DEALS CRUD
    def create_deal(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._validate_relations(client_id=payload.get("client_id"))
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO deals (title, description, amount, status, client_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    payload["title"],
                    payload.get("description"),
                    payload.get("amount", 0),
                    payload.get("status", "new"),
                    payload.get("client_id"),
                    now,
                    now,
                ),
            )
            conn.commit()
            return self.get_deal(cur.lastrowid)

    def list_deals(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM deals ORDER BY id DESC;").fetchall()
            return self._rows(rows)

    def get_deal(self, deal_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM deals WHERE id = ?;", (deal_id,)).fetchone()
            return self._row(row)

    def update_deal(self, deal_id: int, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if "client_id" in payload:
            self._validate_relations(client_id=payload["client_id"])
        payload["updated_at"] = self._now()
        fields, values = self._build_update_payload(
            payload, nullable_keys=self.NULLABLE_DEAL_KEYS
        )
        if not fields:
            return self.get_deal(deal_id)
        values.append(deal_id)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE deals SET {', '.join(fields)} WHERE id = ?;",
                values,
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
            return self.get_deal(deal_id)

    def delete_deal(self, deal_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM deals WHERE id = ?;", (deal_id,))
            conn.commit()
            return cur.rowcount > 0

    def link_deal_to_client(self, deal_id: int, client_id: Optional[int]) -> Optional[Dict[str, Any]]:
        self._validate_relations(client_id=client_id)
        return self.update_deal(deal_id, {"client_id": client_id})

    def search_deals(self, query_text: str) -> List[Dict[str, Any]]:
        q = f"%{query_text.lower()}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM deals
                WHERE LOWER(title) LIKE ?
                   OR LOWER(COALESCE(description, '')) LIKE ?
                   OR LOWER(status) LIKE ?
                ORDER BY id DESC;
                """,
                (q, q, q),
            ).fetchall()
            return self._rows(rows)

    # ORDERS CRUD
    def create_order(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._validate_relations(
            client_id=payload.get("client_id"),
            deal_id=payload.get("deal_id"),
        )
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO orders (order_number, total_amount, status, client_id, deal_id, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    payload["order_number"],
                    payload.get("total_amount", 0),
                    payload.get("status", "new"),
                    payload.get("client_id"),
                    payload.get("deal_id"),
                    payload.get("notes"),
                    now,
                    now,
                ),
            )
            conn.commit()
            return self.get_order(cur.lastrowid)

    def list_orders(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM orders ORDER BY id DESC;").fetchall()
            return self._rows(rows)

    def search_orders(self, query_text: str) -> List[Dict[str, Any]]:
        q = f"%{query_text.lower()}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM orders
                WHERE LOWER(order_number) LIKE ?
                   OR LOWER(COALESCE(notes, '')) LIKE ?
                   OR LOWER(status) LIKE ?
                ORDER BY id DESC;
                """,
                (q, q, q),
            ).fetchall()
            return self._rows(rows)

    def get_order(self, order_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM orders WHERE id = ?;", (order_id,)).fetchone()
            return self._row(row)

    def update_order(self, order_id: int, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if "client_id" in payload or "deal_id" in payload:
            self._validate_relations(
                client_id=payload.get("client_id"),
                deal_id=payload.get("deal_id"),
            )
        payload["updated_at"] = self._now()
        fields, values = self._build_update_payload(
            payload, nullable_keys=self.NULLABLE_ORDER_KEYS
        )
        if not fields:
            return self.get_order(order_id)
        values.append(order_id)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE orders SET {', '.join(fields)} WHERE id = ?;",
                values,
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
            return self.get_order(order_id)

    def delete_order(self, order_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM orders WHERE id = ?;", (order_id,))
            conn.commit()
            return cur.rowcount > 0

    # TASKS CRUD
    def create_task(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._validate_relations(
            client_id=payload.get("client_id"),
            deal_id=payload.get("deal_id"),
        )
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tasks (title, description, due_date, is_done, priority, client_id, deal_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    payload["title"],
                    payload.get("description"),
                    payload.get("due_date"),
                    1 if payload.get("is_done", False) else 0,
                    payload.get("priority", "normal"),
                    payload.get("client_id"),
                    payload.get("deal_id"),
                    now,
                    now,
                ),
            )
            conn.commit()
            return self.get_task(cur.lastrowid)

    def list_tasks(
        self,
        done_only: Optional[bool] = None,
    ) -> List[Dict[str, Any]]:
        query = "SELECT * FROM tasks"
        params: tuple[Any, ...] = ()
        if done_only is not None:
            query += " WHERE is_done = ?"
            params = (1 if done_only else 0,)
        query += " ORDER BY id DESC;"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return self._rows(rows)

    def search_tasks(self, query_text: str) -> List[Dict[str, Any]]:
        q = f"%{query_text.lower()}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT *
                FROM tasks
                WHERE LOWER(title) LIKE ?
                   OR LOWER(COALESCE(description, '')) LIKE ?
                   OR LOWER(priority) LIKE ?
                ORDER BY id DESC;
                """,
                (q, q, q),
            ).fetchall()
            return self._rows(rows)

    def get_task(self, task_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?;", (task_id,)).fetchone()
            return self._row(row)

    def update_task(self, task_id: int, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if "client_id" in payload or "deal_id" in payload:
            self._validate_relations(
                client_id=payload.get("client_id"),
                deal_id=payload.get("deal_id"),
            )
        if "is_done" in payload and payload["is_done"] is not None:
            payload["is_done"] = 1 if payload["is_done"] else 0
        payload["updated_at"] = self._now()
        fields, values = self._build_update_payload(
            payload, nullable_keys=self.NULLABLE_TASK_KEYS
        )
        if not fields:
            return self.get_task(task_id)
        values.append(task_id)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?;",
                values,
            )
            conn.commit()
            if cur.rowcount == 0:
                return None
            return self.get_task(task_id)

    def set_task_done(self, task_id: int, is_done: bool) -> Optional[Dict[str, Any]]:
        return self.update_task(task_id, {"is_done": is_done})

    def delete_task(self, task_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
            conn.commit()
            return cur.rowcount > 0

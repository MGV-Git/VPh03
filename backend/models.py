from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

ClientStatus = Literal["active", "archived"]
DealStatus = Literal["new", "in_progress", "won", "lost", "on_hold"]
OrderStatus = Literal["new", "processing", "completed", "cancelled"]
TaskPriority = Literal["low", "normal", "high"]

TABLE_SCHEMAS = {
    "clients": """
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE,
            phone TEXT,
            status TEXT NOT NULL DEFAULT 'active'
                CHECK (status IN ('active', 'archived')),
            notes TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
    """,
    "deals": """
        CREATE TABLE IF NOT EXISTS deals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            amount REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'in_progress', 'won', 'lost', 'on_hold')),
            client_id INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE SET NULL
        );
    """,
    "orders": """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_number TEXT NOT NULL UNIQUE,
            total_amount REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'new'
                CHECK (status IN ('new', 'processing', 'completed', 'cancelled')),
            client_id INTEGER,
            deal_id INTEGER,
            notes TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE SET NULL,
            FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE SET NULL
        );
    """,
    "tasks": """
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            description TEXT,
            due_date TEXT,
            is_done INTEGER NOT NULL DEFAULT 0 CHECK (is_done IN (0, 1)),
            priority TEXT NOT NULL DEFAULT 'normal'
                CHECK (priority IN ('low', 'normal', 'high')),
            client_id INTEGER,
            deal_id INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE SET NULL,
            FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE SET NULL
        );
    """,
}

INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_clients_status ON clients(status);",
    "CREATE INDEX IF NOT EXISTS idx_deals_status ON deals(status);",
    "CREATE INDEX IF NOT EXISTS idx_deals_client_id ON deals(client_id);",
    "CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);",
    "CREATE INDEX IF NOT EXISTS idx_orders_client_id ON orders(client_id);",
    "CREATE INDEX IF NOT EXISTS idx_orders_deal_id ON orders(deal_id);",
    "CREATE INDEX IF NOT EXISTS idx_tasks_is_done ON tasks(is_done);",
    "CREATE INDEX IF NOT EXISTS idx_tasks_client_id ON tasks(client_id);",
    "CREATE INDEX IF NOT EXISTS idx_tasks_deal_id ON tasks(deal_id);",
]


class OperationResult(BaseModel):
    ok: bool = True
    message: str


class ClientBase(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    status: ClientStatus = "active"
    notes: Optional[str] = None


class ClientCreate(ClientBase):
    pass


class ClientUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    email: Optional[str] = Field(default=None, max_length=255)
    phone: Optional[str] = Field(default=None, max_length=50)
    status: Optional[ClientStatus] = None
    notes: Optional[str] = None


class ClientOut(ClientBase):
    id: int
    created_at: str
    updated_at: str


class DealBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    amount: float = 0
    status: DealStatus = "new"
    client_id: Optional[int] = None


class DealCreate(DealBase):
    pass


class DealUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    amount: Optional[float] = None
    status: Optional[DealStatus] = None
    client_id: Optional[int] = None


class DealClientLinkPayload(BaseModel):
    client_id: Optional[int] = None


class DealOut(DealBase):
    id: int
    created_at: str
    updated_at: str


class OrderBase(BaseModel):
    order_number: str = Field(..., min_length=1, max_length=100)
    total_amount: float = 0
    status: OrderStatus = "new"
    client_id: Optional[int] = None
    deal_id: Optional[int] = None
    notes: Optional[str] = None


class OrderCreate(OrderBase):
    pass


class OrderUpdate(BaseModel):
    order_number: Optional[str] = Field(default=None, min_length=1, max_length=100)
    total_amount: Optional[float] = None
    status: Optional[OrderStatus] = None
    client_id: Optional[int] = None
    deal_id: Optional[int] = None
    notes: Optional[str] = None


class OrderOut(OrderBase):
    id: int
    created_at: str
    updated_at: str


class TaskBase(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    due_date: Optional[str] = None
    is_done: bool = False
    priority: TaskPriority = "normal"
    client_id: Optional[int] = None
    deal_id: Optional[int] = None


class TaskCreate(TaskBase):
    pass


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = None
    due_date: Optional[str] = None
    is_done: Optional[bool] = None
    priority: Optional[TaskPriority] = None
    client_id: Optional[int] = None
    deal_id: Optional[int] = None


class TaskDonePayload(BaseModel):
    is_done: bool


class TaskOut(TaskBase):
    id: int
    created_at: str
    updated_at: str

    @field_validator("is_done", mode="before")
    @classmethod
    def _bool_from_sqlite(cls, v: Any) -> bool:
        if isinstance(v, int):
            return v != 0
        return bool(v)

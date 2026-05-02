import os
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from sqlite3 import IntegrityError

load_dotenv()

from crm_db import CRMDatabase
from models import (
    ClientCreate,
    ClientOut,
    ClientUpdate,
    DealClientLinkPayload,
    DealCreate,
    DealOut,
    DealUpdate,
    OperationResult,
    OrderCreate,
    OrderOut,
    OrderUpdate,
    TaskCreate,
    TaskDonePayload,
    TaskOut,
    TaskUpdate,
)

app = FastAPI(
    title="Mini CRM API",
    description="MVP backend for clients, deals, orders and tasks.",
    version="0.1.0",
)

_default_db_path = Path(__file__).resolve().parent.parent / "data" / "crm.sqlite3"
db = CRMDatabase(db_path=os.getenv("CRM_DB_PATH", str(_default_db_path)))


def _or_404(entity: Optional[dict], name: str) -> dict:
    if entity is None:
        raise HTTPException(status_code=404, detail=f"{name} not found")
    return entity


# Health
@app.get("/", tags=["Health"])
def root() -> dict:
    return {"ok": True, "service": "mini-crm", "version": "0.1.0"}


# Clients endpoints
@app.post("/clients", response_model=ClientOut, tags=["Clients"])
def create_client(payload: ClientCreate) -> dict:
    try:
        return db.create_client(payload.model_dump())
    except IntegrityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/clients", response_model=List[ClientOut], tags=["Clients"])
def list_clients(include_archived: bool = Query(False)) -> List[dict]:
    return db.list_clients(include_archived=include_archived)


@app.get("/clients/search", response_model=List[ClientOut], tags=["Clients"])
def search_clients(
    q: str = Query(..., min_length=1),
    include_archived: bool = Query(True),
) -> List[dict]:
    return db.search_clients(query_text=q, include_archived=include_archived)


@app.get("/clients/{client_id}", response_model=ClientOut, tags=["Clients"])
def get_client(client_id: int) -> dict:
    return _or_404(db.get_client(client_id), "Client")


@app.patch("/clients/{client_id}", response_model=ClientOut, tags=["Clients"])
def update_client(client_id: int, payload: ClientUpdate) -> dict:
    try:
        updated = db.update_client(client_id, payload.model_dump(exclude_unset=True))
    except IntegrityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _or_404(updated, "Client")


@app.patch("/clients/{client_id}/archive", response_model=ClientOut, tags=["Clients"])
def archive_client(client_id: int) -> dict:
    archived = db.archive_client(client_id)
    return _or_404(archived, "Client")


@app.delete("/clients/{client_id}", response_model=OperationResult, tags=["Clients"])
def delete_client(client_id: int) -> OperationResult:
    ok = db.delete_client(client_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Client not found")
    return OperationResult(message=f"Client {client_id} deleted")


# Deals endpoints
@app.post("/deals", response_model=DealOut, tags=["Deals"])
def create_deal(payload: DealCreate) -> dict:
    try:
        return db.create_deal(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/deals", response_model=List[DealOut], tags=["Deals"])
def list_deals() -> List[dict]:
    return db.list_deals()


@app.get("/deals/search", response_model=List[DealOut], tags=["Deals"])
def search_deals(q: str = Query(..., min_length=1)) -> List[dict]:
    return db.search_deals(query_text=q)


@app.get("/deals/{deal_id}", response_model=DealOut, tags=["Deals"])
def get_deal(deal_id: int) -> dict:
    return _or_404(db.get_deal(deal_id), "Deal")


@app.patch("/deals/{deal_id}", response_model=DealOut, tags=["Deals"])
def update_deal(deal_id: int, payload: DealUpdate) -> dict:
    try:
        updated = db.update_deal(deal_id, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _or_404(updated, "Deal")


@app.patch("/deals/{deal_id}/link-client", response_model=DealOut, tags=["Deals"])
def link_deal_to_client(deal_id: int, payload: DealClientLinkPayload) -> dict:
    try:
        linked = db.link_deal_to_client(deal_id, payload.client_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _or_404(linked, "Deal")


@app.delete("/deals/{deal_id}", response_model=OperationResult, tags=["Deals"])
def delete_deal(deal_id: int) -> OperationResult:
    ok = db.delete_deal(deal_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Deal not found")
    return OperationResult(message=f"Deal {deal_id} deleted")


# Orders endpoints
@app.post("/orders", response_model=OrderOut, tags=["Orders"])
def create_order(payload: OrderCreate) -> dict:
    try:
        return db.create_order(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/orders", response_model=List[OrderOut], tags=["Orders"])
def list_orders() -> List[dict]:
    return db.list_orders()


@app.get("/orders/search", response_model=List[OrderOut], tags=["Orders"])
def search_orders(q: str = Query(..., min_length=1)) -> List[dict]:
    return db.search_orders(query_text=q)


@app.get("/orders/{order_id}", response_model=OrderOut, tags=["Orders"])
def get_order(order_id: int) -> dict:
    return _or_404(db.get_order(order_id), "Order")


@app.patch("/orders/{order_id}", response_model=OrderOut, tags=["Orders"])
def update_order(order_id: int, payload: OrderUpdate) -> dict:
    try:
        updated = db.update_order(order_id, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except IntegrityError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _or_404(updated, "Order")


@app.delete("/orders/{order_id}", response_model=OperationResult, tags=["Orders"])
def delete_order(order_id: int) -> OperationResult:
    ok = db.delete_order(order_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Order not found")
    return OperationResult(message=f"Order {order_id} deleted")


# Tasks endpoints
@app.post("/tasks", response_model=TaskOut, tags=["Tasks"])
def create_task(payload: TaskCreate) -> dict:
    try:
        return db.create_task(payload.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/tasks", response_model=List[TaskOut], tags=["Tasks"])
def list_tasks(done_only: Optional[bool] = Query(default=None)) -> List[dict]:
    return db.list_tasks(done_only=done_only)


@app.get("/tasks/search", response_model=List[TaskOut], tags=["Tasks"])
def search_tasks(q: str = Query(..., min_length=1)) -> List[dict]:
    return db.search_tasks(query_text=q)


@app.get("/tasks/{task_id}", response_model=TaskOut, tags=["Tasks"])
def get_task(task_id: int) -> dict:
    return _or_404(db.get_task(task_id), "Task")


@app.patch("/tasks/{task_id}", response_model=TaskOut, tags=["Tasks"])
def update_task(task_id: int, payload: TaskUpdate) -> dict:
    try:
        updated = db.update_task(task_id, payload.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _or_404(updated, "Task")


@app.patch("/tasks/{task_id}/done", response_model=TaskOut, tags=["Tasks"])
def set_task_done(task_id: int, payload: TaskDonePayload) -> dict:
    updated = db.set_task_done(task_id, payload.is_done)
    return _or_404(updated, "Task")


@app.delete("/tasks/{task_id}", response_model=OperationResult, tags=["Tasks"])
def delete_task(task_id: int) -> OperationResult:
    ok = db.delete_task(task_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Task not found")
    return OperationResult(message=f"Task {task_id} deleted")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("crm:app", host="127.0.0.1", port=8000, reload=True)

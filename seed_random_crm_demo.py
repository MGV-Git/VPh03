#!/usr/bin/env python3
"""Наполняет Mini CRM через HTTP API случайными правдоподобными данными.

Перед запуском поднимите бэкенд (из каталога ``backend``)::

    ..\\venv\\Scripts\\python.exe crm.py

Затем из корня проекта::

    ..\\venv\\Scripts\\python.exe seed_random_crm_demo.py

Переменные окружения::

    CRM_API_BASE    — базовый URL API (по умолчанию http://127.0.0.1:8000)
    CRM_SEED_COUNT  — сколько записей создать в каждой сущности (по умолчанию 1000)
"""

from __future__ import annotations

import os
import random
import secrets
import sys
from datetime import datetime, timedelta
from typing import Any

import requests

BASE = os.getenv("CRM_API_BASE", "http://127.0.0.1:8000").rstrip("/")
COUNT = int(os.getenv("CRM_SEED_COUNT", "1000"))

LAST_NAMES = (
    "Иванов Петров Сидоров Смирнов Кузнецов Попов Васильев Соколов Михайлов Новиков "
    "Фёдоров Морозов Волков Алексеев Лебедев Семёнов Егоров Павлов Козлов Степанов Николаев "
    "Орлов Андреев Макаров Захаров Зайцев Соловьёв Борисов Яковлев Григорьев Романов "
    "Воробьёв Сергеев Зубков Данилов Жуков Фролов Журавлёв Никитин Крылов Максимов "
    "Сорокин Белов Комаров Орда Дьяконов Гуляев Антонов Давыдов Белоусова Шестакова"
).split()

FIRST_M = (
    "Александр Дмитрий Максим Сергей Андрей Алексей Артём Илья Кирилл Михаил Никита Матвей "
    "Роман Евгений Даниил Тимофей Владислав Игорь Владимир Павел Руслан Марк Константин "
    "Тимур Никита Герман Олег Антон Виктор Ярослав Глеб Арсений Денис Степан Пётр"
).split()

FIRST_F = (
    "Анна Мария Елена Дарья Алиса Полина Елизавета Виктория Александра Ксения Арина Вероника "
    "Маргарита Софья Светлана Мария Алёна Юлия Таисия Ольга Наталья Ирина Екатерина Кристина "
    "Диана Анастасия Милана Валерия Милена Амина Камилла Василиса Алина Карина Жанна"
).split()

COMPANY_PREFIXES = (
    "Альфа Вега Норд Спектр Горизонт Интеграл Промтех Логистик Сфера Клио Актив Феникс "
    "Гранит Меркурий Титан Полюс Стрела Аквамарин Лотос Сигма Плазма Ритм Формат"
).split()

DEAL_TOPICS = (
    "Поставка оборудования",
    "Сервисное обслуживание",
    "Лицензии ПО",
    "Консалтинг и внедрение",
    "Абонентское сопровождение",
    "Модернизация линии",
    "Пилотный проект",
    "Расширение контракта",
    "Закупка комплектующих",
    "Облачная миграция",
    "Аудит безопасности",
    "Обучение персонала",
    "Интеграция с ERP",
    "Тендерное сопровождение",
)

DEAL_STATUSES = ("new", "in_progress", "won", "lost", "on_hold")
ORDER_STATUSES = ("new", "processing", "completed", "cancelled")
TASK_PRIOS = ("low", "normal", "high")


def _phone_ru() -> str:
    code = random.randint(900, 999)
    a = random.randint(100, 999)
    b = random.randint(10, 99)
    c = random.randint(10, 99)
    return f"+7 ({code}) {a}-{b}-{c}"


def _person_name() -> str:
    if random.random() < 0.52:
        return f"{random.choice(LAST_NAMES)} {random.choice(FIRST_M)} {random.choice('АБВГДЕЗИКЛМНПРСТУФХЦ').lower()}."
    return f"{random.choice(LAST_NAMES)}а {random.choice(FIRST_F)} {random.choice('АБВГДЕЗИКЛМНПРСТУФХЦ').lower()}."


def _company_name() -> str:
    form = random.choice(("ООО", "ИП", "АО"))
    core = random.choice(COMPANY_PREFIXES)
    return f'{form} «{core}{random.choice(["", "-Сервис", "-Трейд", "-Проект"])}»'


def _notes_client() -> str:
    snippets = (
        "Предпочитает связь по email.",
        "Запросил КП до конца квартала.",
        "Работает по безналу, НДС.",
        "Перенос созвона возможен.",
        "Контакт через ассистента.",
        "Интерес к расширению лицензий.",
        "Первичная встреча — онлайн.",
    )
    return random.choice(snippets)


def _deal_title() -> str:
    return f"{random.choice(DEAL_TOPICS)} — {_company_name() if random.random() < 0.45 else _person_name()}"


def _deal_description() -> str:
    lines = (
        "Уточнить сроки поставки и гарантийные условия.",
        "Согласовать техническое задание со службой безопасности.",
        "Подготовить коммерческое предложение в двух вариантах.",
        "Требуется демонстрация на тестовом стенде.",
        "Клиент ожидает скидку при объёме от порога.",
        "Связаться после праздничных дней.",
    )
    return random.choice(lines)


def _order_notes() -> str:
    return random.choice(
        (
            "Доставка до терминала ТК.",
            "Оплата по счёту, 14 дней.",
            "Частичная предоплата 30%.",
            "Упаковка по стандарту экспорт.",
            "Нужен акт сверки за квартал.",
            "Повтор заказа по шаблону прошлого месяца.",
        )
    )


def _task_title() -> str:
    return random.choice(
        (
            "Позвонить клиенту по статусу оплаты",
            "Отправить акт выполненных работ",
            "Согласовать дату демонстрации",
            "Обновить карточку в CRM",
            "Проверить остатки на складе",
            "Напомнить о продлении договора",
            "Подготовить отчёт для руководителя",
            "Сверить реквизиты в счёте",
            "Ответить на запрос из тендерной площадки",
            "Запланировать встречу с техническим директором",
        )
    )


def _task_description() -> str:
    return random.choice(
        (
            "Приоритет — до пятницы.",
            "Уточнить у менеджера детали поставки.",
            "Закрепить ответственного в календаре.",
            "Добавить ссылку на письмо в комментарий.",
            "Проверить дубли по телефону.",
        )
    )


def _due_date_str() -> str | None:
    if random.random() < 0.15:
        return None
    day = datetime.now().date() + timedelta(days=random.randint(-5, 120))
    return day.isoformat()


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update({"Accept": "application/json", "Content-Type": "application/json"})
    return s


def _post(session: requests.Session, path: str, body: dict[str, Any]) -> dict[str, Any]:
    url = f"{BASE}{path}"
    r = session.post(url, json=body, timeout=120)
    if r.status_code >= 400:
        raise RuntimeError(f"POST {path} -> HTTP {r.status_code}: {r.text[:500]}")
    return r.json()


def _check_api(session: requests.Session) -> None:
    r = session.get(f"{BASE}/", timeout=30)
    r.raise_for_status()
    data = r.json()
    if not isinstance(data, dict) or data.get("service") != "mini-crm":
        raise RuntimeError(f"Не похоже на Mini CRM API по адресу {BASE!r}: {data!r}")


def seed_clients(session: requests.Session, n: int) -> list[int]:
    ids: list[int] = []
    for i in range(n):
        status = "archived" if random.random() < 0.05 else "active"
        body = {
            "full_name": _person_name() if random.random() < 0.62 else _company_name(),
            "email": f"seed.{i:05d}.{secrets.token_hex(4)}@demo-crm.local",
            "phone": _phone_ru() if random.random() < 0.88 else None,
            "status": status,
            "notes": _notes_client() if random.random() < 0.55 else None,
        }
        row = _post(session, "/clients", body)
        ids.append(int(row["id"]))
        if (i + 1) % 200 == 0 or i + 1 == n:
            print(f"  клиенты: {i + 1}/{n}")
    return ids


def seed_deals(session: requests.Session, n: int, client_ids: list[int]) -> list[int]:
    ids: list[int] = []
    for i in range(n):
        cid: int | None
        if client_ids and random.random() < 0.82:
            cid = random.choice(client_ids)
        else:
            cid = None
        body = {
            "title": _deal_title(),
            "description": _deal_description() if random.random() < 0.7 else None,
            "amount": round(random.uniform(5_000, 2_500_000), 2),
            "status": random.choice(DEAL_STATUSES),
            "client_id": cid,
        }
        row = _post(session, "/deals", body)
        ids.append(int(row["id"]))
        if (i + 1) % 200 == 0 or i + 1 == n:
            print(f"  сделки: {i + 1}/{n}")
    return ids


def seed_orders(session: requests.Session, n: int, client_ids: list[int], deal_ids: list[int]) -> None:
    for i in range(n):
        # Уникальный номер заказа (ограничение БД UNIQUE)
        order_number = f"ORD-{datetime.now().strftime('%Y%m')}-{i:05d}-{secrets.token_hex(4)}"
        cid = random.choice(client_ids) if client_ids and random.random() < 0.85 else None
        did = random.choice(deal_ids) if deal_ids and random.random() < 0.45 else None
        body = {
            "order_number": order_number,
            "total_amount": round(random.uniform(1_000, 980_000), 2),
            "status": random.choice(ORDER_STATUSES),
            "client_id": cid,
            "deal_id": did,
            "notes": _order_notes() if random.random() < 0.65 else None,
        }
        _post(session, "/orders", body)
        if (i + 1) % 200 == 0 or i + 1 == n:
            print(f"  заказы: {i + 1}/{n}")


def seed_tasks(session: requests.Session, n: int, client_ids: list[int], deal_ids: list[int]) -> None:
    for i in range(n):
        cid = random.choice(client_ids) if client_ids and random.random() < 0.78 else None
        did = random.choice(deal_ids) if deal_ids and random.random() < 0.38 else None
        body = {
            "title": _task_title(),
            "description": _task_description() if random.random() < 0.55 else None,
            "due_date": _due_date_str(),
            "is_done": random.random() < 0.22,
            "priority": random.choice(TASK_PRIOS),
            "client_id": cid,
            "deal_id": did,
        }
        _post(session, "/tasks", body)
        if (i + 1) % 200 == 0 or i + 1 == n:
            print(f"  задачи: {i + 1}/{n}")


def main() -> int:
    if COUNT < 1:
        print("CRM_SEED_COUNT должен быть >= 1.", file=sys.stderr)
        return 1
    print(f"API: {BASE}")
    print(f"Записей на сущность: {COUNT}")
    session = _session()
    try:
        _check_api(session)
    except Exception as exc:
        print(f"Не удалось подключиться к API: {exc}", file=sys.stderr)
        print("Запущен ли сервер (python crm.py в каталоге backend)?", file=sys.stderr)
        return 2

    random.seed()

    print("Создание клиентов…")
    client_ids = seed_clients(session, COUNT)
    print("Создание сделок…")
    deal_ids = seed_deals(session, COUNT, client_ids)
    print("Создание заказов…")
    seed_orders(session, COUNT, client_ids, deal_ids)
    print("Создание задач…")
    seed_tasks(session, COUNT, client_ids, deal_ids)

    print("Готово.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

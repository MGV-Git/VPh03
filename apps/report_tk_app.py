from __future__ import annotations

import os
import random
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean
from tkinter import messagebox, ttk
from typing import Any, Callable

from sheet_module import GoogleSheetClient


DATE_FORMAT = "%d.%m.%Y"


@dataclass(frozen=True)
class ScenarioConfig:
    headers: tuple[str, ...]
    metric_column_index: int
    metric_label: str
    numeric_columns: tuple[int, ...]
    row_builder: Callable[[datetime, int, str], list[Any]]
    report_title: str
    title_bg_color: tuple[float, float, float]
    header_bg_color: tuple[float, float, float]
    header_text_color: tuple[float, float, float]
    first_band_color: tuple[float, float, float]
    second_band_color: tuple[float, float, float]
    summary_bg_color: tuple[float, float, float]


def parse_date(value: str) -> datetime:
    """Parses date in DD.MM.YYYY format."""
    return datetime.strptime(value.strip(), DATE_FORMAT)


def random_date_between(start: datetime, end: datetime) -> datetime:
    """Returns random date in [start, end] range."""
    total_days = (end - start).days
    return start + timedelta(days=random.randint(0, total_days))


def _build_sales_row(op_date: datetime, row_idx: int, manager_name: str) -> list[Any]:
    clients = [
        "ООО Альфа",
        "ИП Петров",
        "АО Норд",
        "ООО Вега",
        "ИП Смирнова",
        "ООО Горизонт",
        "АО Спектр",
    ]
    categories = ["Новый контракт", "Доп. продажа", "Продление"]
    statuses = ["Завершено", "В работе", "Ожидание", "Отменено"]
    comments = [
        "Выполнено по плану",
        "Потребовалось согласование",
        "Клиент подтвердил результат",
        "Есть потенциал для оптимизации",
        "Нужен дополнительный контроль",
    ]
    amount = round(random.uniform(50000, 240000), 2)
    return [
        op_date.strftime(DATE_FORMAT),
        f"SLS-{op_date:%y%m}-{row_idx + 1:04d}",
        random.choice(clients),
        random.choice(categories),
        manager_name,
        amount,
        random.choice(statuses),
        random.choice(comments),
    ]


def _build_logistics_row(op_date: datetime, row_idx: int, manager_name: str) -> list[Any]:
    routes = ["Алматы - Астана", "Шымкент - Алматы", "Атырау - Актау", "Караганда - Павлодар"]
    vehicles = ["Фура 20т", "Газель", "Рефрижератор", "Тент 10т"]
    statuses = ["Доставлено", "В пути", "Задержка", "Отменено"]
    comments = [
        "Маршрут выполнен по графику",
        "Требуется корректировка окна доставки",
        "Клиент подтвердил приемку",
        "Ожидание отгрузки на складе",
    ]
    amount = round(random.uniform(15000, 120000), 2)
    return [
        op_date.strftime(DATE_FORMAT),
        f"LOG-{op_date:%y%m}-{row_idx + 1:04d}",
        random.choice(routes),
        random.choice(vehicles),
        manager_name,
        amount,
        random.choice(statuses),
        random.choice(comments),
    ]


def _build_support_row(op_date: datetime, row_idx: int, manager_name: str) -> list[Any]:
    clients = [
        "ООО Альфа",
        "ИП Петров",
        "АО Норд",
        "ООО Вега",
        "ИП Смирнова",
        "ООО Горизонт",
        "АО Спектр",
    ]
    channels = ["Телефон", "Email", "Чат", "Портал"]
    priorities = ["Низкий", "Средний", "Высокий", "Критичный"]
    statuses = ["Решено", "В работе", "Ожидает клиента", "Эскалация"]
    spent_hours = round(random.uniform(0.5, 8.0), 2)
    return [
        op_date.strftime(DATE_FORMAT),
        f"SUP-{op_date:%y%m}-{row_idx + 1:04d}",
        random.choice(clients),
        random.choice(channels),
        manager_name,
        spent_hours,
        random.choice(priorities),
        random.choice(statuses),
    ]


def _build_mixed_row(op_date: datetime, row_idx: int, manager_name: str) -> list[Any]:
    directions = ["Продажи", "Логистика", "Поддержка"]
    statuses = ["Завершено", "В работе", "Ожидание", "Отменено"]
    comments = [
        "Выполнено в пределах SLA",
        "Проверено руководителем",
        "Требуется дополнительное согласование",
        "Закрыто без замечаний",
    ]
    amount = round(random.uniform(10000, 150000), 2)
    quantity = random.randint(1, 20)
    return [
        op_date.strftime(DATE_FORMAT),
        f"MIX-{op_date:%y%m}-{row_idx + 1:04d}",
        random.choice(directions),
        manager_name,
        quantity,
        amount,
        random.choice(statuses),
        random.choice(comments),
    ]


SCENARIO_CONFIGS: dict[str, ScenarioConfig] = {
    "Продажи": ScenarioConfig(
        headers=(
            "Дата",
            "№ сделки",
            "Клиент",
            "Категория",
            "Менеджер",
            "Сумма, руб.",
            "Статус",
            "Комментарий",
        ),
        metric_column_index=5,
        metric_label="Сумма, руб.",
        numeric_columns=(5,),
        row_builder=_build_sales_row,
        report_title="ОТЧЕТ ПО ПРОДАЖАМ",
        title_bg_color=(0.90, 0.96, 0.90),
        header_bg_color=(0.17, 0.50, 0.26),
        header_text_color=(1.0, 1.0, 1.0),
        first_band_color=(0.97, 1.0, 0.97),
        second_band_color=(0.91, 0.97, 0.91),
        summary_bg_color=(0.93, 0.98, 0.93),
    ),
    "Логистика": ScenarioConfig(
        headers=(
            "Дата",
            "№ рейса",
            "Маршрут",
            "Транспорт",
            "Диспетчер",
            "Стоимость, руб.",
            "Статус",
            "Комментарий",
        ),
        metric_column_index=5,
        metric_label="Стоимость, руб.",
        numeric_columns=(5,),
        row_builder=_build_logistics_row,
        report_title="ОТЧЕТ ПО ЛОГИСТИКЕ",
        title_bg_color=(0.88, 0.93, 0.98),
        header_bg_color=(0.22, 0.40, 0.74),
        header_text_color=(1.0, 1.0, 1.0),
        first_band_color=(0.98, 0.98, 0.98),
        second_band_color=(0.93, 0.96, 1.0),
        summary_bg_color=(0.96, 0.96, 0.92),
    ),
    "Поддержка": ScenarioConfig(
        headers=(
            "Дата",
            "№ обращения",
            "Клиент",
            "Канал",
            "Специалист",
            "Время, ч.",
            "Приоритет",
            "Статус",
        ),
        metric_column_index=5,
        metric_label="Время, ч.",
        numeric_columns=(5,),
        row_builder=_build_support_row,
        report_title="ОТЧЕТ ПО ПОДДЕРЖКЕ",
        title_bg_color=(0.99, 0.95, 0.88),
        header_bg_color=(0.80, 0.45, 0.14),
        header_text_color=(1.0, 1.0, 1.0),
        first_band_color=(1.0, 0.99, 0.96),
        second_band_color=(1.0, 0.95, 0.88),
        summary_bg_color=(0.99, 0.95, 0.88),
    ),
    "Смешанный": ScenarioConfig(
        headers=(
            "Дата",
            "№ операции",
            "Направление",
            "Ответственный",
            "Кол-во",
            "Сумма, руб.",
            "Статус",
            "Комментарий",
        ),
        metric_column_index=5,
        metric_label="Сумма, руб.",
        numeric_columns=(4, 5),
        row_builder=_build_mixed_row,
        report_title="СВОДНЫЙ ОТЧЕТ ПО ОПЕРАЦИЯМ",
        title_bg_color=(0.93, 0.90, 0.97),
        header_bg_color=(0.39, 0.25, 0.57),
        header_text_color=(1.0, 1.0, 1.0),
        first_band_color=(0.98, 0.97, 0.99),
        second_band_color=(0.93, 0.90, 0.97),
        summary_bg_color=(0.95, 0.92, 0.98),
    ),
}


def build_random_rows(
    start_date: datetime,
    end_date: datetime,
    rows_count: int,
    scenario: str,
    manager_name: str,
) -> tuple[ScenarioConfig, list[list[Any]]]:
    """Builds random report rows according to selected scenario."""
    config = SCENARIO_CONFIGS.get(scenario, SCENARIO_CONFIGS["Смешанный"])

    report_rows: list[list[Any]] = []
    for i in range(rows_count):
        op_date = random_date_between(start_date, end_date)
        report_rows.append(config.row_builder(op_date, i, manager_name))
    return config, report_rows


class RandomReportApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Генератор случайных отчетов")
        self.root.geometry("760x430")
        self.root.minsize(700, 400)

        default_start = (datetime.now() - timedelta(days=30)).strftime(DATE_FORMAT)
        default_end = datetime.now().strftime(DATE_FORMAT)

        self.sheet_name_var = tk.StringVar(value=os.getenv("GOOGLE_SHEETS_TAB", ""))
        self.date_from_var = tk.StringVar(value=default_start)
        self.date_to_var = tk.StringVar(value=default_end)
        self.department_var = tk.StringVar(value="Коммерческий отдел")
        self.manager_var = tk.StringVar(value="Иванов И.И.")
        self.scenario_var = tk.StringVar(value="Продажи")
        self.rows_count_var = tk.StringVar(value="25")

        self._build_ui()

    def _build_ui(self) -> None:
        frame = ttk.Frame(self.root, padding=16)
        frame.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(
            frame,
            text="Параметры отчета",
            font=("Segoe UI", 14, "bold"),
        )
        title.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        self._add_labeled_entry(frame, row=1, label="Лист", var=self.sheet_name_var, width=25)
        self._add_labeled_entry(
            frame, row=2, label="Дата с (дд.мм.гггг)", var=self.date_from_var, width=25
        )
        self._add_labeled_entry(
            frame, row=3, label="Дата по (дд.мм.гггг)", var=self.date_to_var, width=25
        )
        self._add_labeled_entry(frame, row=4, label="Отдел", var=self.department_var, width=40)
        self._add_labeled_entry(
            frame, row=5, label="Ответственный", var=self.manager_var, width=40
        )

        ttk.Label(frame, text="Сценарий").grid(row=6, column=0, sticky="w", pady=6)
        scenario_box = ttk.Combobox(
            frame,
            textvariable=self.scenario_var,
            values=["Продажи", "Логистика", "Поддержка", "Смешанный"],
            state="readonly",
            width=22,
        )
        scenario_box.grid(row=6, column=1, sticky="w", padx=(10, 0), pady=6)

        ttk.Label(frame, text="Количество строк").grid(row=7, column=0, sticky="w", pady=6)
        rows_spin = ttk.Spinbox(
            frame,
            from_=5,
            to=200,
            increment=1,
            textvariable=self.rows_count_var,
            width=10,
        )
        rows_spin.grid(row=7, column=1, sticky="w", padx=(10, 0), pady=6)

        hint = ttk.Label(
            frame,
            text=(
                "Нажмите кнопку ниже: приложение сгенерирует случайные данные и оформит "
                "лист как отчетный документ."
            ),
            foreground="#3f3f3f",
            wraplength=680,
        )
        hint.grid(row=8, column=0, columnspan=4, sticky="w", pady=(12, 16))

        run_btn = ttk.Button(
            frame,
            text="Сгенерировать и выгрузить в Google Sheets",
            command=self.on_generate_report,
        )
        run_btn.grid(row=9, column=0, columnspan=2, sticky="w")

        frame.columnconfigure(1, weight=1)

    @staticmethod
    def _add_labeled_entry(
        frame: ttk.Frame,
        row: int,
        label: str,
        var: tk.StringVar,
        width: int = 30,
    ) -> None:
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=6)
        ttk.Entry(frame, textvariable=var, width=width).grid(
            row=row, column=1, columnspan=3, sticky="w", padx=(10, 0), pady=6
        )

    def on_generate_report(self) -> None:
        try:
            spreadsheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID", "").strip()
            if not spreadsheet_id:
                raise ValueError(
                    "Не задан GOOGLE_SHEETS_SPREADSHEET_ID в .env. "
                    "Добавьте ID таблицы в переменную окружения."
                )

            date_from = parse_date(self.date_from_var.get())
            date_to = parse_date(self.date_to_var.get())
            if date_from > date_to:
                raise ValueError("Дата 'с' не может быть больше даты 'по'.")

            rows_count = int(self.rows_count_var.get())
            if rows_count < 5 or rows_count > 200:
                raise ValueError("Количество строк должно быть в диапазоне 5-200.")

            department = self.department_var.get().strip() or "Не указан"
            manager = self.manager_var.get().strip() or "Не указан"
            scenario = self.scenario_var.get().strip() or "Смешанный"
            sheet_name = self.sheet_name_var.get().strip() or self._default_sheet_name(scenario)

            scenario_config, rows = build_random_rows(
                start_date=date_from,
                end_date=date_to,
                rows_count=rows_count,
                scenario=scenario,
                manager_name=manager,
            )
            self._export_report_to_sheet(
                spreadsheet_id=spreadsheet_id,
                sheet_name=sheet_name,
                date_from=date_from,
                date_to=date_to,
                department=department,
                manager=manager,
                scenario=scenario,
                scenario_config=scenario_config,
                rows=rows,
            )
            messagebox.showinfo(
                "Готово",
                "Отчет успешно сформирован и загружен в Google Sheets.",
            )
        except Exception as exc:
            messagebox.showerror("Ошибка", str(exc))

    @staticmethod
    def _default_sheet_name(scenario: str) -> str:
        # Если пользователь не указал вкладку вручную, разделяем отчеты по сценариям.
        return f"Отчет - {scenario}"

    def _export_report_to_sheet(
        self,
        spreadsheet_id: str,
        sheet_name: str,
        date_from: datetime,
        date_to: datetime,
        department: str,
        manager: str,
        scenario: str,
        scenario_config: ScenarioConfig,
        rows: list[list[Any]],
    ) -> None:
        client = GoogleSheetClient(
            spreadsheet_id=spreadsheet_id,
            range_name="A1",
        )

        resolved_sheet_name, sheet_id = self._ensure_sheet(
            client=client,
            spreadsheet_id=spreadsheet_id,
            requested_sheet_name=sheet_name,
        )
        client.clear_range(range_name=self._to_a1(resolved_sheet_name, "A1:Z1000"))

        title = [[scenario_config.report_title]]
        info_rows = [
            ["Период", f"{date_from.strftime(DATE_FORMAT)} - {date_to.strftime(DATE_FORMAT)}"],
            ["Отдел", department],
            ["Ответственный", manager],
            ["Сценарий", scenario],
            ["Дата формирования", datetime.now().strftime("%d.%m.%Y %H:%M:%S")],
        ]
        headers = [list(scenario_config.headers)]
        column_count = len(scenario_config.headers)
        end_column_letter = self._column_letter(column_count)

        amounts = [float(row[scenario_config.metric_column_index]) for row in rows]
        summary_rows = [
            ["Итого операций", len(rows)],
            [f"Сумма ({scenario_config.metric_label})", round(sum(amounts), 2)],
            [f"Среднее ({scenario_config.metric_label})", round(mean(amounts), 2)],
            [f"Максимум ({scenario_config.metric_label})", round(max(amounts), 2)],
        ]

        header_row_num = 9
        data_start_row_num = header_row_num + 1
        data_end_row_num = data_start_row_num + len(rows) - 1
        summary_start_row = data_end_row_num + 2

        client.write_range(values=title, range_name=self._to_a1(resolved_sheet_name, "A1"))
        client.write_range(values=info_rows, range_name=self._to_a1(resolved_sheet_name, "A3:B7"))
        client.write_range(
            values=headers,
            range_name=self._to_a1(
                resolved_sheet_name,
                f"A{header_row_num}:{end_column_letter}{header_row_num}",
            ),
        )
        client.write_range(
            values=rows,
            range_name=self._to_a1(
                resolved_sheet_name,
                f"A{data_start_row_num}:{end_column_letter}{data_end_row_num}",
            ),
        )
        client.write_range(
            values=summary_rows,
            range_name=self._to_a1(resolved_sheet_name, f"A{summary_start_row}:B{summary_start_row + 3}"),
        )

        self._apply_report_formatting(
            client=client,
            spreadsheet_id=spreadsheet_id,
            sheet_id=sheet_id,
            data_start_row_num=data_start_row_num,
            data_end_row_num=data_end_row_num,
            summary_start_row=summary_start_row,
            column_count=column_count,
            numeric_columns=scenario_config.numeric_columns,
            scenario_config=scenario_config,
        )

    @staticmethod
    def _quote_sheet_title(sheet_title: str) -> str:
        escaped = sheet_title.replace("'", "''")
        return f"'{escaped}'"

    @classmethod
    def _to_a1(cls, sheet_title: str, a1_range: str) -> str:
        return f"{cls._quote_sheet_title(sheet_title)}!{a1_range}"

    @staticmethod
    def _column_letter(column_index: int) -> str:
        if column_index < 1:
            raise ValueError("Индекс колонки должен быть >= 1.")
        result = ""
        current = column_index
        while current > 0:
            current, remainder = divmod(current - 1, 26)
            result = chr(65 + remainder) + result
        return result

    @staticmethod
    def _ensure_sheet(
        client: GoogleSheetClient,
        spreadsheet_id: str,
        requested_sheet_name: str,
    ) -> tuple[str, int]:
        metadata = (
            client._service.spreadsheets()  # pylint: disable=protected-access
            .get(spreadsheetId=spreadsheet_id)
            .execute()
        )
        sheets = metadata.get("sheets", [])
        by_title: dict[str, int] = {}
        for sheet in sheets:
            props = sheet.get("properties", {})
            title = str(props.get("title", ""))
            if title:
                by_title[title] = int(props["sheetId"])

        if requested_sheet_name:
            existing_id = by_title.get(requested_sheet_name)
            if existing_id is not None:
                return requested_sheet_name, existing_id

            add_response = (
                client._service.spreadsheets()  # pylint: disable=protected-access
                .batchUpdate(
                    spreadsheetId=spreadsheet_id,
                    body={
                        "requests": [
                            {"addSheet": {"properties": {"title": requested_sheet_name}}},
                        ]
                    },
                )
                .execute()
            )
            replies = add_response.get("replies", [])
            if not replies:
                raise RuntimeError("Не удалось создать вкладку листа для отчета.")
            new_sheet_id = int(replies[0]["addSheet"]["properties"]["sheetId"])
            return requested_sheet_name, new_sheet_id

        if sheets:
            first_props = sheets[0]["properties"]
            first_title = str(first_props.get("title", "Sheet1"))
            return first_title, int(first_props["sheetId"])

        add_response = (
            client._service.spreadsheets()  # pylint: disable=protected-access
            .batchUpdate(
                spreadsheetId=spreadsheet_id,
                body={"requests": [{"addSheet": {"properties": {"title": "Sheet1"}}}]},
            )
            .execute()
        )
        new_sheet_id = int(add_response["replies"][0]["addSheet"]["properties"]["sheetId"])
        return "Sheet1", new_sheet_id

    @staticmethod
    def _apply_report_formatting(
        client: GoogleSheetClient,
        spreadsheet_id: str,
        sheet_id: int,
        data_start_row_num: int,
        data_end_row_num: int,
        summary_start_row: int,
        column_count: int,
        numeric_columns: tuple[int, ...],
        scenario_config: ScenarioConfig,
    ) -> None:
        table_start_index = 8  # Row 9 in Sheets
        table_end_index = data_end_row_num  # Exclusive end index
        title_bg_color = RandomReportApp._color_to_rgb_object(scenario_config.title_bg_color)
        header_bg_color = RandomReportApp._color_to_rgb_object(scenario_config.header_bg_color)
        header_text_color = RandomReportApp._color_to_rgb_object(scenario_config.header_text_color)
        first_band_color = RandomReportApp._color_to_rgb_object(scenario_config.first_band_color)
        second_band_color = RandomReportApp._color_to_rgb_object(scenario_config.second_band_color)
        summary_bg_color = RandomReportApp._color_to_rgb_object(scenario_config.summary_bg_color)

        RandomReportApp._delete_existing_banding(
            client=client,
            spreadsheet_id=spreadsheet_id,
            sheet_id=sheet_id,
        )

        requests = [
            {
                "mergeCells": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": column_count,
                    },
                    "mergeType": "MERGE_ALL",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": column_count,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "horizontalAlignment": "CENTER",
                            "textFormat": {"bold": True, "fontSize": 14},
                            "backgroundColor": title_bg_color,
                        }
                    },
                    "fields": "userEnteredFormat(horizontalAlignment,textFormat,backgroundColor)",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 2,
                        "endRowIndex": 7,
                        "startColumnIndex": 0,
                        "endColumnIndex": 1,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "backgroundColor": {"red": 0.95, "green": 0.95, "blue": 0.95},
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,backgroundColor)",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": 8,
                        "endRowIndex": 9,
                        "startColumnIndex": 0,
                        "endColumnIndex": column_count,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "horizontalAlignment": "CENTER",
                            "textFormat": {"bold": True, "foregroundColor": header_text_color},
                            "backgroundColor": header_bg_color,
                        }
                    },
                    "fields": "userEnteredFormat(horizontalAlignment,textFormat,backgroundColor)",
                }
            },
            {
                "updateBorders": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": table_start_index,
                        "endRowIndex": table_end_index,
                        "startColumnIndex": 0,
                        "endColumnIndex": column_count,
                    },
                    "top": {"style": "SOLID", "width": 1},
                    "bottom": {"style": "SOLID", "width": 1},
                    "left": {"style": "SOLID", "width": 1},
                    "right": {"style": "SOLID", "width": 1},
                    "innerHorizontal": {"style": "SOLID", "width": 1},
                    "innerVertical": {"style": "SOLID", "width": 1},
                }
            },
            {
                "addBanding": {
                    "bandedRange": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": data_start_row_num - 1,
                            "endRowIndex": data_end_row_num,
                            "startColumnIndex": 0,
                            "endColumnIndex": column_count,
                        },
                        "rowProperties": {
                            "firstBandColor": first_band_color,
                            "secondBandColor": second_band_color,
                        },
                    }
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": summary_start_row - 1,
                        "endRowIndex": summary_start_row + 3,
                        "startColumnIndex": 0,
                        "endColumnIndex": 1,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "backgroundColor": summary_bg_color,
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,backgroundColor)",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sheet_id,
                        "startRowIndex": summary_start_row - 1,
                        "endRowIndex": summary_start_row + 3,
                        "startColumnIndex": 1,
                        "endColumnIndex": 2,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "numberFormat": {"type": "NUMBER", "pattern": "#,##0.00"},
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,numberFormat)",
                }
            },
            {
                "autoResizeDimensions": {
                    "dimensions": {
                        "sheetId": sheet_id,
                        "dimension": "COLUMNS",
                        "startIndex": 0,
                        "endIndex": column_count,
                    }
                }
            },
            {
                "updateSheetProperties": {
                    "properties": {"sheetId": sheet_id, "gridProperties": {"frozenRowCount": 9}},
                    "fields": "gridProperties.frozenRowCount",
                }
            },
        ]

        for numeric_column in numeric_columns:
            if numeric_column < 0 or numeric_column >= column_count:
                continue
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sheet_id,
                            "startRowIndex": data_start_row_num - 1,
                            "endRowIndex": data_end_row_num,
                            "startColumnIndex": numeric_column,
                            "endColumnIndex": numeric_column + 1,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "numberFormat": {"type": "NUMBER", "pattern": "#,##0.00"}
                            }
                        },
                        "fields": "userEnteredFormat.numberFormat",
                    }
                }
            )

        client._service.spreadsheets().batchUpdate(  # pylint: disable=protected-access
            spreadsheetId=spreadsheet_id, body={"requests": requests}
        ).execute()

    @staticmethod
    def _color_to_rgb_object(color: tuple[float, float, float]) -> dict[str, float]:
        return {"red": color[0], "green": color[1], "blue": color[2]}

    @staticmethod
    def _delete_existing_banding(
        client: GoogleSheetClient,
        spreadsheet_id: str,
        sheet_id: int,
    ) -> None:
        metadata = (
            client._service.spreadsheets()  # pylint: disable=protected-access
            .get(
                spreadsheetId=spreadsheet_id,
                fields="sheets(properties(sheetId),bandedRanges(bandedRangeId))",
            )
            .execute()
        )
        delete_requests: list[dict[str, Any]] = []

        for sheet in metadata.get("sheets", []):
            properties = sheet.get("properties", {})
            if int(properties.get("sheetId", -1)) != sheet_id:
                continue
            for banded_range in sheet.get("bandedRanges", []):
                banding_id = banded_range.get("bandedRangeId")
                if banding_id is None:
                    continue
                delete_requests.append(
                    {"deleteBanding": {"bandedRangeId": int(banding_id)}}
                )

        if delete_requests:
            client._service.spreadsheets().batchUpdate(  # pylint: disable=protected-access
                spreadsheetId=spreadsheet_id,
                body={"requests": delete_requests},
            ).execute()


def main() -> None:
    root = tk.Tk()
    app = RandomReportApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

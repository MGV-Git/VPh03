"""Переиспользуемый клиент Google Sheets с авторизацией Service Account и OAuth2.

Модуль предоставляет `GoogleSheetClient` с CRUD-подобными операциями:
- Create: добавление строк в лист
- Read: чтение значений из диапазона
- Update: обновление значений в существующем диапазоне
- Delete: очистка содержимого диапазона
- Оформление отчёта: `get_first_sheet_id`, `apply_crm_export_style`
"""

from __future__ import annotations

import importlib
import os
from pathlib import Path
from typing import Any, Optional, Sequence

from dotenv import load_dotenv
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError


DEFAULT_SCOPES: tuple[str, ...] = ("https://www.googleapis.com/auth/spreadsheets",)


def _load_local_env_file() -> None:
    """Автоматически загружает `.env` из рабочей директории или директории модуля."""
    cwd_env = Path.cwd() / ".env"
    module_env = Path(__file__).resolve().parent / ".env"

    if cwd_env.exists():
        load_dotenv(dotenv_path=cwd_env, override=False)
    elif module_env.exists():
        load_dotenv(dotenv_path=module_env, override=False)
    else:
        # Резервный сценарий: стандартный поиск файла dotenv.
        load_dotenv(override=False)


_load_local_env_file()


class GoogleSheetClient:
    """ООП-обертка для выполнения операций через Google Sheets API.

    Args:
        credentials_path: Путь к JSON-ключу сервисного аккаунта (режим `service_account`).
        spreadsheet_id: ID таблицы по умолчанию. Можно переопределить в вызове метода.
        range_name: Диапазон по умолчанию в A1-нотации (например, `Sheet1!A:Z`).
        auth_mode: `service_account` (по умолчанию) или `oauth_user`.
        oauth_client_secret_path: OAuth client-secret JSON (только `oauth_user`).
        oauth_token_path: Файл пользовательского OAuth-токена (`oauth_user`).
        oauth_local_server_port: Порт локального callback для OAuth flow.
        scopes: OAuth-scopes для авторизации.
    """

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        range_name: Optional[str] = None,
        auth_mode: str = "service_account",
        oauth_client_secret_path: Optional[str] = None,
        oauth_token_path: Optional[str] = None,
        oauth_local_server_port: int = 0,
        scopes: Optional[Sequence[str]] = None,
    ) -> None:
        self.auth_mode = auth_mode.strip().lower()
        self.credentials_path = credentials_path or os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
        self.oauth_client_secret_path = (
            oauth_client_secret_path or os.getenv("GOOGLE_OAUTH_CLIENT_SECRET_FILE")
        )
        self.oauth_token_path = oauth_token_path or os.getenv("GOOGLE_OAUTH_TOKEN_FILE") or (
            Path.cwd() / "google_oauth_token.json"
        ).as_posix()
        self.oauth_local_server_port = oauth_local_server_port
        self.spreadsheet_id = spreadsheet_id
        self.range_name = range_name
        self.scopes = tuple(scopes) if scopes is not None else DEFAULT_SCOPES

        if self.auth_mode not in {"service_account", "oauth_user"}:
            raise ValueError(
                "Неподдерживаемый `auth_mode`. Используйте `service_account` или `oauth_user`."
            )
        if self.auth_mode == "service_account" and not self.credentials_path:
            raise ValueError(
                "Не указан путь к JSON-ключу сервисного аккаунта. "
                "Передайте `credentials_path` или задайте `GOOGLE_SERVICE_ACCOUNT_FILE`."
            )
        if self.auth_mode == "oauth_user" and not self.oauth_client_secret_path:
            raise ValueError(
                "Не указан путь к OAuth client-secret JSON. "
                "Передайте `oauth_client_secret_path` или задайте "
                "`GOOGLE_OAUTH_CLIENT_SECRET_FILE`."
            )

        self._service = self._authorize()

    def _authorize(self) -> Resource:
        """Выполняет авторизацию и создает клиент Google Sheets API."""
        if self.auth_mode == "oauth_user":
            return self._authorize_with_oauth_user()
        return self._authorize_with_service_account()

    def _authorize_with_service_account(self) -> Resource:
        """Авторизация через JSON-ключ сервисного аккаунта."""
        try:
            credentials = Credentials.from_service_account_file(
                str(self.credentials_path),
                scopes=list(self.scopes),
            )
            return build("sheets", "v4", credentials=credentials, cache_discovery=False)
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"Файл ключа сервисного аккаунта не найден: '{self.credentials_path}'."
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Не удалось инициализировать сервис Google Sheets через Service Account: {exc}"
            ) from exc

    def _authorize_with_oauth_user(self) -> Resource:
        """Авторизация через OAuth2 Installed App Flow (личный аккаунт)."""
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials as UserCredentials
            oauth_flow_module = importlib.import_module("google_auth_oauthlib.flow")
            InstalledAppFlow = oauth_flow_module.InstalledAppFlow
        except ImportError as exc:
            raise RuntimeError(
                "Для OAuth2-авторизации установите пакет `google-auth-oauthlib` "
                "(например: `pip install google-auth-oauthlib`)."
            ) from exc

        client_secret_path = Path(str(self.oauth_client_secret_path)).expanduser().resolve()
        token_path = Path(str(self.oauth_token_path)).expanduser().resolve()

        if not client_secret_path.exists():
            raise RuntimeError(
                "OAuth client-secret JSON не найден. "
                f"Проверьте путь: '{client_secret_path}'."
            )

        try:
            credentials: Optional[Any] = None
            if token_path.exists():
                credentials = UserCredentials.from_authorized_user_file(
                    str(token_path),
                    scopes=list(self.scopes),
                )

            if credentials and credentials.expired and credentials.refresh_token:
                credentials.refresh(Request())

            if not credentials or not credentials.valid:
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(client_secret_path),
                    scopes=list(self.scopes),
                )
                credentials = flow.run_local_server(port=self.oauth_local_server_port)

                token_path.parent.mkdir(parents=True, exist_ok=True)
                token_path.write_text(credentials.to_json(), encoding="utf-8")

            return build("sheets", "v4", credentials=credentials, cache_discovery=False)
        except Exception as exc:
            raise RuntimeError(f"Не удалось выполнить OAuth2 авторизацию пользователя: {exc}") from exc

    def _resolve_targets(
        self,
        spreadsheet_id: Optional[str],
        range_name: Optional[str],
        require_range: bool = True,
    ) -> tuple[str, Optional[str]]:
        """Определяет spreadsheet_id и range_name из аргументов или значений по умолчанию."""
        final_spreadsheet_id = spreadsheet_id or self.spreadsheet_id
        final_range_name = range_name or self.range_name

        if not final_spreadsheet_id:
            raise ValueError(
                "Не указан Spreadsheet ID. Передайте `spreadsheet_id` в конструкторе "
                "или при вызове метода."
            )
        if require_range and not final_range_name:
            raise ValueError(
                "Не указан диапазон. Передайте `range_name` в конструкторе "
                "или при вызове метода."
            )
        return final_spreadsheet_id, final_range_name

    @staticmethod
    def _prepare_values(values: Sequence[Sequence[Any]]) -> list[list[Any]]:
        """Преобразует входные данные в сериализуемый список списков."""
        if not values:
            raise ValueError("Параметр `values` не должен быть пустым.")
        return [list(row) for row in values]

    def create_rows(
        self,
        values: Sequence[Sequence[Any]],
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        value_input_option: str = "USER_ENTERED",
        insert_data_option: str = "INSERT_ROWS",
    ) -> dict[str, Any]:
        """Создает данные: добавляет новые строки в диапазон листа."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)
        payload = {"values": self._prepare_values(values)}

        try:
            return (
                self._service.spreadsheets()
                .values()
                .append(
                    spreadsheetId=final_spreadsheet_id,
                    range=final_range_name,
                    valueInputOption=value_input_option,
                    insertDataOption=insert_data_option,
                    body=payload,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при создании строк в "
                f"'{final_spreadsheet_id}' / '{final_range_name}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при создании строк: {exc}") from exc

    def read_range(
        self,
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ) -> list[list[Any]]:
        """Читает значения из указанного диапазона листа."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)

        try:
            response = (
                self._service.spreadsheets()
                .values()
                .get(spreadsheetId=final_spreadsheet_id, range=final_range_name)
                .execute()
            )
            return response.get("values", [])
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при чтении диапазона "
                f"'{final_range_name}' из таблицы '{final_spreadsheet_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при чтении диапазона: {exc}") from exc

    def write_range(
        self,
        values: Sequence[Sequence[Any]],
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        value_input_option: str = "USER_ENTERED",
    ) -> dict[str, Any]:
        """Записывает (перезаписывает) значения в указанный диапазон."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)
        payload = {"values": self._prepare_values(values)}

        try:
            return (
                self._service.spreadsheets()
                .values()
                .update(
                    spreadsheetId=final_spreadsheet_id,
                    range=final_range_name,
                    valueInputOption=value_input_option,
                    body=payload,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при записи диапазона "
                f"'{final_range_name}' in '{final_spreadsheet_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при записи диапазона: {exc}") from exc

    def update_range(
        self,
        values: Sequence[Sequence[Any]],
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
        value_input_option: str = "USER_ENTERED",
    ) -> dict[str, Any]:
        """Обновляет существующие значения в диапазоне (alias для write-операции)."""
        return self.write_range(
            values=values,
            range_name=range_name,
            spreadsheet_id=spreadsheet_id,
            value_input_option=value_input_option,
        )

    def clear_range(
        self,
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Удаляет содержимое ячеек через очистку указанного диапазона."""
        final_spreadsheet_id, final_range_name = self._resolve_targets(spreadsheet_id, range_name)

        try:
            return (
                self._service.spreadsheets()
                .values()
                .clear(spreadsheetId=final_spreadsheet_id, range=final_range_name, body={})
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при очистке диапазона "
                f"'{final_range_name}' in '{final_spreadsheet_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при очистке диапазона: {exc}") from exc

    def delete_range(
        self,
        range_name: Optional[str] = None,
        spreadsheet_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Delete-операция для CRUD-совместимости (очищает содержимое диапазона)."""
        return self.clear_range(range_name=range_name, spreadsheet_id=spreadsheet_id)

    def get_first_sheet_id(self, spreadsheet_id: Optional[str] = None) -> int:
        """Возвращает числовой `sheetId` первого листа таблицы (для `batchUpdate`)."""
        final_spreadsheet_id = spreadsheet_id or self.spreadsheet_id
        if not final_spreadsheet_id:
            raise ValueError(
                "Не указан Spreadsheet ID. Передайте `spreadsheet_id` в конструкторе "
                "или при вызове метода."
            )
        try:
            meta = (
                self._service.spreadsheets()
                .get(spreadsheetId=final_spreadsheet_id, fields="sheets(properties(sheetId))")
                .execute()
            )
            sheets = meta.get("sheets") or []
            if not sheets:
                raise RuntimeError("Таблица не содержит листов.")
            return int(sheets[0]["properties"]["sheetId"])
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при чтении листов '{final_spreadsheet_id}': {exc}"
            ) from exc

    def apply_crm_export_style(
        self,
        spreadsheet_id: Optional[str] = None,
        *,
        sheet_id: Optional[int] = None,
        column_count: int,
        data_row_count: int,
        analysis_row_count: int,
    ) -> dict[str, Any]:
        """Оформляет лист после выгрузки матрицы CRM (как в `crm_gui`).

        Ожидаемая разметка строк (индексы с нуля): 0 — заголовок отчёта; 2 — метаданные;
        4 — шапка таблицы; далее строки данных; блок «Анализ» в конце.
        """
        final_spreadsheet_id = spreadsheet_id or self.spreadsheet_id
        if not final_spreadsheet_id:
            raise ValueError("Не указан Spreadsheet ID.")
        if column_count < 1:
            raise ValueError("column_count должен быть >= 1.")

        sid = sheet_id if sheet_id is not None else self.get_first_sheet_id(final_spreadsheet_id)
        end_col = column_count
        # Метаданные и блок «Анализ» занимают минимум две колонки (метка + значение).
        fmt_cols = max(2, end_col)

        title_bg = {"red": 0.93, "green": 0.95, "blue": 0.99}
        header_bg = {"red": 0.11, "green": 0.45, "blue": 0.28}
        header_fg = {"red": 1.0, "green": 1.0, "blue": 1.0}
        meta_label_bg = {"red": 0.94, "green": 0.94, "blue": 0.94}
        band_a = {"red": 0.97, "green": 0.99, "blue": 0.97}
        band_b = {"red": 0.90, "green": 0.95, "blue": 0.91}
        analysis_title_bg = {"red": 0.84, "green": 0.88, "blue": 0.94}
        analysis_body_bg = {"red": 0.99, "green": 0.98, "blue": 0.93}

        analysis_title_row_idx = 6 + data_row_count
        analysis_data_start_idx = 7 + data_row_count
        analysis_data_end_idx = analysis_data_start_idx + max(0, analysis_row_count) - 1

        requests: list[dict[str, Any]] = [
            {
                "mergeCells": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": end_col,
                    },
                    "mergeType": "MERGE_ALL",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 0,
                        "endRowIndex": 1,
                        "startColumnIndex": 0,
                        "endColumnIndex": end_col,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "horizontalAlignment": "CENTER",
                            "verticalAlignment": "MIDDLE",
                            "wrapStrategy": "WRAP",
                            "textFormat": {"bold": True, "fontSize": 14, "foregroundColor": {"red": 0.12, "green": 0.18, "blue": 0.28}},
                            "backgroundColor": title_bg,
                        }
                    },
                    "fields": "userEnteredFormat(horizontalAlignment,verticalAlignment,wrapStrategy,textFormat,backgroundColor)",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 2,
                        "endRowIndex": 3,
                        "startColumnIndex": 0,
                        "endColumnIndex": 1,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "backgroundColor": meta_label_bg,
                            "verticalAlignment": "MIDDLE",
                        }
                    },
                    "fields": "userEnteredFormat(textFormat,backgroundColor,verticalAlignment)",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 2,
                        "endRowIndex": 3,
                        "startColumnIndex": 1,
                        "endColumnIndex": fmt_cols,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "verticalAlignment": "MIDDLE",
                            "wrapStrategy": "WRAP",
                        }
                    },
                    "fields": "userEnteredFormat(verticalAlignment,wrapStrategy)",
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 4,
                        "endRowIndex": 5,
                        "startColumnIndex": 0,
                        "endColumnIndex": end_col,
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "horizontalAlignment": "CENTER",
                            "verticalAlignment": "MIDDLE",
                            "wrapStrategy": "WRAP",
                            "textFormat": {"bold": True, "foregroundColor": header_fg},
                            "backgroundColor": header_bg,
                        }
                    },
                    "fields": "userEnteredFormat(horizontalAlignment,verticalAlignment,wrapStrategy,textFormat,backgroundColor)",
                }
            },
            {
                "updateBorders": {
                    "range": {
                        "sheetId": sid,
                        "startRowIndex": 4,
                        "endRowIndex": 5 + data_row_count,
                        "startColumnIndex": 0,
                        "endColumnIndex": end_col,
                    },
                    "top": {"style": "SOLID", "width": 1, "color": {"red": 0.3, "green": 0.3, "blue": 0.3}},
                    "bottom": {"style": "SOLID", "width": 1, "color": {"red": 0.3, "green": 0.3, "blue": 0.3}},
                    "left": {"style": "SOLID", "width": 1, "color": {"red": 0.3, "green": 0.3, "blue": 0.3}},
                    "right": {"style": "SOLID", "width": 1, "color": {"red": 0.3, "green": 0.3, "blue": 0.3}},
                    "innerHorizontal": {"style": "SOLID", "width": 1, "color": {"red": 0.75, "green": 0.75, "blue": 0.75}},
                    "innerVertical": {"style": "SOLID", "width": 1, "color": {"red": 0.75, "green": 0.75, "blue": 0.75}},
                }
            },
        ]

        if data_row_count > 0:
            requests.append(
                {
                    "repeatCell": {
                        "range": {
                            "sheetId": sid,
                            "startRowIndex": 5,
                            "endRowIndex": 5 + data_row_count,
                            "startColumnIndex": 0,
                            "endColumnIndex": end_col,
                        },
                        "cell": {
                            "userEnteredFormat": {
                                "verticalAlignment": "TOP",
                                "wrapStrategy": "WRAP",
                            }
                        },
                        "fields": "userEnteredFormat(verticalAlignment,wrapStrategy)",
                    }
                }
            )
            requests.append(
                {
                    "addBanding": {
                        "bandedRange": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": 5,
                                "endRowIndex": 5 + data_row_count,
                                "startColumnIndex": 0,
                                "endColumnIndex": end_col,
                            },
                            "rowProperties": {
                                "firstBandColor": band_a,
                                "secondBandColor": band_b,
                            },
                        }
                    }
                }
            )

        if analysis_row_count > 0:
            requests.extend(
                [
                    {
                        "mergeCells": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": analysis_title_row_idx,
                                "endRowIndex": analysis_title_row_idx + 1,
                                "startColumnIndex": 0,
                                "endColumnIndex": fmt_cols,
                            },
                            "mergeType": "MERGE_ALL",
                        }
                    },
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": analysis_title_row_idx,
                                "endRowIndex": analysis_title_row_idx + 1,
                                "startColumnIndex": 0,
                                "endColumnIndex": fmt_cols,
                            },
                            "cell": {
                                "userEnteredFormat": {
                                    "horizontalAlignment": "CENTER",
                                    "verticalAlignment": "MIDDLE",
                                    "textFormat": {"bold": True, "fontSize": 11},
                                    "backgroundColor": analysis_title_bg,
                                }
                            },
                            "fields": "userEnteredFormat(horizontalAlignment,verticalAlignment,textFormat,backgroundColor)",
                        }
                    },
                    {
                        "updateBorders": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": analysis_data_start_idx,
                                "endRowIndex": analysis_data_end_idx + 1,
                                "startColumnIndex": 0,
                                "endColumnIndex": fmt_cols,
                            },
                            "top": {"style": "SOLID", "width": 1, "color": {"red": 0.5, "green": 0.5, "blue": 0.5}},
                            "bottom": {"style": "SOLID", "width": 1, "color": {"red": 0.5, "green": 0.5, "blue": 0.5}},
                            "left": {"style": "SOLID", "width": 1, "color": {"red": 0.5, "green": 0.5, "blue": 0.5}},
                            "right": {"style": "SOLID", "width": 1, "color": {"red": 0.5, "green": 0.5, "blue": 0.5}},
                            "innerHorizontal": {"style": "SOLID", "width": 1, "color": {"red": 0.85, "green": 0.85, "blue": 0.85}},
                            "innerVertical": {"style": "SOLID", "width": 1, "color": {"red": 0.85, "green": 0.85, "blue": 0.85}},
                        }
                    },
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": analysis_data_start_idx,
                                "endRowIndex": analysis_data_end_idx + 1,
                                "startColumnIndex": 0,
                                "endColumnIndex": 1,
                            },
                            "cell": {
                                "userEnteredFormat": {
                                    "textFormat": {"bold": True},
                                    "backgroundColor": analysis_body_bg,
                                    "verticalAlignment": "MIDDLE",
                                }
                            },
                            "fields": "userEnteredFormat(textFormat,backgroundColor,verticalAlignment)",
                        }
                    },
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": sid,
                                "startRowIndex": analysis_data_start_idx,
                                "endRowIndex": analysis_data_end_idx + 1,
                                "startColumnIndex": 1,
                                "endColumnIndex": fmt_cols,
                            },
                            "cell": {
                                "userEnteredFormat": {
                                    "backgroundColor": analysis_body_bg,
                                    "verticalAlignment": "MIDDLE",
                                    "horizontalAlignment": "RIGHT",
                                    "numberFormat": {"type": "NUMBER", "pattern": "#,##0.####"},
                                }
                            },
                            "fields": "userEnteredFormat(backgroundColor,verticalAlignment,horizontalAlignment,numberFormat)",
                        }
                    },
                ]
            )

        requests.extend(
            [
                {
                    "autoResizeDimensions": {
                        "dimensions": {
                            "sheetId": sid,
                            "dimension": "COLUMNS",
                            "startIndex": 0,
                            "endIndex": fmt_cols,
                        }
                    }
                },
                {
                    "updateSheetProperties": {
                        "properties": {"sheetId": sid, "gridProperties": {"frozenRowCount": 5}},
                        "fields": "gridProperties.frozenRowCount",
                    }
                },
            ]
        )

        try:
            return (
                self._service.spreadsheets()
                .batchUpdate(spreadsheetId=final_spreadsheet_id, body={"requests": requests})
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Sheets API при оформлении отчёта '{final_spreadsheet_id}': {exc}"
            ) from exc


if __name__ == "__main__":
    # Демонстрационная конфигурация:
    # - GOOGLE_SERVICE_ACCOUNT_FILE: абсолютный/относительный путь к JSON-ключу
    # - GOOGLE_SHEETS_SPREADSHEET_ID: ID целевой таблицы
    # - GOOGLE_SHEETS_RANGE: диапазон в A1-нотации (по умолчанию все колонки активного листа)
    credentials_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
    demo_spreadsheet_id = os.getenv("GOOGLE_SHEETS_SPREADSHEET_ID")
    demo_range_name = os.getenv("GOOGLE_SHEETS_RANGE", "A:Z")

    if not credentials_file or not demo_spreadsheet_id:
        print(
            "Перед запуском демо задайте переменные окружения "
            "GOOGLE_SERVICE_ACCOUNT_FILE и GOOGLE_SHEETS_SPREADSHEET_ID."
        )
    else:
        try:
            client = GoogleSheetClient(
                credentials_path=credentials_file,
                spreadsheet_id=demo_spreadsheet_id,
                range_name=demo_range_name,
            )

            all_values = client.read_range()
            print(f"Подключение успешно. Данные из диапазона '{demo_range_name}':")
            if not all_values:
                print("Диапазон листа пуст.")
            else:
                for row in all_values:
                    print(row)
        except Exception as error:
            print(f"Ошибка в демо-режиме: {error}")

"""Переиспользуемый клиент Google Drive с авторизацией Service Account и OAuth2.

Модуль предоставляет `GoogleDriveClient` с CRUD-операциями:
- Create: загрузка локального файла в Google Drive
- Read: чтение метаданных файла и списка файлов в папке
- Update: обновление имени файла
- Delete: удаление файла

Дополнительно поддерживается:
- OAuth2 (Installed App Flow) для личного аккаунта пользователя
- создание Google Docs и Google Sheets в указанной папке от имени пользователя
"""

from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Any, Optional, Sequence
import importlib

from dotenv import load_dotenv
from google.oauth2.service_account import Credentials as ServiceAccountCredentials
from googleapiclient.discovery import Resource, build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload


DEFAULT_SCOPES: tuple[str, ...] = ("https://www.googleapis.com/auth/drive",)
GOOGLE_DOC_MIME_TYPE = "application/vnd.google-apps.document"
GOOGLE_SHEET_MIME_TYPE = "application/vnd.google-apps.spreadsheet"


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


class GoogleDriveClient:
    """ООП-обертка для выполнения операций через Google Drive API.

    Args:
        credentials_path: Путь к JSON-ключу сервисного аккаунта.
            Используется только в режиме `service_account`.
            Если не указан, используются `GOOGLE_SERVICE_ACCOUNT_FILE` или
            `GOOGLE_APPLICATION_CREDENTIALS`.
        auth_mode: Режим аутентификации:
            - `service_account` (по умолчанию)
            - `oauth_user` (личный аккаунт пользователя через OAuth2)
        oauth_client_secret_path: Путь к OAuth2 client-secret JSON.
            Используется только в режиме `oauth_user`.
            Если не указан, используется `GOOGLE_OAUTH_CLIENT_SECRET_FILE`.
        oauth_token_path: Путь к файлу хранения пользовательского OAuth токена.
            Если не указан, используется `GOOGLE_OAUTH_TOKEN_FILE` или
            `google_oauth_token.json`.
        oauth_local_server_port: Порт локального callback-сервера для OAuth flow.
        folder_id: ID папки Drive по умолчанию для операций чтения/создания.
            Если не задан, используется `GOOGLE_DRIVE_FOLDER_ID` или `root`.
        folder_name: Имя папки Drive по умолчанию (например, `root` или `CRM`).
            Если задано, имеет приоритет над `folder_id` и автоматически
            преобразуется в ID папки.
        scopes: OAuth-scopes для авторизации.
    """

    def __init__(
        self,
        credentials_path: Optional[str] = None,
        folder_id: Optional[str] = None,
        folder_name: Optional[str] = None,
        auth_mode: str = "service_account",
        oauth_client_secret_path: Optional[str] = None,
        oauth_token_path: Optional[str] = None,
        oauth_local_server_port: int = 0,
        scopes: Optional[Sequence[str]] = None,
    ) -> None:
        self.auth_mode = auth_mode.strip().lower()
        self.credentials_path = (
            credentials_path
            or os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE")
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        )
        self.oauth_client_secret_path = (
            oauth_client_secret_path or os.getenv("GOOGLE_OAUTH_CLIENT_SECRET_FILE")
        )
        self.oauth_token_path = oauth_token_path or os.getenv("GOOGLE_OAUTH_TOKEN_FILE") or (
            Path.cwd() / "google_oauth_token.json"
        ).as_posix()
        self.oauth_local_server_port = oauth_local_server_port
        self.folder_id = folder_id or os.getenv("GOOGLE_DRIVE_FOLDER_ID") or "root"
        self.folder_name = (folder_name or os.getenv("GOOGLE_DRIVE_FOLDER_NAME") or "").strip()
        self.scopes = tuple(scopes) if scopes is not None else DEFAULT_SCOPES

        if self.auth_mode not in {"service_account", "oauth_user"}:
            raise ValueError(
                "Неподдерживаемый `auth_mode`. Используйте `service_account` или `oauth_user`."
            )
        if self.auth_mode == "service_account" and not self.credentials_path:
            raise ValueError(
                "Не указан путь к JSON-ключу сервисного аккаунта. "
                "Передайте `credentials_path` или задайте `GOOGLE_SERVICE_ACCOUNT_FILE` "
                "(либо `GOOGLE_APPLICATION_CREDENTIALS`)."
            )
        if self.auth_mode == "oauth_user" and not self.oauth_client_secret_path:
            raise ValueError(
                "Не указан путь к OAuth client-secret JSON. "
                "Передайте `oauth_client_secret_path` или задайте "
                "`GOOGLE_OAUTH_CLIENT_SECRET_FILE`."
            )

        self._service = self._authorize()
        self._apply_default_folder_name()

    def _authorize(self) -> Resource:
        """Выполняет авторизацию и создает клиент Google Drive API."""
        if self.auth_mode == "oauth_user":
            return self._authorize_with_oauth_user()
        return self._authorize_with_service_account()

    def _authorize_with_service_account(self) -> Resource:
        """Авторизация через JSON-ключ сервисного аккаунта."""
        try:
            credentials = ServiceAccountCredentials.from_service_account_file(
                self.credentials_path,
                scopes=list(self.scopes),
            )
            return build("drive", "v3", credentials=credentials, cache_discovery=False)
        except FileNotFoundError as exc:
            raise RuntimeError(
                f"Файл ключа сервисного аккаунта не найден: '{self.credentials_path}'."
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Не удалось инициализировать сервис Google Drive через Service Account: {exc}"
            ) from exc

    def _authorize_with_oauth_user(self) -> Resource:
        """Авторизация через OAuth2 Installed App Flow от имени пользователя."""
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

            return build("drive", "v3", credentials=credentials, cache_discovery=False)
        except Exception as exc:
            raise RuntimeError(f"Не удалось выполнить OAuth2 авторизацию пользователя: {exc}") from exc

    def _resolve_folder_id(self, folder_id: Optional[str]) -> str:
        """Определяет folder_id из аргумента метода или значения по умолчанию."""
        return folder_id or self.folder_id or "root"

    def _resolve_target_folder_id(
        self,
        folder_id: Optional[str] = None,
        folder_name: Optional[str] = None,
        parent_folder_id: Optional[str] = None,
    ) -> str:
        """Определяет целевой folder_id по ID/имени папки.

        Приоритет:
        1) `folder_name` (если задан) -> поиск папки по имени;
        2) `folder_id` (если задан);
        3) папка клиента по умолчанию (`self.folder_id`).
        """
        normalized_folder_name = (folder_name or "").strip()
        if normalized_folder_name:
            if normalized_folder_name.lower() == "root":
                return "root"

            final_parent_folder_id = self._resolve_folder_id(parent_folder_id)
            resolved_folder_id = self.get_folder_id_by_name(
                folder_name=normalized_folder_name,
                parent_folder_id=final_parent_folder_id,
            )
            if not resolved_folder_id:
                raise ValueError(
                    f"Папка '{normalized_folder_name}' не найдена в "
                    f"родительской папке '{final_parent_folder_id}'."
                )
            return resolved_folder_id

        return self._resolve_folder_id(folder_id)

    def _apply_default_folder_name(self) -> None:
        """Применяет папку по имени как папку по умолчанию для всех операций."""
        if not self.folder_name:
            return

        normalized_name = self.folder_name.strip()
        if not normalized_name:
            return
        if normalized_name.lower() == "root":
            self.folder_id = "root"
            return

        resolved_folder_id = self.get_folder_id_by_name(
            folder_name=normalized_name,
            parent_folder_id="root",
        )
        if not resolved_folder_id:
            raise RuntimeError(
                f"Папка '{normalized_name}' не найдена в корне Google Drive. "
                "Проверьте `GOOGLE_DRIVE_FOLDER_NAME`."
            )
        self.folder_id = resolved_folder_id

    @staticmethod
    def _resolve_mime_type(file_path: str, mime_type: Optional[str]) -> str:
        """Определяет MIME-тип по аргументу или расширению файла."""
        if mime_type:
            return mime_type
        guessed_mime_type, _ = mimetypes.guess_type(file_path)
        return guessed_mime_type or "application/octet-stream"

    @staticmethod
    def _human_readable_type(mime_type: Optional[str]) -> str:
        """Преобразует MIME-тип в более читаемый тип файла для CLI."""
        if not mime_type:
            return "Неизвестный"

        known_types = {
            "application/vnd.google-apps.folder": "Google Folder",
            "application/vnd.google-apps.document": "Google Doc",
            "application/vnd.google-apps.spreadsheet": "Google Sheet",
            "application/vnd.google-apps.presentation": "Google Slides",
            "application/vnd.google-apps.form": "Google Form",
            "application/vnd.google-apps.drawing": "Google Drawing",
            "application/pdf": "PDF",
            "text/plain": "Text",
        }
        if mime_type in known_types:
            return known_types[mime_type]

        if mime_type.startswith("application/vnd.google-apps."):
            subtype = mime_type.removeprefix("application/vnd.google-apps.")
            pretty_subtype = subtype.replace("-", " ").title()
            return f"Google {pretty_subtype}"
        return mime_type

    @staticmethod
    def _truncate_for_cli(value: str, max_width: int) -> str:
        """Обрезает длинную строку для выравнивания табличного вывода."""
        if len(value) <= max_width:
            return value
        return value[: max_width - 3] + "..."

    def create_file(
        self,
        file_path: str,
        file_name: Optional[str] = None,
        folder_id: Optional[str] = None,
        mime_type: Optional[str] = None,
    ) -> dict[str, Any]:
        """Create-операция: загружает локальный файл в Google Drive."""
        source_file = Path(file_path)
        if not source_file.exists():
            raise ValueError(f"Локальный файл для загрузки не найден: '{file_path}'.")
        if not source_file.is_file():
            raise ValueError(f"Указанный путь не является файлом: '{file_path}'.")

        final_folder_id = self._resolve_folder_id(folder_id)
        final_name = file_name or source_file.name
        final_mime_type = self._resolve_mime_type(file_path=str(source_file), mime_type=mime_type)

        metadata: dict[str, Any] = {"name": final_name, "parents": [final_folder_id]}
        media = MediaFileUpload(str(source_file), mimetype=final_mime_type, resumable=False)

        try:
            return (
                self._service.files()
                .create(
                    body=metadata,
                    media_body=media,
                    fields="id, name, mimeType, parents, createdTime, webViewLink",
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Drive API при создании файла '{final_name}' "
                f"в папке '{final_folder_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при создании файла: {exc}") from exc

    def _create_google_workspace_file(
        self,
        title: str,
        mime_type: str,
        folder_id: Optional[str] = None,
        folder_name: Optional[str] = None,
        parent_folder_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Создает Google Workspace файл (Docs/Sheets) в указанной папке."""
        final_title = title.strip()
        if not final_title:
            raise ValueError("Параметр `title` не должен быть пустым.")

        final_folder_id = self._resolve_target_folder_id(
            folder_id=folder_id,
            folder_name=folder_name,
            parent_folder_id=parent_folder_id,
        )
        metadata: dict[str, Any] = {
            "name": final_title,
            "mimeType": mime_type,
            "parents": [final_folder_id],
        }

        try:
            return (
                self._service.files()
                .create(
                    body=metadata,
                    fields="id, name, mimeType, parents, createdTime, webViewLink",
                    supportsAllDrives=True,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Drive API при создании файла '{final_title}' "
                f"в папке '{final_folder_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(
                f"Непредвиденная ошибка при создании Google Workspace файла: {exc}"
            ) from exc

    def create_google_document(
        self,
        title: str,
        folder_id: Optional[str] = None,
        folder_name: Optional[str] = None,
        parent_folder_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Создает Google Документ в указанной папке Drive."""
        return self._create_google_workspace_file(
            title=title,
            mime_type=GOOGLE_DOC_MIME_TYPE,
            folder_id=folder_id,
            folder_name=folder_name,
            parent_folder_id=parent_folder_id,
        )

    def create_google_spreadsheet(
        self,
        title: str,
        folder_id: Optional[str] = None,
        folder_name: Optional[str] = None,
        parent_folder_id: Optional[str] = None,
    ) -> dict[str, Any]:
        """Создает Google Таблицу в указанной папке Drive."""
        return self._create_google_workspace_file(
            title=title,
            mime_type=GOOGLE_SHEET_MIME_TYPE,
            folder_id=folder_id,
            folder_name=folder_name,
            parent_folder_id=parent_folder_id,
        )

    def list_files(
        self,
        folder_id: Optional[str] = None,
        page_size: int = 100,
    ) -> list[dict[str, Any]]:
        """Read-операция: возвращает список файлов в указанной папке Drive."""
        final_folder_id = self._resolve_folder_id(folder_id)
        query = f"'{final_folder_id}' in parents and trashed = false"

        items: list[dict[str, Any]] = []
        next_page_token: Optional[str] = None
        try:
            while True:
                response = (
                    self._service.files()
                    .list(
                        q=query,
                        pageSize=page_size,
                        pageToken=next_page_token,
                        fields=(
                            "nextPageToken, "
                            "files(id, name, mimeType, createdTime, modifiedTime, size, webViewLink)"
                        ),
                        orderBy="folder,name",
                        supportsAllDrives=True,
                        includeItemsFromAllDrives=True,
                    )
                    .execute()
                )
                items.extend(response.get("files", []))
                next_page_token = response.get("nextPageToken")
                if not next_page_token:
                    break
            return items
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Drive API при чтении файлов папки '{final_folder_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при чтении файлов: {exc}") from exc

    def get_folder_id_by_name(
        self,
        folder_name: str,
        parent_folder_id: Optional[str] = None,
    ) -> Optional[str]:
        """Возвращает ID папки по имени в указанной родительской папке.

        Args:
            folder_name: Название искомой папки (например, `CRM`).
            parent_folder_id: ID родительской папки, в которой выполнять поиск.
                Если не указан, используется `self.folder_id` (по умолчанию `root`).

        Returns:
            ID найденной папки или `None`, если папка не найдена.
        """
        normalized_folder_name = folder_name.strip()
        if not normalized_folder_name:
            raise ValueError("Параметр `folder_name` не должен быть пустым.")

        final_parent_folder_id = self._resolve_folder_id(parent_folder_id)
        escaped_name = normalized_folder_name.replace("\\", "\\\\").replace("'", "\\'")
        query = (
            "mimeType = 'application/vnd.google-apps.folder' and "
            f"name = '{escaped_name}' and "
            "trashed = false and "
            f"'{final_parent_folder_id}' in parents"
        )

        try:
            response = (
                self._service.files()
                .list(
                    q=query,
                    pageSize=10,
                    fields="files(id, name, parents, createdTime)",
                    orderBy="createdTime desc,name",
                    supportsAllDrives=True,
                    includeItemsFromAllDrives=True,
                )
                .execute()
            )
            folders = response.get("files", [])
            if not folders:
                return None
            return folders[0].get("id")
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Drive API при поиске папки '{normalized_folder_name}' "
                f"в '{final_parent_folder_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при поиске папки: {exc}") from exc

    def get_file_metadata(self, file_id: str) -> dict[str, Any]:
        """Read-операция: получает метаданные файла по его ID."""
        if not file_id:
            raise ValueError("Параметр `file_id` не должен быть пустым.")

        try:
            return (
                self._service.files()
                .get(
                    fileId=file_id,
                    fields="id, name, mimeType, parents, createdTime, modifiedTime, size, webViewLink",
                    supportsAllDrives=True,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Drive API при чтении метаданных файла '{file_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при чтении метаданных файла: {exc}") from exc

    def update_file_name(self, file_id: str, new_name: str) -> dict[str, Any]:
        """Update-операция: переименовывает файл по ID."""
        if not file_id:
            raise ValueError("Параметр `file_id` не должен быть пустым.")
        if not new_name.strip():
            raise ValueError("Параметр `new_name` не должен быть пустым.")

        try:
            return (
                self._service.files()
                .update(
                    fileId=file_id,
                    body={"name": new_name.strip()},
                    fields="id, name, mimeType, modifiedTime, webViewLink",
                    supportsAllDrives=True,
                )
                .execute()
            )
        except HttpError as exc:
            raise RuntimeError(
                f"Ошибка Google Drive API при переименовании файла '{file_id}': {exc}"
            ) from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при обновлении файла: {exc}") from exc

    def delete_file(self, file_id: str) -> bool:
        """Delete-операция: удаляет файл по ID."""
        if not file_id:
            raise ValueError("Параметр `file_id` не должен быть пустым.")

        try:
            self._service.files().delete(fileId=file_id, supportsAllDrives=True).execute()
            return True
        except HttpError as exc:
            raise RuntimeError(f"Ошибка Google Drive API при удалении файла '{file_id}': {exc}") from exc
        except Exception as exc:
            raise RuntimeError(f"Непредвиденная ошибка при удалении файла: {exc}") from exc


if __name__ == "__main__":
    # Демонстрационная конфигурация:
    # - GOOGLE_DRIVE_AUTH_MODE: режим авторизации (`service_account` или `oauth_user`)
    # - GOOGLE_SERVICE_ACCOUNT_FILE: путь к JSON-ключу сервисного аккаунта
    # - GOOGLE_OAUTH_CLIENT_SECRET_FILE: путь к OAuth client-secret JSON
    # - GOOGLE_OAUTH_TOKEN_FILE: путь для сохранения пользовательского OAuth токена
    # - GOOGLE_DRIVE_FOLDER_ID: ID целевой папки (по умолчанию `root`)
    # - GOOGLE_DRIVE_FOLDER_NAME: имя целевой папки (`root`, `CRM`, ...)
    # - GOOGLE_DRIVE_CREATE_SPREADSHEET_TITLE: если задано, создать таблицу в выбранной папке
    demo_auth_mode = os.getenv("GOOGLE_DRIVE_AUTH_MODE", "service_account").strip().lower()
    credentials_file = os.getenv("GOOGLE_SERVICE_ACCOUNT_FILE") or os.getenv(
        "GOOGLE_APPLICATION_CREDENTIALS"
    )
    oauth_client_secret_file = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET_FILE")
    oauth_token_file = os.getenv("GOOGLE_OAUTH_TOKEN_FILE")
    demo_folder_id = os.getenv("GOOGLE_DRIVE_FOLDER_ID")
    demo_folder_name = os.getenv("GOOGLE_DRIVE_FOLDER_NAME")
    demo_spreadsheet_title = os.getenv("GOOGLE_DRIVE_CREATE_SPREADSHEET_TITLE", "").strip()

    if demo_auth_mode == "oauth_user" and not oauth_client_secret_file:
        print(
            "Для OAuth2 режима задайте переменную окружения "
            "GOOGLE_OAUTH_CLIENT_SECRET_FILE."
        )
    elif demo_auth_mode == "service_account" and not credentials_file:
        print(
            "Перед запуском демо задайте переменную окружения "
            "GOOGLE_SERVICE_ACCOUNT_FILE (или GOOGLE_APPLICATION_CREDENTIALS)."
        )
    else:
        try:
            client = GoogleDriveClient(
                credentials_path=credentials_file,
                folder_id=demo_folder_id,
                folder_name=demo_folder_name,
                auth_mode=demo_auth_mode,
                oauth_client_secret_path=oauth_client_secret_file,
                oauth_token_path=oauth_token_file,
            )

            if demo_spreadsheet_title:
                created_sheet = client.create_google_spreadsheet(title=demo_spreadsheet_title)
                created_sheet_name = created_sheet.get("name", "Без имени")
                created_sheet_id = created_sheet.get("id", "Нет ID")
                print(
                    "Создание Google Таблицы в указанной папке выполнено: "
                    f"{created_sheet_name} | id={created_sheet_id}"
                )

            all_files = client.list_files()
            print(
                f"Подключение успешно ({demo_auth_mode}). "
                "Получение списка файлов из Google_Drive:"
            )
            if not all_files:
                print("Папка пуста или у текущей учетной записи нет доступа к ее содержимому.")
            else:
                rows: list[tuple[str, str, str]] = []
                for file_info in all_files:
                    name = str(file_info.get("name", "Без имени"))
                    file_id = str(file_info.get("id", "Нет ID"))
                    mime_type = str(file_info.get("mimeType", ""))
                    file_type = GoogleDriveClient._human_readable_type(mime_type)
                    rows.append((name, file_type, file_id))

                index_header = "№"
                name_header = "Название"
                type_header = "Тип"
                id_header = "ID"

                index_width = max(len(index_header), len(str(len(rows))))
                max_name_width = 40
                max_type_width = 22
                max_id_width = 48
                name_width = min(
                    max_name_width,
                    max(len(name_header), *(len(name) for name, _, _ in rows)),
                )
                type_width = min(
                    max_type_width,
                    max(len(type_header), *(len(file_type) for _, file_type, _ in rows)),
                )
                id_width = min(
                    max_id_width,
                    max(len(id_header), *(len(file_id) for _, _, file_id in rows)),
                )

                horizontal_line = (
                    f"+-{'-' * index_width}-+-{'-' * name_width}-+-{'-' * type_width}"
                    f"-+-{'-' * id_width}-+"
                )
                header_row = (
                    f"| {index_header:<{index_width}} | "
                    f"{name_header:<{name_width}} | "
                    f"{type_header:<{type_width}} | "
                    f"{id_header:<{id_width}} |"
                )
                print(horizontal_line)
                print(header_row)
                print(horizontal_line)

                for index, (name, file_type, file_id) in enumerate(rows, start=1):
                    display_name = GoogleDriveClient._truncate_for_cli(name, name_width)
                    display_type = GoogleDriveClient._truncate_for_cli(file_type, type_width)
                    display_id = GoogleDriveClient._truncate_for_cli(file_id, id_width)
                    print(
                        f"| {index:<{index_width}} | "
                        f"{display_name:<{name_width}} | "
                        f"{display_type:<{type_width}} | "
                        f"{display_id:<{id_width}} |"
                    )
                print(horizontal_line)
        except Exception as error:
            print(f"Ошибка в демо-режиме: {error}")

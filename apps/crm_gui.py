"""Десктопный клиент CRM на Tkinter: обращения к локальному FastAPI (REST).

Запуск бэкенда (из каталога ``backend``)::

    ..\\venv\\Scripts\\python.exe crm.py

Затем GUI::

    python crm_gui.py

Переменная окружения ``CRM_API_BASE`` (по умолчанию http://127.0.0.1:8000).
"""

from __future__ import annotations

import json
import os
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, Mapping, MutableMapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


# Корень репозитория в sys.path — чтобы работал импорт пакета ``modules`` при запуске ``python apps/crm_gui.py``.
_REPO_ROOT_FOR_IMPORT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT_FOR_IMPORT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT_FOR_IMPORT))

from modules.drive_module import GoogleDriveClient  # noqa: E402
from modules.sheet_module import GoogleSheetClient  # noqa: E402


CRM_GOOGLE_API_SCOPES: tuple[str, ...] = (
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
)


def _crm_repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


CRM_GOOGLE_SETTINGS_JSON = _crm_repo_root() / "crm_google_gui_settings.json"


def _truncate(text: Any, max_len: int = 40) -> str:
    if text is None:
        return ""
    s = str(text).replace("\n", " ").strip()
    return s if len(s) <= max_len else s[: max_len - 1] + "…"


class RestClient:
    def __init__(self, base_url: str, timeout_sec: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec

    def _url(self, path: str, query: Mapping[str, Any] | None = None) -> str:
        url = self.base_url + "/" + path.lstrip("/")
        if query:
            flat: dict[str, str] = {}
            for key, val in query.items():
                if val is None:
                    continue
                if isinstance(val, bool):
                    flat[key] = "true" if val else "false"
                else:
                    flat[str(key)] = str(val)
            if flat:
                url += "?" + urlencode(flat)
        return url

    def request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, Any] | None = None,
        body: MutableMapping[str, Any] | None = None,
    ) -> Any:
        url = self._url(path, query)
        data: bytes | None = None
        headers: dict[str, str] = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
            cleaned = {k: v for k, v in body.items() if v is not Ellipsis}
            data = json.dumps(cleaned, ensure_ascii=False).encode("utf-8")
        req = Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urlopen(req, timeout=self.timeout_sec) as resp:
                raw = resp.read().decode("utf-8") or "{}"
                if raw == "":
                    return None
                ct = resp.headers.get("Content-Type", "")
                if "application/json" in ct:
                    return json.loads(raw)
                return raw
        except HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            detail = err_body
            try:
                err_json = json.loads(err_body)
                if isinstance(err_json, dict) and "detail" in err_json:
                    detail = err_json["detail"]
            except json.JSONDecodeError:
                pass
            raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Ошибка сети: {exc.reason}") from exc


class CrmTkApp(ttk.Frame):
    def __init__(self, master: tk.Tk, client: RestClient) -> None:
        super().__init__(master)
        self.client = client
        self.master.title("Mini CRM — клиент")
        self.master.geometry("1100x640")
        self.pack(fill="both", expand=True, padx=8, pady=8)

        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 8))
        ttk.Label(top, text="API:").pack(side="left")
        self.api_entry = ttk.Entry(top, width=48)
        self.api_entry.insert(0, self.client.base_url)
        self.api_entry.pack(side="left", padx=4)

        def apply_base_url() -> None:
            raw = self.api_entry.get().strip()
            self.client.base_url = raw.rstrip("/")

        ttk.Button(top, text="Применить URL", command=apply_base_url).pack(side="left", padx=4)
        ttk.Button(top, text="Google…", command=self._open_google_settings_dialog).pack(
            side="left", padx=(14, 4),
        )
        self.status_var = tk.StringVar(value="Готово.")
        ttk.Label(top, textvariable=self.status_var, foreground="#333").pack(side="right")

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True)
        notebook.add(self._build_clients_tab(notebook), text="Клиенты")
        notebook.add(self._build_deals_tab(notebook), text="Сделки")
        notebook.add(self._build_orders_tab(notebook), text="Заказы")
        notebook.add(self._build_tasks_tab(notebook), text="Задачи")

        self._google_settings = self._default_google_settings()
        self._load_google_settings_from_disk()

        self.master.bind("<Escape>", lambda e: self.master.destroy())

    def _set_busy(self, msg: str) -> None:
        self.status_var.set(msg)

    def _run_async(
        self,
        fn: Callable[[], Any],
        on_success: Callable[[Any], None],
        *,
        busy_message: str = "Запрос к серверу…",
    ) -> None:

        self._set_busy(busy_message)

        def worker() -> None:
            error: RuntimeError | None = None
            result: Any = None
            try:
                result = fn()
            except Exception as exc:  # pragma: no cover - UI only
                error = RuntimeError(str(exc))

            def ui_done() -> None:
                self._set_busy("Готово.")
                if error is not None:
                    messagebox.showerror("Ошибка", str(error), parent=self)
                    return
                on_success(result)

            self.master.after(0, ui_done)

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _default_google_settings() -> dict[str, str]:
        default_token = (_crm_repo_root() / "google_oauth_token_crm_gui.json").resolve().as_posix()
        return {
            "oauth_client_secret_path": "",
            "oauth_token_path": default_token,
            "folder_id": "",
        }

    def _load_google_settings_from_disk(self) -> None:
        path = CRM_GOOGLE_SETTINGS_JSON
        if not path.is_file():
            return
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        for key in self._google_settings:
            val = data.get(key)
            if isinstance(val, str):
                self._google_settings[key] = val.strip()

    def _save_google_settings_to_disk(self) -> None:
        CRM_GOOGLE_SETTINGS_JSON.parent.mkdir(parents=True, exist_ok=True)
        CRM_GOOGLE_SETTINGS_JSON.write_text(
            json.dumps(self._google_settings, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _open_google_settings_dialog(self) -> None:
        dlg = tk.Toplevel(self.master)
        dlg.title("Google: OAuth и папка Drive")
        dlg.transient(self.master)
        dlg.grab_set()
        dlg.minsize(520, 220)

        frm = ttk.Frame(dlg, padding=10)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        secret_var = tk.StringVar(value=self._google_settings.get("oauth_client_secret_path", ""))
        token_var = tk.StringVar(value=self._google_settings.get("oauth_token_path", ""))
        folder_var = tk.StringVar(value=self._google_settings.get("folder_id", ""))

        def browse_secret() -> None:
            p = filedialog.askopenfilename(
                parent=dlg,
                title="OAuth client secret JSON",
                filetypes=[("JSON", "*.json"), ("Все файлы", "*.*")],
            )
            if p:
                secret_var.set(p)

        def browse_token() -> None:
            p = filedialog.asksaveasfilename(
                parent=dlg,
                title="Файл для сохранения OAuth-токена",
                defaultextension=".json",
                filetypes=[("JSON", "*.json"), ("Все файлы", "*.*")],
            )
            if p:
                token_var.set(p)

        def paste_folder() -> None:
            try:
                txt = dlg.clipboard_get()
            except tk.TclError:
                return
            folder_var.set(txt.strip())

        r = 0

        def grid_row(label: str, widget: tk.Widget, extra: tk.Widget | None = None) -> None:
            nonlocal r
            ttk.Label(frm, text=label).grid(row=r, column=0, sticky="ne", pady=4, padx=(0, 8))
            widget.grid(row=r, column=1, sticky="ew", pady=4)
            if extra is not None:
                extra.grid(row=r, column=2, sticky="w", padx=(6, 0), pady=4)
            r += 1

        grid_row(
            "OAuth client JSON",
            ttk.Entry(frm, textvariable=secret_var, width=52),
            ttk.Button(frm, text="Обзор…", command=browse_secret),
        )
        grid_row(
            "Файл токена",
            ttk.Entry(frm, textvariable=token_var, width=52),
            ttk.Button(frm, text="Обзор…", command=browse_token),
        )
        folder_entry = ttk.Entry(frm, textvariable=folder_var, width=52)
        grid_row(
            "ID папки Drive",
            folder_entry,
            ttk.Button(frm, text="Вставить", command=paste_folder),
        )

        hint = ttk.Label(
            frm,
            text=(
                "Укажите JSON клиента OAuth (Desktop app). Файл токена можно оставить по умолчанию — "
                "он создаётся после первого входа. Настройки сохраняются в JSON при «Сохранить». "
                "ID папки Drive — часть адреса после /folders/ (например …/folders/1Q60w…)."
            ),
            foreground="#444",
            wraplength=520,
            justify="left",
        )
        hint.grid(row=r, column=0, columnspan=3, sticky="w", pady=(8, 4))
        r += 1

        bar = ttk.Frame(frm)
        bar.grid(row=r, column=0, columnspan=3, sticky="e", pady=(12, 0))

        def save_settings() -> None:
            sec = secret_var.get().strip()
            tok = token_var.get().strip()
            if not tok:
                tok = self._default_google_settings()["oauth_token_path"]
            self._google_settings["oauth_client_secret_path"] = sec
            self._google_settings["oauth_token_path"] = tok
            self._google_settings["folder_id"] = folder_var.get().strip()
            try:
                self._save_google_settings_to_disk()
            except OSError as exc:
                messagebox.showerror("Сохранение", str(exc), parent=dlg)
                return
            messagebox.showinfo("Google", "Настройки сохранены.", parent=dlg)
            dlg.destroy()

        ttk.Button(bar, text="Сохранить", command=save_settings).pack(side="right", padx=(4, 0))
        ttk.Button(bar, text="Закрыть", command=dlg.destroy).pack(side="right")

    def _google_export_validation_error(self) -> str | None:
        sec = self._google_settings.get("oauth_client_secret_path", "").strip()
        if not sec:
            return "Откройте «Google…» и укажите путь к JSON OAuth-клиента."
        if not Path(sec).expanduser().is_file():
            return f"Файл OAuth-клиента не найден: {sec}"
        fid = self._google_settings.get("folder_id", "").strip()
        if not fid:
            return "Откройте «Google…» и укажите ID папки Google Drive."
        tok = self._google_settings.get("oauth_token_path", "").strip()
        if not tok:
            return "Не задан путь к файлу токена."
        return None

    @staticmethod
    def _tree_headers_and_rows(tree: ttk.Treeview) -> tuple[list[str], list[list[Any]]]:
        cols = tree["columns"]
        show = tree.cget("show")
        if show == "tree headings":
            headers = [tree.heading("#0")["text"] or "ID"]
            for c in cols:
                headers.append(tree.heading(c)["text"] or str(c))
            rows: list[list[Any]] = []
            for iid in tree.get_children():
                item = tree.item(iid)
                row_head = item.get("text") or ""
                vals = item.get("values") or ()
                rows.append([row_head, *list(vals)])
            return headers, rows
        headers = [tree.heading(c)["text"] or str(c) for c in cols]
        rows_out: list[list[Any]] = []
        for iid in tree.get_children():
            vals = tree.item(iid).get("values") or ()
            rows_out.append(list(vals))
        return headers, rows_out

    @staticmethod
    def _pad_row(width: int, row: list[Any]) -> list[Any]:
        cells = list(row)
        while len(cells) < width:
            cells.append("")
        return cells[:width]

    @classmethod
    def _analyze_table(cls, headers: list[str], rows: list[list[Any]]) -> list[list[Any]]:
        """Краткая числовая сводка по колонкам, где большинство значений — числа."""
        if not rows:
            return [["Строк в таблице", 0]]
        n = len(rows)
        width = len(headers)
        summary: list[list[Any]] = [["Строк в таблице", n]]
        for j in range(width):
            nums: list[float] = []
            for row in rows:
                cells = cls._pad_row(width, row)
                raw = cells[j]
                if raw is None or raw == "":
                    continue
                try:
                    nums.append(float(str(raw).replace(",", ".").replace(" ", "")))
                except ValueError:
                    nums.clear()
                    break
            if len(nums) >= max(2, int(n * 0.5)):
                label = headers[j] if j < len(headers) else f"Кол.{j + 1}"
                summary.append([f"Σ ({label})", round(sum(nums), 4)])
                summary.append([f"Среднее ({label})", round(sum(nums) / len(nums), 4)])
                summary.append([f"Min ({label})", round(min(nums), 4)])
                summary.append([f"Max ({label})", round(max(nums), 4)])
        return summary

    def _build_google_sheet_matrix(
        self, report_title: str, headers: list[str], rows: list[list[Any]]
    ) -> tuple[list[list[Any]], int, int]:
        stamp = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
        analysis = self._analyze_table(headers, rows)
        width = len(headers)
        norm_rows = [self._pad_row(width, r) for r in rows]
        matrix: list[list[Any]] = [
            [report_title],
            [],
            ["Сформировано", stamp],
            [],
            headers,
            *norm_rows,
            [],
            ["Анализ"],
            *analysis,
        ]
        return matrix, len(norm_rows), len(analysis)

    def _export_tree_report_worker(self, tree: ttk.Treeview, tab_title: str) -> dict[str, Any]:
        err = self._google_export_validation_error()
        if err:
            raise RuntimeError(err)

        headers, rows = self._tree_headers_and_rows(tree)
        title_safe = "".join(ch if ch not in '\\/:*?"<>|' else "_" for ch in tab_title.strip() or "Отчёт")
        report_title = f"CRM — {title_safe}"
        spreadsheet_display_title = f"{report_title} — {datetime.now():%Y-%m-%d %H-%M}"

        secret = self._google_settings["oauth_client_secret_path"].strip()
        token = self._google_settings["oauth_token_path"].strip()
        folder_id = self._google_settings["folder_id"].strip()

        drive = GoogleDriveClient(
            auth_mode="oauth_user",
            oauth_client_secret_path=secret,
            oauth_token_path=token,
            folder_id=folder_id,
            scopes=CRM_GOOGLE_API_SCOPES,
        )
        created = drive.create_google_spreadsheet(title=spreadsheet_display_title, folder_id=folder_id)
        spreadsheet_id = str(created.get("id") or "")
        if not spreadsheet_id:
            raise RuntimeError("Drive не вернул ID созданной таблицы.")

        sheet = GoogleSheetClient(
            auth_mode="oauth_user",
            oauth_client_secret_path=secret,
            oauth_token_path=token,
            spreadsheet_id=spreadsheet_id,
            scopes=CRM_GOOGLE_API_SCOPES,
        )
        payload, data_n, analysis_n = self._build_google_sheet_matrix(report_title, headers, rows)
        sheet.clear_range(spreadsheet_id=spreadsheet_id, range_name="A1:ZZ3000")
        sheet.write_range(spreadsheet_id=spreadsheet_id, range_name="A1", values=payload)
        sheet.apply_crm_export_style(
            spreadsheet_id=spreadsheet_id,
            column_count=len(headers),
            data_row_count=data_n,
            analysis_row_count=analysis_n,
        )
        return created

    @staticmethod
    def _google_sheet_browser_url(info: Mapping[str, Any]) -> str:
        link = str(info.get("webViewLink") or "").strip()
        if link:
            return link
        sid = info.get("id")
        if sid:
            return f"https://docs.google.com/spreadsheets/d/{sid}/edit"
        return ""

    def _show_google_sheet_created_dialog(self, info: Mapping[str, Any]) -> None:
        url = self._google_sheet_browser_url(info)
        dlg = tk.Toplevel(self.master)
        dlg.title("Отчёт в Google Sheets")
        dlg.transient(self.master)
        dlg.resizable(True, False)

        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)

        ttk.Label(frm, text="Таблица успешно создана.").pack(
            anchor="w",
        )
        name = str(info.get("name") or "").strip()
        if name:
            ttk.Label(frm, text=f"Файл: {name}", wraplength=460).pack(anchor="w", pady=(8, 0))

        btns = ttk.Frame(frm)
        btns.pack(fill="x", pady=(14, 0))

        def close_dlg() -> None:
            dlg.destroy()

        if url:

            def open_in_browser() -> None:
                webbrowser.open(url)

            ttk.Label(frm, text="Ссылка:", foreground="#444").pack(anchor="w", pady=(12, 2))
            url_var = tk.StringVar(value=url)
            entry = ttk.Entry(frm, textvariable=url_var, width=62)
            entry.pack(fill="x")
            entry.selection_range(0, tk.END)
            entry.focus_set()

            ttk.Button(btns, text="Открыть в браузере", command=open_in_browser).pack(side="left")
            ttk.Button(btns, text="Закрыть", command=close_dlg).pack(side="right")
        else:
            ttk.Label(
                frm,
                text="Не удалось построить ссылку на таблицу (нет webViewLink и id в ответе).",
                foreground="#a04444",
                wraplength=440,
            ).pack(anchor="w", pady=(12, 0))
            ttk.Button(btns, text="Закрыть", command=close_dlg).pack(side="right")

        dlg.bind("<Escape>", lambda _e: close_dlg())

    def _export_tree_report(self, tree: ttk.Treeview, tab_title: str) -> None:
        err = self._google_export_validation_error()
        if err:
            messagebox.showwarning("Google", err, parent=self.master)
            return

        self._run_async(
            lambda: self._export_tree_report_worker(tree, tab_title),
            lambda info: self._show_google_sheet_created_dialog(info),
            busy_message="Выгрузка отчёта в Google Sheets…",
        )

    def _pick_tree_selection(self, tree: ttk.Treeview) -> str | None:
        sel = tree.selection()
        if not sel:
            messagebox.showinfo("Подсказка", "Выберите строку в таблице.", parent=self.master)
            return None
        return sel[0]

    # --- Tabs -----------------------------------------------------------
    def _build_clients_tab(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent)
        search_row = ttk.Frame(frame)
        search_row.pack(fill="x")
        q_var = tk.StringVar()
        ttk.Entry(search_row, textvariable=q_var, width=32).pack(side="left")
        chk_arch = tk.BooleanVar(value=False)

        def do_search() -> None:
            text = q_var.get().strip()
            if len(text) < 1:
                messagebox.showwarning("Поиск", "Укажите строку запроса (минимум 1 символ).", parent=self.master)
                return

            self._run_async(
                lambda: self.client.request(
                    "GET",
                    "/clients/search",
                    query={"q": text, "include_archived": True},
                ),
                reload_clients_into_tree,
            )

        ttk.Button(search_row, text="Поиск", command=do_search).pack(side="left", padx=(4, 12))

        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True, pady=6)

        cols = ("full_name", "email", "phone", "status", "notes_short")
        items_tree = ttk.Treeview(
            tree_frame,
            columns=cols,
            show="tree headings",
            selectmode="browse",
        )
        items_tree.column("#0", width=52, anchor="center", stretch=False)
        items_tree.heading("#0", text="ID")
        items_tree.heading("full_name", text="Имя")
        items_tree.column("full_name", width=170)
        items_tree.heading("email", text="Email")
        items_tree.column("email", width=160)
        items_tree.heading("phone", text="Телефон")
        items_tree.column("phone", width=110)
        items_tree.heading("status", text="Статус")
        items_tree.column("status", width=80, anchor="center")
        items_tree.heading("notes_short", text="Примечания")
        items_tree.pack(side="left", fill="both", expand=True)

        ys = ttk.Scrollbar(tree_frame, orient="vertical", command=items_tree.yview)
        items_tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=4)

        def client_columns_fill(rec: Mapping[str, Any]) -> tuple[Any, ...]:
            return (
                rec.get("full_name"),
                rec.get("email") or "",
                rec.get("phone") or "",
                rec.get("status"),
                _truncate(rec.get("notes"), 52),
            )

        def reload_clients_into_tree(rows: list[Mapping[str, Any]] | None) -> None:
            """ID в колонке #0: на Windows иначе первая колонка values часто не рисуется."""
            for child in items_tree.get_children():
                items_tree.delete(child)
            if not isinstance(rows, list):
                return
            for rec in rows:
                if not isinstance(rec, Mapping) or rec.get("id") is None:
                    continue
                pk = rec["id"]
                iid = str(pk)
                items_tree.insert(
                    "",
                    "end",
                    iid=iid,
                    text=str(pk),
                    values=client_columns_fill(rec),
                )

        def reload_list() -> None:
            self._run_async(
                lambda: self.client.request(
                    "GET",
                    "/clients",
                    query={"include_archived": chk_arch.get()},
                ),
                reload_clients_into_tree,
            )

        ttk.Checkbutton(
            search_row,
            text="Список: показывать архивные",
            variable=chk_arch,
            command=reload_list,
        ).pack(side="left")

        ttk.Button(btns, text="Обновить список", command=reload_list).pack(side="left", padx=2)
        ttk.Button(
            btns,
            text="Выгрузить отчёт",
            command=lambda: self._export_tree_report(items_tree, "Клиенты"),
        ).pack(side="left", padx=(14, 2))

        def add_edit(edit_id: str | None) -> None:

            dlg = tk.Toplevel(self.master)
            dlg.title("Клиент — редактирование" if edit_id else "Новый клиент")
            dlg.transient(self.master)
            dlg.grab_set()

            frm = ttk.Frame(dlg, padding=8)
            frm.grid(row=0, column=0, sticky="ew")

            def row(r: int, label: str, widget: tk.Widget, col: int = 1) -> None:
                ttk.Label(frm, text=label).grid(row=r, column=0, sticky="e", pady=2, padx=4)
                widget.grid(row=r, column=col, sticky="ew", pady=2, padx=4)

            name_var = tk.StringVar()
            email_var = tk.StringVar()
            phone_var = tk.StringVar()

            cb_status = ttk.Combobox(
                frm,
                values=("active", "archived"),
                state="readonly",
                width=30,
            )
            cb_status.set("active")

            txt_notes = tk.Text(frm, width=42, height=4, wrap="word")

            row(0, "ФИО *", ttk.Entry(frm, textvariable=name_var, width=42))
            row(1, "Email", ttk.Entry(frm, textvariable=email_var, width=42))
            row(2, "Телефон", ttk.Entry(frm, textvariable=phone_var, width=42))
            row(3, "Статус", cb_status)
            row(4, "Заметки", txt_notes)

            if edit_id is not None:

                def after_load(payload: Mapping[str, Any]) -> None:
                    name_var.set(str(payload.get("full_name") or ""))
                    email_var.set(str(payload.get("email") or ""))
                    phone_var.set(str(payload.get("phone") or ""))
                    cb_status.set(str(payload.get("status") or "active"))
                    txt_notes.delete("1.0", "end")
                    txt_notes.insert("1.0", str(payload.get("notes") or ""))

                self._run_async(
                    lambda: self.client.request(
                        "GET",
                        f"/clients/{edit_id}",
                    ),
                    after_load,
                )

            dlg.columnconfigure(0, weight=1)
            frm.columnconfigure(1, weight=1)

            actions = ttk.Frame(dlg, padding=(8, 0, 8, 8))
            actions.grid(row=1, column=0, sticky="ew")

            def submit() -> None:
                nm = name_var.get().strip()
                if not nm:
                    messagebox.showerror("Клиент", "Укажите ФИО.", parent=dlg)
                    return

                payload: dict[str, Any] = {
                    "full_name": nm,
                    "email": email_var.get().strip() or None,
                    "phone": phone_var.get().strip() or None,
                    "status": cb_status.get(),
                }
                payload["notes"] = txt_notes.get("1.0", "end").strip() or None
                try:
                    if edit_id:
                        patch = payload.copy()
                        self.client.request("PATCH", f"/clients/{edit_id}", body=patch)
                    else:
                        self.client.request("POST", "/clients", body=payload)
                except RuntimeError as exc:
                    messagebox.showerror("Сохранение", str(exc), parent=dlg)
                    return
                dlg.destroy()
                reload_list()

            ttk.Button(actions, text="Сохранить", command=submit).pack(side="right", padx=4)

        ttk.Button(
            btns, text="Новый клиент", command=lambda: add_edit(None),
        ).pack(side="left", padx=2)
        ttk.Button(
            btns,
            text="Изменить",
            command=lambda: add_edit(self._pick_tree_selection(items_tree)),
        ).pack(side="left", padx=2)

        def archive_selected() -> None:
            cid = self._pick_tree_selection(items_tree)
            if cid is None:
                return

            try:
                self.client.request("PATCH", f"/clients/{cid}/archive")
            except RuntimeError as exc:
                messagebox.showerror("Архив", str(exc), parent=self.master)
                return
            reload_list()

        ttk.Button(btns, text="В архив", command=lambda: archive_selected()).pack(side="left", padx=2)

        def delete_selected() -> None:
            cid = self._pick_tree_selection(items_tree)
            if cid is None:
                return
            if not messagebox.askyesno("Удалить", "Удалить клиента безвозвратно?", parent=self.master):
                return

            try:
                self.client.request("DELETE", f"/clients/{cid}")
            except RuntimeError as exc:
                messagebox.showerror("Удаление", str(exc), parent=self.master)
                return
            reload_list()

        ttk.Button(btns, text="Удалить", command=delete_selected).pack(side="left", padx=12)

        reload_list()
        return frame

    def _reload_tree(
        self,
        tree: ttk.Treeview,
        rows: list[Mapping[str, Any]] | None,
        row_fn: Callable[[Mapping[str, Any]], tuple[Any, ...]],
    ) -> None:
        for child in tree.get_children():
            tree.delete(child)
        if not isinstance(rows, list):
            return
        for rec in rows:
            iid = str(rec["id"]) if isinstance(rec, Mapping) else str(rec.get("id"))
            tree.insert("", "end", iid=iid, values=row_fn(rec))

    def _build_deals_tab(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent)
        search_row = ttk.Frame(frame)
        search_row.pack(fill="x")
        dq = tk.StringVar()
        ttk.Entry(search_row, textvariable=dq, width=32).pack(side="left")

        def deal_search() -> None:
            t = dq.get().strip()
            if len(t) < 1:
                messagebox.showwarning("Поиск", "Минимум 1 символ.", parent=self.master)
                return
            self._run_async(
                lambda: self.client.request("GET", "/deals/search", query={"q": t}),
                lambda rows: fill_deals(rows),
            )

        ttk.Button(search_row, text="Поиск", command=deal_search).pack(side="left", padx=4)

        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True, pady=6)
        cols = ("id", "title", "amount", "status", "client_id", "desc_short")
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        headings = ["ID", "Заголовок", "Сумма", "Статус", "Клиент ID", "Описание"]
        widths = [40, 200, 80, 100, 80, 220]
        for c, h, w in zip(cols, headings, widths, strict=True):
            tree.heading(c, text=h)
            tree.column(c, width=w, anchor="w" if c != "amount" else "center")
        tree.pack(side="left", fill="both", expand=True)

        ys = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")

        def fill_deals(rows: list[Mapping[str, Any]] | Any) -> None:
            self._reload_tree(tree, rows, lambda r: (
                r["id"],
                _truncate(r.get("title")),
                r.get("amount"),
                r.get("status"),
                r.get("client_id") or "",
                _truncate(r.get("description"), 72),
            ))

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=4)

        def reload_deals() -> None:
            self._run_async(
                lambda: self.client.request("GET", "/deals"),
                lambda rows: fill_deals(rows),
            )

        statuses = ("new", "in_progress", "won", "lost", "on_hold")

        def open_deal(edit: str | None) -> None:
            dlg = tk.Toplevel(self.master)
            dlg.title("Сделка — редактирование" if edit else "Новая сделка")
            dlg.transient(self.master)
            dlg.grab_set()
            pad = ttk.Frame(dlg, padding=10)
            pad.pack(fill="both", expand=True)
            tv = tk.StringVar()
            av = tk.StringVar(value="0")
            cv_var = tk.StringVar()
            st = ttk.Combobox(pad, values=statuses, state="readonly", width=42)
            st.set(statuses[0])

            txt = tk.Text(pad, width=50, height=5, wrap="word")

            r = 0

            def g_row(label: str, w: tk.Widget) -> None:
                nonlocal r
                ttk.Label(pad, text=label).grid(row=r, column=0, sticky="e", pady=2)
                w.grid(row=r, column=1, sticky="ew", pady=2)
                r += 1

            g_row("Заголовок *", ttk.Entry(pad, textvariable=tv, width=42))
            g_row("Сумма", ttk.Entry(pad, textvariable=av, width=42))
            g_row("Статус", st)
            g_row("ID клиента (пусто = нет)", ttk.Entry(pad, textvariable=cv_var, width=42))
            g_row("Описание", txt)
            pad.columnconfigure(1, weight=1)

            if edit is not None:
                self._run_async(
                    lambda: self.client.request("GET", f"/deals/{edit}"),
                    lambda payload: (
                        tv.set(str(payload.get("title") or "")),
                        txt.delete("1.0", "end"),
                        txt.insert("1.0", str(payload.get("description") or "")),
                        av.set(str(payload.get("amount") if payload.get("amount") is not None else 0)),
                        st.set(payload.get("status") or statuses[0]),
                        cv_var.set("" if payload.get("client_id") is None else str(payload["client_id"])),
                    ),
                )

            def save() -> None:
                tit = tv.get().strip()
                if not tit:
                    messagebox.showerror("Сделка", "Укажите заголовок.", parent=dlg)
                    return

                cid_raw = cv_var.get().strip()
                client_id: Any = None if cid_raw == "" else int(cid_raw)

                try:
                    amount = float(av.get().strip().replace(",", "."))
                except ValueError:
                    messagebox.showerror("Сделка", "Сумма должна быть числом.", parent=dlg)
                    return

                body: dict[str, Any] = {
                    "title": tit,
                    "description": txt.get("1.0", "end").strip() or None,
                    "amount": amount,
                    "status": st.get(),
                    "client_id": client_id,
                }
                try:
                    if edit:
                        self.client.request("PATCH", f"/deals/{edit}", body=body)
                    else:
                        self.client.request("POST", "/deals", body=body)
                except RuntimeError as exc:
                    messagebox.showerror("Сделка", str(exc), parent=dlg)
                    return
                dlg.destroy()
                reload_deals()

            def link_quick() -> None:
                if edit is None:
                    messagebox.showinfo("Связь", "Сначала сохраните сделку.", parent=dlg)
                    return
                cid_raw = cv_var.get().strip()
                client_id: Any = None if cid_raw == "" else int(cid_raw)
                try:
                    self.client.request(
                        "PATCH",
                        f"/deals/{edit}/link-client",
                        body={"client_id": client_id},
                    )
                except RuntimeError as exc:
                    messagebox.showerror("Связь", str(exc), parent=dlg)
                    return
                messagebox.showinfo("Связь", "Клиент привязан.", parent=dlg)
                reload_deals()

            bar = ttk.Frame(dlg, padding=(10, 0, 10, 10))
            bar.pack(fill="x")
            ttk.Button(bar, text="Сохранить", command=save).pack(side="right", padx=4)
            if edit:
                ttk.Button(bar, text="Только привязать клиента", command=link_quick).pack(side="right", padx=4)

        ttk.Button(btns, text="Обновить", command=reload_deals).pack(side="left", padx=2)
        ttk.Button(
            btns,
            text="Выгрузить отчёт",
            command=lambda: self._export_tree_report(tree, "Сделки"),
        ).pack(side="left", padx=(14, 2))
        ttk.Button(btns, text="Новая", command=lambda: open_deal(None)).pack(side="left", padx=2)
        ttk.Button(btns, text="Изменить", command=lambda: open_deal(self._pick_tree_selection(tree))).pack(
            side="left", padx=2,
        )

        def delete_deal() -> None:
            did = self._pick_tree_selection(tree)
            if did is None:
                return
            if not messagebox.askyesno("Удалить", "Удалить сделку?", parent=self.master):
                return
            try:
                self.client.request("DELETE", f"/deals/{did}")
            except RuntimeError as exc:
                messagebox.showerror("Удаление", str(exc), parent=self.master)
                return
            reload_deals()

        ttk.Button(btns, text="Удалить", command=delete_deal).pack(side="left", padx=12)
        reload_deals()
        return frame

    def _build_orders_tab(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent)
        search_row = ttk.Frame(frame)
        search_row.pack(fill="x")
        oq = tk.StringVar()
        ttk.Entry(search_row, textvariable=oq, width=32).pack(side="left")

        def order_search() -> None:
            t = oq.get().strip()
            if len(t) < 1:
                messagebox.showwarning("Поиск", "Минимум 1 символ.", parent=self.master)
                return
            self._run_async(
                lambda: self.client.request("GET", "/orders/search", query={"q": t}),
                lambda rows: fill_orders(rows),
            )

        ttk.Button(search_row, text="Поиск", command=order_search).pack(side="left", padx=4)

        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True, pady=6)
        cols = ("id", "order_number", "total", "status", "client_id", "deal_id", "notes")
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        for c, h, w in zip(
            cols,
            ["ID", "№ заказа", "Сумма", "Статус", "Клиент", "Сделка", "Заметки"],
            [40, 120, 80, 100, 70, 70, 200],
            strict=True,
        ):
            tree.heading(c, text=h)
            tree.column(c, width=w)
        tree.pack(side="left", fill="both", expand=True)
        ys = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")

        def fill_orders(rows: list[Mapping[str, Any]] | Any) -> None:
            self._reload_tree(tree, rows, lambda r: (
                r["id"],
                r.get("order_number"),
                r.get("total_amount"),
                r.get("status"),
                r.get("client_id") or "",
                r.get("deal_id") or "",
                _truncate(r.get("notes"), 36),
            ))

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=4)

        def reload_orders() -> None:
            self._run_async(lambda: self.client.request("GET", "/orders"), lambda rows: fill_orders(rows))

        o_status = ("new", "processing", "completed", "cancelled")

        def open_order(edit: str | None) -> None:
            dlg = tk.Toplevel(self.master)
            dlg.title("Заказ — редактирование" if edit else "Новый заказ")
            dlg.transient(self.master)
            dlg.grab_set()
            pad = ttk.Frame(dlg, padding=10)
            pad.pack(fill="both", expand=True)
            num_var = tk.StringVar()
            tot_var = tk.StringVar(value="0")
            st_combo = ttk.Combobox(pad, values=o_status, state="readonly", width=40)
            st_combo.set(o_status[0])
            cid_var = tk.StringVar()
            did_var = tk.StringVar()
            notes_txt = tk.Text(pad, width=46, height=4, wrap="word")
            rr = 0

            def o_row(label: str, widget: tk.Widget) -> None:
                nonlocal rr
                ttk.Label(pad, text=label).grid(row=rr, column=0, sticky="e", pady=2)
                widget.grid(row=rr, column=1, sticky="ew", pady=2)
                rr += 1

            o_row("Номер заказа *", ttk.Entry(pad, textvariable=num_var, width=40))
            o_row("Сумма", ttk.Entry(pad, textvariable=tot_var, width=40))
            o_row("Статус", st_combo)
            o_row("ID клиента (пусто = нет)", ttk.Entry(pad, textvariable=cid_var, width=40))
            o_row("ID сделки (пусто = нет)", ttk.Entry(pad, textvariable=did_var, width=40))
            o_row("Заметки", notes_txt)
            pad.columnconfigure(1, weight=1)

            if edit is not None:

                self._run_async(
                    lambda: self.client.request("GET", f"/orders/{edit}"),
                    lambda p: (
                        num_var.set(str(p.get("order_number") or "")),
                        tot_var.set(str(p.get("total_amount") if p.get("total_amount") is not None else 0)),
                        st_combo.set(p.get("status") or o_status[0]),
                        cid_var.set("" if p.get("client_id") is None else str(p["client_id"])),
                        did_var.set("" if p.get("deal_id") is None else str(p["deal_id"])),
                        notes_txt.delete("1.0", "end"),
                        notes_txt.insert("1.0", str(p.get("notes") or "")),
                    ),
                )

            def save() -> None:
                num = num_var.get().strip()
                if not num:
                    messagebox.showerror("Заказ", "Укажите номер заказа.", parent=dlg)
                    return
                try:
                    ta = float(tot_var.get().strip().replace(",", "."))
                except ValueError:
                    messagebox.showerror("Заказ", "Сумма должна быть числом.", parent=dlg)
                    return
                c_raw, d_raw = cid_var.get().strip(), did_var.get().strip()
                body: dict[str, Any] = {
                    "order_number": num,
                    "total_amount": ta,
                    "status": st_combo.get(),
                    "client_id": None if c_raw == "" else int(c_raw),
                    "deal_id": None if d_raw == "" else int(d_raw),
                    "notes": notes_txt.get("1.0", "end").strip() or None,
                }
                try:
                    if edit:
                        self.client.request("PATCH", f"/orders/{edit}", body=body)
                    else:
                        self.client.request("POST", "/orders", body=body)
                except RuntimeError as exc:
                    messagebox.showerror("Заказ", str(exc), parent=dlg)
                    return
                dlg.destroy()
                reload_orders()

            ttk.Frame(dlg, padding=(10, 0, 10, 10)).pack(fill="x")
            ttk.Button(dlg, text="Сохранить", command=save).pack(side="right", padx=16, pady=(0, 12))

        ttk.Button(btns, text="Обновить", command=reload_orders).pack(side="left", padx=2)
        ttk.Button(
            btns,
            text="Выгрузить отчёт",
            command=lambda: self._export_tree_report(tree, "Заказы"),
        ).pack(side="left", padx=(14, 2))
        ttk.Button(btns, text="Новый", command=lambda: open_order(None)).pack(side="left", padx=2)
        ttk.Button(btns, text="Изменить", command=lambda: open_order(self._pick_tree_selection(tree))).pack(
            side="left", padx=2,
        )

        def delete_order() -> None:
            oid = self._pick_tree_selection(tree)
            if oid is None:
                return
            if not messagebox.askyesno("Удалить", "Удалить заказ?", parent=self.master):
                return
            try:
                self.client.request("DELETE", f"/orders/{oid}")
            except RuntimeError as exc:
                messagebox.showerror("Удаление", str(exc), parent=self.master)
                return
            reload_orders()

        ttk.Button(btns, text="Удалить", command=delete_order).pack(side="left", padx=12)

        reload_orders()
        return frame

    def _build_tasks_tab(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent)
        filt = ttk.Frame(frame)
        filt.pack(fill="x")
        ttk.Label(filt, text="Фильтр выполнено:").pack(side="left")
        done_combo = ttk.Combobox(filt, values=("все", "да", "нет"), state="readonly", width=8)
        done_combo.set("все")
        done_combo.pack(side="left", padx=(4, 16))
        tq = tk.StringVar()
        ttk.Entry(filt, textvariable=tq, width=26).pack(side="left")

        tree_frame = ttk.Frame(frame)
        tree_frame.pack(fill="both", expand=True, pady=6)
        cols = ("id", "title", "done", "due", "pri", "cl", "dl", "desc")
        tree = ttk.Treeview(tree_frame, columns=cols, show="headings", selectmode="browse")
        lbls = ["ID", "Заголовок", "Готово", "Срок", "Приор.", "Клиент", "Сделка", "Описание"]
        wds = [40, 180, 60, 100, 60, 60, 55, 200]
        for c, lab, ww in zip(cols, lbls, wds, strict=True):
            tree.heading(c, text=lab)
            tree.column(c, width=ww)

        tree.pack(side="left", fill="both", expand=True)

        ys = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")

        def fill_tasks(rows: Any) -> None:
            self._reload_tree(tree, rows, lambda r: (
                r["id"],
                _truncate(r.get("title")),
                "да" if r.get("is_done") else "нет",
                r.get("due_date") or "",
                r.get("priority"),
                r.get("client_id") or "",
                r.get("deal_id") or "",
                _truncate(r.get("description"), 40),
            ))

        def reload_tasks() -> None:
            val = done_combo.get()
            qparam: dict[str, Any]
            if val == "да":
                qparam = {"done_only": True}
            elif val == "нет":
                qparam = {"done_only": False}
            else:
                qparam = {}
            self._run_async(
                lambda: self.client.request("GET", "/tasks", query=qparam),
                lambda rows: fill_tasks(rows),
            )

        done_combo.bind("<<ComboboxSelected>>", lambda e: reload_tasks())

        def task_search() -> None:
            text = tq.get().strip()
            if len(text) < 1:
                messagebox.showwarning("Поиск", "Минимум 1 символ.", parent=self.master)
                return
            self._run_async(
                lambda: self.client.request("GET", "/tasks/search", query={"q": text}),
                lambda rows: fill_tasks(rows),
            )

        ttk.Button(filt, text="Поиск", command=task_search).pack(side="left", padx=(4, 8))
        ttk.Button(filt, text="Обновить", command=reload_tasks).pack(side="left", padx=(8, 0))

        prio_vals = ("low", "normal", "high")

        def open_task(edit: str | None) -> None:
            dlg = tk.Toplevel(self.master)
            dlg.title("Задача — редактирование" if edit else "Новая задача")
            dlg.transient(self.master)
            dlg.grab_set()
            pad = ttk.Frame(dlg, padding=10)
            pad.pack(fill="both", expand=True)

            tt = tk.StringVar()
            dv = tk.StringVar()
            pr = ttk.Combobox(pad, values=prio_vals, state="readonly", width=44)
            pr.set(prio_vals[1])
            done_chk = tk.BooleanVar(value=False)
            cid_var = tk.StringVar()
            did_var = tk.StringVar()

            descr = tk.Text(pad, width=50, height=5, wrap="word")
            tr = 0

            def t_row(label: str, widget: tk.Widget) -> None:
                nonlocal tr
                ttk.Label(pad, text=label).grid(row=tr, column=0, sticky="e", pady=2)
                widget.grid(row=tr, column=1, sticky="ew", pady=2)
                tr += 1

            t_row("Заголовок *", ttk.Entry(pad, textvariable=tt, width=44))
            t_row("Срок (ISO / текст)", ttk.Entry(pad, textvariable=dv, width=44))
            t_row("Приоритет", pr)
            t_row("Готово", ttk.Checkbutton(pad, variable=done_chk))

            cid_e = ttk.Entry(pad, textvariable=cid_var, width=44)
            did_e = ttk.Entry(pad, textvariable=did_var, width=44)
            t_row("ID клиента (пусто = нет)", cid_e)
            t_row("ID сделки (пусто = нет)", did_e)
            t_row("Описание", descr)
            pad.columnconfigure(1, weight=1)

            if edit:

                self._run_async(
                    lambda: self.client.request("GET", f"/tasks/{edit}"),
                    lambda r: (
                        tt.set(str(r.get("title") or "")),
                        dv.set(str(r.get("due_date") or "")),
                        pr.set(r.get("priority") or prio_vals[1]),
                        done_chk.set(bool(r.get("is_done"))),
                        cid_var.set("" if r.get("client_id") is None else str(r["client_id"])),
                        did_var.set("" if r.get("deal_id") is None else str(r["deal_id"])),
                        descr.delete("1.0", "end"),
                        descr.insert("1.0", str(r.get("description") or "")),
                    ),
                )

            def save() -> None:
                headline = tt.get().strip()
                if not headline:
                    messagebox.showerror("Задача", "Укажите заголовок.", parent=dlg)
                    return

                cc, dd = cid_var.get().strip(), did_var.get().strip()
                body = {
                    "title": headline,
                    "description": descr.get("1.0", "end").strip() or None,
                    "due_date": dv.get().strip() or None,
                    "is_done": done_chk.get(),
                    "priority": pr.get(),
                    "client_id": None if cc == "" else int(cc),
                    "deal_id": None if dd == "" else int(dd),
                }
                try:
                    if edit:
                        self.client.request("PATCH", f"/tasks/{edit}", body=body)
                    else:
                        self.client.request("POST", "/tasks", body=body)
                except RuntimeError as exc:
                    messagebox.showerror("Задача", str(exc), parent=dlg)
                    return
                dlg.destroy()
                reload_tasks()

            def toggle_done_quick() -> None:
                tid = edit
                if tid is None:
                    return
                new_state = not done_chk.get()
                try:
                    self.client.request("PATCH", f"/tasks/{tid}/done", body={"is_done": new_state})
                except RuntimeError as exc:
                    messagebox.showerror("Статус", str(exc), parent=dlg)
                    return
                done_chk.set(new_state)
                reload_tasks()

            bb = ttk.Frame(dlg, padding=(10, 0, 10, 10))
            bb.pack(fill="x")
            ttk.Button(bb, text="Сохранить", command=save).pack(side="right", padx=4)
            if edit:
                ttk.Button(bb, text="Переключить «готово»", command=toggle_done_quick).pack(side="right", padx=4)

        btns = ttk.Frame(frame)
        btns.pack(fill="x", pady=4)
        ttk.Button(
            btns,
            text="Выгрузить отчёт",
            command=lambda: self._export_tree_report(tree, "Задачи"),
        ).pack(side="left", padx=2)
        ttk.Button(btns, text="Новая", command=lambda: open_task(None)).pack(side="left", padx=(14, 2))
        ttk.Button(btns, text="Изменить", command=lambda: open_task(self._pick_tree_selection(tree))).pack(
            side="left", padx=2,
        )

        def delete_task() -> None:
            tid = self._pick_tree_selection(tree)
            if tid is None:
                return
            if not messagebox.askyesno("Удалить", "Удалить задачу?", parent=self.master):
                return
            try:
                self.client.request("DELETE", f"/tasks/{tid}")
            except RuntimeError as exc:
                messagebox.showerror("Удаление", str(exc), parent=self.master)
                return
            reload_tasks()

        ttk.Button(btns, text="Удалить", command=delete_task).pack(side="left", padx=12)

        reload_tasks()
        return frame


def main() -> None:
    root = tk.Tk()
    style = ttk.Style()
    if "vista" in style.theme_names():
        style.theme_use("vista")
    base = os.getenv("CRM_API_BASE", "http://127.0.0.1:8000").strip()
    client = RestClient(base)
    CrmTkApp(root, client)
    root.mainloop()


if __name__ == "__main__":
    main()

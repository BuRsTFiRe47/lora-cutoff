"""PySide6 GUI — shared Breeze-Dark look (same as LoRA Librarian / Preview Smith)."""
from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import __version__, config, core, style
from .breeze import Check, PathField, apply_app_identity
from .i18n import t
from .widgets import DateEdit, SegGroup

PRESETS = (7, 30, 90, 180, 365)
MAX_ROWS = 5000
HISTORY_MAX = 12


def human_size(n: int) -> str:
    size = float(n)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{n} B"


class Worker(QThread):
    """Runs fn(progress, cancel) off the UI thread."""

    progress = Signal(int)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn
        self.cancelled = False

    def run(self):
        try:
            result = self._fn(self.progress.emit, lambda: self.cancelled)
        except Exception as exc:  # noqa: BLE001 - shown to the user
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        else:
            self.done.emit(result)


def action_button() -> QPushButton:
    b = QPushButton()
    b.setProperty("role", "action")
    b.setCursor(Qt.PointingHandCursor)
    return b


def plain_button() -> QPushButton:
    b = QPushButton()
    b.setCursor(Qt.PointingHandCursor)
    return b


def muted_label() -> QLabel:
    lbl = QLabel()
    lbl.setObjectName("muted")
    lbl.setWordWrap(True)
    return lbl


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = config.load()
        self.lang = self.cfg["lang"] if self.cfg["lang"] in ("tr", "en") else "tr"
        self.theme = self.cfg["theme"] if self.cfg["theme"] in ("dark", "light") else "dark"
        self._busy = False
        self._cancelled = False
        self._threads: list[Worker] = []
        self._worker: Worker | None = None
        self._status = ("status_ready", {})
        self._truncated = 0
        self._built = False
        self._page = 0

        self.apply_theme()
        self._build()
        self._load_cfg()
        self._built = True
        self.retranslate()
        self.resize(1060, 940)
        if config.MIGRATED:
            self._log("settings_moved", path=str(config.config_path()))

    # ------------------------------------------------------------------ build
    def _card(self):
        frame = QFrame()
        frame.setObjectName("card")
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        title = QLabel()
        title.setObjectName("bold")
        lay.addWidget(title)
        return frame, lay, title

    def _build(self):
        central = QWidget()
        central.setObjectName("root")
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- header
        header = QFrame()
        header.setObjectName("header")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 10, 18, 10)
        hl.setSpacing(10)
        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("title")
        self.version_lbl = QLabel(f"v{__version__}")
        self.version_lbl.setObjectName("version")
        hl.addWidget(self.title_lbl)
        hl.addWidget(self.version_lbl, 0, Qt.AlignBottom)
        hl.addStretch(1)
        self.lang_seg = SegGroup(2)
        self.lang_seg.setLabels(["TR", "EN"])
        self.lang_seg.changed.connect(lambda i: self.set_lang(("tr", "en")[i]))
        self.theme_seg = SegGroup(2)
        self.theme_seg.changed.connect(lambda i: self.set_theme(("dark", "light")[i]))
        hl.addWidget(self.lang_seg)
        hl.addSpacing(8)
        hl.addWidget(self.theme_seg)
        outer.addWidget(header)

        # ---- body: sidebar tabs | pages
        body = QHBoxLayout()
        body.setSpacing(0)
        side = QWidget()
        side.setFixedWidth(180)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 10, 0, 10)
        sl.setSpacing(0)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_btns = []
        for i in range(2):
            b = QPushButton()
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            self.nav_group.addButton(b, i)
            sl.addWidget(b)
            self.nav_btns.append(b)
        sl.addStretch(1)
        self.nav_group.idClicked.connect(self.set_page)
        vline = QFrame()
        vline.setObjectName("vline")

        right = QWidget()
        rl = QVBoxLayout(right)
        rl.setContentsMargins(18, 14, 18, 14)
        rl.setSpacing(10)
        # Pages sit directly in the layout and are shown/hidden per tab, so the
        # visible page alone decides the height and the table takes the rest.
        self.pages = [self._page_date(), self._page_manual()]
        for page in self.pages:
            rl.addWidget(page)
        self._build_bottom(rl)

        body.addWidget(side)
        body.addWidget(vline)
        body.addWidget(right, 1)
        outer.addLayout(body, 1)

    def _page_date(self):
        page = QWidget()
        page.setObjectName("page")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        # folder
        card, cv, self.folder_title = self._card()
        self.path_field = PathField(
            self.cfg["folder"], lambda _s: None,
            lambda: self.cfg["history"], self._remember, self._forget,
            "", "", "", "",
        )
        self.recursive_cb = Check()
        cv.addWidget(self.path_field)
        cv.addWidget(self.recursive_cb)
        v.addWidget(card)

        # date
        card, dv, self.date_title = self._card()
        row = QHBoxLayout()
        row.setSpacing(8)
        self.date_edit = DateEdit()
        self.date_edit.setFixedWidth(150)
        row.addWidget(self.date_edit)
        self.preset_btns = []
        for n in PRESETS:
            b = plain_button()
            b.clicked.connect(lambda _=False, n=n: self.set_preset(n))
            self.preset_btns.append((n, b))
            row.addWidget(b)
        row.addStretch(1)
        dv.addLayout(row)
        brow = QHBoxLayout()
        brow.setSpacing(10)
        self.basis_lbl = QLabel()
        self.basis_lbl.setObjectName("muted")
        self.basis_seg = SegGroup(3)
        brow.addWidget(self.basis_lbl)
        brow.addWidget(self.basis_seg)
        brow.addStretch(1)
        dv.addLayout(brow)
        self.date_hint = muted_label()
        dv.addWidget(self.date_hint)
        v.addWidget(card)

        # exceptions
        card, ev, self.exc_title = self._card()
        erow = QHBoxLayout()
        erow.setSpacing(8)
        self.exc_edit = QLineEdit()
        self.exc_edit.returnPressed.connect(self.add_exception_text)
        self.exc_add_btn = plain_button()
        self.exc_add_btn.clicked.connect(self.add_exception_text)
        erow.addWidget(self.exc_edit, 1)
        erow.addWidget(self.exc_add_btn)
        ev.addLayout(erow)
        self.exc_list = QListWidget()
        self.exc_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.exc_list.setFixedHeight(76)
        ev.addWidget(self.exc_list)
        erow2 = QHBoxLayout()
        erow2.setSpacing(8)
        self.exc_folder_btn = plain_button()
        self.exc_folder_btn.clicked.connect(self.add_exception_folder)
        self.exc_file_btn = plain_button()
        self.exc_file_btn.clicked.connect(self.add_exception_file)
        self.exc_rm_btn = plain_button()
        self.exc_rm_btn.clicked.connect(self.remove_exception)
        erow2.addWidget(self.exc_folder_btn)
        erow2.addWidget(self.exc_file_btn)
        erow2.addWidget(self.exc_rm_btn)
        erow2.addStretch(1)
        ev.addLayout(erow2)
        self.exc_hint = muted_label()
        ev.addWidget(self.exc_hint)
        v.addWidget(card)

        # actions
        arow = QHBoxLayout()
        arow.setSpacing(8)
        self.preview_btn = plain_button()
        self.preview_btn.clicked.connect(lambda: self.start_scan(apply=False))
        self.enable_btn = plain_button()
        self.enable_btn.clicked.connect(self.start_enable)
        self.disable_btn = action_button()
        self.disable_btn.clicked.connect(lambda: self.start_scan(apply=True))
        arow.addWidget(self.preview_btn)
        arow.addWidget(self.enable_btn)
        arow.addStretch(1)
        arow.addWidget(self.disable_btn)
        v.addLayout(arow)
        return page

    def _page_manual(self):
        page = QWidget()
        page.setObjectName("page")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(10)

        card, mv, self.manual_title = self._card()
        mrow = QHBoxLayout()
        self.mode_seg = SegGroup(2)
        mrow.addWidget(self.mode_seg)
        mrow.addStretch(1)
        mv.addLayout(mrow)
        self.mode_desc = muted_label()
        mv.addWidget(self.mode_desc)
        brow = QHBoxLayout()
        brow.setSpacing(8)
        self.man_folder_btn = action_button()
        self.man_folder_btn.clicked.connect(lambda: self.start_manual("folder"))
        self.man_files_btn = action_button()
        self.man_files_btn.clicked.connect(lambda: self.start_manual("files"))
        brow.addWidget(self.man_folder_btn)
        brow.addWidget(self.man_files_btn)
        brow.addStretch(1)
        mv.addLayout(brow)
        self.mode_seg.changed.connect(lambda _i: self._render_mode())
        v.addWidget(card)
        v.addStretch(1)
        return page

    def _build_bottom(self, rl):
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setRange(0, 1)
        rl.addWidget(self.progress_bar)

        srow = QHBoxLayout()
        srow.setSpacing(10)
        self.status_lbl = QLabel()
        self.status_lbl.setObjectName("status")
        self.status_lbl.setWordWrap(True)
        self.confirm_cb = Check()
        self.cancel_btn = plain_button()
        self.cancel_btn.setObjectName("cancel")
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.hide()
        srow.addWidget(self.status_lbl, 1)
        srow.addWidget(self.cancel_btn)
        srow.addWidget(self.confirm_cb)
        rl.addLayout(srow)
        self.refresh_lbl = muted_label()
        rl.addWidget(self.refresh_lbl)

        self.table = QTableWidget(0, 3)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        hh.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hh.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.setMinimumHeight(120)
        rl.addWidget(self.table, 1)
        self.note_lbl = muted_label()
        rl.addWidget(self.note_lbl)

        self.log = QPlainTextEdit()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        self.log.setFixedHeight(84)
        rl.addWidget(self.log)

    # ---------------------------------------------------------- config / i18n
    def _load_cfg(self):
        c = self.cfg
        self.recursive_cb.setChecked(bool(c["recursive"]))
        self.confirm_cb.setChecked(bool(c["confirm"]))
        try:
            d = dt.date.fromisoformat(c["cutoff"]) if c["cutoff"] else None
        except (TypeError, ValueError):
            d = None
        d = d or (dt.date.today() - dt.timedelta(days=30))
        self.date_edit.setDate(QDate(d.year, d.month, d.day))
        basis = c["basis"] if c["basis"] in core.BASES else core.BASIS_NEWEST
        self.basis_seg.setIndex(core.BASES.index(basis))
        for e in c["exceptions"]:
            if isinstance(e, str) and e.strip():
                self.exc_list.addItem(e.strip())
        self.lang_seg.setIndex(0 if self.lang == "tr" else 1)
        self.theme_seg.setIndex(0 if self.theme == "dark" else 1)
        self.mode_seg.setIndex(0)
        self.set_page(c["page"])

    def _collect_cfg(self):
        d = self.date_edit.date()
        self.cfg.update(
            folder=self.folder(),
            cutoff=dt.date(d.year(), d.month(), d.day()).isoformat(),
            basis=self.basis(),
            recursive=self.recursive_cb.isChecked(),
            exceptions=self.exceptions(),
            confirm=self.confirm_cb.isChecked(),
            lang=self.lang,
            theme=self.theme,
            page=self._page,
        )

    def tr_(self, key, **kw):
        return t(self.lang, key, **kw)

    def retranslate(self):
        if not self._built:
            return
        T = self.tr_
        self.setWindowTitle(f"{T('app_title')} v{__version__}")
        self.title_lbl.setText(T("app_title"))
        self.nav_btns[0].setText(T("nav_date"))
        self.nav_btns[1].setText(T("nav_manual"))
        self.theme_seg.setLabels([T("theme_dark"), T("theme_light")])

        self.folder_title.setText(T("grp_folder"))
        pf = self.path_field
        pf.browse.setText(T("browse"))
        pf.edit.arrow.setToolTip(T("hist_tip"))
        pf.edit.setPlaceholderText(T("folder_ph"))
        pf._empty_text = T("hist_empty")
        pf._dialog_title = T("grp_folder")
        self.recursive_cb.setText(T("recursive"))
        self.recursive_cb.updateGeometry()

        self.date_title.setText(T("grp_date"))
        for n, b in self.preset_btns:
            b.setText(T("preset_days", n=n))
        self.basis_lbl.setText(T("basis_label"))
        self.basis_seg.setLabels([T("basis_newest"), T("basis_created"), T("basis_modified")])
        self.date_hint.setText(T("date_hint"))

        self.exc_title.setText(T("grp_exc"))
        self.exc_edit.setPlaceholderText(T("exc_ph"))
        self.exc_add_btn.setText(T("exc_add"))
        self.exc_folder_btn.setText(T("exc_add_folder"))
        self.exc_file_btn.setText(T("exc_add_file"))
        self.exc_rm_btn.setText(T("exc_remove"))
        self.exc_hint.setText(T("exc_hint"))

        self.preview_btn.setText(T("btn_preview"))
        self.disable_btn.setText(T("btn_disable"))
        self.enable_btn.setText(T("btn_enable_all"))
        self.cancel_btn.setText(T("btn_cancel"))
        self.confirm_cb.setText(T("confirm_cb"))
        self.confirm_cb.updateGeometry()

        self.manual_title.setText(T("grp_manual"))
        self.mode_seg.setLabels([T("mode_disable"), T("mode_enable")])
        self.man_folder_btn.setText(T("man_pick_folder"))
        self.man_files_btn.setText(T("man_pick_files"))
        self._render_mode()

        self.refresh_lbl.setText(T("hint_refresh"))
        self.table.setHorizontalHeaderLabels([T("col_file"), T("col_date"), T("col_size")])
        self._render_status()
        self._render_note()

    def _render_mode(self):
        self.mode_desc.setText(
            self.tr_("mode_dis_desc" if self.mode() == core.MODE_DISABLE else "mode_en_desc")
        )

    def set_lang(self, lang):
        self.lang = lang
        self.retranslate()

    def set_theme(self, name):
        self.theme = name
        self.apply_theme()

    def apply_theme(self):
        app = QApplication.instance()
        qss = style.full_qss(self.theme)       # selects the breeze palette first
        app.setPalette(style.make_palette())
        app.setStyleSheet(qss)
        if self._built:
            for w in self.findChildren(QWidget):
                w.update()

    def set_page(self, idx: int):
        idx = 1 if idx == 1 else 0
        self._page = idx
        self.nav_btns[idx].setChecked(True)
        for i, page in enumerate(self.pages):
            page.setVisible(i == idx)

    # ------------------------------------------------------------- accessors
    def folder(self) -> str:
        return self.path_field.text().strip().strip('"')

    def basis(self) -> str:
        idx = self.basis_seg.index()
        return core.BASES[idx] if 0 <= idx < len(core.BASES) else core.BASIS_NEWEST

    def mode(self) -> str:
        return core.MODE_ENABLE if self.mode_seg.index() == 1 else core.MODE_DISABLE

    def cutoff_ts(self) -> float:
        d = self.date_edit.date()
        return core.cutoff_from_date(dt.date(d.year(), d.month(), d.day()))

    def exceptions(self) -> list:
        return [self.exc_list.item(i).text() for i in range(self.exc_list.count())]

    # ---------------------------------------------------------------- history
    def _remember(self, path: str):
        hist = [h for h in self.cfg["history"] if h != path]
        hist.insert(0, path)
        self.cfg["history"] = hist[:HISTORY_MAX]

    def _forget(self, path: str):
        self.cfg["history"] = [h for h in self.cfg["history"] if h != path]

    # --------------------------------------------------------------- status
    def _set_status(self, key, **kw):
        self._status = (key, kw)
        self._render_status()

    def _render_status(self):
        key, kw = self._status
        self.status_lbl.setText(self.tr_(key, **kw))

    def _render_note(self):
        self.note_lbl.setText(self.tr_("table_note", n=MAX_ROWS) if self._truncated else "")

    def _log(self, key, **kw):
        stamp = dt.datetime.now().strftime("%H:%M:%S")
        self.log.appendPlainText(f"[{stamp}] {self.tr_(key, **kw)}")

    def _error(self, key):
        QMessageBox.warning(self, self.tr_("title_error"), self.tr_(key))

    def _ask(self, text) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle(self.tr_("title_confirm"))
        box.setText(text)
        box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        box.setDefaultButton(QMessageBox.No)
        return box.exec() == QMessageBox.Yes

    def _valid_folder(self) -> str | None:
        root = self.folder()
        if not root or not Path(root).is_dir():
            self._error("err_folder")
            return None
        self._remember(root)
        return root

    # ----------------------------------------------------------------- date
    def set_preset(self, days: int):
        d = dt.date.today() - dt.timedelta(days=days)
        self.date_edit.setDate(QDate(d.year, d.month, d.day))

    # ------------------------------------------------------------ exceptions
    def _add_exception(self, text: str):
        text = text.strip()
        if not text:
            return
        if text.lower() not in {e.lower() for e in self.exceptions()}:
            self.exc_list.addItem(text)

    def add_exception_text(self):
        self._add_exception(self.exc_edit.text())
        self.exc_edit.clear()

    def _rel_to_root(self, path: str):
        root = self.folder()
        try:
            rel = Path(path).resolve().relative_to(Path(root).resolve())
        except ValueError:
            self._error("err_outside")
            return None
        return rel.as_posix()

    def add_exception_folder(self):
        root = self._valid_folder()
        if not root:
            return
        path = QFileDialog.getExistingDirectory(self, self.tr_("exc_add_folder"), root)
        if path:
            rel = self._rel_to_root(path)
            if rel:
                self._add_exception(rel)

    def add_exception_file(self):
        root = self._valid_folder()
        if not root:
            return
        path, _ = QFileDialog.getOpenFileName(self, self.tr_("exc_add_file"), root)
        if path:
            rel = self._rel_to_root(path)
            if rel:
                self._add_exception(rel)

    def remove_exception(self):
        for item in self.exc_list.selectedItems():
            self.exc_list.takeItem(self.exc_list.row(item))

    # --------------------------------------------------------------- workers
    def set_busy(self, busy: bool):
        self._busy = busy
        for w in (self.preview_btn, self.disable_btn, self.enable_btn,
                  self.man_folder_btn, self.man_files_btn, self.path_field.browse,
                  self.path_field.edit.arrow):
            w.setEnabled(not busy)
        self.cancel_btn.setVisible(busy)
        self.progress_bar.setRange(0, 0 if busy else 1)
        self.progress_bar.setValue(0)

    def cancel(self):
        if self._worker:
            self._worker.cancelled = True
            self._cancelled = True

    def _run(self, fn, on_done, progress_key):
        if self._busy:
            return
        self._cancelled = False
        self.set_busy(True)
        w = Worker(fn, self)
        self._worker = w
        self._threads.append(w)
        w.progress.connect(lambda n: self._set_status(progress_key, n=n))
        w.done.connect(lambda r: self._finish(on_done, r))
        w.failed.connect(self._fail)
        w.finished.connect(lambda w=w: self._reap(w))
        self._set_status(progress_key, n=0)
        w.start()

    def _reap(self, w):
        if w in self._threads:
            self._threads.remove(w)
        w.deleteLater()

    def _finish(self, on_done, result):
        self._worker = None
        self.set_busy(False)
        cancelled, self._cancelled = self._cancelled, False
        try:
            on_done(result, cancelled)
        except Exception:  # noqa: BLE001 - show it instead of failing silently
            import traceback
            self._fail(traceback.format_exc(limit=-6))

    def _fail(self, message):
        self._worker = None
        self.set_busy(False)
        self._set_status("status_ready")
        self.log.appendPlainText(f"[{dt.datetime.now():%H:%M:%S}] {message}")
        QMessageBox.warning(self, self.tr_("title_error"), message)

    # ------------------------------------------------------------------ scan
    def start_scan(self, apply: bool):
        root = self._valid_folder()
        if not root:
            return
        self._collect_cfg()
        cutoff, basis = self.cutoff_ts(), self.basis()
        recursive, exc = self.recursive_cb.isChecked(), self.exceptions()
        self._run(
            lambda p, c: core.scan(root, cutoff, basis, recursive, exc, p, c),
            lambda res, cancelled: self._after_scan(res, cancelled, apply),
            "status_scanning",
        )

    def _after_scan(self, res: core.ScanResult, cancelled: bool, apply: bool):
        self._fill_table(res.to_disable)
        if cancelled:
            self._set_status("status_cancelled")
            return self._log("status_cancelled")
        kw = dict(total=res.total, old=len(res.to_disable), new=res.kept_new,
                  exc=res.excepted, off=res.already_disabled)
        self._set_status("summary", **kw)
        self._log("summary", **kw)
        if not apply:
            return
        if not res.to_disable:
            return self._set_status("nothing_to_do")
        if self.confirm_cb.isChecked() and not self._ask(
            self.tr_("confirm_disable", n=len(res.to_disable))
        ):
            return
        items = res.to_disable
        self._run(lambda p, c: core.disable(items, p, c), self._after_disable, "status_working")

    def _after_disable(self, res: core.ApplyResult, cancelled: bool = False):
        self._report(res, cancelled, "status_disabled", "status_disabled_f")

    # ---------------------------------------------------------------- enable
    def start_enable(self):
        root = self._valid_folder()
        if not root:
            return
        if self.confirm_cb.isChecked() and not self._ask(self.tr_("confirm_enable")):
            return
        self._collect_cfg()
        recursive = self.recursive_cb.isChecked()
        self._run(
            lambda p, c: core.enable_all(root, recursive, p, c),
            self._after_enable,
            "status_working",
        )

    def _after_enable(self, res: core.ApplyResult, cancelled: bool = False):
        self._report(res, cancelled, "status_enabled", "status_enabled_f")

    def _report(self, res, cancelled, ok_key, fail_key):
        self._fill_table([])
        if cancelled:
            self._set_status("status_cancelled_n", n=res.done)
            self._log("status_cancelled_n", n=res.done)
        elif res.failed:
            self._set_status(fail_key, n=res.done, f=len(res.failed))
            self._log(fail_key, n=res.done, f=len(res.failed))
        else:
            self._set_status(ok_key, n=res.done)
            self._log(ok_key, n=res.done)
        if res.renamed:
            self._log("dup_note", n=len(res.renamed))
            stamp = f"[{dt.datetime.now():%H:%M:%S}] "
            for rel, new in res.renamed[:20]:
                self.log.appendPlainText(f"{stamp}  {rel}  →  {new}")
        if res.failed:
            self._show_failures(res)

    def _show_failures(self, res: core.ApplyResult):
        stamp = f"[{dt.datetime.now():%H:%M:%S}] "
        for rel, err in res.failed[:20]:
            self.log.appendPlainText(f"{stamp}{rel}: {err}")
        lines = [f"{rel}: {err}" for rel, err in res.failed[:10]]
        if len(res.failed) > 10:
            lines.append("…")
        QMessageBox.warning(
            self, self.tr_("failed_title"),
            self.tr_("failed_body", n=len(res.failed), list="\n".join(lines)),
        )

    # ---------------------------------------------------------------- manual
    def start_manual(self, kind: str, mode: str | None = None):
        mode = mode or self.mode()
        dis = mode == core.MODE_DISABLE
        start = self.folder() or str(Path.home())
        if kind == "folder":
            path = QFileDialog.getExistingDirectory(
                self, self.tr_("pick_folder_dis" if dis else "pick_folder_en"), start
            )
            paths = [path] if path else []
        else:
            paths, _ = QFileDialog.getOpenFileNames(
                self,
                self.tr_("pick_files_dis" if dis else "pick_files_en"),
                start,
                self.tr_("filter_models" if dis else "filter_disabled"),
            )
        if not paths:
            return
        self._collect_cfg()
        self._run(
            lambda p, c: core.collect(paths, mode, c),
            lambda items, cancelled: self._after_collect(items, cancelled, mode),
            "status_scanning",
        )

    def _after_collect(self, items, cancelled: bool, mode: str):
        dis = mode == core.MODE_DISABLE
        self._fill_table(items)
        if cancelled:
            self._set_status("status_cancelled")
            return self._log("status_cancelled")
        if not items:
            key = "nothing_to_do" if dis else "nothing_to_enable"
            self._set_status(key)
            return self._log(key)
        self._set_status("selection_found", n=len(items))
        self._log("selection_found", n=len(items))
        if self.confirm_cb.isChecked() and not self._ask(
            self.tr_("confirm_manual_disable" if dis else "confirm_manual_enable", n=len(items))
        ):
            return
        self._run(
            lambda p, c: (core.disable if dis else core.enable)(items, p, c),
            self._after_disable if dis else self._after_enable,
            "status_working",
        )

    # ----------------------------------------------------------------- table
    def _fill_table(self, items):
        shown = items[:MAX_ROWS]
        self._truncated = len(items) > MAX_ROWS
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(shown))
        for r, it in enumerate(shown):
            self.table.setItem(r, 0, QTableWidgetItem(it.rel))
            try:
                when = dt.datetime.fromtimestamp(it.timestamp).strftime("%Y-%m-%d %H:%M")
            except (OSError, OverflowError, ValueError):   # odd timestamps on Windows
                when = "?"
            self.table.setItem(r, 1, QTableWidgetItem(when))
            size = QTableWidgetItem(human_size(it.size))
            size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.table.setItem(r, 2, size)
        self.table.setUpdatesEnabled(True)
        self._render_note()

    # ----------------------------------------------------------------- close
    def closeEvent(self, event):
        self._collect_cfg()
        config.save(self.cfg)
        for w in list(self._threads):
            w.cancelled = True
            w.wait(5000)
        super().closeEvent(event)


def _install_excepthook():
    """Unexpected errors: show them and keep a copy in <config dir>/error.log."""
    import traceback

    def hook(etype, value, tb):
        text = "".join(traceback.format_exception(etype, value, tb))
        try:
            config.config_dir().mkdir(parents=True, exist_ok=True)
            with open(config.config_dir() / "error.log", "a", encoding="utf-8") as fh:
                fh.write(f"[{dt.datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}\n")
        except OSError:
            pass
        sys.__excepthook__(etype, value, tb)
        try:
            QMessageBox.critical(None, "LoRA Cutoff", text[-1500:])
        except Exception:  # noqa: BLE001
            pass

    sys.excepthook = hook


def run():
    _install_excepthook()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    apply_app_identity(app, "lora-cutoff", "LoRA Cutoff")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())

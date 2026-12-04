"""
Окно «Вышла новая версия»: номер версии, что нового (Markdown из релиза на GitHub),
кнопка «Установить» — установщик скачивается тут же, с прогрессом, потом Lucent
перезапускается уже новым (core/updater.py). Окно не модальное: пока идёт загрузка,
видео можно смотреть дальше.
"""

from PyQt6.QtCore import QUrl, Qt, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPalette, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                             QTextBrowser, QVBoxLayout)

from core import updater
from core.i18n import tr
from core.version import APP_VERSION, RELEASES_URL
from ui.glass import GlassPanel
from ui.glass_button import GlassLook
from ui.styles import T


def _size_mb(size: int) -> str:
    return tr("{} МБ").format(f"{size / 1048576:.1f}")


class UpdateDialog(QDialog):
    WIDTH, HEIGHT = 560, 520
    install_ready = pyqtSignal(str)  # путь к проверенному установщику — пора перезапускаться
    skipped = pyqtSignal(str)        # «Пропустить эту версию»

    def __init__(self, version: str, notes: str, page: str, setup_url: str,
                 setup_sha256: str = "", parent=None):
        super().__init__(parent)
        self.version = version
        self.page = page or RELEASES_URL
        self.setup_url = setup_url
        self.setup_sha256 = setup_sha256
        # Ставить можно только из собранной программы и если у релиза есть установщик
        self.can_install = bool(setup_url) and updater.can_install()
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle("Lucent")
        self.resize(self.WIDTH, self.HEIGHT)
        self.setMinimumSize(440, 360)
        self._drag_from = None

        self.downloader = updater.UpdateDownloader(self)
        self.downloader.progress.connect(self._on_progress)
        self.downloader.finished.connect(self._on_downloaded)
        self.downloader.failed.connect(self._on_failed)

        self.panel = GlassPanel(self, radius=26, tint_alpha=248)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.panel)
        layout = QVBoxLayout(self.panel)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.setSpacing(10)

        self.badge = QLabel(tr("Доступно обновление"))
        self.badge.setObjectName("badge")
        layout.addWidget(self.badge)
        self.title = QLabel(f"Lucent {version}")
        self.title.setObjectName("title")
        layout.addWidget(self.title)
        self.subtitle = QLabel(tr("Сейчас установлена версия {}").format(APP_VERSION))
        self.subtitle.setObjectName("sub")
        layout.addWidget(self.subtitle)
        layout.addSpacing(6)

        notes = (notes or "").strip()
        heading = QLabel(tr("Что нового"))
        heading.setObjectName("heading")
        heading.setVisible(not notes.startswith("#"))  # у описания свой заголовок — второй не нужен
        layout.addWidget(heading)
        self.notes = QTextBrowser()
        self.notes.setObjectName("notes")
        self.notes.setOpenExternalLinks(True)
        self.notes.setFrameShape(QTextBrowser.Shape.NoFrame)
        self._markdown = notes or tr("Описание этой версии — [на странице релиза]({}).").format(self.page)
        layout.addWidget(self.notes, 1)

        # Загрузка: полоска и подпись под ней (видны только во время установки)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(6)
        self.progress.setRange(0, 0)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = QLabel("")
        self.status.setObjectName("status")
        self.status.setWordWrap(True)
        self.status.hide()
        layout.addWidget(self.status)

        self.skip_button = QPushButton(tr("Пропустить эту версию"))
        self.skip_button.setObjectName("link")
        self.skip_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.skip_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.skip_button.clicked.connect(self._skip)

        self.later_button = QPushButton(tr("Позже"))
        self.later_button.setObjectName("plain")
        self.later_button.setFixedSize(130, 38)
        self.later_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.later_button.clicked.connect(self._later)
        GlassLook(self.later_button)

        self.install_button = QPushButton(tr("Установить") if self.can_install else tr("Скачать"))
        self.install_button.setObjectName("primary")
        self.install_button.setFixedSize(170, 38)
        self.install_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_button.setDefault(True)
        self.install_button.clicked.connect(self._install)
        GlassLook(self.install_button)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addWidget(self.skip_button)
        buttons.addStretch()
        buttons.addWidget(self.later_button)
        buttons.addWidget(self.install_button)
        layout.addSpacing(6)
        layout.addLayout(buttons)

        if self.can_install:
            hint = tr("Lucent перезапустится на несколько секунд и откроет видео с того же места.")
        else:
            hint = tr("Установщик откроется на странице релиза.")
        self.hint = QLabel(hint)
        self.hint.setObjectName("hint")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)

        self.apply_theme()

    def apply_theme(self):
        self.setStyleSheet(f"""
            QLabel#badge {{ color: {T.accent}; font-size: 12px; font-weight: 700; }}
            QLabel#title {{ color: {T.text}; font-size: 26px; font-weight: 700; }}
            QLabel#sub, QLabel#hint, QLabel#status {{ color: {T.text_sub}; font-size: 12px; }}
            QLabel#heading {{ color: {T.text}; font-size: 14px; font-weight: 600; }}
            QTextBrowser#notes {{
                background: transparent; color: {T.text}; font-size: 13px;
                border: none; selection-background-color: {T.accent_soft};
            }}
            QProgressBar {{ background: {T.stroke}; border: none; border-radius: 3px; }}
            QProgressBar::chunk {{ background: {T.accent}; border-radius: 3px; }}
            QPushButton#link {{
                background: transparent; border: none; padding: 0;
                color: {T.text_sub}; font-size: 12px; text-align: left;
            }}
            QPushButton#link:hover {{ color: {T.text}; text-decoration: underline; }}
            QPushButton#plain, QPushButton#plain:hover, QPushButton#plain:pressed,
            QPushButton#primary, QPushButton#primary:hover, QPushButton#primary:pressed {{
                background: transparent; color: {T.text}; border: none;  /* объём — GlassLook */
                font-size: 13px; font-weight: 600;
            }}
            QPushButton#primary {{ color: {T.accent}; }}
            QPushButton#primary:disabled, QPushButton#plain:disabled {{ color: {T.text_muted}; }}
        """)
        palette = self.notes.palette()  # ссылки — цветом темы
        palette.setColor(QPalette.ColorRole.Link, T.color("accent"))
        self.notes.setPalette(palette)
        self._show_notes()

    def _show_notes(self):
        """Markdown релиза; заголовки — чуть крупнее текста, а не во весь экран"""
        document = self.notes.document()
        document.setDocumentMargin(0)
        document.setIndentWidth(18)
        self.notes.setMarkdown(self._markdown)
        block = document.begin()
        while block.isValid():
            level = block.blockFormat().headingLevel()
            if level:
                spacing = block.blockFormat()
                spacing.setTopMargin(10 if block != document.begin() else 0)
                spacing.setBottomMargin(4)
                cursor = QTextCursor(block)  # без выделения: формат только этого абзаца
                cursor.setBlockFormat(spacing)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
                char = QTextCharFormat()
                char.setFontPointSize(12 if level <= 2 else 10.5)
                char.setFontWeight(700)
                cursor.mergeCharFormat(char)
            block = block.next()

    # ----- Кнопки -----

    def _skip(self):
        self.downloader.cancel()
        self.skipped.emit(self.version)
        self.close()

    def _later(self):
        # Во время загрузки эта кнопка — «Отмена»: загрузку прервать, окно оставить
        if self.downloader.is_running():
            self.downloader.cancel()
            self._set_busy(False)
            self._show_status(tr("Загрузка отменена."))
            return
        self.close()

    def _install(self):
        if not self.can_install:
            QDesktopServices.openUrl(QUrl(self.page))
            self.close()
            return
        self._set_busy(True)
        self.progress.setRange(0, 0)
        self._show_status(tr("Скачиваю…"))
        self.downloader.start(self.setup_url, self.setup_sha256)

    def _set_busy(self, busy: bool):
        self.install_button.setEnabled(not busy)
        self.skip_button.setEnabled(not busy)
        self.later_button.setText(tr("Отмена") if busy else tr("Позже"))
        self.progress.setVisible(busy)

    def _show_status(self, text: str):
        self.status.setText(text)
        self.status.setVisible(bool(text))

    # ----- Загрузка -----

    def _on_progress(self, got: int, total: int):
        if total > 0:
            self.progress.setRange(0, 1000)
            self.progress.setValue(round(got * 1000 / total))
            self._show_status(tr("Скачиваю… {} из {}").format(_size_mb(got), _size_mb(total)))
        else:
            self._show_status(tr("Скачиваю… {}").format(_size_mb(got)))

    def _on_downloaded(self, path: str):
        self.progress.setRange(0, 1000)
        self.progress.setValue(1000)
        self.later_button.setEnabled(False)
        self._show_status(tr("Устанавливаю… Lucent сейчас перезапустится."))
        self.install_ready.emit(path)

    def _on_failed(self, error: str):
        self._set_busy(False)
        if error == "checksum":
            text = tr("Файл скачался с ошибкой (не совпала контрольная сумма). Попробуйте ещё раз.")
        else:
            text = tr("Не удалось скачать обновление: {}").format(error)
        self._show_status(text)
        self.install_button.setText(tr("Повторить"))

    def closeEvent(self, event):
        self.downloader.cancel()
        super().closeEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:  # Esc — как «Позже», но загрузку не прерывает
            if not self.downloader.is_running():
                self.close()
            return
        super().keyPressEvent(event)

    # ----- Перетаскивание окна за пустое место -----

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, event):
        self._drag_from = None

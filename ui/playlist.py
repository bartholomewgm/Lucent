import random

from PyQt6.QtWidgets import QAbstractItemView, QListWidget, QListWidgetItem, QWidget, QLabel, QVBoxLayout
from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPainter
from core.i18n import tr
from core.media_formats import display_name, is_video, media_key

from ui.glass import make_glass_menu
from ui.icons import Icons, draw_icon
from ui.styles import FONT_NAME, T


class PlaylistWidget(QListWidget):
    """Виджет плейлиста"""

    count_changed = pyqtSignal(int)
    remove_requested = pyqtSignal(str)  # путь видео, которое просят убрать из очереди
    properties_requested = pyqtSignal(str)  # путь видео для окна «Свойства»
    clear_requested = pyqtSignal()      # «Очистить очередь» (играющее останется)
    shuffle_requested = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.video_files = []
        self.setMouseTracking(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        # Порядок меняется перетаскиванием; video_files следует за строками
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.model().rowsMoved.connect(self._sync_order)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.apply_theme()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.count():
            return
        # Пустая очередь: подсказка вместо пустой стеклянной панели
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.viewport().rect())
        top = area.height() * 0.32
        size = 34
        draw_icon(p, Icons.VIDEO, QRectF(area.center().x() - size / 2, top, size, size), T.color("text_muted"))
        title = QFont(FONT_NAME)
        title.setPixelSize(14)
        title.setWeight(QFont.Weight.DemiBold)
        p.setFont(title)
        p.setPen(T.color("text"))
        p.drawText(QRectF(12, top + size + 14, area.width() - 24, 22), Qt.AlignmentFlag.AlignCenter, tr("Очередь пуста"))
        hint = QFont(FONT_NAME)
        hint.setPixelSize(12)
        p.setFont(hint)
        p.setPen(T.color("text_sub"))
        p.drawText(QRectF(16, top + size + 40, area.width() - 32, 60),
                   Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap,
                   tr("Перетащите видео сюда или нажмите +"))

    def apply_theme(self):
        self.setStyleSheet(f"""
            QListWidget {{
                background-color: transparent;
                border: none;
                color: {T.text_sub};
                font-size: 13px;
                outline: none;
                padding: 2px 0px;
            }}
            QListWidget::item {{
                padding: 10px 12px;
                border-radius: 12px;
                margin: 2px 0px;
            }}
            QListWidget::item:hover {{
                color: {T.text};
                background-color: {T.fill};
            }}
            QListWidget::item:selected {{
                background-color: {T.accent_soft};
                color: {T.text};
                font-weight: 600;
            }}
        """)

    def _show_context_menu(self, pos):
        item = self.itemAt(pos)
        menu = make_glass_menu(self)
        if item is not None:
            path = str(item.data(Qt.ItemDataRole.UserRole))
            menu.addAction(tr("Свойства")).triggered.connect(lambda: self.properties_requested.emit(path))
            menu.addAction(tr("Удалить из очереди")).triggered.connect(lambda: self.remove_requested.emit(path))
            menu.addSeparator()
        if self.count() > 1:
            menu.addAction(tr("Перемешать очередь")).triggered.connect(self.shuffle_requested)
        if self.count():
            menu.addAction(tr("Очистить очередь")).triggered.connect(self.clear_requested)
        if not menu.isEmpty():
            menu.exec(self.viewport().mapToGlobal(pos))

    def _sync_order(self):
        self.video_files = [str(self.item(row).data(Qt.ItemDataRole.UserRole)) for row in range(self.count())]

    def shuffle(self, keep=None):
        """Перемешать; keep (играющее) — первым, чтобы дальше шли все остальные"""
        paths = list(self.video_files)
        random.shuffle(paths)
        if keep in paths:
            paths.remove(keep)
            paths.insert(0, keep)
        self.clear()
        self.video_files = []
        for path in paths:
            self.add_video(path)
        if keep:
            self.select_video(keep)

    def request_remove_current(self):
        """Удалить выделенное видео (клавиша Delete)"""
        path = self.current_video()
        if path:
            self.remove_requested.emit(path)

    def add_video(self, file_path: str) -> int:
        """Добавить видео в очередь. Не видео не добавляется: -1"""
        file_path = media_key(file_path)
        if not is_video(file_path):
            return -1
        if file_path in self.video_files:
            return self.video_files.index(file_path)

        self.video_files.append(file_path)
        video_name = display_name(file_path)
        if len(video_name) > 32:
            video_name = video_name[:29] + "..."

        item = QListWidgetItem(video_name)
        item.setData(Qt.ItemDataRole.UserRole, file_path)
        item.setToolTip(file_path)
        self.addItem(item)
        self.count_changed.emit(len(self.video_files))
        return len(self.video_files) - 1

    def select_video(self, file_path: str):
        file_path = media_key(file_path)
        if file_path not in self.video_files:
            return
        row = self.video_files.index(file_path)
        self.setCurrentRow(row)
        self.scrollToItem(self.item(row), QListWidget.ScrollHint.PositionAtCenter)

    def get_video_path(self, row: int):
        if 0 <= row < self.count():
            item = self.item(row)
            if item:
                path = item.data(Qt.ItemDataRole.UserRole)
                if path:
                    return str(path)
        return None

    def current_video(self):
        return self.get_video_path(self.currentRow())

    def _row_of(self, current) -> int:
        """Строка играющего видео; выделение пользователь мог перевести на другую"""
        if current:
            path = media_key(current)
            if path in self.video_files:
                return self.video_files.index(path)
        return self.currentRow()

    def next_video(self, current=None):
        """Видео после current (играющего); без него — после выделенного"""
        row = self._row_of(current) + 1
        if row < self.count():
            self.setCurrentRow(row)
            return self.get_video_path(row)
        return None

    def previous_video(self, current=None):
        row = self._row_of(current) - 1
        if row >= 0:
            self.setCurrentRow(row)
            return self.get_video_path(row)
        return None

    def has_next(self, current=None) -> bool:
        return self._row_of(current) + 1 < self.count()

    def clear_playlist(self):
        self.clear()
        self.video_files.clear()
        self.count_changed.emit(0)

    def has_videos(self) -> bool:
        return len(self.video_files) > 0

    def get_count(self) -> int:
        return len(self.video_files)

    def remove_path(self, file_path: str) -> bool:
        file_path = media_key(file_path)
        if file_path not in self.video_files:
            return False
        return self.remove_video(self.video_files.index(file_path))

    def remove_video(self, row: int) -> bool:
        if 0 <= row < self.count():
            self.takeItem(row)
            if row < len(self.video_files):
                del self.video_files[row]
            self.count_changed.emit(len(self.video_files))
            return True
        return False


class PlaylistHeaderWidget(QWidget):
    """Заголовок плейлиста с количеством видео"""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(48)
        self.setStyleSheet("""
            QWidget {
                background-color: transparent;
                border-bottom: 1px solid rgba(255, 255, 255, 0.05);
            }
        """)
        
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 8, 16, 8)
        layout.setSpacing(0)
        
        self.title_label = QLabel("Плейлист")
        self.title_label.setStyleSheet(f"""
            color: {T.text};
            font-size: 14px;
            font-weight: 700;
        """)
        
        self.count_label = QLabel("0 видео")
        self.count_label.setStyleSheet(f"""
            color: {T.text_sub};
            font-size: 11px;
        """)
        
        layout.addWidget(self.title_label)
        layout.addWidget(self.count_label)
        self.setLayout(layout)
    
    def update_count(self, count: int):
        if count == 0:
            self.count_label.setText("Нет видео")
        elif count == 1:
            self.count_label.setText("1 видео")
        else:
            self.count_label.setText(f"{count} видео")
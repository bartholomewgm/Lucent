"""
Глобальные стили приложения в стиле Liquid Glass (iOS) и темы оформления.

Цвета берутся из текущей палитры `T` в момент построения стиля или рисования,
поэтому при смене темы (set_theme) достаточно перестроить стили виджетов.
"""

import sys
from pathlib import Path

from PyQt6.QtGui import QColor, QFont, QFontDatabase
from PyQt6.QtWidgets import QApplication


class Palette:
    """Цвета темы: атрибут — CSS-строка для стилей, color(имя) — QColor для рисования"""

    def __init__(self, name, *, flat, blobs, glow, edge, colors):
        self.name = name
        self.flat = flat      # True — однотонный фон, цвета видео только вокруг окна видео
        self.blobs = blobs    # цвета пятен фона по умолчанию (для «Градиента»)
        self.glow = glow      # прозрачность трёх пятен фона
        self.edge = edge      # прозрачность свечения края стекла: сверху, снизу
        self._colors = colors

    def __getattr__(self, key):
        try:
            r, g, b, a = self.__dict__["_colors"][key]
        except KeyError:
            raise AttributeError(key) from None
        return f"rgba({r}, {g}, {b}, {a / 255:.3f})"

    def color(self, key) -> QColor:
        return QColor(*self._colors[key])


_DARK_COMMON = dict(
    # Второстепенный текст поярче, чем у iOS (60%/30%): на стекле и градиенте он терялся
    text=(255, 255, 255, 255), text_sub=(235, 235, 245, 186), text_muted=(235, 235, 245, 105),
    fill=(255, 255, 255, 18), fill_hover=(255, 255, 255, 36), fill_pressed=(255, 255, 255, 51),
    stroke=(255, 255, 255, 41), accent=(10, 132, 255, 255), accent_soft=(10, 132, 255, 71),
    card=(255, 255, 255, 13), segmented=(255, 255, 255, 18), segment_checked=(255, 255, 255, 56),
    groove=(255, 255, 255, 41), scroll=(255, 255, 255, 56), scroll_hover=(255, 255, 255, 97),
    play_top=(255, 255, 255, 255), play_bottom=(228, 230, 238, 255), play_fg=(10, 12, 20, 255),
    play_pressed=(214, 216, 224, 255), toggle_off=(255, 255, 255, 40), danger=(255, 105, 97, 255),
    outline=(255, 255, 255, 44), placeholder=(0, 0, 0, 140), sheen=(255, 255, 255, 255),
    edge_line=(255, 255, 255, 255),
    # Объёмные стеклянные кнопки (ui/glass_button.py)
    glass_top=(255, 255, 255, 62), glass_bottom=(255, 255, 255, 16),
    glass_highlight=(255, 255, 255, 160), glass_shade=(0, 0, 0, 80), glass_shadow=(0, 0, 0, 140),
)

THEMES = {
    # Тёмные «обои» с цветными пятнами — исходный вид плеера
    "gradient": Palette(
        "gradient", flat=False,
        blobs=((47, 107, 255), (155, 77, 255), (20, 200, 180)),  # синий, фиолетовый, бирюзовый
        glow=(120, 95, 80), edge=(16, 6),
        colors=dict(_DARK_COMMON, base=(10, 12, 20, 255), panel=(12, 14, 24, 120),
                    menu=(36, 38, 50, 245), tooltip=(36, 38, 50, 255), dialog=(28, 30, 40, 255)),
    ),
    # Нейтральная тёмная, как тёмная тема iOS
    "dark": Palette(
        "dark", flat=True, blobs=None, glow=(130, 105, 90), edge=(14, 5),
        colors=dict(_DARK_COMMON, base=(22, 22, 24, 255), panel=(44, 44, 48, 190),
                    menu=(44, 44, 48, 248), tooltip=(44, 44, 48, 255), dialog=(32, 32, 36, 255)),
    ),
    # Светлая: светло-серый фон, белое стекло, тёмный текст
    "light": Palette(
        "light", flat=True, blobs=None, glow=(150, 125, 105), edge=(10, 16),
        colors=dict(
            text=(28, 28, 30, 255), text_sub=(60, 60, 67, 180), text_muted=(60, 60, 67, 100),
            fill=(0, 0, 0, 13), fill_hover=(0, 0, 0, 23), fill_pressed=(0, 0, 0, 36),
            stroke=(0, 0, 0, 31), accent=(0, 122, 255, 255), accent_soft=(0, 122, 255, 46),
            card=(0, 0, 0, 10), segmented=(0, 0, 0, 15), segment_checked=(255, 255, 255, 255),
            groove=(0, 0, 0, 31), scroll=(0, 0, 0, 56), scroll_hover=(0, 0, 0, 97),
            play_top=(44, 44, 46, 255), play_bottom=(20, 20, 22, 255), play_fg=(255, 255, 255, 255),
            play_pressed=(70, 70, 74, 255), toggle_off=(0, 0, 0, 31), danger=(255, 59, 48, 255),
            outline=(0, 0, 0, 38), placeholder=(0, 0, 0, 20), sheen=(255, 255, 255, 255),
            edge_line=(0, 0, 0, 255),
            glass_top=(255, 255, 255, 250), glass_bottom=(234, 234, 240, 240),
            glass_highlight=(255, 255, 255, 255), glass_shade=(0, 0, 0, 30), glass_shadow=(0, 0, 0, 60),
            base=(242, 242, 247, 255), panel=(255, 255, 255, 175),
            menu=(255, 255, 255, 250), tooltip=(255, 255, 255, 255), dialog=(242, 242, 247, 255),
        ),
    ),
}

THEME_NAMES = (("Градиент", "gradient"), ("Тёмная", "dark"), ("Светлая", "light"))

# Текущая палитра. Один и тот же объект на всё приложение — set_theme меняет его содержимое
T = Palette("gradient", flat=False, blobs=None, glow=(0, 0, 0), edge=(0, 0), colors={})
T.__dict__.update(THEMES["gradient"].__dict__)

# Панель поверх видео в полноэкранном режиме всегда тёмная, в любой теме
OVERLAY = THEMES["gradient"]


def set_theme(name: str):
    T.__dict__.update(THEMES.get(name, THEMES["gradient"]).__dict__)

GLASS_RADIUS = 24
GLASS_GAP = 12

# Шрифт интерфейса — Inter (resources/fonts, лицензия OFL), встроен в приложение,
# чтобы выглядеть одинаково на любом компьютере. Если не загрузился — Segoe UI
FONT_NAME = "Inter"
FONT_FAMILY = f"'{FONT_NAME}', 'Segoe UI', sans-serif"
_FONTS_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "resources" / "fonts"


def tabular_digits(target):
    """Цифры одинаковой ширины (tnum у Inter): идущее время не дёргается, когда меняются цифры.
    target — виджет или QFont; свойство переживает font-size из стилей"""
    from PyQt6.QtGui import QFont
    font = target if isinstance(target, QFont) else target.font()
    font.setFeature(QFont.Tag("tnum"), 1)
    if not isinstance(target, QFont):
        target.setFont(font)
    return font


def load_fonts():
    """Подключить встроенный шрифт и сделать его шрифтом приложения (для QPainter и QFont())"""
    if FONT_NAME not in QFontDatabase.families():
        for path in sorted(_FONTS_DIR.glob("*.ttf")):
            QFontDatabase.addApplicationFont(str(path))
    font = QFont(FONT_NAME if FONT_NAME in QFontDatabase.families() else "Segoe UI")
    font.setPointSizeF(9.5)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)  # ровные формы, как в iOS
    QApplication.setFont(font)

def app_style(p=None) -> str:
    """Общий стиль окна: меню, подсказки, полосы прокрутки, системные диалоги"""
    p = p or T
    return f"""
QWidget {{
    background-color: transparent;
    color: {p.text};
    font-family: {FONT_FAMILY};
}}

QMenu {{
    background-color: {p.menu};
    color: {p.text};
    border: none;
    border-radius: 14px;
    padding: 6px;
}}

QMenu::item {{
    padding: 8px 28px 8px 16px;
    border-radius: 9px;
    font-size: 13px;
}}

QMenu::item:selected {{
    background-color: {p.accent};
    color: white;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 6px 2px;
}}

QScrollBar::handle:vertical {{
    background: {p.scroll};
    border-radius: 3px;
    min-height: 40px;
    margin: 0 1px;
}}

QScrollBar::handle:vertical:hover {{
    background: {p.scroll_hover};
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    border: none;
    background: none;
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
}}

QScrollBar::handle:horizontal {{
    background: {p.scroll};
    border-radius: 3px;
    min-width: 40px;
    margin: 1px 0;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    border: none;
    background: none;
    width: 0px;
}}

/* Дорожка под ручкой: без этого Qt рисует свою — в точку */
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
}}

QToolTip {{
    background-color: {p.tooltip};
    color: {p.text};
    border: 1px solid {p.stroke};
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
}}

QMessageBox, QFileDialog {{
    background-color: {p.dialog};
}}
"""

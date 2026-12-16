"""Riddle Coding "Gunmetal Glass" theme: black and gray, gold as the only accent."""

import os

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette

ASSETS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")

BG_BASE = "#0A0A0A"
BG_SURFACE = "#161616"
BG_ELEVATED = "#1F1F20"
GRAY_HOVER = "#2A2A2C"
BORDER = "#38383C"
GOLD = "#D8B478"
GOLD_BRIGHT = "#F0CC84"
BRONZE = "#A67C44"
TEXT = "#ECECEE"
TEXT_MUTED = "#98989F"
OK = "#7FA88A"
WARN = "#C9A45C"
ERROR = "#C27070"

FONT_FAMILY = "Inter"


def asset(*parts: str) -> str:
    return os.path.join(ASSETS, *parts)


def load_fonts() -> str:
    global FONT_FAMILY
    fam = None
    folder = asset("fonts")
    if os.path.isdir(folder):
        for name in sorted(os.listdir(folder)):
            if name.endswith(".ttf"):
                fid = QFontDatabase.addApplicationFont(os.path.join(folder, name))
                fams = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
                fam = fam or (fams[0] if fams else None)
    FONT_FAMILY = fam or "Segoe UI"
    return FONT_FAMILY


def apply(app) -> None:
    family = load_fonts()
    font = QFont(family, 10)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    app.setFont(font)
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in (
        (QPalette.ColorRole.Window, BG_BASE), (QPalette.ColorRole.WindowText, TEXT),
        (QPalette.ColorRole.Base, BG_SURFACE), (QPalette.ColorRole.AlternateBase, BG_ELEVATED),
        (QPalette.ColorRole.Text, TEXT), (QPalette.ColorRole.Button, BG_ELEVATED),
        (QPalette.ColorRole.ButtonText, TEXT), (QPalette.ColorRole.Highlight, GOLD),
        (QPalette.ColorRole.HighlightedText, "#120D05"), (QPalette.ColorRole.ToolTipBase, BG_ELEVATED),
        (QPalette.ColorRole.ToolTipText, TEXT), (QPalette.ColorRole.PlaceholderText, TEXT_MUTED),
        (QPalette.ColorRole.Link, GOLD_BRIGHT),
    ):
        pal.setColor(role, QColor(color))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#5A5A60"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#5A5A60"))
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor("#5A5A60"))
    app.setPalette(pal)
    app.setStyleSheet(QSS)


GOLD_GRADIENT = (f"qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {GOLD_BRIGHT}, "
                 f"stop:0.45 {GOLD}, stop:1 {BRONZE})")

QSS = f"""
* {{ outline: none; }}
QWidget {{ color: {TEXT}; font-size: 13px; }}
QMainWindow, #Root {{ background: {BG_BASE}; }}
QToolTip {{ background: {BG_ELEVATED}; color: {TEXT}; border: 1px solid {BORDER};
           border-radius: 6px; padding: 6px 8px; }}

/* ---- sidebar ---- */
#Sidebar {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #141414, stop:1 #0E0E0E);
           border-right: 1px solid #222224; }}
#BrandTitle {{ font-size: 17px; font-weight: 700; color: {TEXT}; letter-spacing: 0.3px; }}
#BrandSub {{ font-size: 11px; color: {GOLD}; letter-spacing: 1.6px; font-weight: 600; }}
#NavButton {{ text-align: left; padding: 10px 14px; border-radius: 10px; border: 1px solid transparent;
             background: transparent; color: {TEXT_MUTED}; font-size: 13px; font-weight: 500; }}
#NavButton:hover {{ background: {GRAY_HOVER}; color: {TEXT}; }}
#NavButton:checked {{ background: {BG_ELEVATED}; color: {GOLD_BRIGHT}; border: 1px solid {BORDER}; }}
#SideCaption {{ color: #6A6A70; font-size: 10px; font-weight: 600; letter-spacing: 1.4px; padding-left: 6px; }}
#Version {{ color: #6A6A70; font-size: 11px; }}

/* ---- page ---- */
#PageTitle {{ font-size: 22px; font-weight: 700; color: {TEXT}; }}
#PageSub {{ color: {TEXT_MUTED}; font-size: 13px; }}
#Muted {{ color: {TEXT_MUTED}; }}
#Hint {{ color: {TEXT_MUTED}; font-size: 12px; }}
#GoldLabel {{ color: {GOLD}; font-weight: 600; }}

/* ---- glass panels and cards ---- */
#Panel {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 rgba(255,255,255,0.035), stop:0.4 rgba(22,22,22,0.92), stop:1 rgba(22,22,22,0.92));
         border: 1px solid #2C2C30; border-radius: 14px; }}
#Card {{ background: rgba(31,31,32,0.80); border: 1px solid #2E2E32; border-radius: 10px; }}
#Card[active="true"] {{ border: 1px solid #4A4236; }}
#CardTitle {{ font-size: 14px; font-weight: 600; color: {TEXT}; }}
#CardTitle[active="true"] {{ color: {GOLD_BRIGHT}; }}
#Divider {{ background: #2A2A2D; max-height: 1px; min-height: 1px; }}

/* ---- buttons ---- */
QPushButton {{ background: transparent; border: 1px solid {BORDER}; border-radius: 8px;
              padding: 7px 14px; color: {TEXT}; font-weight: 500; }}
QPushButton:hover {{ border-color: {GOLD}; color: {GOLD_BRIGHT}; background: rgba(216,180,120,0.06); }}
QPushButton:pressed {{ background: rgba(216,180,120,0.12); }}
QPushButton:disabled {{ color: #55555B; border-color: #2A2A2D; }}
QPushButton#Primary {{ background: {GOLD_GRADIENT}; color: #120D05; border: 1px solid #B8925A;
                      font-weight: 700; padding: 9px 22px; font-size: 13px; }}
QPushButton#Primary:hover {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #FFE0A0, stop:0.45 {GOLD_BRIGHT}, stop:1 {GOLD});
                            border: 1px solid {GOLD_BRIGHT}; }}
QPushButton#Primary:disabled {{ background: #2A2A2C; color: #6A6A70; border: 1px solid #2E2E32; }}
QPushButton#Portfolio {{ background: rgba(216,180,120,0.08); border: 1px solid #5A4C34; color: {GOLD_BRIGHT};
                        font-weight: 600; padding: 9px 12px; border-radius: 10px; }}
QPushButton#Portfolio:hover {{ background: rgba(216,180,120,0.16); border-color: {GOLD}; }}
QPushButton#Ghost {{ border: 1px solid transparent; color: {TEXT_MUTED}; padding: 6px 10px; }}
QPushButton#Ghost:hover {{ color: {GOLD_BRIGHT}; border-color: {BORDER}; }}
QPushButton#Segment {{ background: rgba(10,10,10,0.55); border: 1px solid {BORDER}; border-radius: 8px; padding: 8px 10px; color: {TEXT_MUTED}; font-weight: 600; }}
QPushButton#Segment:hover {{ color: {TEXT}; border-color: #55555B; background: {GRAY_HOVER}; }}
QPushButton#Segment:checked {{ background: rgba(216,180,120,0.12); border: 1px solid {GOLD}; color: {GOLD_BRIGHT}; }}
QPushButton#Swatch {{ border-radius: 6px; min-width: 34px; max-width: 34px; min-height: 22px; max-height: 22px; padding: 0; }}

/* ---- inputs ---- */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: rgba(10,10,10,0.6); border: 1px solid {BORDER}; border-radius: 6px;
    padding: 5px 8px; min-height: 20px; selection-background-color: {GOLD}; selection-color: #120D05; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QComboBox:on {{
    border: 1px solid {GOLD}; background: rgba(216,180,120,0.05); }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{ color: #55555B; border-color: #262628; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({asset('ui', 'chevron.svg').replace(os.sep, '/')}); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {BG_ELEVATED}; border: 1px solid {BORDER}; border-radius: 6px;
    selection-background-color: {GRAY_HOVER}; selection-color: {GOLD_BRIGHT}; padding: 4px; }}

QCheckBox, QRadioButton {{ spacing: 8px; color: {TEXT}; }}
QCheckBox:disabled, QRadioButton:disabled {{ color: #55555B; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid #4A4A50; background: rgba(10,10,10,0.6); }}
QCheckBox::indicator:hover {{ border-color: {GOLD}; }}
QCheckBox::indicator:checked {{ background: {GOLD}; border-color: {GOLD};
    image: url({asset('ui', 'check.svg').replace(os.sep, '/')}); }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid #4A4A50; background: rgba(10,10,10,0.6); }}
QRadioButton::indicator:checked {{ width: 6px; height: 6px; border-radius: 8px; border: 5px solid {GOLD}; background: #120D05; }}
QRadioButton::indicator:hover {{ border-color: {GOLD}; }}

QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: #2E2E32; }}
QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {GOLD}; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 7px;
    background: {GOLD_BRIGHT}; border: 2px solid #120D05; }}
QSlider::sub-page:horizontal:disabled {{ background: #3A3A3E; }}
QSlider::handle:horizontal:disabled {{ background: #4A4A50; }}

/* ---- tables ---- */
QTableView, QTreeView {{ background: transparent; border: none; gridline-color: transparent;
    selection-background-color: rgba(216,180,120,0.14); selection-color: {TEXT}; alternate-background-color: rgba(255,255,255,0.015); }}
QTableView::item, QTreeView::item {{ padding: 4px 6px; border-bottom: 1px solid #202022; }}
QTableView::item:selected, QTreeView::item:selected {{ background: rgba(216,180,120,0.14); color: {GOLD_BRIGHT}; }}
QHeaderView::section {{ background: transparent; color: {TEXT_MUTED}; border: none; border-bottom: 1px solid {BORDER};
    padding: 6px 8px; font-size: 11px; font-weight: 600; text-transform: uppercase; }}
QTableCornerButton::section {{ background: transparent; border: none; }}

/* ---- scrollbars ---- */
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
QScrollBar::handle {{ background: {BORDER}; border-radius: 3px; min-height: 30px; min-width: 30px; }}
QScrollBar::handle:hover {{ background: {GOLD}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ width: 0; height: 0; background: none; }}

/* ---- tabs (segmented pill bar) ---- */
QTabWidget::pane {{ border: none; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: transparent; color: {TEXT_MUTED}; padding: 6px 14px; border-radius: 7px; margin-right: 4px; font-weight: 500; }}
QTabBar::tab:hover {{ color: {TEXT}; background: {GRAY_HOVER}; }}
QTabBar::tab:selected {{ background: {BG_ELEVATED}; color: {GOLD_BRIGHT}; border: 1px solid {BORDER}; }}

QProgressBar {{ background: #1A1A1C; border: 1px solid #2A2A2D; border-radius: 4px; height: 8px; max-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ border-radius: 3px; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {BRONZE}, stop:1 {GOLD_BRIGHT}); }}

QSplitter::handle {{ background: transparent; }}
QSplitter::handle:horizontal {{ width: 10px; }}
QSplitter::handle:vertical {{ height: 10px; }}

QMenu {{ background: {BG_ELEVATED}; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 18px; border-radius: 5px; }}
QMenu::item:selected {{ background: {GRAY_HOVER}; color: {GOLD_BRIGHT}; }}
QMessageBox {{ background: {BG_SURFACE}; }}
QDialog {{ background: {BG_SURFACE}; }}
"""

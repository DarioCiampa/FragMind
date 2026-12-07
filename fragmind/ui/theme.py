# SPDX-License-Identifier: GPL-3.0-or-later
"""Tema visivo dell'applicazione (Qt e Matplotlib)."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

COLORS = {
    "bg": "#0f141a",
    "bg_deep": "#0a0f14",
    "panel": "#121a22",
    "panel_alt": "#16212b",
    "panel_hi": "#1c2834",
    "border": "#243442",
    "border_soft": "#1b2733",
    "text": "#e4edf5",
    "text_muted": "#93a6b8",
    "text_dim": "#6f8294",
    "accent": "#2b8fa3",
    "accent_hi": "#37a9c0",
    "accent_soft": "#163b45",
    "amber": "#e0a04a",
    "danger": "#d96161",
    "success": "#6fbf8b",
    "grid": "#263644",
    "white": "#ffffff",
}

CHART_COLORS = ["#4cc3d4", "#e6a34f", "#8ccf8a", "#e47b7b", "#a99bf0", "#d8cf6a", "#69a7e8", "#d98bc4"]

QSS = """
* {
    font-family: "Segoe UI";
    font-size: 9pt;
}
QMainWindow, QWidget {
    background-color: #0f141a;
    color: #e4edf5;
}
QWidget#Dashboard { background-color: #0b1117; }
QLabel { background: transparent; }
QLabel#HeroTitle {
    font-size: 38pt;
    font-weight: 800;
    color: #eaf4fb;
    letter-spacing: 2px;
}
QLabel#HeroSubtitle { font-size: 11pt; color: #8fa8bb; }
QLabel#PageTitle { font-size: 16pt; font-weight: 700; color: #eaf4fb; }
QLabel#SectionTitle { font-size: 10pt; font-weight: 650; color: #bcd6e6; }
QLabel#Muted { color: #8fa3b5; }
QLabel#Dim { color: #6d8295; font-size: 8.5pt; }
QLabel#Value { font-size: 13pt; font-weight: 700; color: #e7f3fa; }
QLabel#Good { color: #7fca9a; }
QLabel#Warn { color: #e2b262; }
QLabel#Bad { color: #e07b7b; }
QFrame#Card {
    background-color: #121b24;
    border: 1px solid #22303d;
    border-radius: 10px;
}
QFrame#CardAlt {
    background-color: #0f1720;
    border: 1px solid #1f2d39;
    border-radius: 10px;
}
QFrame#Stat {
    background-color: #101820;
    border: 1px solid #22303d;
    border-radius: 8px;
}
QPushButton {
    background-color: #1a2733;
    border: 1px solid #2b3d4d;
    border-radius: 5px;
    padding: 6px 12px;
    color: #dfeaf3;
}
QPushButton:hover { background-color: #223443; border-color: #3b566b; }
QPushButton:pressed { background-color: #14202a; }
QPushButton:disabled { color: #637585; background-color: #121a22; border-color: #1d2a35; }
QPushButton#primary {
    background-color: #1f6f7f;
    border: 1px solid #2c8fa3;
    font-weight: 650;
    color: #ffffff;
}
QPushButton#primary:hover { background-color: #28879a; }
QPushButton#primary:disabled { background-color: #173b43; border-color: #1d4b55; color: #7d97a1; }
QPushButton#danger { background-color: #3a2226; border-color: #6b3a40; color: #f0c4c4; }
QPushButton#danger:hover { background-color: #4a2a2f; }
QPushButton#ghost { background: transparent; border: 1px solid transparent; color: #9fb7c9; padding: 4px 7px; }
QPushButton#ghost:hover { background-color: #18242e; border-color: #263846; }
QToolBar {
    background-color: #111922;
    border: none;
    border-bottom: 1px solid #20303d;
    spacing: 3px;
    padding: 5px 8px;
}
QToolBar QToolButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 5px;
    padding: 5px 8px;
    color: #d4e2ec;
}
QToolBar QToolButton:hover { background-color: #1b2a36; border-color: #2a3e4f; }
QToolBar QToolButton:pressed { background-color: #14212b; }
QToolBar QToolButton:checked { background-color: #1c4350; border-color: #2b6f7f; }
QToolBar::separator { background: #23323e; width: 1px; margin: 4px 6px; }
QMenuBar { background-color: #0e151c; color: #cfe0ec; border-bottom: 1px solid #1d2a35; }
QMenuBar::item { padding: 5px 9px; background: transparent; }
QMenuBar::item:selected { background-color: #1a2834; border-radius: 3px; }
QMenu { background-color: #121c25; border: 1px solid #273846; padding: 4px; }
QMenu::item { padding: 6px 26px 6px 22px; border-radius: 3px; }
QMenu::item:selected { background-color: #1e4e5c; }
QMenu::item:disabled { color: #617485; }
QMenu::separator { height: 1px; background: #253642; margin: 4px 8px; }
QStatusBar { background-color: #0e151c; color: #91a7b9; border-top: 1px solid #1d2a35; }
QStatusBar::item { border: none; }
QTabWidget::pane { border: 1px solid #22303d; background-color: #101820; border-radius: 5px; top: -1px; }
QTabBar::tab {
    background-color: #121b23;
    color: #97adbe;
    padding: 7px 11px;
    margin-right: 2px;
    border: 1px solid #22303d;
    border-bottom: none;
    border-top-left-radius: 5px;
    border-top-right-radius: 5px;
}
QTabBar::tab:hover { background-color: #182531; color: #cfdfea; }
QTabBar::tab:selected { background-color: #1a2a36; color: #ffffff; border-color: #2d4557; }
QGroupBox {
    border: 1px solid #22303d;
    border-radius: 6px;
    margin-top: 16px;
    padding: 10px 8px 8px 8px;
    background-color: #111a22;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 9px;
    padding: 0 5px;
    color: #9fc8db;
    font-weight: 650;
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #0a1117;
    border: 1px solid #2a3c4b;
    border-radius: 4px;
    padding: 5px 7px;
    color: #e3eef6;
    selection-background-color: #266f7e;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #2e8ba0;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    color: #627585; background-color: #0d141a; border-color: #1d2a34;
}
QComboBox::drop-down { border: none; width: 20px; }
QComboBox::down-arrow { image: none; border-left: 3px solid transparent; border-right: 3px solid transparent; border-top: 5px solid #9fb4c5; margin-right: 6px; }
QComboBox QAbstractItemView {
    background-color: #121c25;
    border: 1px solid #2a3c4b;
    selection-background-color: #1e5563;
    outline: none;
    padding: 3px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {
    background-color: #1b2a36; border: none; width: 15px;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { border-left: 3px solid transparent; border-right: 3px solid transparent; border-bottom: 4px solid #9fb4c5; }
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { border-left: 3px solid transparent; border-right: 3px solid transparent; border-top: 4px solid #9fb4c5; }
QCheckBox, QRadioButton { spacing: 7px; color: #cfdee9; background: transparent; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 15px; height: 15px; border: 1px solid #375063; background-color: #0b1218; border-radius: 3px;
}
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background-color: #2a8ca1; border-color: #45aec4;
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover { border-color: #4c748b; }
QSlider::groove:horizontal {
    height: 4px; background: #22323f; border-radius: 2px;
}
QSlider::sub-page:horizontal { background: #2b8fa3; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 14px; height: 14px; margin: -6px 0; border-radius: 7px;
    background: #cfeaf2; border: 2px solid #2b8fa3;
}
QListWidget, QTableView, QTableWidget, QTreeWidget, QTextBrowser {
    background-color: #0b1218;
    alternate-background-color: #101a22;
    border: 1px solid #22303d;
    border-radius: 5px;
    gridline-color: #1b2a35;
    selection-background-color: #1a5360;
    selection-color: #ffffff;
    outline: none;
}
QListWidget::item { padding: 7px 6px; border-bottom: 1px solid #121d26; }
QListWidget::item:selected { background-color: #1a5360; border-radius: 3px; }
QListWidget::item:hover { background-color: #15232d; }
QHeaderView::section {
    background-color: #17232d;
    color: #b9cddb;
    padding: 5px;
    border: none;
    border-right: 1px solid #22303d;
    border-bottom: 1px solid #22303d;
    font-weight: 600;
}
QTableCornerButton::section { background-color: #17232d; border: none; }
QScrollBar:vertical { background: #0b1218; width: 11px; margin: 0; }
QScrollBar::handle:vertical { background: #2a3b49; min-height: 24px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #375064; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { background: #0b1218; height: 11px; }
QScrollBar::handle:horizontal { background: #2a3b49; min-width: 24px; border-radius: 5px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QProgressBar {
    border: 1px solid #283a48;
    border-radius: 4px;
    background-color: #0a1117;
    text-align: center;
    color: #d7e8f2;
    height: 15px;
    font-size: 8pt;
}
QProgressBar::chunk { background-color: #2b8fa3; border-radius: 3px; }
QSplitter::handle { background-color: #182530; width: 2px; height: 2px; }
QToolTip {
    background-color: #1b2a36;
    color: #e6f1f8;
    border: 1px solid #355064;
    padding: 5px;
}
QScrollArea { border: none; background: transparent; }
QDialog { background-color: #101820; }
QMessageBox { background-color: #101820; }
QInputDialog { background-color: #101820; }
QGraphicsView { border: 1px solid #22303d; border-radius: 5px; background-color: #080c11; }
QMenu::icon { padding-left: 6px; }
"""


def _palette() -> QPalette:
    p = QPalette()
    p.setColor(QPalette.ColorRole.Window, QColor(COLORS["bg"]))
    p.setColor(QPalette.ColorRole.WindowText, QColor(COLORS["text"]))
    p.setColor(QPalette.ColorRole.Base, QColor(COLORS["bg_deep"]))
    p.setColor(QPalette.ColorRole.AlternateBase, QColor(COLORS["panel"]))
    p.setColor(QPalette.ColorRole.ToolTipBase, QColor(COLORS["panel_hi"]))
    p.setColor(QPalette.ColorRole.ToolTipText, QColor(COLORS["text"]))
    p.setColor(QPalette.ColorRole.Text, QColor(COLORS["text"]))
    p.setColor(QPalette.ColorRole.Button, QColor(COLORS["panel_hi"]))
    p.setColor(QPalette.ColorRole.ButtonText, QColor(COLORS["text"]))
    p.setColor(QPalette.ColorRole.BrightText, QColor(COLORS["danger"]))
    p.setColor(QPalette.ColorRole.Link, QColor(COLORS["accent_hi"]))
    p.setColor(QPalette.ColorRole.Highlight, QColor(COLORS["accent"]))
    p.setColor(QPalette.ColorRole.HighlightedText, QColor(COLORS["white"]))
    p.setColor(QPalette.ColorRole.PlaceholderText, QColor(COLORS["text_dim"]))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(COLORS["text_dim"]))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(COLORS["text_dim"]))
    return p


def apply_theme(app: QApplication) -> None:
    from PySide6.QtGui import QFont

    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 9))
    app.setPalette(_palette())
    app.setStyleSheet(QSS)

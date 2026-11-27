from string import Template

LIGHT = dict(
    bg="#f3f5fa", surface="#ffffff", surface2="#f8fafc", border="#e4e8f1", text="#0f172a", sub="#64748b",
    primary="#2563eb", primary_hover="#1d4ed8", soft="#eaf1ff", danger="#dc2626", danger_soft="#fdecec",
    success="#16a34a", success_soft="#e3f6ea", warning="#d97706", warning_soft="#fdf1de", slate_soft="#eceff5",
    shadow="rgba(15,23,42,40)",
)
DARK = dict(
    bg="#0a1020", surface="#121a2e", surface2="#0f1626", border="#232f4a", text="#e7ecf6", sub="#8e9bb8",
    primary="#3b82f6", primary_hover="#2563eb", soft="#172a52", danger="#f26b6b", danger_soft="#3a1d24",
    success="#34c46c", success_soft="#12342a", warning="#f0a23b", warning_soft="#3a2c14", slate_soft="#1c2640",
    shadow="rgba(0,0,0,120)",
)


def palette(night=False):
    return dict(DARK if night else LIGHT)


def tint(hex_color, alpha=0.12):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{int(alpha * 255)})"


QSS = Template("""
QMainWindow, QDialog { background: $bg; }
QWidget#root { background: $bg; }
QWidget { color: $text; font-family: 'Segoe UI', 'Tahoma', 'Arial'; font-size: 10pt; }
QLabel { background: transparent; }
QToolTip { background: $surface; color: $text; border: 1px solid $border; padding: 5px 8px; }

QFrame#card, QFrame#panel { background: $surface; border: 1px solid $border; border-radius: 14px; }
QFrame#topbar { background: $surface; border: 1px solid $border; border-radius: 14px; }
QFrame#hero { background: $soft; border: 1px solid $border; border-radius: 16px; }
QFrame#status { background: $surface; border: 1px solid $border; border-radius: 10px; }
QFrame#detailRow { background: transparent; border: none; border-bottom: 1px solid $border; }
QFrame#empty { background: $surface; border: 1px dashed $border; border-radius: 14px; }

QLabel#brand { font-size: 14pt; font-weight: 800; }
QLabel#brandSub { color: $sub; font-size: 8.5pt; }
QLabel#statNum { font-size: 20pt; font-weight: 800; }
QLabel#statTitle { color: $sub; font-size: 9pt; font-weight: 600; }
QLabel#h1 { font-size: 16pt; font-weight: 800; }
QLabel#h2 { font-size: 12pt; font-weight: 800; }
QLabel#muted { color: $sub; }
QLabel#detailLabel { color: $sub; font-weight: 600; }
QLabel#detailValue { font-weight: 700; }
QLabel#docText { font-weight: 700; }
QLabel#tileTitle { font-weight: 800; font-size: 11pt; }
QLabel#tileSub { color: $sub; font-size: 9pt; }

QPushButton { background: $surface; border: 1px solid $border; border-radius: 9px; padding: 8px 14px; font-weight: 700; }
QPushButton:hover { border-color: $primary; background: $soft; }
QPushButton:pressed { background: $border; }
QPushButton:disabled { color: $sub; background: $surface2; }
QPushButton#primary { background: $primary; color: #ffffff; border: 1px solid $primary; }
QPushButton#primary:hover { background: $primary_hover; border-color: $primary_hover; }
QPushButton#danger { color: $danger; border: 1px solid $danger; background: transparent; }
QPushButton#danger:hover { background: $danger_soft; }
QPushButton#ghost { background: transparent; border: none; color: $sub; }
QPushButton#ghost:hover { background: $soft; color: $primary; }
QPushButton#nav { background: transparent; border: none; color: $sub; padding: 9px 16px; border-radius: 10px; }
QPushButton#nav:hover { background: $surface2; color: $text; }
QPushButton#nav:checked { background: $soft; color: $primary; }
QPushButton#iconbtn { background: transparent; border: none; padding: 5px; border-radius: 8px; }
QPushButton#iconbtn:hover { background: $soft; }
QPushButton#copy { background: $soft; color: $primary; border: none; padding: 5px 10px; border-radius: 8px; }
QPushButton#copy:hover { background: $primary; color: #ffffff; }
QPushButton#doc { background: $surface; border: 1px solid $border; border-radius: 10px; padding: 0px; text-align: right; }
QPushButton#doc:hover { background: $soft; border-color: $border; }
QPushButton#tile { background: $surface; border: 1px solid $border; border-radius: 14px; padding: 0px; }
QPushButton#tile:hover { border-color: $primary; background: $soft; }

QLineEdit, QComboBox, QSpinBox, QPlainTextEdit { background: $surface; border: 1px solid $border; border-radius: 9px; padding: 8px 10px; selection-background-color: $primary; selection-color: #ffffff; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QPlainTextEdit:focus { border: 1px solid $primary; }
QComboBox QAbstractItemView { background: $surface; border: 1px solid $border; selection-background-color: $soft; selection-color: $text; }
QLineEdit#search { padding: 9px 12px; border-radius: 12px; }

QTableWidget { background: $surface; border: 1px solid $border; border-radius: 14px; gridline-color: transparent; outline: 0; }
QTableWidget::item { border-bottom: 1px solid $border; padding: 0px 8px; }
QTableWidget::item:selected { background: $soft; color: $text; }
QHeaderView { background: transparent; }
QHeaderView::section { background: $surface; color: $sub; border: none; border-bottom: 1px solid $border; padding: 11px 8px; font-weight: 800; }
QListWidget { background: $surface; border: 1px solid $border; border-radius: 14px; outline: 0; padding: 4px; }
QListWidget::item { padding: 10px 12px; border-bottom: 1px solid $border; }
QListWidget::item:selected { background: $soft; color: $text; }

QProgressBar { background: $border; border: none; border-radius: 2px; max-height: 4px; min-height: 4px; }
QProgressBar::chunk { background: $primary; border-radius: 2px; }

QMenu { background: $surface; border: 1px solid $border; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 8px 26px 8px 18px; border-radius: 7px; }
QMenu::item:selected { background: $soft; color: $primary; }
QMenu::separator { height: 1px; background: $border; margin: 5px 8px; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: $border; border-radius: 4px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: $sub; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border; border-radius: 4px; min-width: 30px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
""")


def build(pal):
    return QSS.substitute(pal)

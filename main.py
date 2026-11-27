import os
import sys
import shutil

from PyQt5.QtCore import Qt, QUrl, QSize
from PyQt5.QtGui import QDesktopServices, QKeySequence, QFont
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QFrame,
                             QStackedWidget, QMessageBox, QFileDialog, QCheckBox, QAbstractItemView,
                             QPlainTextEdit, QFormLayout, QSpinBox, QProgressBar, QMenu, QShortcut,
                             QListWidget, QListWidgetItem, QComboBox, QSystemTrayIcon)

import config
import db
import icons
import monitor
import pdf_reader
import storage
import styles
from dialogs import (CaptchaDialog, ImportDialog, StudentDialog, DetailsDialog, NotificationsDialog,
                     make_badge, status_kind)
from workers import ImportStudentWorker, DiagnoseWorker, MonitorWorker, UploadWorker

COLS = ["", "الرقم", "الاسم", "الهاتف", "اسم المستخدم", "كلمة المرور", "المستوى", "الولاية", "الحالة", "الملفات"]
NAV = [("الرئيسية", "home"), ("المشتركين", "users"), ("أخرى", "user"),
       ("الفرض الإلكتروني", "edit"), ("إعدادات", "sliders")]


def open_path(p):
    if p and os.path.exists(p):
        QDesktopServices.openUrl(QUrl.fromLocalFile(p))


class StatCard(QFrame):
    def __init__(self, title, icon_name, accent):
        super().__init__()
        self.setObjectName("card")
        self.icon_name, self.accent = icon_name, accent
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(14)
        self.ic = QLabel()
        self.ic.setFixedSize(46, 46)
        self.ic.setAlignment(Qt.AlignCenter)
        box = QVBoxLayout()
        box.setSpacing(0)
        self.num = QLabel("0"); self.num.setObjectName("statNum")
        self.ttl = QLabel(title); self.ttl.setObjectName("statTitle")
        box.addWidget(self.num)
        box.addWidget(self.ttl)
        lay.addWidget(self.ic)
        lay.addLayout(box, 1)

    def set_value(self, n):
        self.num.setText(str(n))

    def restyle(self, pal):
        self.ic.setPixmap(icons.pixmap(self.icon_name, self.accent, 24))
        self.ic.setStyleSheet(f"background:{styles.tint(self.accent, 0.13)}; border-radius:13px;")


class DocButton(QPushButton):
    """زر وثيقة جانبي: أيقونة + عنوان + علامة توفر الملف لدى الطالب المحدد."""

    def __init__(self, key, title, icon_name, color):
        super().__init__()
        self.key, self.title_text, self.icon_name, self.color = key, title, icon_name, color
        self.setObjectName("doc")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(44)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 14, 0)
        lay.setSpacing(10)
        self.ic = QLabel(); self.ic.setFixedSize(22, 22)
        self.tx = QLabel(title); self.tx.setObjectName("docText")
        self.st = QLabel(); self.st.setFixedSize(18, 18)
        for w in (self.ic, self.tx, self.st):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.ic)
        lay.addWidget(self.tx, 1)
        lay.addWidget(self.st)
        self.state = None

    def restyle(self, pal):
        self.ic.setPixmap(icons.pixmap(self.icon_name, self.color, 20))
        self.setStyleSheet(f"QPushButton#doc {{ border-right: 4px solid {self.color}; }}")
        self.set_state(self.state, pal)

    def set_state(self, exists, pal):
        self.state = exists
        if exists is True:
            self.st.setPixmap(icons.pixmap("check-circle", pal["success"], 16))
            self.setToolTip("الملف متوفر — انقر لفتحه")
        elif exists is False:
            self.st.setPixmap(icons.pixmap("plus", pal["sub"], 16))
            self.setToolTip("غير متوفر — انقر لإرفاق ملف")
        else:
            self.st.clear()
            self.setToolTip("")


class Tile(QPushButton):
    def __init__(self, title, subtitle, icon_name, fn):
        super().__init__()
        self.setObjectName("tile")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(84)
        self.icon_name = icon_name
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(14)
        self.ic = QLabel(); self.ic.setFixedSize(46, 46); self.ic.setAlignment(Qt.AlignCenter)
        box = QVBoxLayout(); box.setSpacing(1)
        t = QLabel(title); t.setObjectName("tileTitle")
        s = QLabel(subtitle); s.setObjectName("tileSub"); s.setWordWrap(True)
        box.addWidget(t); box.addWidget(s)
        for w in (self.ic, t, s):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        lay.addWidget(self.ic)
        lay.addLayout(box, 1)
        self.clicked.connect(lambda: fn())

    def restyle(self, pal):
        self.ic.setPixmap(icons.pixmap(self.icon_name, pal["primary"], 24))
        self.ic.setStyleSheet(f"background:{styles.tint(pal['primary'], 0.12)}; border-radius:13px;")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.cfg = config.load_settings()
        self.night = bool(self.cfg.get("night_mode"))
        self.pal = styles.palette(self.night)
        self.worker = None
        self.diag = None
        self.monitor = None
        self.tray = None
        self._quitting = False
        self._tray_hint = False
        self.link_target = None
        self.iconed = []          # (زر، اسم الأيقونة، دور اللون)
        self.stat_sets = []
        self.nav_btns = []
        self.doc_buttons = []
        self.tiles = []
        db.init()
        os.makedirs(config.WORKSPACE, exist_ok=True)

        self.setWindowTitle("ONEFD Manager")
        self.setWindowIcon(icons.icon("cap", "#2563eb", 32))
        self.resize(1240, 770)
        self.setMinimumSize(1100, 650)
        self.setLayoutDirection(Qt.RightToLeft)

        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(18, 14, 18, 14)
        v.setSpacing(12)
        v.addWidget(self.build_topbar())

        self.pages = QStackedWidget()
        v.addWidget(self.pages, 1)
        self.pages.addWidget(self.build_home())
        self.pages.addWidget(self.build_students())
        self.pages.addWidget(self.build_other())
        self.pages.addWidget(self.build_exam())
        self.pages.addWidget(self.build_settings())

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setVisible(False)
        v.addWidget(self.progress)
        v.addWidget(self.build_statusbar())

        QShortcut(QKeySequence("Ctrl+F"), self).activated.connect(self.focus_search)
        self.apply_theme()
        self.goto(1)
        self.setup_tray()
        self.start_monitor()
        self.update_bell()

    # ------------------------------------------------------------ بناء الواجهة
    def reg(self, btn, icon_name, role="text"):
        self.iconed.append((btn, icon_name, role))
        btn.setIconSize(QSize(18, 18))
        return btn

    def button(self, text, icon_name, fn, variant=None, role=None, tip=None):
        b = QPushButton("  " + text if text else "")
        if variant:
            b.setObjectName(variant)
        b.setCursor(Qt.PointingHandCursor)
        if tip:
            b.setToolTip(tip)
        b.clicked.connect(lambda _=False: fn())
        self.reg(b, icon_name, role or ("white" if variant == "primary" else "danger" if variant == "danger" else "text"))
        return b

    def build_topbar(self):
        f = QFrame(); f.setObjectName("topbar")
        h = QHBoxLayout(f)
        h.setContentsMargins(14, 10, 14, 10)
        h.setSpacing(6)
        self.logo = QLabel(); self.logo.setFixedSize(42, 42); self.logo.setAlignment(Qt.AlignCenter)
        box = QVBoxLayout(); box.setSpacing(0)
        b1 = QLabel("ONEFD Manager"); b1.setObjectName("brand")
        b2 = QLabel("إدارة المشتركين ووثائقهم"); b2.setObjectName("brandSub")
        box.addWidget(b1); box.addWidget(b2)
        h.addWidget(self.logo)
        h.addLayout(box)
        h.addSpacing(22)
        for i, (t, ic) in enumerate(NAV):
            b = QPushButton("  " + t)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setIconSize(QSize(18, 18))
            b.clicked.connect(lambda _=False, k=i: self.goto(k))
            self.nav_btns.append((b, ic))
            h.addWidget(b)
        h.addStretch(1)
        self.bell_btn = QPushButton()
        self.bell_btn.setObjectName("ghost")
        self.bell_btn.setCursor(Qt.PointingHandCursor)
        self.bell_btn.setIconSize(QSize(20, 20))
        self.bell_btn.setToolTip("إشعارات الموقع")
        self.bell_btn.clicked.connect(lambda _=False: self.show_notifications())
        h.addWidget(self.bell_btn)
        self.night_btn = QPushButton()
        self.night_btn.setObjectName("ghost")
        self.night_btn.setCursor(Qt.PointingHandCursor)
        self.night_btn.setIconSize(QSize(20, 20))
        self.night_btn.clicked.connect(self.toggle_night)
        h.addWidget(self.night_btn)
        return f

    def make_stats(self):
        row = QHBoxLayout(); row.setSpacing(12)
        cards = [StatCard("إجمالي المشتركين", "users", "#2563eb"),
                 StatCard("مهام مكتملة", "check-circle", "#16a34a"),
                 StatCard("قيد الانتظار", "clock", "#d97706")]
        for c in cards:
            row.addWidget(c)
        self.stat_sets.append(cards)
        return row

    def build_home(self):
        w = QWidget(); l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0); l.setSpacing(14)
        hero = QFrame(); hero.setObjectName("hero")
        hl = QHBoxLayout(hero); hl.setContentsMargins(26, 22, 26, 22); hl.setSpacing(18)
        self.hero_icon = QLabel(); self.hero_icon.setFixedSize(68, 68); self.hero_icon.setAlignment(Qt.AlignCenter)
        t = QVBoxLayout(); t.setSpacing(4)
        h1 = QLabel("مرحباً بك في ONEFD Manager"); h1.setObjectName("h1")
        sub = QLabel("استورد بيانات الطلبة من الموقع أو من استمارة PDF، ونظّم وثائقهم في مجلد مستقل لكل طالب.")
        sub.setObjectName("muted"); sub.setWordWrap(True)
        t.addWidget(h1); t.addWidget(sub)
        hl.addWidget(self.hero_icon); hl.addLayout(t, 1)
        l.addWidget(hero)
        l.addLayout(self.make_stats())

        row = QHBoxLayout(); row.setSpacing(12)
        for title, subt, ic, fn in [
            ("إضافة طالب", "إدخال بيانات طالب يدوياً", "plus", lambda: (self.goto(1), self.add_student())),
            ("استيراد من الموقع", "تسجيل الدخول وتحميل الاستمارة", "globe", lambda: (self.goto(1), self.import_student())),
            ("استيراد من PDF", "قراءة استمارة محفوظة على الجهاز", "file-text", lambda: (self.goto(1), self.import_from_pdf())),
        ]:
            tile = Tile(title, subt, ic, fn)
            self.tiles.append(tile)
            row.addWidget(tile)
        l.addLayout(row)

        cap = QLabel("آخر المشتركين"); cap.setObjectName("h2")
        l.addWidget(cap)
        self.recent = QListWidget()
        self.recent.setFocusPolicy(Qt.NoFocus)
        l.addWidget(self.recent, 1)
        return w

    def build_students(self):
        w = QWidget(); l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0); l.setSpacing(12)
        l.addLayout(self.make_stats())

        bar = QHBoxLayout(); bar.setSpacing(8)
        bar.addWidget(self.button("إضافة طالب", "plus", self.add_student, "primary"))
        bar.addWidget(self.button("من الموقع", "globe", self.import_student, tip="استيراد طالب من الموقع"))
        bar.addWidget(self.button("من PDF", "file-text", self.import_from_pdf, tip="استيراد من استمارة PDF"))
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("البحث بالاسم أو رقم الهاتف... (Ctrl+F)")
        self.search_action = self.search.addAction(icons.icon("search", self.pal["sub"], 16), QLineEdit.LeadingPosition)
        self.search.textChanged.connect(lambda _=None: self.refresh())
        bar.addWidget(self.search, 1)
        bar.addWidget(self.button("تحديد الكل", "check", self.select_all, "ghost", "sub"))
        bar.addWidget(self.button("تفاصيل", "info", self.show_details))
        bar.addWidget(self.button("طباعة", "printer", self.print_form))
        bar.addWidget(self.button("تصدير", "archive", self.export_zip, tip="ضغط مجلد الطالب في ملف ZIP"))
        bar.addWidget(self.button("بيومتري", "user-check", lambda: self.open_doc("biometric", "بيومتري")))
        bar.addWidget(self.button("حذف", "trash", self.delete_selected, "danger"))
        l.addLayout(bar)

        body = QHBoxLayout(); body.setSpacing(12)
        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(52)
        hh = self.table.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Stretch)
        for c, wd in ((0, 46), (1, 64), (8, 130), (9, 76)):
            hh.setSectionResizeMode(c, QHeaderView.Fixed)
            self.table.setColumnWidth(c, wd)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.table_menu)
        self.table.cellDoubleClicked.connect(lambda *_: self.show_details())
        self.table.itemSelectionChanged.connect(self.update_doc_states)

        self.empty = QFrame(); self.empty.setObjectName("empty")
        el = QVBoxLayout(self.empty); el.setAlignment(Qt.AlignCenter); el.setSpacing(8)
        self.empty_ic = QLabel(); self.empty_ic.setAlignment(Qt.AlignCenter)
        self.empty_t1 = QLabel("لا يوجد مشتركون بعد"); self.empty_t1.setObjectName("h2"); self.empty_t1.setAlignment(Qt.AlignCenter)
        self.empty_t2 = QLabel("أضف طالباً، أو استورد استمارة التسجيل (PDF)، أو استورده من الموقع.")
        self.empty_t2.setObjectName("muted"); self.empty_t2.setAlignment(Qt.AlignCenter)
        el.addWidget(self.empty_ic); el.addWidget(self.empty_t1); el.addWidget(self.empty_t2)
        self.tstack = QStackedWidget()
        self.tstack.addWidget(self.empty)
        self.tstack.addWidget(self.table)
        body.addWidget(self.tstack, 1)

        panel = QFrame(); panel.setObjectName("panel"); panel.setFixedWidth(280)
        pl = QVBoxLayout(panel); pl.setContentsMargins(14, 14, 14, 14); pl.setSpacing(8)
        cap = QLabel("وثائق الطالب"); cap.setObjectName("h2")
        hint = QLabel("حدّد طالباً لمعرفة الوثائق المتوفرة لديه"); hint.setObjectName("muted"); hint.setWordWrap(True)
        pl.addWidget(cap); pl.addWidget(hint); pl.addSpacing(4)
        for key, title, ic, color in config.DOC_TYPES:
            b = DocButton(key, title, ic, color)
            b.clicked.connect(lambda _=False, k=key, t=title: self.open_doc(k, t))
            self.doc_buttons.append(b)
            pl.addWidget(b)
        pl.addStretch(1)
        body.addWidget(panel)
        l.addLayout(body, 1)
        return w

    def build_other(self):
        w = QWidget(); l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0); l.setSpacing(10)
        cap = QLabel("ملاحظات عامة"); cap.setObjectName("h2")
        l.addWidget(cap)
        self.notes = QPlainTextEdit()
        self.notes_path = os.path.join(config.BASE_DIR, "notes.txt")
        if os.path.exists(self.notes_path):
            try:
                self.notes.setPlainText(open(self.notes_path, encoding="utf-8").read())
            except Exception:
                pass
        self.notes.textChanged.connect(self.save_notes)
        l.addWidget(self.notes, 1)
        l.addWidget(self.button("فتح مجلد ONEFD_Workspace", "folder", lambda: open_path(config.WORKSPACE)))
        return w

    def save_notes(self):
        try:
            with open(self.notes_path, "w", encoding="utf-8") as f:
                f.write(self.notes.toPlainText())
        except Exception:
            pass

    def build_exam(self):
        w = QWidget(); l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0)
        card = QFrame(); card.setObjectName("card")
        cl = QVBoxLayout(card); cl.setContentsMargins(26, 24, 26, 24); cl.setSpacing(6)
        t = QLabel("الفرض الإلكتروني"); t.setObjectName("h1")
        s = QLabel("هذا القسم محجوز للمرحلة القادمة. حالياً يمكنك إرفاق ملفات الفرضين وحلولهما لكل طالب "
                   "من لوحة «وثائق الطالب» في صفحة المشتركين.")
        s.setObjectName("muted"); s.setWordWrap(True)
        cl.addWidget(t); cl.addWidget(s)
        l.addWidget(card)
        l.addStretch(1)
        return w

    def build_settings(self):
        w = QWidget(); l = QVBoxLayout(w)
        l.setContentsMargins(0, 0, 0, 0); l.setSpacing(12)

        card = QFrame(); card.setObjectName("card")
        cl = QVBoxLayout(card); cl.setContentsMargins(22, 18, 22, 18); cl.setSpacing(10)
        t = QLabel("إعدادات الاستيراد"); t.setObjectName("h2"); cl.addWidget(t)
        form = QFormLayout(); form.setSpacing(10)
        self.e_login = QLineEdit(self.cfg["login_url"])
        self.e_status = QLineEdit(self.cfg["status_url"])
        self.c_engine = QComboBox()
        for label, val in (("تلقائي — اتصال مباشر سريع بدون متصفح (موصى به)", "auto"),
                           ("اتصال مباشر فقط", "http"),
                           ("متصفح مخفي (أبطأ)", "browser"),
                           ("متصفح ظاهر (للتشخيص فقط)", "browser_visible")):
            self.c_engine.addItem(label, val)
        self.c_engine.setCurrentIndex(max(self.c_engine.findData(self.cfg.get("engine", "auto")), 0))
        self.s_to = QSpinBox(); self.s_to.setRange(10, 120); self.s_to.setValue(int(self.cfg["timeout"]))
        form.addRow("رابط تسجيل الدخول:", self.e_login)
        form.addRow("رابط حالة التسجيل (اختياري):", self.e_status)
        form.addRow("مهلة الانتظار (ثانية):", self.s_to)
        form.addRow("طريقة الاتصال:", self.c_engine)
        self.c_mon = QCheckBox("مراقبة الموقع وإشعاري بكل جديد (فروض، حلول، استدعاءات، كشف النقاط...)")
        self.c_mon.setChecked(bool(self.cfg.get("monitor_enabled", True)))
        self.s_mon = QSpinBox(); self.s_mon.setRange(2, 120); self.s_mon.setSuffix(" دقيقة")
        self.s_mon.setValue(int(self.cfg.get("monitor_minutes", 10)))
        form.addRow("", self.c_mon)
        form.addRow("الفحص كل:", self.s_mon)
        cl.addLayout(form)
        row = QHBoxLayout()
        row.addWidget(self.button("حفظ الإعدادات", "check", self.save_cfg, "primary"))
        row.addStretch(1)
        cl.addLayout(row)
        l.addWidget(card)

        card2 = QFrame(); card2.setObjectName("card")
        c2 = QVBoxLayout(card2); c2.setContentsMargins(22, 18, 22, 18); c2.setSpacing(8)
        t2 = QLabel("أدوات التشخيص"); t2.setObjectName("h2"); c2.addWidget(t2)
        d = QLabel("إذا لم يلتقط البرنامج حقول الموقع: شغّل «فحص صفحة الدخول» ثم أرسل محتوى مجلد Debug "
                   "(ملف diagnose.txt وملف HTML ولقطة الشاشة) لضبط المحددات.")
        d.setObjectName("muted"); d.setWordWrap(True); c2.addWidget(d)
        r2 = QHBoxLayout()
        r2.addWidget(self.button("فحص صفحة الدخول", "tool", self.run_diagnose))
        r2.addWidget(self.button("فتح مجلد Debug", "folder", lambda: open_path(config.DEBUG_DIR)))
        r2.addWidget(self.button("فتح مجلد الطلبة", "folder", lambda: open_path(config.WORKSPACE)))
        r2.addStretch(1)
        c2.addLayout(r2)
        l.addWidget(card2)
        l.addStretch(1)
        return w

    def build_statusbar(self):
        f = QFrame(); f.setObjectName("status")
        h = QHBoxLayout(f); h.setContentsMargins(14, 8, 14, 8); h.setSpacing(10)
        self.status_icon = QLabel(); self.status_icon.setFixedSize(20, 20)
        self.status_text = QLabel("النظام جاهز.")
        h.addWidget(self.status_icon)
        h.addWidget(self.status_text, 1)
        self.status_kind = "ok"
        return f

    # ------------------------------------------------------------ الثيم والتنقل
    def apply_theme(self):
        self.pal = p = styles.palette(self.night)
        self.setStyleSheet(styles.build(p))
        self.logo.setPixmap(icons.pixmap("cap", "#ffffff", 22))
        self.logo.setStyleSheet(f"background:{p['primary']}; border-radius:12px;")
        self.hero_icon.setPixmap(icons.pixmap("cap", "#ffffff", 34))
        self.hero_icon.setStyleSheet(f"background:{p['primary']}; border-radius:18px;")
        roles = {"text": p["text"], "white": "#ffffff", "primary": p["primary"], "danger": p["danger"], "sub": p["sub"]}
        for btn, name, role in self.iconed:
            btn.setIcon(icons.icon(name, roles.get(role, p["text"]), 18))
        self.style_nav()
        for cards in self.stat_sets:
            for c in cards:
                c.restyle(p)
        for d in self.doc_buttons:
            d.restyle(p)
        for t in self.tiles:
            t.restyle(p)
        self.search_action.setIcon(icons.icon("search", p["sub"], 16))
        self.night_btn.setIcon(icons.icon("sun" if self.night else "moon", p["sub"], 20))
        self.update_bell()
        self.night_btn.setToolTip("الوضع النهاري" if self.night else "الوضع الليلي")
        self.empty_ic.setPixmap(icons.pixmap("inbox", p["sub"], 44))
        self.set_status_icon()
        self.refresh()

    def style_nav(self):
        cur = self.pages.currentIndex()
        for i, (b, ic) in enumerate(self.nav_btns):
            b.setChecked(i == cur)
            b.setIcon(icons.icon(ic, self.pal["primary"] if i == cur else self.pal["sub"], 18))

    def goto(self, i):
        self.pages.setCurrentIndex(i)
        self.style_nav()
        self.refresh()

    def toggle_night(self):
        self.night = not self.night
        self.cfg["night_mode"] = self.night
        config.save_settings(self.cfg)
        self.apply_theme()

    def focus_search(self):
        self.goto(1)
        self.search.setFocus()

    def save_cfg(self):
        self.cfg.update(login_url=self.e_login.text().strip(), status_url=self.e_status.text().strip(),
                        engine=self.c_engine.currentData(), timeout=self.s_to.value(),
                        monitor_enabled=self.c_mon.isChecked(), monitor_minutes=self.s_mon.value())
        config.save_settings(self.cfg)
        self.restart_monitor()
        self.say("تم حفظ الإعدادات")

    # ------------------------------------------------------------ الحالة والتقدم
    def set_status_icon(self):
        p = self.pal
        name, color = {"ok": ("check-circle", p["success"]), "err": ("alert", p["danger"]),
                       "info": ("info", p["primary"])}.get(self.status_kind, ("info", p["primary"]))
        self.status_icon.setPixmap(icons.pixmap(name, color, 18))
        self.status_text.setStyleSheet(f"color:{color}; font-weight:700;")

    def say(self, msg, ok=True, kind=None):
        self.status_kind = kind or ("ok" if ok else "err")
        self.status_text.setText(msg)
        self.set_status_icon()

    def show_progress(self):
        self.progress.setVisible(True)

    def hide_progress(self):
        self.progress.setVisible(False)

    def ask(self, title, text, yes="نعم", no="لا"):
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setText(text)
        box.setIcon(QMessageBox.Question)
        y = box.addButton(yes, QMessageBox.YesRole)
        box.addButton(no, QMessageBox.NoRole)
        box.exec_()
        return box.clickedButton() is y

    # ------------------------------------------------------------ البيانات والجدول
    def refresh(self):
        total, done, wait = db.stats()
        for cards in self.stat_sets:
            cards[0].set_value(total); cards[1].set_value(done); cards[2].set_value(wait)

        keep = self.current_id()
        query = self.search.text()
        rows = db.all_students(query)
        p = self.pal

        self.recent.clear()
        for s in list(reversed(db.all_students()))[:6]:
            self.recent.addItem(QListWidgetItem(f"{s['name']}   —   المستوى {s['level'] or '—'}   —   {s['wilaya'] or '—'}"))

        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            chk = QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            chk.setCheckState(Qt.Unchecked)
            self.table.setItem(r, 0, chk)
            vals = [s["id"], s["name"], s["phone"], s["username"],
                    "••••••" if s["password"] else "", s["level"], s["wilaya"]]
            for c, val in enumerate(vals, start=1):
                it = QTableWidgetItem(str(val) if val not in (None, "") else "—")
                it.setTextAlignment(Qt.AlignCenter)
                if c == 1:
                    it.setData(Qt.UserRole, s["id"])
                if c == 2:
                    f = it.font(); f.setBold(True); it.setFont(f)
                self.table.setItem(r, c, it)
            self.table.setCellWidget(r, 8, self.centered(make_badge(s["status"] or db.STATUS_STOPPED,
                                                                     status_kind(s["status"]), p)))
            fb = QPushButton()
            fb.setObjectName("iconbtn")
            fb.setCursor(Qt.PointingHandCursor)
            fb.setIcon(icons.icon("folder", p["warning"], 20))
            fb.setIconSize(QSize(20, 20))
            fb.setToolTip("فتح مجلد الطالب")
            fb.setEnabled(bool(s["folder"]))
            fb.clicked.connect(lambda _=False, path=s["folder"]: open_path(path))
            self.table.setCellWidget(r, 9, self.centered(fb))
            if keep is not None and s["id"] == keep:
                self.table.selectRow(r)
        self.table.blockSignals(False)

        self.tstack.setCurrentIndex(1 if rows else 0)
        if query.strip() and not rows:
            self.empty_t1.setText("لا توجد نتائج مطابقة")
            self.empty_t2.setText("جرّب كلمة بحث أخرى.")
        else:
            self.empty_t1.setText("لا يوجد مشتركون بعد")
            self.empty_t2.setText("أضف طالباً، أو استورد استمارة التسجيل (PDF)، أو استورده من الموقع.")
        self.update_doc_states()

    def centered(self, widget):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(4, 0, 4, 0)
        h.addStretch(1); h.addWidget(widget); h.addStretch(1)
        return w

    def row_id(self, r):
        it = self.table.item(r, 1)
        return it.data(Qt.UserRole) if it else None

    def checked_ids(self):
        ids = []
        for r in range(self.table.rowCount()):
            it = self.table.item(r, 0)
            if it and it.checkState() == Qt.Checked:
                ids.append(self.row_id(r))
        return ids

    def current_id(self):
        r = self.table.currentRow()
        if r >= 0 and self.table.item(r, 1):
            return self.row_id(r)
        ids = self.checked_ids()
        return ids[0] if ids else None

    def need_student(self):
        sid = self.current_id()
        if sid is None:
            self.say("اختر طالباً أولاً", False)
        return sid

    def select_all(self):
        n = self.table.rowCount()
        all_on = n > 0 and all(self.table.item(r, 0).checkState() == Qt.Checked for r in range(n))
        for r in range(n):
            self.table.item(r, 0).setCheckState(Qt.Unchecked if all_on else Qt.Checked)

    def update_doc_states(self):
        sid = self.current_id()
        s = db.get(sid) if sid is not None else None
        for b in self.doc_buttons:
            if s is None:
                b.set_state(None, self.pal)
            else:
                b.set_state(storage.find_doc(s["folder"], b.key) is not None, self.pal)

    def table_menu(self, pos):
        idx = self.table.indexAt(pos)
        if not idx.isValid():
            return
        self.table.selectRow(idx.row())
        sid = self.row_id(idx.row())
        s = db.get(sid)
        if not s:
            return
        p = self.pal
        m = QMenu(self)

        def act(text, icon_name, fn, color=None):
            a = m.addAction(icons.icon(icon_name, color or p["text"], 16), text)
            a.triggered.connect(lambda _=False, f=fn: f())

        act("تفاصيل الطالب", "info", self.show_details)
        act("فتح مجلد الطالب", "folder", lambda: open_path(s["folder"]))
        if s["username"] and s["password"]:
            linked = monitor.has_session(sid)
            act("إعادة ربط الحساب بالموقع" if linked else "ربط الحساب بالموقع (إشعارات الجديد)", "link",
                lambda: self.link_student(sid))
            if linked:
                act("رفع الوثائق المطلوبة إلى الموقع", "link", lambda: self.upload_docs(sid))
        m.addSeparator()
        act("نسخ اسم المستخدم", "copy", lambda: QApplication.clipboard().setText(s["username"] or ""))
        act("نسخ كلمة المرور", "copy", lambda: QApplication.clipboard().setText(s["password"] or ""))
        act("نسخ رقم الهاتف", "copy", lambda: QApplication.clipboard().setText(s["phone"] or ""))
        m.addSeparator()
        sub = m.addMenu("تغيير الحالة")
        for st in (db.STATUS_DONE, db.STATUS_PENDING, db.STATUS_STOPPED):
            a = sub.addAction(st)
            a.triggered.connect(lambda _=False, v=st: self.set_status(sid, v))
        m.addSeparator()
        act("حذف الطالب", "trash", lambda: self.delete_student(sid), p["danger"])
        m.exec_(self.table.viewport().mapToGlobal(pos))

    def set_status(self, sid, value):
        db.update(sid, status=value)
        self.refresh()
        self.say(f"تم تغيير الحالة إلى «{value}»")

    # ------------------------------------------------------------ الطلبة
    def add_student(self):
        d = StudentDialog(parent=self)
        if d.exec_():
            v = d.values()
            if not v["name"]:
                self.say("الاسم مطلوب", False)
                return
            sid = db.add(**v)
            folder = storage.folder_for(v["name"], "", str(sid))
            db.update(sid, folder=folder)
            self.refresh()
            self.say(f"تمت إضافة الطالب {v['name']} بنجاح")

    def edit_student(self, sid):
        s = db.get(sid)
        d = StudentDialog(s, self)
        if d.exec_():
            db.update(sid, **d.values())
            self.refresh()
            self.say("تم تعديل بيانات الطالب")

    def delete_student(self, sid):
        s = db.get(sid)
        if s and self.ask("حذف طالب", f"حذف الطالب «{s['name']}»؟\n(لن تُحذف ملفاته من القرص)", "حذف", "إلغاء"):
            db.delete(sid)
            self.refresh()
            self.say("تم حذف الطالب")

    def delete_selected(self):
        ids = self.checked_ids() or ([self.current_id()] if self.current_id() is not None else [])
        if not ids:
            self.say("اختر طالباً أولاً", False)
            return
        if self.ask("حذف", f"حذف {len(ids)} من المشتركين؟\n(لن تُحذف ملفاتهم من القرص)", "حذف", "إلغاء"):
            for i in ids:
                db.delete(i)
            self.refresh()
            self.say("تم الحذف")

    def show_details(self):
        sid = self.need_student()
        if sid is None:
            return
        s = db.get(sid)
        DetailsDialog(s, lambda: self.edit_student(sid), lambda: self.delete_student(sid), self).exec_()

    # ------------------------------------------------------------ الوثائق
    def student_folder(self, s):
        if not s["folder"] or not os.path.isdir(s["folder"]):
            s["folder"] = storage.folder_for(s["name"], "", str(s["id"]))
            db.update(s["id"], folder=s["folder"])
        return s["folder"]

    def open_doc(self, key, title):
        sid = self.need_student()
        if sid is None:
            return
        s = db.get(sid)
        folder = self.student_folder(s)
        p = storage.find_doc(folder, key)
        if p:
            open_path(p)
            return
        if not self.ask(title, f"لا يوجد ملف «{title}» لهذا الطالب.\nهل تريد إرفاق ملف الآن؟", "إرفاق ملف", "إلغاء"):
            return
        src, _ = QFileDialog.getOpenFileName(self, f"اختر ملف {title}")
        if src:
            shutil.copy2(src, os.path.join(folder, f"{key}__{os.path.basename(src)}"))
            self.update_doc_states()
            self.say(f"تم إرفاق «{title}»")

    def print_form(self):
        sid = self.need_student()
        if sid is None:
            return
        s = db.get(sid)
        p = storage.find_doc(self.student_folder(s), "form")
        if not p:
            self.say("لا توجد استمارة لهذا الطالب", False)
            return
        open_path(p)      # يفتح الملف ببرنامج PDF الافتراضي ومنه الطباعة Ctrl+P

    def export_zip(self):
        sid = self.need_student()
        if sid is None:
            return
        s = db.get(sid)
        folder = self.student_folder(s)
        os.makedirs(config.EXPORTS, exist_ok=True)
        out = shutil.make_archive(os.path.join(config.EXPORTS, os.path.basename(folder)), "zip", folder)
        self.say(f"تم إنشاء الأرشيف: {os.path.basename(out)}")
        open_path(config.EXPORTS)

    # ------------------------------------------------------------ الاستيراد
    def save_student(self, fields, reg_no):
        """يضيف الطالب، أو يحدّث الموجود بنفس رقم التسجيل (دون مسح الحقول المملوءة)."""
        old = db.find_by_reg(reg_no)
        if old:
            keep = {k: v for k, v in fields.items() if v not in ("", None) and k != "status"}
            db.update(old["id"], **keep)
            return old["id"], True
        return db.add(**fields), False

    def import_from_pdf(self):
        """إضافة طالب من ملف استمارة PDF محفوظ على الجهاز (بدون الدخول للموقع)."""
        src, _ = QFileDialog.getOpenFileName(self, "اختر استمارة التسجيل (PDF)", "", "PDF (*.pdf)")
        if not src:
            return
        info = pdf_reader.parse(src)
        if not (info["surname"] or info["firstname"]):
            self.say("تعذر قراءة بيانات الاستمارة — تأكد أنه ملف استمارة التسجيل الأصلي", False)
            return
        old = db.find_by_reg(info["reg_no"]) or {}
        data = dict(name=f"{info['surname']} {info['firstname']}".strip(), phone=info["phone"],
                    level=info["level_code"], wilaya=info["wilaya"],
                    username=old.get("username", ""), password=old.get("password", ""))
        d = StudentDialog(data, self, title="مراجعة بيانات الاستمارة",
                          hint="راجع البيانات المستخرجة. اسم المستخدم وكلمة المرور غير موجودين في الاستمارة، أضفهما إن رغبت.",
                          icon_name="file-text")
        if not d.exec_():
            return
        folder = storage.folder_for(info["surname"], info["firstname"], info["reg_no"])
        storage.store_form(src, folder, info["reg_no"])
        fields = dict(d.values(), folder=folder, birth=info["birth"], form_no=info["form_no"],
                      reg_no=info["reg_no"], reg_date=info["reg_date"], status=db.STATUS_STOPPED)
        _, updated = self.save_student(fields, info["reg_no"])
        self.refresh()
        self.say(f"تم تحديث الطالب {fields['name']}" if updated else f"تمت إضافة الطالب {fields['name']} بنجاح")

    def import_student(self):
        if self.worker and self.worker.isRunning():
            self.say("عملية استيراد جارية بالفعل", False)
            return
        d = ImportDialog(self)
        if not d.exec_():
            return
        u, p = d.values()
        if not u or not p:
            self.say("أدخل اسم المستخدم وكلمة المرور", False)
            return
        self.cfg = config.load_settings()
        self.link_target = None
        self.start_worker(ImportStudentWorker(u, p, self.cfg, self))

    def start_worker(self, w):
        self.worker = w
        w.status.connect(lambda m: self.say(m, kind="info"))
        w.captcha_needed.connect(self.on_captcha)
        w.finished_ok.connect(self.on_import_ok)
        w.failed.connect(lambda m: self.say("فشل: " + m, False))
        w.finished.connect(self.hide_progress)
        self.show_progress()
        w.start()

    def link_student(self, sid):
        s = db.get(sid)
        if not s or not s["username"] or not s["password"]:
            self.say("أضف اسم المستخدم وكلمة المرور للطالب أولاً (تعديل)", False)
            return
        if self.worker and self.worker.isRunning():
            self.say("عملية جارية بالفعل", False)
            return
        self.cfg = config.load_settings()
        self.link_target = sid
        self.start_worker(ImportStudentWorker(s["username"], s["password"], self.cfg, self, link_only=True))

    def upload_docs(self, sid):
        s = db.get(sid)
        if not s or not monitor.has_session(sid):
            self.say("اربط الحساب بالموقع أولاً", False)
            return
        if getattr(self, "up", None) and self.up.isRunning():
            self.say("عملية رفع جارية", False)
            return
        files, _ = QFileDialog.getOpenFileNames(
            self, "اختر الوثيقتين المطلوبتين (حدّدهما معاً بالترتيب)", s.get("folder") or "",
            "ملفات (*.pdf *.jpg *.jpeg *.png);;الكل (*.*)")
        if not files:
            return
        if len(files) != 2 and QMessageBox.question(
                self, "تأكيد", f"اخترت {len(files)} ملف، والموقع يطلب وثيقتين عادةً. متابعة؟") != QMessageBox.Yes:
            return
        folder = s.get("folder")
        if folder and os.path.isdir(folder):                 # نسخة في مجلد الطالب
            for i, f in enumerate(files, 1):
                try:
                    shutil.copy(f, os.path.join(folder, f"Document_requis_{i}{os.path.splitext(f)[1]}"))
                except Exception:
                    pass
        self.cfg = config.load_settings()
        w = UploadWorker(sid, files, self.cfg, self)
        self.up = w
        w.status.connect(lambda m: self.say(m, kind="info"))
        w.finished_ok.connect(lambda m: (self.say(m), self.monitor and self.monitor.scan_now()))
        w.failed.connect(lambda m: self.say("فشل الرفع: " + m, False))
        w.finished.connect(self.hide_progress)
        self.show_progress()
        w.start()

    def on_captcha(self, png):
        d = CaptchaDialog(png, self)
        ok = d.exec_()
        self.worker.provide_captcha(d.text() if ok else "")

    def on_import_ok(self, info):
        if info.get("link_only"):
            sid = self.link_target
            if sid is not None:
                monitor.write_session(sid, info["session"])
                if self.monitor:
                    self.monitor.scan_now()
                s = db.get(sid) or {}
                self.say(f"تم ربط حساب {s.get('name', '')} — ستصلك إشعارات كل جديد")
            return
        fields = dict(name=info["name"], phone=info["phone"], username=info["username"],
                      password=info["password"], level=info["level"], wilaya=info["wilaya"],
                      status=db.STATUS_STOPPED, folder=info["folder"], form_no=info["form_no"],
                      reg_no=info["reg_no"], reg_date=info["reg_date"], birth=info["birth"])
        sid, updated = self.save_student(fields, info["reg_no"])
        if info.get("session"):
            monitor.write_session(sid, info["session"])       # ربط تلقائي بالمراقبة
            if self.monitor:
                self.monitor.scan_now()
        self.refresh()
        self.say(f"تم تحديث الطالب {info['name']}" if updated else f"تمت إضافة الطالب {info['name']} بنجاح")

    # ------------------------------------------------------------ المراقبة والإشعارات
    def setup_tray(self):
        self.tray = None
        try:
            if not QSystemTrayIcon.isSystemTrayAvailable():
                return
            self.tray = QSystemTrayIcon(icons.icon("cap", "#2563eb", 32), self)
            self.tray.setToolTip("ONEFD Manager — مراقبة الموقع")
            menu = QMenu()
            menu.addAction("فتح ONEFD Manager").triggered.connect(lambda _=False: self.show_window())
            menu.addAction("فحص الموقع الآن").triggered.connect(lambda _=False: self.monitor and self.monitor.scan_now())
            menu.addAction("الإشعارات").triggered.connect(lambda _=False: self.show_notifications())
            menu.addSeparator()
            menu.addAction("خروج").triggered.connect(lambda _=False: self.quit_app())
            self._tray_menu = menu
            self.tray.setContextMenu(menu)
            self.tray.messageClicked.connect(self.show_notifications)
            self.tray.activated.connect(lambda reason: self.show_window() if reason == QSystemTrayIcon.Trigger else None)
            self.tray.show()
            QApplication.setQuitOnLastWindowClosed(False)
        except Exception:
            self.tray = None

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self._quitting = True
        self.close()

    def start_monitor(self):
        if not self.cfg.get("monitor_enabled", True) or self.monitor:
            return
        self.monitor = MonitorWorker(config.load_settings(), self)
        self.monitor.events.connect(self.on_monitor_events)
        self.monitor.expired.connect(self.on_monitor_expired)
        self.monitor.status.connect(lambda m: self.say(m, kind="info"))
        self.monitor.start()

    def stop_monitor(self):
        if self.monitor:
            self.monitor.stop()
            self.monitor.wait(3000)
            self.monitor = None

    def restart_monitor(self):
        self.stop_monitor()
        self.start_monitor()

    def notify(self, title, text):
        self.say(f"{title}: {text}" if text else title, kind="info")
        QApplication.beep()
        if self.tray:
            self.tray.showMessage(title, text or " ", QSystemTrayIcon.Information, 12000)

    def on_monitor_events(self, evs):
        labels = {"e_hw": "الفرض الإلكتروني", "hw1": "الفرض الأول", "hw2": "الفرض الثاني",
                  "hw1_sol": "حلول الفرض الأول", "hw2_sol": "حلول الفرض الثاني",
                  "confirmed": "التسجيل المؤكد", "level_call": "استدعاء إثبات المستوى",
                  "grades": "كشف النقاط", "certificate": "شهادة التسجيل", "level_cert": "شهادة إثبات المستوى"}
        for ev in evs:
            lab = labels.get(ev.get("key"))
            if ev.get("key") == "confirmed":
                db.update(ev["student_id"], status=db.STATUS_DONE)
            if lab:
                ev["title"] = f"{lab} — {ev['title']}" if lab not in ev["title"] else ev["title"]
            title = f"{ev['student_name']}: جديد — {ev['title']}"
            detail = "تم تنزيل الملف تلقائياً إلى مجلد الطالب" if ev.get("saved") else ""
            db.add_notification(ev["student_id"], ev["kind"], title, detail, ev.get("url", ""))
        first = evs[0]
        more = f" (+{len(evs) - 1})" if len(evs) > 1 else ""
        self.notify("جديد في الموقع" + more, f"{first['student_name']}: {first['title']}")
        self.update_bell()
        self.refresh()

    def on_monitor_expired(self, sid, name):
        title = f"انتهت جلسة {name} في الموقع"
        db.add_notification(sid, "expired", title, "انقر بزر الفأرة الأيمن على الطالب ← إعادة ربط الحساب بالموقع")
        self.notify(title, "أعد ربط الحساب (كابتشا) لاستمرار الإشعارات")
        self.update_bell()

    def update_bell(self):
        n = db.unseen_count()
        self.bell_btn.setText(f" {n}" if n else "")
        color = self.pal["danger"] if n else self.pal["sub"]
        self.bell_btn.setIcon(icons.icon("bell", color, 20))

    def show_notifications(self):
        NotificationsDialog(db.list_notifications(60), self).exec_()
        db.mark_all_seen()
        self.update_bell()

    # ------------------------------------------------------------ التشخيص
    def run_diagnose(self):
        if self.diag and self.diag.isRunning():
            return
        self.cfg = config.load_settings()
        self.diag = DiagnoseWorker(self.cfg, self)
        self.diag.status.connect(lambda m: self.say(m, kind="info"))
        self.diag.done.connect(self.on_diag_done)
        self.diag.failed.connect(lambda m: self.say("فشل الفحص: " + m, False))
        self.diag.finished.connect(self.hide_progress)
        self.show_progress()
        self.diag.start()

    def on_diag_done(self, path):
        self.say("تم حفظ تقرير الفحص في مجلد Debug")
        open_path(path)

    def closeEvent(self, event):
        if self.tray and self.tray.isVisible() and not self._quitting and self.cfg.get("monitor_enabled", True):
            event.ignore()
            self.hide()
            if not self._tray_hint:
                self._tray_hint = True
                self.tray.showMessage("ONEFD Manager يعمل في الخلفية", "يراقب الموقع ويُشعرك بكل جديد. للخروج: الأيقونة بجانب الساعة ← خروج.",
                                      QSystemTrayIcon.Information, 8000)
            return
        self.stop_monitor()
        try:
            if self.worker and self.worker.isRunning():
                self.worker.provide_captcha("")
                self.worker.wait(3000)
        except Exception:
            pass
        event.accept()
        QApplication.quit()


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.RightToLeft)
    app.setFont(QFont("Segoe UI", 10))
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()

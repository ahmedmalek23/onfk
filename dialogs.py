from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QPixmap, QFont
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QFormLayout, QApplication, QFrame, QComboBox, QListWidget, QListWidgetItem)

import icons
import styles
import db

LEVELS = ["", "111", "112", "113", "211", "212", "213", "311", "312", "313", "321", "322", "323"]
WILAYAS = ["", "الطارف", "عنابة", "قالمة", "سكيكدة", "سوق أهراس", "تبسة", "قسنطينة", "باتنة", "الجزائر",
           "وهران", "سطيف", "بجاية", "تيزي وزو", "بسكرة", "ورقلة", "غرداية", "أخرى"]


def _pal(parent):
    return getattr(parent, "pal", None) or styles.palette(False)


def status_kind(status):
    if status == db.STATUS_DONE:
        return "done"
    if status == db.STATUS_PENDING:
        return "wait"
    return "stop"


def make_badge(text, kind, pal):
    colors = {"done": (pal["success"], pal["success_soft"]),
              "wait": (pal["warning"], pal["warning_soft"]),
              "stop": (pal["sub"], pal["slate_soft"])}
    fg, bg = colors.get(kind, colors["stop"])
    lab = QLabel(text)
    lab.setAlignment(Qt.AlignCenter)
    lab.setStyleSheet(f"color:{fg}; background:{bg}; border-radius:10px; padding:3px 12px; "
                      f"font-weight:700; font-size:9pt;")
    return lab


def title_block(icon_name, title, subtitle, pal):
    """رأس موحّد للنوافذ: أيقونة داخل مربع ملوّن + عنوان + وصف."""
    row = QHBoxLayout()
    ic = QLabel()
    ic.setFixedSize(44, 44)
    ic.setAlignment(Qt.AlignCenter)
    ic.setPixmap(icons.pixmap(icon_name, pal["primary"], 22))
    ic.setStyleSheet(f"background:{styles.tint(pal['primary'], 0.12)}; border-radius:12px;")
    box = QVBoxLayout()
    box.setSpacing(0)
    t = QLabel(title); t.setObjectName("h2")
    box.addWidget(t)
    if subtitle:
        s = QLabel(subtitle); s.setObjectName("muted"); s.setWordWrap(True)
        box.addWidget(s)
    row.addWidget(ic)
    row.addLayout(box, 1)
    return row


class CaptchaDialog(QDialog):
    def __init__(self, png_bytes, parent=None):
        super().__init__(parent)
        pal = _pal(parent)
        self.setWindowTitle("تأكيد الكابتشا")
        self.setMinimumWidth(360)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addLayout(title_block("alert", "أدخل رمز التحقق", "اكتب الأحرف الظاهرة في الصورة ثم اضغط Enter", pal))
        frame = QFrame(); frame.setObjectName("card")
        fl = QVBoxLayout(frame)
        pm = QPixmap()
        pm.loadFromData(png_bytes)
        img = QLabel()
        img.setAlignment(Qt.AlignCenter)
        if not pm.isNull():
            img.setPixmap(pm.scaledToWidth(min(320, max(pm.width(), 220)), Qt.SmoothTransformation))
        fl.addWidget(img)
        lay.addWidget(frame)
        self.edit = QLineEdit()
        self.edit.setAlignment(Qt.AlignCenter)
        self.edit.setPlaceholderText("رمز التحقق")
        self.edit.setStyleSheet("font-size:16pt; letter-spacing:6px; padding:8px;")
        self.edit.returnPressed.connect(self.accept)
        lay.addWidget(self.edit)
        ok = QPushButton("تأكيد  (Enter)")
        ok.setObjectName("primary")
        ok.setMinimumHeight(40)
        ok.clicked.connect(self.accept)
        lay.addWidget(ok)
        self.edit.setFocus()

    def text(self):
        return self.edit.text().strip()


class ImportDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        pal = _pal(parent)
        self.setWindowTitle("استيراد طالب من الموقع")
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addLayout(title_block("globe", "استيراد طالب مسجّل مسبقاً",
                                  "أدخل بيانات حساب الطالب في الموقع. تُدخل الكابتشا يدوياً في الخطوة التالية.", pal))
        form = QFormLayout()
        form.setSpacing(10)
        self.user = QLineEdit()
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        form.addRow("اسم المستخدم:", self.user)
        form.addRow("كلمة المرور:", self.pw)
        lay.addLayout(form)
        b = QPushButton("بدء الاستيراد")
        b.setObjectName("primary")
        b.setMinimumHeight(40)
        b.clicked.connect(self.accept)
        lay.addWidget(b)
        self.user.setFocus()

    def values(self):
        return self.user.text().strip(), self.pw.text()


class StudentDialog(QDialog):
    def __init__(self, data=None, parent=None, title=None, hint=None, icon_name="user"):
        super().__init__(parent)
        data = data or {}
        pal = _pal(parent)
        self.setWindowTitle(title or ("تعديل بيانات الطالب" if data else "إضافة طالب"))
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addLayout(title_block(icon_name, self.windowTitle(), hint, pal))
        form = QFormLayout()
        form.setSpacing(10)
        self.name = QLineEdit(data.get("name", ""))
        self.phone = QLineEdit(data.get("phone", ""))
        self.username = QLineEdit(data.get("username", ""))
        self.password = QLineEdit(data.get("password", ""))
        self.level = QComboBox(); self.level.setEditable(True); self.level.addItems(LEVELS)
        self.level.setCurrentText(data.get("level", ""))
        self.wilaya = QComboBox(); self.wilaya.setEditable(True); self.wilaya.addItems(WILAYAS)
        self.wilaya.setCurrentText(data.get("wilaya", ""))
        form.addRow("الاسم واللقب:", self.name)
        form.addRow("الهاتف:", self.phone)
        form.addRow("اسم المستخدم:", self.username)
        form.addRow("كلمة المرور:", self.password)
        form.addRow("المستوى:", self.level)
        form.addRow("الولاية (المركز):", self.wilaya)
        lay.addLayout(form)
        row = QHBoxLayout()
        ok = QPushButton("حفظ"); ok.setObjectName("primary"); ok.setMinimumHeight(38)
        no = QPushButton("إلغاء"); no.setMinimumHeight(38)
        ok.clicked.connect(self.accept)
        no.clicked.connect(self.reject)
        row.addWidget(ok, 2)
        row.addWidget(no, 1)
        lay.addLayout(row)

    def values(self):
        return dict(name=self.name.text().strip(), phone=self.phone.text().strip(),
                    username=self.username.text().strip(), password=self.password.text(),
                    level=self.level.currentText().strip(), wilaya=self.wilaya.currentText().strip())


class DetailsDialog(QDialog):
    """بطاقة الطالب: صورة رمزية + حالة + حقول بزر نسخ لكل حقل."""
    ROWS = [("رقم التسجيل", "reg_no"), ("المستوى والشعبة", "level"), ("اسم المستخدم", "username"),
            ("كلمة المرور", "password"), ("رقم الهاتف", "phone"), ("الولاية (المركز)", "wilaya"),
            ("تاريخ الميلاد", "birth"), ("رقم الاستمارة", "form_no"), ("تاريخ التسجيل", "reg_date")]

    def __init__(self, s, on_edit, on_delete, parent=None):
        super().__init__(parent)
        pal = _pal(parent)
        self.setWindowTitle(f"معلومات الطالب: {s['name']}")
        self.setMinimumWidth(500)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(6)

        head = QHBoxLayout()
        parts = [p for p in (s["name"] or "?").split() if p]
        initials = "".join(p[0] for p in parts[:2]).upper() or "?"
        av = QLabel(initials); av.setAlignment(Qt.AlignCenter); av.setFixedSize(52, 52)
        av.setStyleSheet(f"background:{pal['primary']}; color:white; border-radius:26px; font-weight:800; font-size:14pt;")
        box = QVBoxLayout(); box.setSpacing(2)
        nm = QLabel(s["name"] or "—"); nm.setObjectName("h2")
        nm.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.addWidget(nm)
        b = QHBoxLayout()
        b.addWidget(make_badge(s["status"] or db.STATUS_STOPPED, status_kind(s["status"]), pal))
        b.addStretch(1)
        box.addLayout(b)
        head.addWidget(av)
        head.addLayout(box, 1)
        lay.addLayout(head)
        lay.addSpacing(8)

        lines = []
        for label, key in self.ROWS:
            val = str(s.get(key, "") or "")
            if key == "reg_no" and not val:
                val = str(s["id"])
            lines.append(f"{label}: {val}")
            row = QFrame(); row.setObjectName("detailRow")
            h = QHBoxLayout(row)
            h.setContentsMargins(4, 8, 4, 8)
            lab = QLabel(label); lab.setObjectName("detailLabel"); lab.setMinimumWidth(130)
            v = QLabel(val or "—"); v.setObjectName("detailValue")
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            cp = QPushButton(); cp.setObjectName("iconbtn"); cp.setToolTip("نسخ")
            cp.setIcon(icons.icon("copy", pal["primary"], 16)); cp.setIconSize(QSize(16, 16))
            cp.clicked.connect(lambda _, t=val: QApplication.clipboard().setText(t))
            h.addWidget(lab); h.addWidget(v, 1); h.addWidget(cp)
            lay.addWidget(row)
        self._all_text = "\n".join([f"الاسم واللقب: {s['name']}"] + lines)

        lay.addSpacing(8)
        copy_all = QPushButton("  نسخ كل البيانات")
        copy_all.setIcon(icons.icon("copy", pal["primary"], 16))
        copy_all.clicked.connect(lambda: QApplication.clipboard().setText(self._all_text))
        lay.addWidget(copy_all)

        btns = QHBoxLayout()
        e = QPushButton("  تعديل"); e.setIcon(icons.icon("edit", pal["text"], 16))
        d = QPushButton("  حذف"); d.setObjectName("danger"); d.setIcon(icons.icon("trash", pal["danger"], 16))
        e.clicked.connect(lambda: (self.accept(), on_edit()))
        d.clicked.connect(lambda: (self.accept(), on_delete()))
        btns.addWidget(e); btns.addWidget(d)
        lay.addLayout(btns)
        c = QPushButton("إغلاق"); c.setObjectName("primary"); c.setMinimumHeight(38)
        c.clicked.connect(self.accept)
        lay.addWidget(c)


class NotificationsDialog(QDialog):
    """سجل الإشعارات: كل جديد اكتُشف في الموقع (الجديد بخط عريض)."""

    def __init__(self, items, parent=None):
        super().__init__(parent)
        pal = _pal(parent)
        self.setWindowTitle("الإشعارات")
        self.setMinimumSize(560, 460)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(12)
        lay.addLayout(title_block("bell", "إشعارات الموقع",
                                  "كل جديد يُكتشف يظهر هنا: فروض، حلول، استدعاءات، كشف النقاط، شهادات...", pal))
        self.list = QListWidget()
        if not items:
            self.list.addItem(QListWidgetItem("لا توجد إشعارات بعد"))
        for n in items:
            line2 = "   ".join(x for x in (n.get("detail") or "", n.get("created") or "") if x)
            it = QListWidgetItem(f"{n['title']}\n{line2}")
            if not n.get("seen"):
                f = QFont(it.font()); f.setBold(True); it.setFont(f)
            self.list.addItem(it)
        lay.addWidget(self.list, 1)
        close = QPushButton("إغلاق")
        close.setObjectName("primary")
        close.setMinimumHeight(38)
        close.clicked.connect(self.accept)
        lay.addWidget(close)

import os
import sys
import json

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

WORKSPACE = os.path.join(BASE_DIR, "ONEFD_Workspace")
EXPORTS = os.path.join(BASE_DIR, "Exports")
DEBUG_DIR = os.path.join(BASE_DIR, "Debug")
SESSIONS_DIR = os.path.join(BASE_DIR, "Sessions")
DB_PATH = os.path.join(BASE_DIR, "onefd.db")
SETTINGS_PATH = os.path.join(BASE_DIR, "settings.json")

DEFAULTS = {
    "login_url": "https://inscriptic.onefd.edu.dz/login",
    "status_url": "https://inscriptic.onefd.edu.dz/status",
    "engine": "auto",          # auto = اتصال مباشر سريع بلا متصفح (ومتصفح مخفي احتياطاً) | http | browser | browser_visible
    "verify_ssl": "auto",      # auto = يتجاوز خطأ الشهادة تلقائياً إن وُجد | strict = لا يتجاوزه
    "headless": True,
    "monitor_enabled": True,   # مراقبة الموقع وإشعار بكل جديد
    "monitor_minutes": 10,     # الفحص كل كم دقيقة
    "night_mode": False,
    "timeout": 30,
    # محددات CSS — عدّلها إذا غيّر الموقع تصميمه (يجرّب البرنامج كل محدد بالترتيب)
    "sel_username": ["input[name='username']", "input[name='login']", "input[type='text']"],
    "sel_password": ["input[name='password']", "input[type='password']"],
    "sel_captcha_img": ["img[src*='captcha']", "img[alt*='captcha' i]", "form img"],
    "sel_captcha_input": ["input[name*='captcha' i]", "input[placeholder*='التحقق']"],
    "sel_submit": ["button[type='submit']", "input[type='submit']"],
}


def load_settings():
    data = dict(DEFAULTS)
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            data.update(json.load(f))
    except Exception:
        pass
    return data


def save_settings(data):
    try:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# أنواع الوثائق (الأزرار الجانبية): المفتاح، العنوان، اسم الأيقونة، لون الشريط
DOC_TYPES = [
    ("form", "إستمارة التسجيل", "file-text", "#2563eb"),
    ("confirmed", "تسجيل مؤكد", "check-circle", "#2563eb"),
    ("certificate", "شهادة التسجيل", "award", "#2563eb"),
    ("hw1", "الفرض الأول", "book", "#16a34a"),
    ("hw1_sol", "حلول الفرض الأول", "bulb", "#16a34a"),
    ("hw2", "الفرض الثاني", "book", "#16a34a"),
    ("hw2_sol", "حلول الفرض الثاني", "bulb", "#16a34a"),
    ("level_call", "إستدعاء إثبات المستوى", "mail", "#d97706"),
    ("grades", "كشف النقاط", "bar-chart", "#d97706"),
    ("level_cert", "شهادة إثبات المستوى", "award", "#d97706"),
]

"""تنظيم ملفات الطلبة: إنشاء المجلد، حفظ الاستمارة، والعثور على الوثائق."""
import os
import re
import shutil

import config

DOC_PREFIXES = ("hw", "level", "grades", "certificate", "confirmed", "biometric")


def safe_name(s):
    s = re.sub(r"[^\w\-]+", "_", s or "", flags=re.UNICODE).strip("_")
    return s or "UNKNOWN"


def folder_for(surname, firstname, reg_no):
    """مجلد الطالب: اللقب_الاسم_رقمالتسجيل داخل ONEFD_Workspace."""
    name = f"{safe_name(surname)}_{safe_name(firstname)}_{reg_no or 'X'}"
    path = os.path.join(config.WORKSPACE, name)
    os.makedirs(path, exist_ok=True)
    return path


def store_form(src, folder, reg_no):
    """ينسخ الاستمارة داخل مجلد الطالب باسم ثابت: Formulaire_<رقم التسجيل>.pdf"""
    dst = os.path.join(folder, f"Formulaire_{reg_no or 'form'}.pdf")
    if os.path.abspath(src) != os.path.abspath(dst):
        shutil.copy2(src, dst)
    return dst


def find_doc(folder, key):
    """يعيد مسار وثيقة الطالب أو None. الاستمارة تُعرَف بأكثر من طريقة لتفادي أخطاء التسمية."""
    if not folder or not os.path.isdir(folder):
        return None
    files = sorted(os.listdir(folder))
    for f in files:
        low = f.lower()
        if low.startswith(key + "__") or low.startswith(key + "."):
            return os.path.join(folder, f)
    if key == "form":
        pdfs = [f for f in files if f.lower().endswith(".pdf")]
        for f in pdfs:
            low = f.lower()
            if "formulaire" in low or "inscription" in low or low.startswith("form"):
                return os.path.join(folder, f)
        for f in pdfs:                      # احتياط: أول PDF ليس وثيقة أخرى مرفقة
            if not f.lower().startswith(DOC_PREFIXES):
                return os.path.join(folder, f)
    return None


def save_doc(folder, key, data, name=None):
    """يحفظ وثيقة منزّلة تلقائياً باسم <المفتاح>__<الاسم>.pdf داخل مجلد الطالب."""
    os.makedirs(folder, exist_ok=True)
    name = re.sub(r"[^\w\-.]+", "_", name or "") or key
    if "." not in name:
        name += ".pdf"
    path = os.path.join(folder, f"{key}__{name}")
    with open(path, "wb") as f:
        f.write(data)
    return path

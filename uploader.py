"""رفع «الوثائق المطلوبة» إلى الموقع عبر جلسة الطالب المحفوظة (بلا متصفح، بلا Qt)."""
import mimetypes
import os
import re
import urllib.parse

from http_client import parse, login_form, norm
from monitor import SessionExpired

ATTACH_WORDS = [norm(w) for w in ("ارفاق", "إرفاق", "رفع", "الوثائق")]
OK_WORDS = [norm(w) for w in ("بنجاح", "تم رفع", "تم ارفاق", "تم الإرفاق", "تم الارفاق", "success")]


def _same_host(a, b):
    return urllib.parse.urlparse(a).netloc == urllib.parse.urlparse(b).netloc


def _get(client, url):
    r = client._req("GET", url)
    if r.status_code in (401, 403):
        raise SessionExpired()
    page = parse(client._text(r))
    if login_form(page) is not None:
        raise SessionExpired()
    return r, page


def _file_form(page):
    for f in page.forms:
        if any(i["type"] == "file" for i in f["inputs"]):
            return f
    return None


def find_upload_form(client, start, max_pages=6):
    """يبحث عن نموذج فيه حقل ملف: في صفحة الحالة ثم في روابط «إرفاق الوثائق»."""
    queue, seen = [start], set()
    while queue and len(seen) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        r, page = _get(client, url)
        form = _file_form(page)
        if form:
            return r.url, form, page
        for l in page.links:
            t, h = norm(l["text"]), (l["href"] or "").strip()
            if h and not h.startswith(("#", "javascript:")) and any(w in t for w in ATTACH_WORDS):
                u = urllib.parse.urljoin(r.url, h)
                if _same_host(u, start) and u not in seen:
                    queue.append(u)
    return None, None, None


def upload_required(client, start, files, log=lambda m: None):
    """يرفع الملفات (قائمة مسارات) بالترتيب على حقول الملفات. يعيد (نجح، رسالة)."""
    url, form, _ = find_upload_form(client, start)
    if not form:
        client.dump("upload")
        raise RuntimeError("لم أجد نموذج رفع الوثائق في الموقع (قد يكون يعمل بجافاسكربت) — أرسل ملفات مجلد Debug")
    fin = [i for i in form["inputs"] if i["type"] == "file"]
    log(f"حقول الملفات: {len(fin)}")
    data = {}
    for i in form["inputs"]:
        if not i["name"] or i["type"] in ("file", "submit", "button", "image", "reset"):
            continue
        if i["type"] in ("checkbox", "radio") and not i["checked"]:
            continue
        data[i["name"]] = i["value"]
    for i in form["inputs"]:                       # زر الإرسال إن كان له اسم
        if i["type"] == "submit" and i["name"]:
            data.setdefault(i["name"], i["value"])
            break
    blobs = []
    for p in files:
        with open(p, "rb") as f:
            blobs.append((os.path.basename(p), f.read(), mimetypes.guess_type(p)[0] or "application/octet-stream"))
    parts = []
    if len(fin) >= len(blobs):
        for i, b in zip(fin, blobs):
            parts.append((i["name"] or "file", b))
    else:                                           # حقل واحد (متعدد) أو حقول أقل من الملفات
        for b in blobs:
            parts.append((fin[0]["name"] or "file", b))
    action = urllib.parse.urljoin(url, form["action"] or "")
    method = "POST" if form["method"] != "get" else "POST"
    log("رفع الملفات...")
    r = client._req(method, action, data=data, files=parts, timeout=(8, 120))
    if r.status_code in (401, 403):
        raise SessionExpired()
    if r.status_code >= 400:
        client.dump("upload_error")
        return False, f"رفض الموقع الطلب (HTTP {r.status_code})"
    txt = norm(" ".join(parse(client._text(r)).text))
    if any(w in txt for w in OK_WORDS) or r.status_code < 400 and "error" not in txt and "خطا" not in txt:
        return True, "تم رفع الوثائق — راقب الإشعارات لفتح «تأكيد التسجيل»"
    client.dump("upload_result")
    return False, "لم أتأكد من نجاح الرفع — راجع الموقع"

"""مراقبة الموقع: يحفظ جلسة كل طالب بعد دخوله مرة واحدة، ثم يفحص صفحاته دورياً ويكتشف كل جديد
(فرض، حلول، استدعاء، كشف نقاط، شهادة...). بلا Qt، فيمكن اختباره منفرداً.

الاكتشاف عام: يقارن روابط ونصوص الصفحات مع آخر لقطة محفوظة. أول فحص لكل طالب يُعتمد كخط أساس بلا إشعارات.
"""
import json
import os
import re
import urllib.parse

import config
from http_client import parse, login_form, norm


class SessionExpired(Exception):
    """انتهت جلسة الطالب في الموقع — يلزم دخول جديد (بكابتشا)."""


# (مفتاح الوثيقة، كلمات يجب أن تتوفر كلها في نص الرابط) — الأخص أولاً
DOC_RULES = [
    ("hw1_sol", ("حلول", "الأول")), ("hw2_sol", ("حلول", "الثاني")),
    ("e_hw", ("فرض", "الكتروني")),
    ("hw1", ("فرض", "الأول")), ("hw2", ("فرض", "الثاني")),
    ("level_call", ("استدعاء",)), ("grades", ("كشف", "نقاط")),
    ("level_cert", ("شهادة", "المستوى")), ("certificate", ("شهادة", "التسجيل")),
    ("confirmed", ("تسجيل", "مؤكد")), ("confirmed", ("تاكيد", "التسجيل")),
]
RULES = [(k, tuple(norm(w) for w in ws)) for k, ws in DOC_RULES]
GENERIC = [norm(k) for k in ("فرض", "استدعاء", "نقاط", "إعلان", "إشعار", "نتيجة", "نتائج", "شهادة", "حلول", "كشف",
                                  "مؤكد", "تاكيد", "الكتروني", "موعد", "تحويل", "قبول", "امتحان", "اختبار")]
FILE_EXT = (".pdf", ".zip", ".rar", ".doc", ".docx", ".jpg", ".png")


def classify(text):
    t = norm(text)
    for key, words in RULES:
        if all(w in t for w in words):
            return key
    return None


def interesting(text):
    t = norm(text)
    return classify(text) is not None or any(k in t for k in GENERIC)


# ------------------------------------------------------------ الجلسات واللقطات (ملفات محلية)
def session_file(sid):
    return os.path.join(config.SESSIONS_DIR, f"{sid}.json")


def snap_file(sid):
    return os.path.join(config.SESSIONS_DIR, f"{sid}.snap.json")


def _read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write(path, data):
    os.makedirs(config.SESSIONS_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def export_session(client, start_url):
    cookies = [dict(name=c.name, value=c.value, domain=c.domain, path=c.path) for c in client.s.cookies]
    return dict(cookies=cookies, auth=client.s.headers.get("Authorization"), start=start_url, verify=client.verify)


def write_session(sid, data, reset=True):
    _write(session_file(sid), data)
    if reset:
        try:
            os.remove(snap_file(sid))                # دخول جديد = خط أساس جديد
        except OSError:
            pass


def read_session(sid):
    return _read(session_file(sid))


def has_session(sid):
    return os.path.exists(session_file(sid))


def apply_session(client, data):
    for c in data.get("cookies", []):
        client.s.cookies.set(c["name"], c["value"], domain=c.get("domain") or None, path=c.get("path") or "/")
    if data.get("auth"):
        client.s.headers["Authorization"] = data["auth"]
    client.verify = data.get("verify", True)


def read_snap(sid):
    return _read(snap_file(sid)) or {}


def write_snap(sid, snap):
    _write(snap_file(sid), snap)


# ------------------------------------------------------------ الفحص
def fetch_page(client, url):
    """يعيد (الرابط النهائي، الروابط، الأسطر) أو None للمحتوى غير HTML. يرفع SessionExpired."""
    r = client._req("GET", url)
    if r.status_code in (401, 403):
        raise SessionExpired()
    ct = r.headers.get("content-type", "").lower()
    if ct and "html" not in ct:
        return None
    page = parse(client._text(r))
    if login_form(page) is not None:
        raise SessionExpired()
    links = []
    for l in page.links:
        h = (l["href"] or "").strip()
        t = re.sub(r"\s+", " ", l["text"]).strip()
        if h and t and not h.startswith(("#", "javascript:", "mailto:", "tel:")):
            links.append([t, urllib.parse.urljoin(r.url, h)])
    lines = [t for t in page.text if 4 < len(t) < 200]
    return r.url, links, lines


def _same_host(a, b):
    return urllib.parse.urlparse(a).netloc == urllib.parse.urlparse(b).netloc


def scan(client, snap, start, max_pages=12):
    """يعيد (الأحداث الجديدة، اللقطة الجديدة). أول فحص (بلا لقطة سابقة) لا يُنتج أحداثاً."""
    first = not snap.get("pages")
    old_pages = snap.get("pages", {})
    new_pages, events, queue, seen = {}, [], [start], set()
    while queue and len(seen) < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        got = fetch_page(client, url)
        if got is None:
            continue
        _, links, lines = got
        new_pages[url] = dict(links=links, lines=lines)
        old = old_pages.get(url)
        if old is not None:
            old_links = {(a, b) for a, b in old["links"]}
            for t, h in links:
                if (t, h) not in old_links and interesting(t):
                    events.append(dict(kind="link", title=t, url=h, key=classify(t)))
            old_lines = set(old["lines"])
            for l in [x for x in lines if x not in old_lines and interesting(x)][:3]:
                events.append(dict(kind="text", title=l, url=url, key=classify(l)))
        for t, h in links:
            if interesting(t) and h not in seen and _same_host(h, start) and not h.lower().split("?")[0].endswith(FILE_EXT):
                queue.append(h)
    uniq, keys = [], set()
    link_titles = {norm(e["title"]) for e in events if e["kind"] == "link"}
    for e in events:
        if e["kind"] == "text" and any(lt in norm(e["title"]) for lt in link_titles):
            continue                                  # نفس الخبر ظهر كرابط ونص
        k = (e["kind"], norm(e["title"]))
        if k not in keys:
            keys.add(k)
            uniq.append(e)
    return ([] if first else uniq), dict(start=start, pages=new_pages)

"""اتصال مباشر بموقع inscriptic.onefd.edu.dz بدون متصفح (سريع).

الخطوات: جلب صفحة الدخول ← التعرّف تلقائياً على الحقول وصورة الكابتشا ← تنزيل الكابتشا بنفس الجلسة
← إرسال النموذج ← إيجاد صفحة حالة التسجيل ← تنزيل استمارة PDF.
إذا لم يُشبه الموقع نموذجاً عادياً (مثلاً يُبنى بالجافاسكربت) يرفع BrowserNeeded ليستخدم البرنامج متصفحاً مخفياً.
لا يعتمد على Qt، فيمكن اختباره منفرداً.
"""
import base64
import os
import re
import urllib.parse
from datetime import datetime
from html.parser import HTMLParser

import requests

import config

UA = ("Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/109.0.0.0 Safari/537.36")
CAPTCHA_HINTS = ("captcha", "التحقق", "security", "verif", "رمز")
ERROR_HINTS = ("خطأ", "غير صحيح", "غير صالح", "incorrect", "invalid", "wrong", "captcha", "التحقق", "erreur")


class BrowserNeeded(Exception):
    """الموقع لا يعمل بنموذج عادي — يلزم متصفح (مخفي)."""


def norm(s):
    s = (s or "").replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ى", "ي")
    return re.sub(r"\s+", " ", s).strip().lower()


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms, self.imgs, self.links, self.text, self.loose = [], [], [], [], []
        self._form = None
        self._a = None
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "form":
            self._form = dict(action=a.get("action", ""), method=(a.get("method") or "get").lower(),
                              inputs=[], imgs=[])
            self.forms.append(self._form)
        elif tag in ("input", "button"):
            typ = (a.get("type") or ("submit" if tag == "button" else "text")).lower()
            item = dict(name=a.get("name", ""), id=a.get("id", ""), type=typ, value=a.get("value", ""),
                        placeholder=a.get("placeholder", ""), cls=a.get("class", ""), checked=("checked" in a),
                        multiple=("multiple" in a))
            (self._form["inputs"] if self._form is not None else self.loose).append(item)
        elif tag == "img":
            item = dict(src=a.get("src", ""), id=a.get("id", ""), alt=a.get("alt", ""), cls=a.get("class", ""))
            self.imgs.append(item)
            if self._form is not None:
                self._form["imgs"].append(item)
        elif tag == "a":
            self._a = dict(href=a.get("href", ""), text="")
            self.links.append(self._a)

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag == "form":
            self._form = None
        elif tag == "a":
            self._a = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._a is not None:
            self._a["text"] += data
        t = data.strip()
        if t:
            self.text.append(t)


def parse(html):
    p = PageParser()
    try:
        p.feed(html or "")
    except Exception:
        pass
    return p


def login_form(page):
    for f in page.forms:
        if any(i["type"] == "password" for i in f["inputs"]):
            return f
    return None


def _is_captcha(i):
    s = " ".join([i["name"], i["id"], i["placeholder"], i["cls"]]).lower()
    return any(k in s for k in CAPTCHA_HINTS)


class HttpClient:
    def __init__(self, cfg, log=None):
        self.cfg = cfg
        self.log_fn = log or (lambda m: None)
        self.lines = []
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "ar,fr;q=0.9,en;q=0.8",
                               "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})
        self.verify = True
        self.last = ("", "")
        self.form = None
        self.form_url = ""
        self.fields = {}

    # ------------------------------------------------------------ أدوات
    def log(self, msg):
        self.lines.append(f"[{datetime.now():%H:%M:%S}] {msg}")
        self.log_fn(msg)

    def _req(self, method, url, **kw):
        kw.setdefault("timeout", (8, 30))
        for attempt in (1, 2):
            try:
                r = self.s.request(method, url, verify=self.verify, **kw)
                self.log(f"{method} {url} -> {r.status_code} {r.headers.get('content-type', '')[:40]}"
                         + (f" (redirected to {r.url})" if r.url != url else ""))
                return r
            except requests.exceptions.SSLError as e:
                if attempt == 1 and self.verify and self.cfg.get("verify_ssl", "auto") == "auto":
                    self.log(f"SSL verification failed ({type(e).__name__}); retrying without verification")
                    self.verify = False
                    try:
                        import urllib3
                        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
                    except Exception:
                        pass
                    continue
                raise

    @staticmethod
    def _text(r):
        if "charset" not in r.headers.get("content-type", "").lower():
            r.encoding = "utf-8"
        return r.text

    def dump(self, tag="http"):
        """يحفظ آخر صفحة وسجل الطلبات في Debug (بلا كلمات مرور)."""
        try:
            os.makedirs(config.DEBUG_DIR, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            base = os.path.join(config.DEBUG_DIR, f"{ts}_{tag}")
            with open(base + ".html", "w", encoding="utf-8") as f:
                f.write(f"<!-- {self.last[0]} -->\n{self.last[1]}")
            with open(base + ".log.txt", "w", encoding="utf-8") as f:
                f.write("\n".join(self.lines))
            return base
        except Exception:
            return None

    # ------------------------------------------------------------ الدخول
    def _classify(self, form):
        o = self.cfg
        pw = next(i for i in form["inputs"] if i["type"] == "password")
        texts = [i for i in form["inputs"] if i["type"] in ("text", "email", "tel", "number", "search") and i["name"]]
        cap = next((i for i in texts if _is_captcha(i)), None)
        user = next((i for i in texts if i is not cap), None)
        fields = dict(user=o.get("http_username_field") or (user or {}).get("name", ""),
                      pw=o.get("http_password_field") or pw["name"],
                      cap=o.get("http_captcha_field") or (cap or {}).get("name", ""))
        missing = [k for k, v in fields.items() if not v]
        if missing:
            raise BrowserNeeded("حقول بلا اسم في النموذج: " + ", ".join(missing))
        return fields

    def _captcha_image(self, page, form, base_url):
        def hit(i):
            return any(k in (i["src"] + i["id"] + i["alt"] + i["cls"]).lower() for k in CAPTCHA_HINTS)
        img = next((i for i in form["imgs"] if hit(i)), None) or next((i for i in page.imgs if hit(i)), None)
        if img is None and form["imgs"]:
            img = form["imgs"][-1]
        if img is None or not img["src"]:
            raise BrowserNeeded("لم أجد صورة الكابتشا في الصفحة")
        src = img["src"].strip()
        if src.startswith("data:"):
            try:
                data = base64.b64decode(src.split(",", 1)[1])
            except Exception:
                raise BrowserNeeded("صورة الكابتشا المضمنة غير مقروءة")
        else:
            r = self._req("GET", urllib.parse.urljoin(base_url, src),
                          headers={"Referer": base_url, "Accept": "image/avif,image/webp,image/*,*/*;q=0.8"})
            data = r.content
        if not (data[:8].startswith(b"\x89PNG") or data[:3] == b"\xff\xd8\xff" or data[:3] == b"GIF"
                or data[:4] == b"RIFF" or data[:2] == b"BM"):
            raise BrowserNeeded("رابط الكابتشا لم يُرجع صورة")
        return data

    def open_login(self):
        """يعيد بايتات صورة الكابتشا (ويحتفظ بالجلسة والنموذج لاستخدامهما في login)."""
        r = self._req("GET", self.cfg["login_url"])
        html = self._text(r)
        self.last = (r.url, html)
        page = parse(html)
        form = login_form(page)
        if form is None:                                  # الصفحة الرئيسية: اتبع رابط /login
            nxt = next((l["href"] for l in page.links if "/login" in (l["href"] or "")), None)
            if nxt:
                r = self._req("GET", urllib.parse.urljoin(r.url, nxt))
                html = self._text(r)
                self.last = (r.url, html)
                page = parse(html)
                form = login_form(page)
        if form is None:
            raise BrowserNeeded("لم أجد نموذج تسجيل الدخول (الصفحة تُبنى بالجافاسكربت)")
        self.form, self.form_url = form, r.url
        self.fields = self._classify(form)
        return self._captcha_image(page, form, r.url)

    def _error_text(self, page):
        for t in page.text:
            if len(t) < 160 and any(k in t.lower() for k in ERROR_HINTS):
                return t
        return ""

    def login(self, username, password, captcha):
        """يعيد (نجح؟، رسالة)."""
        f = self.form
        data = {}
        for i in f["inputs"]:
            n, t = i["name"], i["type"]
            if not n or t in ("submit", "button", "image", "file", "reset"):
                continue
            if t in ("checkbox", "radio"):
                if i["checked"]:
                    data[n] = i["value"] or "on"
            else:
                data[n] = i["value"]
        for i in f["inputs"]:
            if i["type"] == "submit" and i["name"]:
                data[i["name"]] = i["value"]
                break
        data[self.fields["user"]] = username
        data[self.fields["pw"]] = password
        data[self.fields["cap"]] = captcha
        action = urllib.parse.urljoin(self.form_url, f["action"] or "")
        p = urllib.parse.urlparse(self.form_url)
        headers = {"Referer": self.form_url, "Origin": f"{p.scheme}://{p.netloc}"}
        if f["method"] == "post":
            r = self._req("POST", action, data=data, headers=headers)
        else:
            r = self._req("GET", action, params=data, headers=headers)
        return self._check_login(r)

    def _check_login(self, r):
        ct = r.headers.get("content-type", "").lower()
        if "json" in ct:
            try:
                j = r.json()
            except Exception:
                j = {}
            if not isinstance(j, dict):
                j = {}
            if r.status_code >= 400 or j.get("success") is False or j.get("error") or j.get("errors"):
                return False, str(j.get("message") or j.get("error") or f"HTTP {r.status_code}")[:150]
            tok = j.get("token") or j.get("access_token")
            if tok:
                self.s.headers["Authorization"] = "Bearer " + str(tok)
            self.last = (r.url, r.text)
            return True, ""
        html = self._text(r)
        self.last = (r.url, html)
        page = parse(html)
        if login_form(page) is not None or r.status_code >= 400:
            return False, self._error_text(page) or f"ما زالت صفحة الدخول ظاهرة (HTTP {r.status_code})"
        return True, ""

    # ------------------------------------------------------------ الاستمارة
    def _find_link(self, page, base, text_keys, href_keys):
        keys = [norm(k) for k in text_keys]
        for l in page.links:
            if l["href"] and not l["href"].startswith(("#", "javascript:")) and any(k in norm(l["text"]) for k in keys):
                return urllib.parse.urljoin(base, l["href"])
        for l in page.links:
            if l["href"] and not l["href"].startswith(("#", "javascript:")) and any(k in l["href"].lower() for k in href_keys):
                return urllib.parse.urljoin(base, l["href"])
        return None

    def _try_pdf(self, method, url, **kw):
        r = self._req(method, url, headers={"Referer": self.last[0], "Accept": "application/pdf,*/*"}, **kw)
        if r.content[:4] == b"%PDF":
            return r.content
        return None

    def _pdf_from(self, page, base):
        cands = []
        for l in page.links:
            h = (l["href"] or "").strip()
            if not h or h.startswith(("#", "javascript:", "mailto:")):
                continue
            t, hl = norm(l["text"]), h.lower()
            score = 0
            if "تحميل" in t and "استماره" in t:
                score += 5
            elif "استماره" in t or "formulaire" in t:
                score += 2
            if ".pdf" in hl:
                score += 3
            if any(k in hl for k in ("formulaire", "inscription", "download", "telecharg", "print", "pdf")):
                score += 1
            if score:
                cands.append((score, urllib.parse.urljoin(base, h)))
        for _, url in sorted(cands, key=lambda c: -c[0])[:4]:
            data = self._try_pdf("GET", url)
            if data:
                return data
        for f in page.forms:                                  # زر تنزيل داخل نموذج POST
            if any(i["type"] == "password" for i in f["inputs"]):
                continue
            if any(k in (f["action"] or "").lower() for k in ("pdf", "download", "formulaire", "print", "telecharg")):
                data = {i["name"]: i["value"] for i in f["inputs"] if i["name"] and i["type"] not in ("submit", "button")}
                url = urllib.parse.urljoin(base, f["action"])
                got = self._try_pdf("POST", url, data=data) if f["method"] == "post" else self._try_pdf("GET", url, params=data)
                if got:
                    return got
        return None

    def fetch_form(self):
        """يعيد (نص صفحة الحالة، بايتات PDF) أو يرفع BrowserNeeded."""
        base, html = self.last
        page = parse(html)
        pdf = self._pdf_from(page, base)
        text = " ".join(page.text)
        if pdf is None:
            target = self.cfg.get("status_url") or self._find_link(
                page, base, ("حالة التسجيل", "حالة الاستمارة", "حالة الطلب"), ("status", "etat", "situation"))
            if target:
                r = self._req("GET", target, headers={"Referer": base})
                html = self._text(r)
                self.last = (r.url, html)
                page = parse(html)
                text = " ".join(page.text)
                pdf = self._pdf_from(page, r.url)
        if pdf is None:
            raise BrowserNeeded("لم أجد رابط تحميل الاستمارة بعد الدخول")
        return text, pdf

    # ------------------------------------------------------------ تشخيص
    def diagnose(self):
        """تقرير نصي عمّا يراه البرنامج في صفحة الدخول (بلا متصفح)."""
        out = []
        try:
            r = self._req("GET", self.cfg["login_url"])
            html = self._text(r)
            self.last = (r.url, html)
            page = parse(html)
            out.append(f"URL: {r.url}  (HTTP {r.status_code}, {len(html)} حرف)")
            form = login_form(page)
            if form is None:
                out.append("لا يوجد نموذج دخول في HTML الثابت — الصفحة مبنية بالجافاسكربت (سيُستخدم متصفح مخفي).")
            else:
                self.form, self.form_url = form, r.url
                out.append(f"نموذج الدخول: action={form['action']!r} method={form['method']}")
                for i in form["inputs"]:
                    out.append(f"   input name={i['name']!r} type={i['type']} id={i['id']!r} placeholder={i['placeholder']!r}")
                try:
                    out.append("الحقول المكتشفة: " + str(self._classify(form)))
                    png = self._captcha_image(page, form, r.url)
                    out.append(f"صورة الكابتشا: تم تنزيلها ({len(png)} بايت)")
                except BrowserNeeded as e:
                    out.append("مشكلة: " + str(e))
        except Exception as e:  # noqa
            out.append(f"خطأ اتصال: {type(e).__name__}: {e}")
        base = self.dump("login_page")
        out.append(f"الملفات: {base}.html / .log.txt" if base else "")
        return "\n".join(out)

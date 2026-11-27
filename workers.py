import os          # استيراد واحد في أعلى الملف (سبب خطأ UnboundLocalError السابق كان import os داخل الدالة)
import re
import time
import shutil
import threading
import traceback
from datetime import datetime

from PyQt5.QtCore import QThread, pyqtSignal

import requests

import config
import db
import monitor
import pdf_reader
import storage
import uploader
from http_client import HttpClient, BrowserNeeded


def first_match(driver, selectors):
    from selenium.webdriver.common.by import By
    for sel in selectors:
        try:
            for e in driver.find_elements(By.CSS_SELECTOR, sel):
                if e.is_displayed():
                    return e
        except Exception:
            continue
    return None


def build_driver(cfg, download_dir):
    from selenium import webdriver
    opts = webdriver.ChromeOptions()
    if cfg.get("headless", False):
        opts.add_argument("--headless=new")
    opts.page_load_strategy = "eager"       # لا ينتظر تحميل كل الموارد
    opts.add_argument("--window-size=1280,900")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_experimental_option("prefs", {
        "download.default_directory": download_dir,
        "download.prompt_for_download": False,
        "plugins.always_open_pdf_externally": True,
    })
    return webdriver.Chrome(options=opts)   # Selenium Manager يحمّل chromedriver المناسب تلقائياً


def log(msg):
    """سجل مبسّط في Debug/log.txt (لا يحوي كلمات المرور)."""
    try:
        os.makedirs(config.DEBUG_DIR, exist_ok=True)
        with open(os.path.join(config.DEBUG_DIR, "log.txt"), "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except Exception:
        pass


def dump_page(driver, tag):
    """يحفظ لقطة شاشة + HTML الصفحة الحالية في Debug لإرسالها للمطور عند الفشل."""
    try:
        os.makedirs(config.DEBUG_DIR, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.join(config.DEBUG_DIR, f"{ts}_{tag}")
        with open(base + ".html", "w", encoding="utf-8") as f:
            f.write(driver.page_source)
        driver.save_screenshot(base + ".png")
        log(f"saved page dump: {base}.html/.png  url={driver.current_url}")
        return base
    except Exception:
        return None


class ImportStudentWorker(QThread):
    """يسجّل الدخول بحساب الطالب (الكابتشا تُدخل يدوياً) ثم يحمّل الاستمارة ويستخرج بياناتها."""
    status = pyqtSignal(str)
    captcha_needed = pyqtSignal(bytes)
    finished_ok = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, username, password, settings=None, parent=None, link_only=False):
        super().__init__(parent)
        self.link_only = link_only      # دخول لربط الحساب بالمراقبة فقط (بلا تنزيل الاستمارة)
        self.username = username
        self.password = password
        self.cfg = settings or config.load_settings()
        self._event = threading.Event()
        self._captcha_text = None
        self._driver = None
        self._http = None
        self.tmp_dir = None

    # تُستدعى من الواجهة بعد أن يكتب المستخدم الكابتشا
    def provide_captcha(self, text):
        self._captcha_text = text
        self._event.set()

    def _wait_captcha(self, png):
        self._event.clear()
        self._captcha_text = None
        self.captcha_needed.emit(png)
        self._event.wait(timeout=300)
        return self._captcha_text

    def _say(self, msg):
        log(msg)
        self.status.emit(msg)

    def run(self):
        try:
            result = self._run()
            if result:
                self.finished_ok.emit(result)
        except Exception as e:  # noqa
            log("ERROR " + traceback.format_exc())
            base = None
            if self._driver:
                base = dump_page(self._driver, "error")
            elif self._http:
                base = self._http.dump("http_error")
            extra = "  — تقرير الخطأ محفوظ في مجلد Debug" if base else ""
            if isinstance(e, requests.exceptions.RequestException):
                self.failed.emit("تعذّر الاتصال بالموقع، تحقق من الإنترنت ثم أعد المحاولة "
                                 f"({type(e).__name__}){extra}")
            else:
                self.failed.emit(f"{type(e).__name__}: {e}{extra}")
        finally:
            try:
                if self._driver:
                    self._driver.quit()
            except Exception:
                pass

    def _run(self):
        engine = self.cfg.get("engine", "auto")      # auto | http | browser | browser_visible
        if self.link_only and engine in ("browser", "browser_visible"):
            raise RuntimeError("ربط الحساب للإشعارات يتطلب «الاتصال المباشر» — غيّر طريقة الاتصال في الإعدادات")
        os.makedirs(config.WORKSPACE, exist_ok=True)
        self.tmp_dir = os.path.join(config.WORKSPACE, "_tmp_" + str(int(time.time())))
        os.makedirs(self.tmp_dir, exist_ok=True)
        try:
            if engine in ("auto", "http"):
                try:
                    return self._run_http()
                except BrowserNeeded as e:
                    log("HTTP engine unusable: " + str(e))
                    if self._http:
                        self._http.dump("http_fallback")
                    if engine == "http" or self.link_only:
                        raise RuntimeError("الاتصال المباشر غير ممكن مع هذا الموقع: " + str(e))
                    self._say("الاتصال المباشر غير ممكن، سأستخدم متصفحاً مخفياً...")
            return self._run_browser(visible=(engine == "browser_visible"))
        finally:
            shutil.rmtree(self.tmp_dir, ignore_errors=True)

    # ------------------------------------------------------------ اتصال مباشر (سريع، بلا متصفح)
    def _run_http(self):
        self._http = c = HttpClient(self.cfg, log)
        for attempt in range(1, 4):
            self._say("جلب صفحة الدخول..." if attempt == 1 else "جلب كابتشا جديدة...")
            png = c.open_login()
            text = self._wait_captcha(png)
            if not text:
                self.failed.emit("تم إلغاء إدخال الكابتشا")
                return None
            self._say("تسجيل الدخول...")
            ok, msg = c.login(self.username, self.password, text)
            if ok:
                break
            self._say("فشل الدخول: " + msg)
        else:
            c.dump("login_failed")
            raise RuntimeError("فشل تسجيل الدخول بعد 3 محاولات — تحقق من اسم المستخدم وكلمة المرور والكابتشا")
        session = monitor.export_session(c, c.last[0])       # جلسة الطالب للمراقبة اللاحقة
        if self.link_only:
            return {"link_only": True, "session": session}
        self._say("تحميل استمارة التسجيل...")
        page_text, pdf = c.fetch_form()
        pdf_path = os.path.join(self.tmp_dir, "Formulaire_form.pdf")
        with open(pdf_path, "wb") as f:
            f.write(pdf)
        result = self._finalize(pdf_path, page_text)
        result["session"] = session
        return result

    # ------------------------------------------------------------ متصفح (احتياط) — مخفي افتراضياً
    def _run_browser(self, visible=False):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait

        timeout = int(self.cfg.get("timeout", 30))
        tmp_dir = self.tmp_dir
        self._say("تشغيل المتصفح..." if visible else "تشغيل متصفح مخفي...")
        d = self._driver = build_driver(dict(self.cfg, headless=not visible), tmp_dir)
        wait = WebDriverWait(d, timeout)

        # ---------- تسجيل الدخول ----------
        for attempt in range(1, 4):
            self._say(f"فتح صفحة الدخول (محاولة {attempt}/3)...")
            d.get(self.cfg["login_url"])
            wait.until(lambda x: first_match(x, self.cfg["sel_username"]) is not None)

            u = first_match(d, self.cfg["sel_username"])
            u.clear(); u.send_keys(self.username)
            p = first_match(d, self.cfg["sel_password"])
            if p is None:
                raise RuntimeError("لم يتم العثور على حقل كلمة المرور — عدّل sel_password")
            p.clear(); p.send_keys(self.password)

            img = first_match(d, self.cfg["sel_captcha_img"])
            if img is None:
                raise RuntimeError("لم يتم العثور على صورة الكابتشا — عدّل sel_captcha_img في settings.json")
            time.sleep(0.8)
            png = img.screenshot_as_png

            self._say("يرجى إدخال الكابتشا يدوياً...")
            text = self._wait_captcha(png)
            if not text:
                self.failed.emit("تم إلغاء إدخال الكابتشا")
                return None

            c = first_match(d, self.cfg["sel_captcha_input"])
            if c is None:
                raise RuntimeError("لم يتم العثور على حقل الكابتشا — عدّل sel_captcha_input")
            c.clear(); c.send_keys(text)
            btn = first_match(d, self.cfg["sel_submit"])
            if btn is not None:
                btn.click()
            else:
                c.submit()

            time.sleep(2.5)
            if first_match(d, self.cfg["sel_password"]) is None:
                break
            dump_page(d, f"login_failed_{attempt}")
            self._say("فشل الدخول (كابتشا أو بيانات خاطئة)، إعادة المحاولة...")
        else:
            raise RuntimeError("فشل تسجيل الدخول بعد 3 محاولات")

        # ---------- صفحة حالة التسجيل ----------
        self._say("جلب حالة التسجيل...")
        if self.cfg.get("status_url"):
            d.get(self.cfg["status_url"])
        else:
            links = d.find_elements(By.XPATH, "//a[contains(.,'حالة التسجيل') or contains(@href,'status')]")
            if links:
                links[0].click()
        time.sleep(2)
        page = d.find_element(By.TAG_NAME, "body").text

        # ---------- تحميل الاستمارة ----------
        self._say("تحميل استمارة التسجيل (PDF)...")
        pdf_path = self._download_pdf(d, tmp_dir)
        if not pdf_path:
            raise RuntimeError("تعذر العثور على زر تحميل الاستمارة أو تنزيلها")
        return self._finalize(pdf_path, page)

    # ------------------------------------------------------------ مشترك: قراءة الاستمارة وحفظها
    def _finalize(self, pdf_path, page_text):
        def grab(*pats):
            for pat in pats:
                m = re.search(pat, page_text)
                if m:
                    return m.group(1).strip()
            return ""

        form_no = grab(r"رقم الاستمارة\s*:?\s*([0-9A-Za-z\-/]+)", r"رقم الإستمارة\s*:?\s*([0-9A-Za-z\-/]+)")
        reg_no = grab(r"رقم التسجيل\s*:?\s*([0-9A-Za-z\-/]+)")
        reg_date = grab(r"تاريخ التسجيل\s*:?\s*([0-9/\-\.]+)")

        self._say("قراءة بيانات الاستمارة...")
        info = pdf_reader.parse(pdf_path)
        # قيم الـPDF هي الأساس (تنسيقها مؤكد)، وقيم الموقع احتياط
        form_no = info["form_no"] or form_no
        reg_no = info["reg_no"] or reg_no or (re.search(r"(\d{8,})", os.path.basename(pdf_path)) or [None, ""])[1]
        reg_date = info["reg_date"] or reg_date

        folder = storage.folder_for(info["surname"], info["firstname"], reg_no)
        final_pdf = storage.store_form(pdf_path, folder, reg_no)
        log(f"imported student folder={folder} pdf={final_pdf}")

        full_name = " ".join(x for x in (info["surname"], info["firstname"]) if x).strip()
        return {
            "name": full_name or "غير معروف",
            "phone": info["phone"], "level": info["level_code"], "wilaya": info["wilaya"],
            "birth": info["birth"], "form_no": form_no, "reg_no": reg_no, "reg_date": reg_date,
            "username": self.username, "password": self.password,
            "folder": folder, "pdf": final_pdf,
        }

    def _download_pdf(self, d, tmp_dir):
        import requests
        from selenium.webdriver.common.by import By
        xp = ("//a[contains(.,'تحميل استمارة') or contains(.,'استمارة التسجيل') or contains(@href,'.pdf')]"
              " | //button[contains(.,'تحميل استمارة')]")
        els = d.find_elements(By.XPATH, xp)
        if not els:
            return None
        el = els[0]
        href = el.get_attribute("href")
        if href and href.startswith("http"):
            try:
                s = requests.Session()
                for c in d.get_cookies():
                    s.cookies.set(c["name"], c["value"])
                r = s.get(href, timeout=60, headers={"User-Agent": d.execute_script("return navigator.userAgent")})
                if r.ok and r.content[:4] == b"%PDF":
                    m = re.search(r"(\d{6,})", href)
                    p = os.path.join(tmp_dir, f"Formulaire_{m.group(1) if m else 'form'}.pdf")
                    with open(p, "wb") as f:
                        f.write(r.content)
                    return p
            except Exception:
                log("direct download failed, falling back to click: " + traceback.format_exc())
        el.click()                      # الاحتياط: النقر ثم انتظار ظهور الملف
        for _ in range(60):
            files = [f for f in os.listdir(tmp_dir) if f.lower().endswith(".pdf")]
            if files:
                return os.path.join(tmp_dir, files[0])
            time.sleep(0.5)
        return None


class DiagnoseWorker(QThread):
    """يفتح صفحة الدخول ويحفظ HTML ولقطة شاشة وتقرير المحددات في Debug (لإرسالها للمطور)."""
    status = pyqtSignal(str)
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, settings=None, parent=None):
        super().__init__(parent)
        self.cfg = settings or config.load_settings()

    def run(self):
        if self.cfg.get("engine", "auto") in ("auto", "http"):     # فحص مباشر بلا متصفح
            try:
                os.makedirs(config.DEBUG_DIR, exist_ok=True)
                self.status.emit("فحص صفحة الدخول مباشرة (بدون متصفح)...")
                report = HttpClient(self.cfg, log).diagnose()
                with open(os.path.join(config.DEBUG_DIR, "diagnose.txt"), "w", encoding="utf-8") as f:
                    f.write(report)
                self.done.emit(config.DEBUG_DIR)
            except Exception as e:  # noqa
                log("DIAG ERROR " + traceback.format_exc())
                self.failed.emit(f"{type(e).__name__}: {e}")
            return
        from selenium.webdriver.common.by import By
        d = None
        try:
            os.makedirs(config.DEBUG_DIR, exist_ok=True)
            self.status.emit("تشغيل المتصفح وفتح صفحة الدخول...")
            d = build_driver(self.cfg, config.DEBUG_DIR)
            d.get(self.cfg["login_url"])
            time.sleep(5)
            base = dump_page(d, "login_page")
            lines = [f"URL: {d.current_url}", f"Title: {d.title}", ""]
            for key in ("sel_username", "sel_password", "sel_captcha_img", "sel_captcha_input", "sel_submit"):
                lines.append(key)
                for sel in self.cfg[key]:
                    try:
                        els = d.find_elements(By.CSS_SELECTOR, sel)
                        vis = sum(1 for e in els if e.is_displayed())
                        lines.append(f"   {sel}  ->  {len(els)} عنصر ({vis} ظاهر)")
                    except Exception as e:  # noqa
                        lines.append(f"   {sel}  ->  خطأ: {e}")
                lines.append("")
            with open(os.path.join(config.DEBUG_DIR, "diagnose.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            self.done.emit(config.DEBUG_DIR if base else config.DEBUG_DIR)
        except Exception as e:  # noqa
            log("DIAG ERROR " + traceback.format_exc())
            self.failed.emit(f"{type(e).__name__}: {e}")
        finally:
            try:
                if d:
                    d.quit()
            except Exception:
                pass



class MonitorWorker(QThread):
    """يفحص الموقع دورياً بجلسات الطلبة المحفوظة ويرسل كل جديد. لا يفتح أي متصفح."""
    events = pyqtSignal(list)
    expired = pyqtSignal(int, str)
    status = pyqtSignal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.cfg = settings
        self._stop_ev = threading.Event()
        self._wake = threading.Event()
        self._expired = {}          # sid -> وقت تعديل ملف الجلسة المنتهية (لا نكرر الإشعار)

    def stop(self):
        self._stop_ev.set()
        self._wake.set()

    def scan_now(self):
        self._wake.set()

    def run(self):
        while not self._stop_ev.is_set():
            try:
                self.scan_all()
            except Exception:  # noqa
                log("MONITOR ERROR " + traceback.format_exc())
            minutes = max(2, int(self.cfg.get("monitor_minutes", 10)))
            self._wake.wait(timeout=minutes * 60)
            self._wake.clear()

    def scan_all(self):
        out = []
        for s in db.all_students():
            if self._stop_ev.is_set():
                return
            sid = s["id"]
            data = monitor.read_session(sid)
            if not data:
                continue
            mt = os.path.getmtime(monitor.session_file(sid))
            if self._expired.get(sid) == mt:
                continue                                  # ما زالت منتهية ولم يُعد الربط
            client = HttpClient(self.cfg, log)
            monitor.apply_session(client, data)
            try:
                evs, snap = monitor.scan(client, monitor.read_snap(sid), data.get("start") or self.cfg["login_url"])
            except monitor.SessionExpired:
                self._expired[sid] = mt
                self.expired.emit(sid, s["name"])
                continue
            except requests.exceptions.RequestException as e:
                log(f"monitor connection error: {type(e).__name__}")
                self.status.emit("تعذّر الاتصال بالموقع أثناء المراقبة — سأعيد المحاولة لاحقاً")
                continue
            monitor.write_snap(sid, snap)
            monitor.write_session(sid, monitor.export_session(client, data.get("start", "")), reset=False)
            self._expired.pop(sid, None)
            for ev in evs:
                ev.update(student_id=sid, student_name=s["name"], saved="")
                if ev["kind"] == "link" and ev.get("key"):          # وثيقة معروفة: تنزيل تلقائي لمجلد الطالب
                    try:
                        blob = client._try_pdf("GET", ev["url"])
                    except Exception:  # noqa
                        blob = None
                    if blob:
                        folder = s["folder"] or storage.folder_for(s["name"], "", str(sid))
                        ev["saved"] = storage.save_doc(folder, ev["key"], blob,
                                                       os.path.basename(ev["url"].split("?")[0]))
                out.append(ev)
        if out:
            self.events.emit(out)


class UploadWorker(QThread):
    """يرفع «الوثائق المطلوبة» بجلسة الطالب المحفوظة."""
    status = pyqtSignal(str)
    finished_ok = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, sid, files, settings, parent=None):
        super().__init__(parent)
        self.sid, self.files, self.cfg = sid, files, settings

    def run(self):
        try:
            data = monitor.read_session(self.sid)
            if not data:
                self.failed.emit("الحساب غير مربوط — اربطه أولاً (كليك يمين ← ربط الحساب)")
                return
            c = HttpClient(self.cfg, log)
            monitor.apply_session(c, data)
            ok, msg = uploader.upload_required(c, data.get("start") or self.cfg.get("status_url") or self.cfg.get("login_url"),
                                               self.files, lambda m: self.status.emit(m))
            (self.finished_ok if ok else self.failed).emit(msg)
        except monitor.SessionExpired:
            self.failed.emit("انتهت الجلسة — أعد ربط الحساب (كابتشا) ثم أعد المحاولة")
        except Exception as e:  # noqa
            log("UPLOAD ERROR " + traceback.format_exc())
            self.failed.emit(str(e))

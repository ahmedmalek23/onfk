"""استخراج بيانات الطالب من ملف استمارة التسجيل (Formulaire_inscription_*.pdf).

الاستمارة تخزّن النص العربي بترتيب بصري معكوس وبأشكال العرض (ﺐﻘﻠﻟﺍ)، لذلك:
  - نُطبّع الأحرف (NFKC) ثم نعكس المقاطع العربية فقط لنحصل على نص منطقي.
  - الحقول اللاتينية والأرقام (NOM / PRENOM / الهاتف / تاريخ الميلاد) تُقرأ مباشرة.
"""
import re
import unicodedata

AR_RE = re.compile(r"[؀-ۿ]")


def _extract_lines(path):
    """أسطر الصفحة الأولى بترتيب بصري (من اليسار لليمين)."""
    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            text = pdf.pages[0].extract_text() or ""
        if text.strip():
            return text.splitlines()
    except Exception:
        pass
    try:
        from PyPDF2 import PdfReader
        return (PdfReader(path).pages[0].extract_text() or "").splitlines()
    except Exception:
        return []


def _norm_visual(s):
    """NFKC مع إصلاح حروف لام-ألف المركّبة (تُبدَّل لتعود لـ«لا» بعد العكس الكامل)."""
    out = []
    for ch in s:
        n = unicodedata.normalize("NFKC", ch)
        if 0xFEF5 <= ord(ch) <= 0xFEFC:
            n = n[::-1]
        out.append(n)
    return "".join(out)


def _to_logical(visual_ar):
    """مقطع عربي بترتيب بصري → نص عربي منطقي."""
    return _norm_visual(visual_ar)[::-1].strip(" :-")


def _clean_latin(s):
    return re.sub(r"\s+", " ", s).strip(" :-")


def parse(path):
    """يعيد dict: surname, firstname, birth, phone, level_code, level_text, wilaya,
    reg_no, form_no, reg_date, ar_name — أي حقل غير موجود يكون سلسلة فارغة."""
    lines = _extract_lines(path)
    out = dict(surname="", firstname="", birth="", phone="", level_code="", level_text="",
               wilaya="", reg_no="", form_no="", reg_date="", ar_name="", raw="\n".join(lines))
    if not lines:
        return out

    norm_lines = [_norm_visual(l) for l in lines]

    for l in lines:
        # الاسم واللقب اللاتينيان: "NOM : AHMED MALEK <عربي>"
        m = re.match(r"\s*NOM\s*:\s*(.+?)(?=\s+[؀-ۿﭐ-﻿]|$)", l)
        if m and not out["surname"]:
            out["surname"] = _clean_latin(m.group(1))
        m = re.match(r"\s*PRENOM\s*:\s*(.+?)(?=\s+[؀-ۿﭐ-﻿]|$)", l)
        if m and not out["firstname"]:
            out["firstname"] = _clean_latin(m.group(1))

        # الهاتف وتاريخ الميلاد
        if not out["phone"]:
            m = re.search(r"(0[5-7]\d{8})\s*:", l)
            if m:
                out["phone"] = m.group(1)
        if not out["birth"]:
            m = re.search(r"(\d{2}-\d{2}-\d{4})\s*:", l)
            if m:
                out["birth"] = m.group(1)

        # سطر: التاريخ | رقم التسجيل | رقم الاستمارة   "2026-10-06 23 2022 01698 23 / 02732"
        if not out["reg_no"]:
            m = re.match(r"\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}\s+\d{4}\s+\d{5})\s+(\d{2}\s*/\s*\d{4,6})\s*$", l)
            if m:
                out["reg_date"] = m.group(1)
                out["reg_no"] = re.sub(r"\s+", "", m.group(2))      # 23202201698
                out["form_no"] = re.sub(r"\s*/\s*", "/", m.group(3))  # 23/02732

    # الاسم واللقب بالعربية (من سطر «اللقب»)
    # مثال مقطع بصري: "<الاسم> ﺐﻘﻠﻟﺍ" لا نعتمد عليه إن فشل
    for l in lines:
        if "ﺐﻘﻠﻟﺍ" in l and "NOM" in l:
            m = re.search(r"NOM\s*:\s*.+?\s+([؀-ۿﭐ-﻿ ]+?)\s*:\s*ﺐﻘﻠﻟﺍ", l)
            surname_ar = _to_logical(m.group(1)) if m else ""
            break
    else:
        surname_ar = ""
    firstname_ar = ""
    for l in lines:
        if "ﻢﺳﻹﺍ" in l and "PRENOM" in l:
            m = re.search(r"PRENOM\s*:\s*.+?\s+([؀-ۿﭐ-﻿ ]+?)\s*:\s*ﻢﺳﻹﺍ", l)
            firstname_ar = _to_logical(m.group(1)) if m else ""
            break
    out["ar_name"] = " ".join(x for x in (surname_ar, firstname_ar) if x)

    # المستوى والشعبة: "... <فرع بصري> 212 ... : ﺔﺒﻌﺸﻟﺍ ﻭ ﻯﻮﺘﺴﻤﻟﺍ"
    for nl in norm_lines:
        if "ىوتسملا" in nl and "ةبعشلا" in nl:
            m = re.search(r"(\d{3})\s+(.+?)\s*:\s*ةبعشلا", nl)
            if m:
                out["level_code"] = m.group(1)
                out["level_text"] = m.group(2)[::-1].strip()
            break

    # المركز الولائي (= «الولاية (المركز)» في جدول البرنامج): "<عنابة> : المركز الولائي"
    for nl in norm_lines:
        if "زكرملا" in nl:                               # السطر الذي يحوي كلمة «المركز»
            m = re.match(r"\s*(.+?)\s*:\s*", nl)
            if m:
                out["wilaya"] = m.group(1)[::-1].strip()
                break

    return out


if __name__ == "__main__":
    import sys, json
    r = parse(sys.argv[1])
    r.pop("raw", None)
    print(json.dumps(r, ensure_ascii=False, indent=2))

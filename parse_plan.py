#!/usr/bin/env python3
import hashlib
import json
import re
from bs4 import BeautifulSoup

DATE_HEADER_RE = re.compile(r"(\d{1,2}\.\d{1,2}\.\d{4}\s+[A-Za-zäöüÄÖÜ]+)")
ANNOUNCEMENT_KEYWORDS = (
    "unterrichtsende", "vorzeitig", "unterrichtsschluss", "hitzefrei",
    "schulfrei", "nachmittagsunterricht", "entfällt", "entfall", "fällt aus",
    "ausfall", "unwetter", "sturm", "streik", "alle klassen", "gesamte schule",
    "oberstufe", "wichtige", "achtung"
)

def _matches_grade(target_grade, klasse_upper):
    if not target_grade:
        return True
    entry_upper = (klasse_upper or "").upper().strip()
    if entry_upper in ("", "ALLE", "ALLE KLASSEN", "GESAMTE SCHULE", "SCHULE"):
        return True
    if re.search(r"\b5\s*[-–]\s*(?:13|Q13)\b", entry_upper):
        return True
    tokens = [t.strip() for t in re.split(r"[,;\s/]+", entry_upper) if t.strip()]
    for tok in tokens:
        if tok == target_grade or tok.startswith(target_grade + "_"):
            return True
    return bool(re.search(r"(?<![A-Z0-9])" + re.escape(target_grade) + r"(?![A-Z0-9])", entry_upper))

def _is_entfall(fach, vertreter, raum, info_text):
    text_low = (info_text or "").lower()
    fach_low = (fach or "").lower()
    vertr_low = (vertreter or "").lower()

    if "entfall" in text_low or "fällt aus" in text_low or "entfall" in fach_low or "entfall" in vertr_low:
        return True
    if any(k in text_low for k in ("klausur", "findet statt", "aufgabe", "eigenverantwortlich", "mebis", "studierzeit")):
        return False
    if vertreter == "---" and (raum in ("", "---") or fach in ("", "---")):
        return True
    return False

def parse_html(html_content, config):
    soup = BeautifulSoup(html_content, "html.parser")
    target_grade = config.get("grade", "").upper().strip()
    my_courses = [c.upper().strip() for c in config.get("my_courses", []) if c.strip()]
    include_grade_wide = config.get("include_grade_wide_announcements", True)

    results = []

    # Datumsheader und Tabellen in Dokumentreihenfolge zuordnen
    current_date = None
    vplan_tables = []
    info_tables = []

    for el in soup.find_all(["div", "p", "h1", "h2", "h3", "h4", "table"]):
        if el.name == "table":
            classes = el.get("class") or []
            if "contenttable" in classes:
                th_texts = [th.get_text(strip=True) for th in el.find_all("th")]
                if any("Klasse" in th for th in th_texts):
                    vplan_tables.append((el, current_date))
                else:
                    info_tables.append((el, current_date))
        else:
            if not el.find("table"):
                txt = el.get_text(strip=True)
                m = DATE_HEADER_RE.match(txt)
                if m:
                    current_date = m.group(1)

    for idx, (table, tbl_date) in enumerate(info_tables):
        day_date = tbl_date or f"Tag {idx+1}"
        for row in table.find_all("tr"):
            if row.find("th") and not row.find("td"):
                continue
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["td", "th"])]
            text = " — ".join(c for c in cells if c and c != "---").strip()
            if not text:
                continue
            text_low = text.lower()
            if not any(k in text_low for k in ANNOUNCEMENT_KEYWORDS):
                continue
            mentioned_grades = re.findall(r"\b(?:(?:[5-9]|10|11)[A-Za-z](?:_FL)?|[QqKk](?:12|13))\b", text)
            if mentioned_grades and not any(w in text_low for w in ("alle", "gesamte schule")):
                if not any(_matches_grade(target_grade, g.upper()) for g in mentioned_grades):
                    continue
            ann_hash = hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]
            results.append({
                "date": day_date,
                "stunde": "",
                "klasse": "ALLE",
                "kurs": "",
                "fach": "",
                "orig_fach": "",
                "vertreter": "",
                "orig_lehrer": "",
                "raum": "",
                "text": text,
                "entfall": False,
                "is_announcement": True,
                "id": f"{day_date}_INFO_{ann_hash}",
            })

    for idx, (table, tbl_date) in enumerate(vplan_tables):
        day_date = tbl_date or f"Tag {idx+1}"
        
        rows = table.find_all("tr")
        if not rows:
            continue
            
        # Headers ermitteln
        headers = [th.get_text(strip=True) for th in rows[0].find_all(["th", "td"])]
        
        for row in rows[1:]:
            cols = [td.get_text(strip=True) for td in row.find_all(["td", "th"])]
            if len(cols) < len(headers):
                # Padding falls Zellen fehlen
                cols += [""] * (len(headers) - len(cols))
            
            row_data = dict(zip(headers, cols))
            
            klasse = row_data.get("Klasse(n)", "").strip()
            stunde = row_data.get("Stunde", "").strip()
            fach = row_data.get("Fach", "").strip()
            orig_fach = row_data.get("(Fach)", "").strip()
            vertreter = row_data.get("Vertreter", "").strip()
            orig_lehrer = row_data.get("(Lehrer)", "").strip()
            raum = row_data.get("Raum", "").strip()
            info_text = row_data.get("Text", "").strip()

            # Filterung:
            # 1. Passt die Klasse / Stufe?
            klasse_upper = klasse.upper()
            if not _matches_grade(target_grade, klasse_upper):
                continue

            # 2. Oberstufe / Kurskürzel-Filter
            is_relevant = False
            matched_course = None

            if my_courses:
                # Prüfen, ob eines der Kürzel in Fach, (Fach) oder Text vorkommt
                search_pool = f"{fach.upper()} {orig_fach.upper()} {info_text.upper()}"
                for course in my_courses:
                    if re.search(r"(?<![A-Z0-9])" + re.escape(course) + r"(?![A-Z0-9])", search_pool):
                        is_relevant = True
                        matched_course = course
                        break
                
                # Wenn kein spezieller Kurs matcht, aber es eine stufenweite Ankündigung ist
                if not is_relevant and include_grade_wide:
                    if orig_fach in ("", "---") and fach in ("", "---"):
                        is_relevant = True
                        matched_course = "Stufe"
            else:
                # Wenn keine Kurse definiert sind (Unter-/Mittelstufe), gilt alles für die Klasse
                is_relevant = True

            if is_relevant:
                is_entfall = _is_entfall(fach, vertreter, raum, info_text)
                text_hash = hashlib.sha1(info_text.encode("utf-8")).hexdigest()[:6] if info_text else ""
                results.append({
                    "date": day_date,
                    "stunde": stunde,
                    "klasse": klasse,
                    "kurs": matched_course or orig_fach or fach,
                    "fach": fach,
                    "orig_fach": orig_fach,
                    "vertreter": vertreter,
                    "orig_lehrer": orig_lehrer,
                    "raum": raum,
                    "text": info_text,
                    "entfall": is_entfall,
                    "id": f"{day_date}_{stunde}_{klasse}_{orig_fach}_{fach}_{vertreter}_{raum}_{is_entfall}_{text_hash}"
                })

    return results

if __name__ == "__main__":
    with open("config.json") as f:
        config = json.load(f)
    
    # Zum Testen fügen wir 2f2 und 2M1 hinzu, die in den Testdaten vorhanden sind
    test_config = dict(config)
    test_config["grade"] = "Q13"
    test_config["my_courses"] = ["2F2", "2M1", "2B3"]

    with open("vertretungsplan_dump.html") as f:
        html = f.read()

    entries = parse_html(html, test_config)
    print(f"Gefundene relevante Einträge: {len(entries)}")
    for e in entries:
        status = "❌ ENTFALL" if e["entfall"] else "🔄 VERTRETUNG"
        print(f"[{status}] {e['date']} | Std: {e['stunde']}")
        print(f"   Kurs/Fach: {e['orig_fach']} -> {e['fach'] or e['orig_fach']}")
        print(f"   Lehrer: {e['orig_lehrer']} -> Vertreter: {e['vertreter']} | Raum: {e['raum']}")
        if e['text']:
            print(f"   Hinweis: {e['text']}")
        print()

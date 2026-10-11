r"""
uji_judul.py - offline test of the headline test (no API calls, no keys).

The question it answers: can CODE decide, from the copied text alone, whether a
line is a title-case headline/label (capitals allowed, KAP-14) or running text
(KAP-13 applies)?  The model then no longer makes that decision.

It reads the text and findings already saved under hasil\ and writes
hasil\<date>_uji_judul\uji_judul.html.

    python uji_judul.py
"""

import datetime as dt
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Function words that stay lowercase inside a title (KAP-07, KAP-08).
KATA_TUGAS = set("""
    di ke dari dan yang untuk atau pada dengan dalam oleh kepada bagi sebagai demi
    tentang terhadap serta tetapi tapi namun karena agar supaya jika bila kalau
    hingga sampai sejak atas antara tanpa per pun para si sang
    by of the in on at for and or to a an with
""".split())

# Symbols and units that say nothing about the style of a line.
BUKAN_KATA = set("rp gr kg km cm wib wita wit th st nd rd".split())

STRIP = " \t.,!?:;()[]{}\"'“”‘’*<>|/\\«»®©™•…-–—"
AKHIR_KALIMAT = (".", "?", "!")

JUDUL, KALIMAT, CAMPURAN, PENDEK, KAPITAL, LAIN = (
    "JUDUL", "KALIMAT", "CAMPURAN", "PENDEK", "KAPITAL", "LAIN")

NAMA_KELAS = {
    JUDUL: "title case: headline, label or button",
    KALIMAT: "running text",
    CAMPURAN: "mixed",
    PENDEK: "one word only, cannot tell",
    KAPITAL: "all capitals",
    LAIN: "no words (numbers, links, handles)",
}

BUANG, SIMPAN, CEK = "BUANG", "SIMPAN", "PERLU DICEK"


def _words(line):
    """Words of a line that can show its style: (word, kind, starts_sentence).
    kind is 'tugas', 'akronim' or 'isi'."""
    out = []
    new_sentence = True
    for raw in line.split():
        w = raw.strip(STRIP)
        ends = raw.rstrip("\"'”’*)").endswith(AKHIR_KALIMAT)
        skip = (not w or w[0] in "@#" or any(c.isdigit() for c in w)
                or not any(c.isalpha() for c in w)
                or re.search(r"\w\.\w", w) or w.lower() in BUKAN_KATA)
        if not skip:
            if w.lower() in KATA_TUGAS:
                kind = "tugas"
            elif len(w) > 1 and w.isupper():
                kind = "akronim"
            else:
                kind = "isi"
            out.append((w, kind, new_sentence))
        new_sentence = ends
    return out


def classify_line(line):
    """Class of one line, from its letters only (no font size, no layout)."""
    words = _words(line)
    if not words:
        return LAIN
    isi = [(w, start) for w, kind, start in words if kind == "isi"]
    if not isi:
        if any(kind == "akronim" for _, kind, _ in words):
            return KAPITAL
        return LAIN
    first = isi[0][0]
    # The first word and each word after a full stop are capital in both styles.
    rest = [w for w, start in isi[1:] if not start]
    caps = sum(1 for w in rest if w[0].isupper())
    if first[0].islower():
        if len(rest) >= 2 and caps / len(rest) >= 0.8:
            return CAMPURAN
        return KALIMAT
    if not rest:
        return PENDEK
    ratio = caps / len(rest)
    if ratio >= 0.8:
        return JUDUL
    if ratio <= 0.34:
        return KALIMAT
    return CAMPURAN


def classify_text(text):
    """[(line, class, joined)] for every non-empty line.  A one-word line takes
    its class from itself joined to the wordy line before it."""
    out = []
    prev = ""
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        cls = classify_line(line)
        joined = False
        if cls == PENDEK and prev:
            cls2 = classify_line(prev + " " + line)
            if cls2 != PENDEK:
                cls, joined = cls2, True
        if cls != LAIN:
            prev = line
        out.append((line, cls, joined))
    return out


def judge_capital_finding(text, salah, benar):
    """(decision, reason, [(line, class)]) for one finding.  Only findings that
    do nothing but lowercase content words can be dropped."""
    s = salah.replace("*", "").strip()
    b = benar.replace("*", "").strip()
    if salah.count("*") != benar.count("*"):
        return SIMPAN, "changes italics too (MIR-01), not capitals-only", []
    if s == b or s.lower() != b.lower():
        return SIMPAN, "not a capitals-only finding", []
    lowered, raised = [], []
    for ws, wb in zip(s.split(), b.split()):
        if ws == wb:
            continue
        cs, cb = ws.strip(STRIP), wb.strip(STRIP)
        if cs[:1].isupper() and cb[:1].islower():
            lowered.append(cs)
        else:
            raised.append(cs)
    if not lowered:
        return SIMPAN, "adds a capital (KAP-01/KAP-14)", []
    isi = [w for w in lowered if w.lower() not in KATA_TUGAS]
    if not isi:
        return SIMPAN, "lowercases a function word only (KAP-08)", []

    rows = classify_text(text)
    hits = [(l, c, j) for l, c, j in rows if s in l]
    if not hits:
        hits = [(l, c, j) for l, c, j in rows
                if any(w in [x.strip(STRIP) for x in l.split()] for w in isi)]
    if not hits:
        return CEK, "quote not found on one line", []
    # A one-word line (often number + unit) shows no style of its own.
    guessed = any(j for _, _, j in hits)
    hits = [(l, c) for l, c, _ in hits]
    if guessed:
        return CEK, "one-word line, style cannot be told from the text", hits
    # A unit after a number ("15 Hari", "113 Triliun") is a human call.
    if any(re.search(r"\d\S*\s+" + re.escape(w) + r"\b", l) for w in isi for l, _ in hits):
        return CEK, "unit after a number, needs a human decision", hits
    classes = {c for _, c in hits}
    if classes <= {JUDUL, KAPITAL}:
        return BUANG, "line is title case, capitals are allowed (KAP-14)", hits
    if classes <= {KALIMAT}:
        return SIMPAN, "line is running text (KAP-13)", hits
    return CEK, "line is mixed or the quote is in more than one kind of line", hits


# ---------------------------------------------------------------- test data

# From contoh_jawaban.md: capital findings the lecturer's standard expects.
CONTOH = [
    ("Contoh 3",
     'Selamat Memperingati HARI PELANGGAN NASIONAL 4 September 2026\n'
     '"Terimakasih Kepada seluruh nasabah setia PT BPR Bank Daerah Gunungkidul '
     '(Perseroda) atas kepercayaan dan dukungannya. Kepuasan adalah prioritas utama kami"',
     "Kepada", "kepada"),
    ("Contoh 7",
     "ketentuan penempatan dana E-Deposito program gebyar berkah pelanggaan\n"
     "Penempatan E-Deposito* | Jangka Waktu | Hadiah (Nett)",
     "ketentuan", "Ketentuan"),
    ("Contoh 10",
     "Tips Aman\n2 Tetap tenang & lakukan pengecekan melalui Aplikasi DBS digibank.",
     "Aplikasi", "aplikasi"),
    ("No. 25",
     "Tingkat kan literasi dan inklusi keuangan ,pahami investasi. Sejak dini untuk masa depan",
     "Sejak", "sejak"),
    ("No. 27",
     "Sebagai bagian dari MUFG Group, maka Pilot di beberapa cabang Jakarta menerapkan "
     "semangat *Souji* melalui *Cleaning Day*, yang dilakukan setiap Jumat pertama di setiap bulan.",
     "Pilot", "pilot"),
    ("No. 32",
     "Kepada seluruh Nasabah PT. BPRS Bangka Belitung kami sampaikan perubahan Jam Operasional "
     "selama Bulan Suci Ramadhan 1446 H/2025 sebagai berikut :",
     "Nasabah", "nasabah"),
    ("No. 35",
     "2x limit tahunan saat terdiagnosa Serangan Jantung, Kanker & Stroke",
     "Serangan Jantung, Kanker", "serangan jantung, kanker"),
]


def load_saved():
    """[(source, image, text, findings)] from every saved result under hasil."""
    out = []
    for p in sorted((HERE / "hasil").glob("*/hasil.json")):
        for r in json.loads(p.read_text(encoding="utf-8")):
            img = Path(r.get("image_file", "")).name
            out.append(("gemini (run " + p.parent.name[:10] + ")", img,
                        r.get("text", ""), r.get("findings", [])))
    for p in sorted((HERE / "hasil").glob("*/perbandingan.json")):
        for model, imgs in json.loads(p.read_text(encoding="utf-8"))["results"].items():
            for img, r in imgs.items():
                out.append((model, img, r.get("text", ""), r.get("findings", [])))
    return out


def is_capital_finding(f):
    s, b = f["salah"].replace("*", ""), f["benar"].replace("*", "")
    return (s != b and s.lower() == b.lower()
            and f["salah"].count("*") == f["benar"].count("*"))


def main():
    saved = load_saved()
    if not saved:
        sys.exit("No saved results under hasil\\ - nothing to test.")
    e = html.escape

    # 1. every distinct line -> class
    lines = {}
    for src, img, text, _ in saved:
        for line, cls, joined in classify_text(text):
            d = lines.setdefault(line, {"cls": set(), "n": 0})
            d["cls"].add(cls + (" *" if joined else ""))
            d["n"] += 1
    per_class = {}
    for line, d in lines.items():
        for c in d["cls"]:
            per_class.setdefault(c.replace(" *", ""), []).append((line, d["n"], "*" in c))

    # 2. every saved capitals-only finding -> decision
    judged = []
    for src, img, text, findings in saved:
        for f in findings:
            if is_capital_finding(f):
                dec, why, hits = judge_capital_finding(text, f["salah"], f["benar"])
                judged.append((img, src, f, dec, why, hits))

    # 3. same finding against every copy of the same image
    by_img = {}
    for src, img, text, _ in saved:
        by_img.setdefault(img, []).append((src, text))
    consistency = []
    seen = set()
    for img, src, f, dec, why, hits in judged:
        key = (img, f["salah"], f["benar"])
        if key in seen:
            continue
        seen.add(key)
        row = [(s, judge_capital_finding(t, f["salah"], f["benar"])[0])
               for s, t in by_img[img] if f["salah"].replace("*", "") in t]
        consistency.append((img, f, row))

    # 4. worked examples that must survive
    contoh = [(name, s, b, *judge_capital_finding(text, s, b)) for name, text, s, b in CONTOH]

    # ------------------------------------------------------------ console
    print(f"Copies of text read: {len(saved)}   distinct lines: {len(lines)}")
    for c in (JUDUL, KALIMAT, CAMPURAN, PENDEK, KAPITAL, LAIN):
        print(f"   {c:9} {len(per_class.get(c, [])):4}  {NAMA_KELAS[c]}")
    print(f"\nCapitals-only findings in saved results: {len(judged)}")
    for img, src, f, dec, why, hits in judged:
        print(f"   {dec:12} {f['kaidah']}  {f['salah']!r} -> {f['benar']!r}   [{src}]")
        for l, c in hits:
            print(f"                  {c}: {l}")
    print("\nSame finding, every copy of that image:")
    for img, f, row in consistency:
        same = len({d for _, d in row}) == 1
        print(f"   {'same' if same else 'DIFFERENT':9} {f['salah']!r}: "
              + ", ".join(f"{s.split(':')[-1].split(' ')[0]}={d}" for s, d in row))
    print("\nWorked examples (must not be dropped):")
    for name, s, b, dec, why, hits in contoh:
        print(f"   {'ok ' if dec != BUANG else 'BAD'} {name:10} {s!r} -> {b!r}: {dec} ({why})")

    # ------------------------------------------------------------ report
    css = ("body{font:15px/1.5 system-ui,Segoe UI,sans-serif;margin:24px auto;max-width:1000px;"
           "padding:0 16px;color:#1c1c1c;background:#fff}h1{font-size:22px}h2{font-size:17px;"
           "margin-top:32px}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px "
           "solid #ddd;padding:5px 8px;text-align:left;vertical-align:top}th{font-size:13px;"
           "color:#555}.b{color:#a02020;font-weight:600}.s{color:#1a6b2a;font-weight:600}"
           ".c{color:#8a5a00;font-weight:600}.m{color:#666;font-size:13px}code{background:#f2f2f2;"
           "padding:1px 4px;border-radius:3px}")
    tag = {BUANG: "b", SIMPAN: "s", CEK: "c"}
    h = [f"<!doctype html><meta charset='utf-8'><title>Uji judul</title><style>{css}</style>",
         "<h1>Headline test, offline</h1>",
         f"<p class='m'>{len(saved)} copies of text, {len(lines)} distinct lines, "
         f"{len(judged)} capitals-only findings. No API calls.</p>"]

    h.append("<h2>1. Capital findings from the saved runs</h2><table><tr><th>Decision</th>"
             "<th>Finding</th><th>Line it came from</th><th>Image, model</th></tr>")
    for img, src, f, dec, why, hits in judged:
        ln = "<br>".join(f"<code>{e(l)}</code> <span class='m'>{c}</span>" for l, c in hits)
        h.append(f"<tr><td class='{tag[dec]}'>{dec}</td><td>{e(f['kaidah'])} <code>{e(f['salah'])}"
                 f"</code> → <code>{e(f['benar'])}</code><br><span class='m'>{e(why)}</span></td>"
                 f"<td>{ln}</td><td class='m'>{e(img)}<br>{e(src)}</td></tr>")
    h.append("</table>")

    h.append("<h2>2. Same finding against every model's copy of the image</h2><table><tr>"
             "<th>Finding</th><th>Decision per copy</th></tr>")
    for img, f, row in consistency:
        cells = ", ".join(f"{e(s)}: <span class='{tag[d]}'>{d}</span>" for s, d in row)
        h.append(f"<tr><td><code>{e(f['salah'])}</code><br><span class='m'>{e(img)}</span></td>"
                 f"<td>{cells}</td></tr>")
    h.append("</table>")

    h.append("<h2>3. Worked examples that must survive</h2><table><tr><th>Result</th>"
             "<th>Example</th><th>Finding</th><th>Why</th></tr>")
    for name, s, b, dec, why, hits in contoh:
        h.append(f"<tr><td class='{tag[dec]}'>{dec}</td><td>{e(name)}</td><td><code>{e(s)}</code>"
                 f" → <code>{e(b)}</code></td><td class='m'>{e(why)}</td></tr>")
    h.append("</table>")

    h.append("<h2>4. Every line, by class</h2><p class='m'>× = how many copies contain the "
             "line. * = one-word line classed together with the line before it.</p>")
    for c in (JUDUL, KALIMAT, CAMPURAN, PENDEK, KAPITAL):
        rows = sorted(per_class.get(c, []))
        h.append(f"<h3>{c} — {NAMA_KELAS[c]} ({len(rows)})</h3><table>")
        for line, n, joined in rows:
            h.append(f"<tr><td><code>{e(line)}</code>{' *' if joined else ''}</td>"
                     f"<td class='m'>×{n}</td></tr>")
        h.append("</table>")

    out = HERE / "hasil" / (dt.datetime.now().strftime("%Y-%m-%d_%H%M") + "_uji_judul")
    out.mkdir(parents=True, exist_ok=True)
    (out / "uji_judul.html").write_text("\n".join(h), encoding="utf-8")
    print(f"\nOpen {out / 'uji_judul.html'}")


if __name__ == "__main__":
    main()

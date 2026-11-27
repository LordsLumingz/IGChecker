"""Manual (no API call) counterpart of cek_ejaan.py.

Use this when the images are read by an AI session (an instance, not the API):
the findings are written to <run folder>/manual_temuan.jsonl, one JSON object per
image, and this script turns them into the same outputs as the API pipeline
(hasil.json, laporan.md, laporan.html, pesan_dosen.txt) with cek_ejaan.py's own
filters, headline test, boilerplate removal and report writers.

cek_ejaan.py is only imported, never changed, so the API method keeps working as is.
Differences from the API run:
  - the result folder ends with "_manual" (hasil/<date>_<time>_folder_manual)
  - pesan_dosen.txt follows the order of laporan.html, with no shuffle and no
    held-back repeats, and it does not touch pesan_riwayat.json
  - sudah_dicek.csv and cache/ are not updated

Usage:  python cek_manual.py [run folder]     (default: newest *_manual folder in hasil/)

manual_temuan.jsonl record:
  {"file": "bankmandiri_123.jpg", "akun_terlihat": "", "ada_teks_indonesia": true,
   "teks": "...", "teks_diabaikan": "",
   "temuan": [{"salah": "...", "benar": "...", "kaidah": "CAK-01", "alasan": "...", "keyakinan": "tinggi"}]}
"""
import csv
import json
import re
import shutil
import sys
from pathlib import Path

import cek_ejaan as ce
import pesan

SUFFIX = "_manual"
# Link lists (id, account, slide, permalink, timestamp, file). gambar_simpan/daftar.csv is
# written by the 'download' command; data_tautan_gambar_simpan/daftar.csv is a larger copy
# kept by hand. Both are read; for a file in both, the row from gambar_simpan/daftar.csv
# wins, since 'download' rewrites it and the hand-kept copy can be out of date.
LINKS_CSVS = [ce.SAVED_DIR / "daftar.csv", ce.BASE / "data_tautan_gambar_simpan" / "daftar.csv"]


def new_run_dir(prefix="folder"):
    """Same as cek_ejaan.new_run_dir, but the folder name ends with _manual."""
    return ce.new_run_dir(f"{prefix}{SUFFIX}")


def latest_run_dir():
    runs = sorted(d for d in ce.RESULTS_DIR.glob(f"*{SUFFIX}") if d.is_dir())
    return runs[-1] if runs else None


def write_message_manual(run_dir, settings, posts_with):
    """pesan_dosen.txt in the same line format as cek_ejaan.write_message, but in the
    order of the report, one number per post (slides of a carousel share a link),
    every correction included."""
    first = int(settings.get("message_start_number", 0)) or 1
    (run_dir / "pesan_dosen.txt").write_text(pesan.render(first, pesan.group(posts_with)), encoding="utf-8")


def load_links():
    meta = {}
    for path in LINKS_CSVS:
        if path.exists():
            with path.open(encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    meta.setdefault(r["file"], r)
    return meta


def build(run_dir):
    run_dir = Path(run_dir)
    settings = ce.load_settings()
    rb = ce.Rulebook()
    rows = [json.loads(l) for l in (run_dir / "manual_temuan.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    meta = load_links()

    posts, seen, dropped, no_meta, missing_img = [], set(), 0, [], []
    (run_dir / "gambar").mkdir(parents=True, exist_ok=True)
    for r in rows:
        name = r["file"]
        if name in seen:
            continue
        seen.add(name)
        m = meta.get(name)
        if m is None:
            no_meta.append(name)
            m = {}
        link = {"slide": m.get("slide", ""), "permalink": m.get("permalink", ""), "timestamp": m.get("timestamp", "")}
        text = (r.get("teks") or "").strip()
        account = m.get("account") or r.get("akun_terlihat") or re.sub(r"_\d{6,}$", "", Path(name).stem)
        src = ce.SAVED_DIR / name
        if src.exists():
            shutil.copy2(src, run_dir / "gambar" / name)
        else:
            missing_img.append(name)

        res = {"text": text, "ignored_text": r.get("teks_diabaikan", ""), "findings": [], "skipped": "",
               "seen_account": r.get("akun_terlihat", ""), "reasoning": "", "model": f"{settings.get('claude_model', '')} (manual)"}
        if not r.get("ada_teks_indonesia") or len(text.split()) < int(settings["min_words_in_image"]):
            res["skipped"] = "too little Indonesian text"
            posts.append({"account": account, **link, "image_file": f"gambar/{name}", **res})
            continue

        raw = r.get("temuan") or []
        label = f"{account} {link['slide']}".strip()
        kept = ce.filter_findings(raw, text, rb, label)
        # The free part of check_image's italic filter (P412): a foreign word that the
        # read text already shows as *italic* is correct. The image-based check is an
        # API call, so it is not done here.
        italic = [f for f in kept if f["kaidah"] == "MIR-01" and ce.already_italic(text, f["salah"])]
        for f in italic:
            ce.LOG.event("FILTER", "P412", f'already italic in the read text: "{f["salah"]}" -> "{f["benar"]}" [MIR-01]', label)
        kept = [f for f in kept if f not in italic]
        kept = [{"salah": f["salah"], "benar": f["benar"], "kaidah": f["kaidah"], "rujukan": f["rujukan"],
                 "alasan": f.get("alasan", ""), "keyakinan": f.get("keyakinan", "tinggi")} for f in kept]
        dropped += len(raw) - len(kept)
        res["findings"] = kept
        ce.headline_test(res, rb, label)
        posts.append({"account": account, **link, "image_file": f"gambar/{name}", **res})

    ce.drop_boilerplate(posts, settings, run_dir)
    title = "Temuan Kesalahan EYD V — Tangkapan Layar"
    posts_with = ce.write_reports(run_dir, posts, title, int(settings.get("collapse_repeats_from", 3)))
    write_message_manual(run_dir, settings, posts_with)

    need = sum(1 for p in posts for f in p["findings"] if f.get("cek"))
    total = sum(len(p["findings"]) for p in posts) - need
    print(f"images={len(posts)} with_errors={len(posts_with)} findings={total} perlu_dicek={need} filtered_out={dropped}")
    if no_meta:
        print("not in daftar.csv (no link/date):", no_meta)
    if missing_img:
        print(f"image not found in {ce.SAVED_DIR.name}/ (report shows no picture):", missing_img)
    print("run folder:", run_dir)


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else latest_run_dir()
    if not target or not (target / "manual_temuan.jsonl").exists():
        sys.exit("No manual run folder found (needs manual_temuan.jsonl).")
    build(target)

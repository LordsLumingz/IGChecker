"""
gabung_hasil.py: merge every run in hasil/ into one report in "hasil/Hasil Full":
  laporan.html          all findings of all runs, with the review boxes
  pesan_dosen.asli.txt  one message for all of them (numbered 1..N, report order)
  pesan_dosen.txt       the same after your review (ticks / typed entries)
  (images are shown from each run's own gambar/ folder, so keep those folders)

A post checked in more than one run is taken once, from the newest run.
"Perlu dicek" findings stay out of the message, as in the single runs.

Safe to run again (e.g. after new runs): the ticks and typed entries already
saved in Hasil Full/laporan.html are carried over to the new page.

It also makes "hasil/Hasil Ringkas": the slim version, one card per post,
built from Hasil Full/pesan_dosen.txt (so a review in Hasil Full comes first),
with its own review boxes and its own pesan_dosen.txt.

Review it the same way as a single run (tick / type / Ctrl+S), then run
terapkan_review.py, or this script again; both rebuild pesan_dosen.txt.
"""
import json
import re
import html
import shutil
import tempfile
from pathlib import Path

import cek_ejaan as ce
import pesan
import terapkan_review as tr

FULL = tr.HASIL / "Hasil Full"
TITLE = "Temuan Kesalahan EYD V — Hasil Full (semua run)"


def collect():
    """All posts with findings, newest run wins for the same post+slide."""
    chosen, runs = {}, 0
    for run in sorted(d for d in tr.HASIL.iterdir() if d.is_dir() and d.name not in ("Hasil Full", "Hasil Ringkas")):
        if not ((run / "hasil.json").exists() and (run / "laporan.html").exists()):
            continue
        runs += 1
        for p in json.loads((run / "hasil.json").read_text(encoding="utf-8")):
            # Posts without findings count too: a newer run that found nothing
            # replaces an older run's findings for the same post.
            key = (p.get("permalink") or Path(p["image_file"]).name, p.get("slide", ""))
            chosen.pop(key, None)            # re-insert so the order follows the newest run
            chosen[key] = (run, p)
    return runs, [(run, p) for run, p in chosen.values() if p.get("findings")]


def point_images(items):
    """Use each run's own image (../<run>/gambar/...) instead of copying ~1 GB."""
    return [dict(p, image_file=f"../{run.name}/{p['image_file']}", lama=False) for run, p in items]


def message(posts_with):
    """Same line format as pesan_dosen.txt, one number per post link, report order."""
    blocks = pesan.group(posts_with)
    # Within a post: slide 1, 2, 3 ... (stable, so a slide keeps its own order).
    num = lambda it: int(m.group()) if (m := re.search(r"\d+", it[2] or "")) else 0
    for b in blocks:
        b["items"].sort(key=num)
    return pesan.render(1, blocks)


SLIM = tr.HASIL / "Hasil Ringkas"
SLIM_TITLE = "Temuan Kesalahan EYD V — Ringkas (satu kartu per unggahan)"
SLIM_CSS = """
body{font-family:Segoe UI,Arial,sans-serif;background:#ebe9e5;color:#222;margin:0;padding:24px;max-width:1500px}
h1{font-size:22px;margin:0 0 4px} .sub{color:#555;margin-bottom:16px}
.post{background:#f4f3f0;border-radius:10px;padding:18px 22px;margin-bottom:18px;display:flex;gap:24px;align-items:flex-start}
.thumbs{flex:0 0 380px;display:flex;flex-direction:column;gap:12px}
.thumbs figure{margin:0} .thumbs img{display:block;width:100%;border-radius:6px;border:1px solid #ccc;cursor:zoom-in;background:#fff}
.thumbs figcaption{font-size:12px;font-weight:700;color:#555;margin-bottom:3px}
.thumbs figure.hl img{outline:4px solid #d33;outline-offset:2px}
.sl{cursor:pointer;text-decoration:underline dotted} .sl:hover{color:#d33}
#zoom{position:fixed;inset:0;z-index:20;background:rgba(0,0,0,.88);display:flex;align-items:center;justify-content:center;cursor:zoom-out}
#zoom img{max-width:96vw;max-height:94vh;box-shadow:0 0 30px #000}
#zoom span{position:absolute;top:12px;left:16px;color:#fff;font-weight:700}
@media (max-width:900px){.post{flex-direction:column}.thumbs{flex-basis:auto;width:100%}}
.body{flex:1;min-width:0} .meta{font-size:13px;color:#666;margin-bottom:6px;word-break:break-all}
.num{font-weight:800;font-size:18px;margin-right:6px;color:#222}
.row{display:flex;align-items:center;gap:10px;padding:4px 8px;margin:3px 0;background:#fff;border:1.5px solid #222;border-radius:8px}
.row input{width:22px;height:22px;flex:none;cursor:pointer;accent-color:#2a8a2a}
.row .l{flex:none;width:22px;color:#777;font-weight:600} .row .bad{color:#b22;font-weight:600}
.row .good{color:#262;font-weight:600}
.grp{font-weight:800;font-size:15px;margin:12px 0 4px;color:#333} .grp:first-of-type{margin-top:4px}
.row:has(.rv-masuk:checked){border-color:#2a8a2a;background:#eefbe9}
body[data-rv-saved] .row:has(.rv-masuk:not(:checked)){opacity:.5}
.rv-bar{position:sticky;top:0;z-index:5;background:#222;color:#eee;font-size:13px;padding:8px 14px;border-radius:8px;margin-bottom:18px}
#rv-status{margin-left:8px;font-weight:700;color:#9f9}
.rv-tambah{display:block;width:100%;box-sizing:border-box;margin-top:8px;padding:8px 14px;font:14px Segoe UI,Arial,sans-serif;
border:4px solid #d6d6d6;border-radius:18px;background:#fff;resize:vertical;min-height:40px}
.rv-tambah.rv-bad{border-color:#e7a0a0}
.rv-all{font:600 13px Segoe UI,Arial,sans-serif;margin-left:10px;padding:3px 12px;border:1.5px solid #2a8a2a;
border-radius:14px;background:#fff;color:#2a8a2a;cursor:pointer;word-break:normal} .rv-all:hover{background:#eefbe9}
"""

# Click a picture (or a row's "slide N" tag) to see it full screen; click / Esc closes.
# The overlay is removed before Ctrl+S so it never ends up in the saved file.
ZOOM_JS = r"""
(function(){
function close(){var z=document.getElementById('zoom');if(z)z.remove();
  document.querySelectorAll('figure.hl').forEach(function(f){f.classList.remove('hl');});}
function open(img,label){close();var z=document.createElement('div');z.id='zoom';
  z.innerHTML='<span></span><img>';z.querySelector('img').src=img.src;z.querySelector('span').textContent=label||'';
  z.onclick=close;document.body.appendChild(z);}
document.addEventListener('click',function(e){
  var img=e.target.closest('.thumbs img');
  if(img){open(img,img.alt);return;}
  var tag=e.target.closest('.sl');
  if(tag&&tag.textContent){e.preventDefault();
    var f=[].find.call(tag.closest('.post').querySelectorAll('.thumbs figure'),function(x){return x.dataset.slide===tag.textContent;});
    if(f){var i=f.querySelector('img');open(i,i.alt);}}
});
window.addEventListener('keydown',function(e){
  if(e.key==='Escape')close();
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s')close();
},true);
})();
"""


def slim_page(base_text, posts):
    """One card per post of pesan_dosen.txt: its numbered lines with tick boxes,
    small slide pictures, and the box for findings the AI missed."""
    e = lambda x: html.escape(x or "")
    acc_of, imgs_of = {}, {}
    for p in posts:
        link = pesan.post_link(p)
        acc_of.setdefault(link, p["account"])
        imgs_of.setdefault(link, []).append((p.get("slide", ""), p["image_file"]))
    slide_no = lambda sl: int(m.group()) if (m := re.search(r"\d+", sl or "")) else 0
    for v in imgs_of.values():
        v.sort(key=lambda t: slide_no(t[0]))
    first, blocks = tr.parse_message(base_text)
    cards, number = [], first
    for b in blocks:
        if not b["items"]:
            continue
        link, acc = b["link"], acc_of.get(b["link"], "")
        many = len(b["items"]) > 1
        rows, groups = [], {}
        for i, (salah, benar, slide) in enumerate(b["items"]):
            groups.setdefault(slide, []).append(
                f'<label class="row"><input type="checkbox" class="rv-masuk" data-scope="post" '
                f'data-link="{e(link)}" data-account="{e(acc)}" data-salah="{e(salah)}">'
                f'<span class="l">{chr(97 + i) + ")" if many else ""}</span>'
                f'<span class="bad">{e(salah)}</span> → <span class="good">{e(benar)}</span></label>')
        # Grouped per slide (in message order): "slide 2:" then its lines.
        for slide, items in groups.items():
            if slide:
                rows.append(f'<div class="grp"><span class="sl">{e(slide)}</span>:</div>')
            rows += items
        thumbs = "".join(f'<figure data-slide="{e(sl)}"><figcaption>{e(sl)}</figcaption>'
                         f'<img loading="lazy" src="{e(src)}" alt="{e(sl)}"></figure>'
                         for sl, src in imgs_of.get(link, []))
        href = f'<a href="{e(link)}" target="_blank">{e(link)}</a>' if link.startswith("http") else e(link)
        cards.append(f"""
<section class="post"><div class="thumbs">{thumbs}</div><div class="body">
<div class="meta"><span class="num">{number}.</span>@{e(acc)} · {href} {ce.RV_ALL}</div>
{''.join(rows)}
<textarea class="rv-tambah" rows="1" data-link="{e(link)}" data-account="{e(acc)}" data-slide="" placeholder="Temuan manual (yang terlewat AI), satu per baris: salah:benar  (mis. memroduksi:memproduksi)"></textarea>
</div></section>""")
        number += 1
    return f"""<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(SLIM_TITLE)}</title>
<style>{SLIM_CSS}{ce.RV_PROGRESS_CSS}</style></head><body>{ce.RV_PROGRESS}
<div class="rv-bar">Tinjauan manual: centang = masuk ke pesan_dosen.txt (setelah disimpan, yang tidak dicentang tidak masuk) · kotak bawah = tambah temuan (salah:benar) ·
<b>Ctrl+S</b> untuk simpan, lalu jalankan gabung_hasil.py atau terapkan_review.py <span id="rv-status"></span></div>
<h1>{e(SLIM_TITLE)}</h1>
<div class="sub">{len(cards)} unggahan · dibuat dari Hasil Full/pesan_dosen.txt (setelah tinjauan di sana). Nomor di sini nomor asli; pesan_dosen.txt dinomori ulang setelah tinjauan.</div>
{''.join(cards)}
<script>{ce.REVIEW_JS}</script>
<script>{ZOOM_JS}</script>
</body></html>"""


def build_slim(posts):
    SLIM.mkdir(parents=True, exist_ok=True)
    # tr.apply() does not write pesan_dosen.txt when the message is empty or the
    # original is not in the 'salah -> benar' format: fall back to the original.
    src = next((f for f in (FULL / "pesan_dosen.txt", FULL / "pesan_dosen.asli.txt") if f.exists()), None)
    base = src.read_text(encoding="utf-8") if src else ""
    page = SLIM / "laporan.html"
    old = page.read_text(encoding="utf-8") if page.exists() else ""
    new = slim_page(base, posts)
    new, n_tick, n_typed = tr.carry_review(old, new) if old else (new, 0, 0)
    page.write_text(new, encoding="utf-8")
    (SLIM / "pesan_dosen.asli.txt").write_text(base, encoding="utf-8")
    return n_tick, n_typed, tr.apply(SLIM)


def main():
    runs, items = collect()
    FULL.mkdir(parents=True, exist_ok=True)
    posts = point_images(items)
    page = FULL / "laporan.html"
    old = page.read_text(encoding="utf-8") if page.exists() else ""

    collapse = int(ce.load_settings().get("collapse_repeats_from", 3))
    with tempfile.TemporaryDirectory() as tmp:
        posts_with = ce.write_reports(Path(tmp), posts, TITLE, collapse)
        new = (Path(tmp) / "laporan.html").read_text(encoding="utf-8")
        shutil.copyfile(Path(tmp) / "hasil.json", FULL / "hasil.json")
    new, n_tick, n_typed = tr.carry_review(old, new) if old else (new, 0, 0)
    page.write_text(new, encoding="utf-8")

    # Fresh base message, then the review on top of it.
    (FULL / "pesan_dosen.asli.txt").write_text(message(posts_with), encoding="utf-8")
    result = tr.apply(FULL)
    links = len({p.get("permalink") or id(p) for p in posts_with})
    print(f"{runs} runs -> {len(posts_with)} images with findings, {links} posts")
    print(f"review carried over: {n_tick} ticked, {n_typed} typed box(es)")
    print(f"pesan_dosen.txt: {result}")
    print(f"-> {FULL}")
    n_tick, n_typed, result = build_slim(posts_with)
    print(f"Hasil Ringkas: carried over {n_tick} ticked, {n_typed} typed; pesan_dosen.txt: {result}")
    print(f"-> {SLIM}")


if __name__ == "__main__":
    main()

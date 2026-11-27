"""
terapkan_review.py: apply the manual review saved in each laporan.html to its
pesan_dosen.txt.

How to review:
  1. Open hasil/<run>/laporan.html in Chrome or Edge.
  2. Tick the box on each finding that should go into the message. Once the
     page has been saved, unticked findings are left out.
  3. Type findings the AI missed in the box under a card, one per line:
     salah:benar   (e.g. memroduksi:memproduksi)
  4. Press Ctrl+S (the first time, pick that same laporan.html to overwrite).
  5. Run:  python terapkan_review.py

What it does, for every hasil/*/laporan.html:
  - The first time, pesan_dosen.txt is copied to pesan_dosen.asli.txt (the AI's
    original). That copy is never changed.
  - pesan_dosen.txt is rebuilt from pesan_dosen.asli.txt: on a page saved with
    Ctrl+S only ticked findings are kept, typed findings are added to that
    post's link, numbers and letters are redone.
  Always rebuilt from the original, so running it again is safe: a page never
  saved gives back exactly the original text, and ticking a box again brings
  the finding back.

  python terapkan_review.py --html-baru
    Rebuilds every run's laporan.html from hasil.json with the current review
    boxes, keeping ticks / typed entries already saved in it.
"""
import re
import sys
import html
import shutil
import tempfile
from html.parser import HTMLParser
from pathlib import Path

from pesan import NO_LINK, block_link, one_line, render

HERE = Path(__file__).resolve().parent
HASIL = HERE / "hasil"
# "1. a) salah -> benar (slide 2)". Past z the letters run on into {, |, }, ~ ...
ITEM = re.compile(r"^(?:(\d+)\.\s+)?(?:(.)\)\s+)?(.+?) -> (.*?)(?: \((slide [^)]*)\))?$")


class Review(HTMLParser):
    """Reads the review boxes of one saved laporan.html.

    Box meaning: ticked = goes into pesan_dosen.txt. A page counts as reviewed
    only after its first Ctrl+S (the save marks <body data-rv-saved>); before
    that nothing is dropped, so an untouched page gives the original message.
    Pages saved with the older "rv-buang" boxes (ticked = drop) still work."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.boxes, self.add, self.account_of = [], [], {}
        self.has_boxes = self.saved = False
        self._ta = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = (a.get("class") or "").split()
        if tag == "body" and "data-rv-saved" in a:
            self.saved = True
        if a.get("id") == "rv-status":   # page has the review layer (even with no findings)
            self.has_boxes = True
        if tag == "input" and ("rv-masuk" in cls or "rv-buang" in cls):
            self.has_boxes = True
            link, acc = a.get("data-link", ""), a.get("data-account", "")
            self.account_of.setdefault(block_link(link), acc)
            key = (a.get("data-scope", "post"), link, acc, a.get("data-salah", ""))
            ticked = "checked" in a
            # legacy box: ticked meant "drop", i.e. "not in"
            self.boxes.append((key, (not ticked) if "rv-buang" in cls else ticked, "rv-buang" in cls))
        elif tag == "textarea" and "rv-tambah" in cls:
            self.has_boxes = True
            self._ta = {"link": a.get("data-link", ""), "account": a.get("data-account", ""),
                        "slide": a.get("data-slide", ""), "text": ""}
            self.account_of.setdefault(block_link(self._ta["link"]), self._ta["account"])

    def handle_data(self, data):
        if self._ta is not None:
            self._ta["text"] += data

    def handle_endtag(self, tag):
        if tag == "textarea" and self._ta is not None:
            self.add.append(self._ta)
            self._ta = None

    @property
    def legacy_reviewed(self):
        return any(legacy and not inn for _, inn, legacy in self.boxes)

    @property
    def drop(self):
        """Findings to leave out: unticked boxes of a saved page (or legacy ticks)."""
        if self.saved:
            return [k for k, inn, _ in self.boxes if not inn]
        return [k for k, inn, legacy in self.boxes if legacy and not inn]


def carry_review(old_html, new_html):
    """Put the ticks, typed entries and saved state of an old page into a rebuilt one.
    Returns (html, ticked count, typed count)."""
    rv = Review()
    rv.feed(old_html)
    low = lambda k: (k[0], k[1], k[2], k[3].lower())
    reviewed = rv.saved or rv.legacy_reviewed
    ticked = {low(k) for k, inn, _ in rv.boxes if inn} if reviewed else set()
    typed = {(t["link"], t["slide"]): t["text"] for t in rv.add if t["text"].strip()}

    def attrs(tag):
        return {k: html.unescape(v) for k, v in re.findall(r'(data-[a-z]+)="([^"]*)"', tag)}

    def box(m):
        a = attrs(m.group(0))
        key = (a.get("data-scope", "post"), a.get("data-link", ""), a.get("data-account", ""),
               a.get("data-salah", "").lower())
        return m.group(0)[:-1] + " checked>" if key in ticked else m.group(0)

    def area(m):
        a = attrs(m.group(1))
        text = typed.get((a.get("data-link", ""), a.get("data-slide", "")), "")
        return m.group(1) + html.escape(text, quote=False) + "</textarea>"

    new_html = re.sub(r'<input type="checkbox" class="rv-masuk"[^>]*>', box, new_html)
    new_html = re.sub(r'(<textarea class="rv-tambah"[^>]*>)</textarea>', area, new_html)
    if reviewed:
        new_html = new_html.replace("<body>", '<body data-rv-saved="1">', 1)
    return new_html, len(ticked), len(typed)


def parse_message(text):
    """pesan_dosen.txt -> (first number, [{"link", "items": [[salah, benar, slide]]}]).
    A line with " -> " is a finding; any other non-empty line is a post's link."""
    blocks, first = [], None
    for line in text.split(chr(10)):   # not splitlines(): letter 37 is chr(133), a "line break" to it
        line = line.rstrip()
        if not line.strip():
            continue
        m = ITEM.match(line) if " -> " in line else None
        if not m:
            blocks.append({"link": line, "items": []})
            continue
        if m.group(1) and first is None:
            first = int(m.group(1))
        if not blocks:
            blocks.append({"link": NO_LINK, "items": []})
        blocks[-1]["items"].append([m.group(3), m.group(4), m.group(5) or ""])
    return first or 1, blocks


def manual_lines(text):
    out, bad = [], []
    parts = []
    for line in re.split(r"[\n;]", text):
        # "buat:untuk, gak:tidak": two entries on one line, split at the comma
        parts += line.split(",") if line.count(":") > 1 else [line]
    for line in parts:
        line = line.strip()
        if not line:
            continue
        salah, sep, benar = line.partition(":")
        if not sep or not salah.strip() or not benar.strip():
            bad.append(line)
        else:
            out.append((salah.strip(), benar.strip()))
    return out, bad


def apply(run):
    page = run / "laporan.html"
    rv = Review()
    rv.feed(page.read_text(encoding="utf-8"))
    if not rv.has_boxes:
        return "no review boxes (old page: run with --html-baru)"

    msg, orig = run / "pesan_dosen.txt", run / "pesan_dosen.asli.txt"
    if not orig.exists():
        if msg.exists():
            shutil.copyfile(msg, orig)
        else:
            orig.write_text("", encoding="utf-8")
    original = orig.read_text(encoding="utf-8")
    first, blocks = parse_message(original)
    if render(first, blocks) != (original.strip() + "\n" if original.strip() else ""):
        return "pesan_dosen.asli.txt is not in the 'salah -> benar' format, left alone"

    # Remove the findings whose box is unticked (on a saved page).
    # A screenshot block is matched by its own placeholder line (pesan.placeholder).
    # Old messages have one shared placeholder for every screenshot: it is only
    # matched when there is a single such block, so one box can't empty them all.
    legacy_ok = sum(1 for b in blocks if b["link"] == NO_LINK) == 1
    dropped = 0
    for scope, link, acc, salah in rv.drop:
        key = one_line(salah).lower()      # message lines are one-line (pesan.item)
        target = block_link(link)
        for b in blocks:
            if scope == "akun":
                hit = rv.account_of.get(b["link"]) == acc
            else:
                hit = b["link"] == target or (legacy_ok and b["link"] == NO_LINK and not link.startswith("http"))
            if not hit:
                continue
            before = len(b["items"])
            b["items"] = [it for it in b["items"] if it[0].lower() != key]
            dropped += before - len(b["items"])

    # Add typed findings to that post's link (a new block at the end if the
    # post is not in the message yet).
    added, warnings = 0, []
    for ta in rv.add:
        pairs, bad = manual_lines(ta["text"])
        warnings += [f"  ! not salah:benar, skipped: {b!r}" for b in bad]
        if not pairs:
            continue
        link = block_link(ta["link"])
        block = next((b for b in blocks if b["link"] == link and link != NO_LINK), None)
        if block is None:
            block = {"link": link, "items": []}
            blocks.append(block)
        for salah, benar in pairs:
            if salah.lower() not in [it[0].lower() for it in block["items"]]:
                block["items"].append([salah, benar, ta["slide"]])
                added += 1

    new = render(first, blocks)
    old = msg.read_text(encoding="utf-8") if msg.exists() else ""
    if new != old and (new or msg.exists()):
        msg.write_text(new, encoding="utf-8")
        state = "updated"
    else:
        state = "unchanged"
    return f"{state} (removed {dropped}, added {added})" + ("\n" + "\n".join(warnings) if warnings else "")


def upgrade_html(run):
    """Rebuild a run's laporan.html from hasil.json with the current review boxes,
    keeping the ticks / typed entries already saved in it."""
    import json
    sys.path.insert(0, str(HERE))
    import cek_ejaan as ce
    if run.name in ("Hasil Full", "Hasil Ringkas"):
        return "skipped (rebuilt by gabung_hasil.py)"
    page = run / "laporan.html"
    if not (run / "hasil.json").exists():
        return "no hasil.json, skipped"
    old = page.read_text(encoding="utf-8")
    m = re.search(r"<title>(.*?)</title>", old, re.S)
    title = html.unescape(m.group(1)) if m else "Temuan Kesalahan EYD V"
    posts = json.loads((run / "hasil.json").read_text(encoding="utf-8"))
    collapse = int(ce.load_settings().get("collapse_repeats_from", 3))
    with tempfile.TemporaryDirectory() as tmp:
        ce.write_reports(Path(tmp), posts, title, collapse)
        new = (Path(tmp) / "laporan.html").read_text(encoding="utf-8")
    new, n_tick, n_typed = carry_review(old, new)
    page.write_text(new, encoding="utf-8")
    return f"rebuilt (kept {n_tick} ticked, {n_typed} typed)"


def main():
    pages = sorted(HASIL.glob("*/laporan.html"))
    if not pages:
        print(f"No laporan.html found under {HASIL}")
        return
    job = upgrade_html if "--html-baru" in sys.argv else apply
    for page in pages:
        try:
            result = job(page.parent)
        except Exception as e:  # one broken folder should not stop the rest
            result = f"ERROR: {e}"
        print(f"{page.parent.name}: {result}")


if __name__ == "__main__":
    main()

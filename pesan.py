"""
pesan.py: the pesan_dosen.txt format, shared by cek_ejaan.py, cek_manual.py,
terapkan_review.py and gabung_hasil.py so all four write the same text.

  <link>                      one block per post (slides of a carousel share it)

  1. a) salah -> benar (slide 2)
  b) salah -> benar (slide 3)

A screenshot has no link: its block starts with a placeholder line that names
the image file, so each screenshot keeps its own block (see placeholder()).
"""
import re
from pathlib import Path

# Old placeholder (one line for every screenshot). Still read in old messages.
NO_LINK = "(tangkapan layar, tautan belum ada: isi sendiri)"


def placeholder(image_file):
    """The link line of a screenshot block: unique per image file."""
    return f"(tangkapan layar {Path(image_file).name}, tautan belum ada: isi sendiri)"


def block_link(data_link):
    """The message block line for a review box's data-link (a permalink, an image
    file, or a link line taken from the message itself)."""
    if not data_link or data_link.startswith(("http", "(")):
        return data_link or NO_LINK
    return placeholder(data_link)


def post_link(p):
    """The message block line of one post (dict from hasil.json)."""
    return p.get("permalink") or placeholder(p.get("image_file", ""))


def one_line(s):
    """Collapse all whitespace (line breaks included) to single spaces."""
    return " ".join((s or "").split())


def item(f, slide=""):
    """One finding -> [salah, benar, slide]; Instagram shows _word_ as italics.
    Whitespace (also a line break in a quote spanning two lines) becomes one space,
    so every finding stays on one line and terapkan_review.py can read it back."""
    salah = one_line(f["salah"].replace("*", ""))
    benar = one_line(re.sub(r"\*([^*]+)\*", r"_\1_", f["benar"]).replace("*", ""))
    return [salah, benar, slide]


def group(posts):
    """Posts -> blocks [{"link", "items"}], one per post link, in the given order.
    Skips posts from earlier runs ("lama") and "perlu dicek" findings; the same
    word is written once per post."""
    blocks, by_link = [], {}
    for p in posts:
        if p.get("lama"):
            continue
        link = post_link(p)
        b = by_link.get(link)
        if b is None:
            b = by_link[link] = {"link": link, "items": []}
            blocks.append(b)
        for f in p["findings"]:
            if f.get("cek"):
                continue
            it = item(f, p.get("slide", ""))
            if it[0].lower() not in [x[0].lower() for x in b["items"]]:
                b["items"].append(it)
    return blocks


def render(first, blocks):
    """Blocks -> message text, numbered from 'first'; empty blocks are left out."""
    lines, number = [], first
    for b in blocks:
        now = b["items"]
        if not now:
            continue
        many = len(now) > 1
        multi_slide = len({s for _, _, s in now if s}) > 1
        lines += [b["link"], ""]
        for i, (salah, benar, slide) in enumerate(now):
            head = (f"{number}. " if i == 0 else "") + (f"{chr(97 + i)}) " if many else "")
            where = f" ({slide})" if slide and multi_slide else ""
            lines.append(f"{head}{salah} -> {benar}{where}")
        lines += ["", ""]
        number += 1
    return "\n".join(lines).strip() + "\n" if lines else ""

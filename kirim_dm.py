"""
kirim_dm.py - send a text payload to ONE Instagram user by direct message.

Standalone: does not import cek_ejaan.py. It reads IG_ACCESS_TOKEN and
IG_USER_ID from keys.env (the same file cek_ejaan.py uses), and graph_api_version
from settings.json.

By default it sends the newest hasil\\<run>\\pesan_dosen.txt. Long text is split
into messages of at most 1000 characters (Instagram's limit).

Usage:
  python kirim_dm.py --to 1234567890 --dry-run          show the messages, send nothing
  python kirim_dm.py --to 1234567890                    send newest pesan_dosen.txt (asks first)
  python kirim_dm.py --to 1234567890 --file hasil\\...\\pesan_dosen.txt
  python kirim_dm.py --to 1234567890 --text "Halo, ..." --yes

--to is the recipient's Instagram-scoped user ID (IGSID), NOT a username.
The Graph API cannot DM by username. Instagram only allows a business account to
message a user who has messaged it within the last 24 hours.
"""

import argparse
import json
import sys
import time
from pathlib import Path

try:
    import requests
except ImportError:
    sys.exit("The 'requests' library is missing. Run 1_install.bat first.")

BASE = Path(__file__).resolve().parent
KEYS_FILE = BASE / "keys.env"
SETTINGS_FILE = BASE / "settings.json"
HASIL = BASE / "hasil"
MAX_CHARS = 1000        # Instagram text message limit, in UTF-8 bytes
PAUSE_SEC = 2           # pause between messages


def load_keys():
    if not KEYS_FILE.exists():
        sys.exit(f"{KEYS_FILE.name} not found. Run cek_ejaan.py once to create it.")
    keys = {}
    for line in KEYS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        keys[k.strip()] = v.strip().strip('"').strip("'")
    return keys


def graph_version():
    try:
        data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        return data.get("graph_api_version", "v26.0")
    except (OSError, ValueError):
        return "v26.0"


def latest_payload():
    # Run folders start with their date, so the name order is the time order. The merged
    # "Hasil Full" / "Hasil Ringkas" folders would sort after every date: send those with --file.
    files = sorted(f for f in HASIL.glob("*/pesan_dosen.txt") if f.parent.name[:1].isdigit())
    if not files:
        sys.exit("No hasil\\<run>\\pesan_dosen.txt found. Use --file or --text.")
    return files[-1]


def size(s):
    """Instagram counts the limit in UTF-8 bytes, not characters."""
    return len(s.encode("utf-8"))


def cut(line):
    """The longest start of the line that fits MAX_CHARS bytes, without splitting a character."""
    return line.encode("utf-8")[:MAX_CHARS].decode("utf-8", "ignore")


def split_payload(text):
    """Pack lines into messages of at most MAX_CHARS UTF-8 bytes; a longer line is cut."""
    chunks, cur = [], ""
    for line in text.replace("\r\n", "\n").split("\n"):
        while size(line) > MAX_CHARS:
            if cur:
                chunks.append(cur)
                cur = ""
            head = cut(line)
            chunks.append(head)
            line = line[len(head):]
        candidate = line if not cur else cur + "\n" + line
        if size(candidate) > MAX_CHARS:
            chunks.append(cur)
            cur = line
        else:
            cur = candidate
    if cur:
        chunks.append(cur)
    return [c for c in chunks if c.strip()]


def api_host(keys):
    """IG_MESSAGING_TOKEN (Instagram Login) -> graph.instagram.com; else the Facebook token."""
    if keys.get("IG_MESSAGING_TOKEN"):
        return "https://graph.instagram.com", keys["IG_MESSAGING_TOKEN"]
    return "https://graph.facebook.com", keys.get("IG_ACCESS_TOKEN")


def list_conversations(keys, version):
    host, token = api_host(keys)
    r = requests.get(f"{host}/{version}/me/conversations",
                     headers={"Authorization": f"Bearer {token}"},
                     params={"platform": "instagram", "fields": "participants,updated_time", "limit": 10},
                     timeout=60)
    data = r.json()
    if "error" in data:
        sys.exit(f"HTTP {r.status_code}: {data['error'].get('message')}")
    for c in data.get("data", []):
        who = [(p.get("username"), p.get("id")) for p in c.get("participants", {}).get("data", [])]
        print(c.get("updated_time"), who)


def send_text(host, token, recipient, text, version):
    url = f"{host}/{version}/me/messages"
    body = {"recipient": {"id": recipient}, "message": {"text": text}}
    # Token goes in the header, not the URL, so it never shows in error text.
    r = requests.post(url, headers={"Authorization": f"Bearer {token}"}, json=body, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code != 200 or "error" in data:
        msg = data.get("error", {}).get("message", r.text[:200])
        raise RuntimeError(f"HTTP {r.status_code}: {msg}")
    return data.get("message_id", "")


def main():
    ap = argparse.ArgumentParser(description="Send a text payload to one Instagram user by DM.")
    ap.add_argument("--list", action="store_true", help="list recent conversations and their IDs, then exit")
    ap.add_argument("--to", help="recipient Instagram-scoped user ID (IGSID)")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--file", help="text file to send (default: newest hasil\\<run>\\pesan_dosen.txt)")
    src.add_argument("--text", help="send this text instead of a file")
    ap.add_argument("--dry-run", action="store_true", help="show the messages, send nothing")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    args = ap.parse_args()
    if args.list:
        list_conversations(load_keys(), graph_version())
        return
    if not args.to:
        sys.exit("--to is required (or use --list to find IDs).")

    if args.text is not None:
        text, origin = args.text, "--text"
    else:
        path = Path(args.file) if args.file else latest_payload()
        text, origin = path.read_text(encoding="utf-8"), str(path)

    chunks = split_payload(text)
    if not chunks:
        sys.exit("Nothing to send (payload is empty).")

    print(f"Payload: {origin}")
    print(f"Recipient: {args.to}   messages: {len(chunks)}")

    if args.dry_run:
        for i, c in enumerate(chunks, 1):
            print(f"\n--- message {i}/{len(chunks)} ({len(c)} chars) ---\n{c}")
        print("\nDry run: nothing sent.")
        return

    keys = load_keys()
    host, token = api_host(keys)
    if not token:
        sys.exit("IG_MESSAGING_TOKEN (or IG_ACCESS_TOKEN) is empty in keys.env.")

    if not args.yes:
        answer = input(f"Send {len(chunks)} message(s) to {args.to}? [y/N] ").strip().lower()
        if answer not in ("y", "yes"):
            print("Cancelled. Nothing sent.")
            return

    version = graph_version()
    sent = 0
    for i, chunk in enumerate(chunks, 1):
        try:
            mid = send_text(host, token, args.to, chunk, version)
        except requests.RequestException as e:
            # Print only the exception type: its text can contain the request URL.
            print(f"Stopped at message {i}/{len(chunks)}: network problem ({type(e).__name__}). "
                  f"{sent} sent.")
            sys.exit(1)
        except RuntimeError as e:
            print(f"Stopped at message {i}/{len(chunks)}: {e}. {sent} sent.")
            sys.exit(1)
        sent += 1
        print(f"sent {i}/{len(chunks)}  id={mid}")
        if i < len(chunks):
            time.sleep(PAUSE_SEC)

    print(f"Done: {sent} message(s) sent to {args.to}.")


if __name__ == "__main__":
    main()

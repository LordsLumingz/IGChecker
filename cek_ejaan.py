#!/usr/bin/env python3
"""
Cek Ejaan IG: checks the text inside Instagram post images against EYD V.

Pipeline:
  1. Gemini (key 1) suggests official Indonesian accounts   -> accounts.txt
  2. Instagram API verifies each account and fetches posts   (image posts only)
  3. Gemini (key 1) reads the text inside each image
  4. Gemini (key 2) checks the text against eydv_rulebook.md + contoh_jawaban.md
  5. Gemini (key 2) double-checks every finding
  6. Script keeps only findings that quote the real text and cite a real rule
  7. Gemini (key 1) drafts the message to the lecturer
  8. Results go to the "hasil" folder: laporan.html, laporan.md, pesan_dosen.txt
  Every API call is logged with an error code (see ERROR_CODES.md):
    hasil/<run>/log/  for folder and run;  logs/<time>_<command>/  for the other commands

Commands (run in this folder):
  python cek_ejaan.py test-keys          check both Gemini keys work
  python cek_ejaan.py folder gambar      check screenshots in a folder (no Instagram needed)
  python cek_ejaan.py accounts           make / refresh the account list
  python cek_ejaan.py ig-token           turn a Graph API Explorer token into a 60-day token
  python cek_ejaan.py run                full automatic Instagram run
"""

import argparse
import base64
import datetime as dt
import hashlib
import html
import json
import mimetypes
import random
import re
import sys
import time
from pathlib import Path

import uji_judul

try:
    import requests
except ImportError:
    print("Missing library. Run this first:  pip install requests")
    sys.exit(1)

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = Path(__file__).resolve().parent
KEYS_FILE = BASE / "keys.env"
SETTINGS_FILE = BASE / "settings.json"
RULEBOOK_FILE = BASE / "eydv_rulebook.md"
EXAMPLES_FILE = BASE / "contoh_jawaban.md"
ACCOUNTS_FILE = BASE / "accounts.txt"
CACHE_FILE = BASE / "cache" / "sudah_dicek.json"
MESSAGE_HISTORY = BASE / "cache" / "pesan_riwayat.json"
COST_FILE = BASE / "cache" / "biaya.json"
RESULTS_DIR = BASE / "hasil"
LOGS_DIR = BASE / "logs"

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_LIST_URL = "https://generativelanguage.googleapis.com/v1beta/models"
CLAUDE_URL = "https://api.anthropic.com/v1/messages"
CLAUDE_LIST_URL = "https://api.anthropic.com/v1/models"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}

DEFAULT_SETTINGS = {
    "model_read": "gemini-flash-latest",
    "model_check": "gemini-flash-latest",
    "fallback_models": "auto",
    "allow_lite_models": False,
    "settings_version": 4,
    "provider": "gemini",
    "claude_model": "claude-haiku-5-5",
    "claude_effort": "high",
    "claude_max_tokens": 16000,
    "claude_seconds_between_calls": 1,
    "claude_fallback_models": [],
    "single_call": True,
    "draft_with_gemini": False,
    "seconds_between_calls_per_key": 13,
    "double_check": False,
    "log_reasoning": True,
    "min_words_in_image": 6,
    "accounts_to_suggest": 40,
    "posts_per_account": 25,
    "carousel_max_slides": 10,
    "max_images_per_run": 15,
    "shuffle_accounts": True,
    "graph_api_version": "v26.0",
    "posts_in_message": 0,
    "message_start_number": 0,
    "repeat_gap_min": 4,
    "repeat_gap_max": 9,
    "collapse_repeats_from": 3,
    "max_posts_per_account": 3,
    "posts_from": "",
    "posts_until": "",
    "ig_max_pages_per_account": 6,
    "ig_usage_stop_percent": 70,
    "prices_usd_per_million": {
        "claude-haiku-5-5": {"input": 0.10, "cached_input": 0.01, "output": 0.50, "cache_write_factor": 1.25}
    },
    "student_name": "",
    "student_id": "",
    "lecturer_name": "",
    "account_categories": [
        "bank (BUMN, swasta, syariah, BPR, bank daerah)",
        "universitas negeri dan swasta",
        "kementerian dan lembaga negara (OJK, BPJS, dll.)",
        "pemerintah provinsi, kota, dan kabupaten",
        "BUMN nonbank (Pertamina, PLN, Pegadaian, KAI, dll.)",
        "perusahaan dan merek besar Indonesia",
        "rumah sakit dan layanan publik",
    ],
}

KEYS_TEMPLATE = """# Paste your keys after the = sign. No quotes, no spaces.
# NEVER share this file or paste it into a chat.

# Google AI Studio keys (aistudio.google.com -> Get API key)
GEMINI_KEY_1=
GEMINI_KEY_2=

# Claude API key (console.anthropic.com -> API keys), used when settings.json has "provider": "claude"
ANTHROPIC_API_KEY=

# Instagram (fill these in later, see README step 5)
META_APP_ID=
META_APP_SECRET=
IG_ACCESS_TOKEN=
IG_USER_ID=
"""


# --------------------------------------------------------------------------- #
# Small helpers
# --------------------------------------------------------------------------- #

def say(msg=""):
    print(msg, flush=True)


def stop(msg, code=None):
    say("")
    say(f"STOPPED [{code}]: {msg}" if code else "STOPPED: " + msg)
    try:
        LOG.event("STOP", code or "ERR", msg)
        LOG.close()
        if LOG.dir:
            say(f"Log saved in: {LOG.dir}")
    except Exception:
        pass
    sys.exit(1)


def load_keys():
    if not KEYS_FILE.exists():
        KEYS_FILE.write_text(KEYS_TEMPLATE, encoding="utf-8")
        stop(f"I created {KEYS_FILE.name}. Open it, paste your Gemini keys, save, and run again.", "C501")
    keys = {}
    for line in KEYS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        keys[k.strip()] = v.strip().strip('"').strip("'")
    return keys


def save_key(name, value):
    lines = KEYS_FILE.read_text(encoding="utf-8").splitlines()
    done = False
    for i, line in enumerate(lines):
        if line.strip().startswith(name + "="):
            lines[i] = f"{name}={value}"
            done = True
    if not done:
        lines.append(f"{name}={value}")
    KEYS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    if SETTINGS_FILE.exists():
        try:
            saved = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            settings.update(saved)
        except json.JSONDecodeError as e:
            stop(f"settings.json has a typo ({e}). Fix it or delete the file to reset.", "C502")
        if int(saved.get("settings_version", 1)) < 2:
            # free tier is ~20 requests/day and 5/minute per model: move old files to the low-call defaults
            settings.update({"settings_version": 2, "single_call": True, "draft_with_gemini": False,
                             "seconds_between_calls_per_key": 13, "double_check": False,
                             "max_images_per_run": min(int(settings.get("max_images_per_run", 15)), 15)})
            SETTINGS_FILE.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
        if int(settings.get("settings_version", 1)) < 3:
            # each free model has its own daily quota: chain every Flash model automatically
            settings.update({"settings_version": 3, "fallback_models": "auto", "allow_lite_models": False})
            SETTINGS_FILE.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
        if int(settings.get("settings_version", 1)) < 4:
            # show the Claude options in the file (provider stays "gemini" until you change it)
            settings["settings_version"] = 4
            SETTINGS_FILE.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
    else:
        SETTINGS_FILE.write_text(json.dumps(DEFAULT_SETTINGS, indent=2, ensure_ascii=False), encoding="utf-8")
    return settings


def load_cache():
    if CACHE_FILE.exists():
        try:
            return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return {}
    return {}


def save_cache(cache):
    CACHE_FILE.parent.mkdir(exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")


def norm(text):
    """Normalise text for 'does this quote really appear?' checks."""
    t = text.lower().replace("*", "")
    for a, b in (("“", '"'), ("”", '"'), ("„", '"'), ("‘", "'"), ("’", "'"), ("`", "'"),
                 ("–", "-"), ("—", "-"), ("−", "-"), (" ", " ")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


# --------------------------------------------------------------------------- #
# Logging and error codes
# --------------------------------------------------------------------------- #

ERROR_CODES = {
    "OK":   "Success",
    "G101": "Gemini key rejected (invalid key or no permission)",
    "G102": "Gemini model not found; trying the next model",
    "G103": "Gemini model not available on the free tier; trying the next model",
    "G104": "Gemini per-minute rate limit; switching key or waiting",
    "G105": "Gemini daily quota used up for this key and model",
    "G106": "Gemini server busy or error (5xx); retrying",
    "G107": "Network problem or timeout talking to Gemini",
    "G108": "Gemini refused to answer (safety block) or returned nothing",
    "G109": "Gemini's answer was not valid JSON; retrying",
    "G110": "Gemini rejected the request (bad request)",
    "G111": "Model doesn't support reasoning summaries; retried without them",
    "G112": "Claude credit balance too low: top up at console.anthropic.com (Billing)",
    "I201": "Instagram token expired or invalid (run ig-token again)",
    "I202": "Instagram rate limit reached",
    "I203": "Instagram account not found or not a business/creator account",
    "I204": "Instagram permission missing on the token",
    "I205": "Network problem talking to Instagram",
    "I206": "Other Instagram API error",
    "I207": "Instagram API usage near the limit: stopped fetching early, run again later",
    "D301": "Image download failed (bad HTTP status)",
    "D302": "Image download failed (network or timeout)",
    "P401": "Image skipped: too little Indonesian text",
    "P402": "Finding dropped: quoted text is not in the image",
    "P403": "Finding dropped: rule ID not in the rulebook",
    "P404": "Finding dropped: empty, no real change, or duplicate",
    "P405": "Finding rejected by the double-check",
    "P406": "Saved result reused from cache (no API call)",
    "P407": "Double-check failed; findings kept unverified",
    "P408": "Capital finding dropped: the line is a title-case headline (KAP-14)",
    "P409": "Capital finding marked 'perlu dicek': code cannot tell headline from running text",
    "C501": "keys.env missing or has no Gemini key",
    "C502": "settings.json has a typo",
    "C503": "eydv_rulebook.md missing",
    "C504": "Instagram not set up (no token)",
    "C505": "Folder or images missing",
}

SECRET_FIELDS = {"access_token", "client_secret", "fb_exchange_token", "key", "x-goog-api-key"}


def redact(obj):
    """Remove tokens and secrets before anything is written to disk."""
    if isinstance(obj, dict):
        return {k: ("***" if str(k).lower() in SECRET_FIELDS else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return re.sub(r"(access_token|client_secret|fb_exchange_token|[?&]key)=[^&\s\"']+", r"\1=***", obj)
    return obj


def safe_name(text, n=40):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text or "")[:n].strip("_") or "x"


class Logger:
    """
    Writes, per command run:
      run.log        one readable line per event/API call (time | step | code | seconds | item | details)
      calls.jsonl    one JSON line per API call (machine-readable summary)
      calls/NNNN_*.json  full detail of each API call: request summary, response, Gemini reasoning
      summary.json   totals per error code at the end
    Keys and tokens are never written.
    """

    def __init__(self, folder, command, secrets=()):
        self.dir = Path(folder)
        (self.dir / "calls").mkdir(parents=True, exist_ok=True)
        self.secrets = sorted({s for s in secrets if s and len(s) >= 8}, key=len, reverse=True)
        self.command = command
        self.n = 0
        self.counts = {}
        self.t0 = time.time()
        self.closed = False
        self._line("START", "OK", f"command={command}")

    def _clean(self, text):
        for s in self.secrets:
            text = text.replace(s, "***")
        return text

    def _write(self, name, text, mode="a"):
        with open(self.dir / name, mode, encoding="utf-8") as fh:
            fh.write(self._clean(text))

    def _line(self, step, code, msg, label="", dur=None):
        ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        d = f"{dur:6.1f}s" if dur is not None else " " * 7
        self._write("run.log", f"{ts} | {step:<9} | {code:<4} | {d} | {(label or '-')[:38]:<38} | {msg}\n")

    def _count(self, code):
        self.counts[code] = self.counts.get(code, 0) + 1

    def event(self, step, code, msg, label=""):
        self._count(code)
        self._line(step, code, msg, label)

    def call(self, step, code, label, duration, summary, detail, note):
        self.n += 1
        self._count(code)
        rec = {"id": self.n, "time": dt.datetime.now().isoformat(timespec="seconds"), "step": step,
               "code": code, "meaning": ERROR_CODES.get(code, ""), "item": label,
               "seconds": round(duration, 2), **summary}
        rec = redact(rec)
        fname = f"calls/{self.n:04d}_{step}_{safe_name(label)}.json"
        full = dict(rec)
        full["detail"] = redact(detail)
        self._write(fname, json.dumps(full, indent=1, ensure_ascii=False), mode="w")
        rec["file"] = fname
        self._write("calls.jsonl", json.dumps(rec, ensure_ascii=False) + "\n")
        self._line(step, code, note, label, duration)

    def close(self, extra=None):
        if self.closed:
            return
        self.closed = True
        summary = {"command": self.command, "seconds": round(time.time() - self.t0, 1),
                   "api_calls": self.n, **(extra or {}),
                   "codes": {c: {"count": n, "meaning": ERROR_CODES.get(c, "")}
                             for c, n in sorted(self.counts.items())}}
        self._write("summary.json", json.dumps(summary, indent=1, ensure_ascii=False), mode="w")
        self._line("END", "OK", f"api_calls={self.n} codes={dict(sorted(self.counts.items()))}")

    def summary_lines(self):
        lines = []
        for c, n in sorted(self.counts.items()):
            lines.append(f"  {c:<5} x{n:<4} {ERROR_CODES.get(c, '')}")
        return lines


class NullLogger:
    dir = None
    n = 0
    counts = {}

    def event(self, *a, **k):
        pass

    def call(self, *a, **k):
        pass

    def close(self, extra=None):
        pass

    def summary_lines(self):
        return []


LOG = NullLogger()


def start_log(folder, command, keys):
    global LOG
    LOG = Logger(folder, command, secrets=list(keys.values()))
    return LOG


def stamp():
    return dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")


# --------------------------------------------------------------------------- #
# Rulebook
# --------------------------------------------------------------------------- #

class Rulebook:
    def __init__(self):
        if not RULEBOOK_FILE.exists():
            stop("eydv_rulebook.md is missing. Keep it in the same folder as this script.", "C503")
        self.text = RULEBOOK_FILE.read_text(encoding="utf-8")
        self.examples = EXAMPLES_FILE.read_text(encoding="utf-8") if EXAMPLES_FILE.exists() else ""
        self.refs = {}
        for rid, ref in re.findall(r"\*\*([A-Z]{3,4}-\d{2})\*\*\s*\[([^\]]+)\]", self.text):
            self.refs[rid] = ref

    def ref(self, rid):
        return self.refs.get(rid, "")


# --------------------------------------------------------------------------- #
# Gemini client: two keys, automatic fallback, rate limiting
# --------------------------------------------------------------------------- #

class GeminiError(Exception):
    def __init__(self, msg, code="G110"):
        super().__init__(msg)
        self.code = code


class Gemini:
    """Talks to Gemini (Google) or Claude (Anthropic), picked by "provider" in settings.json."""
    def __init__(self, keys, settings):
        self.provider = (settings.get("provider") or "gemini").lower()
        self.keys = {}
        if self.provider == "claude":
            if keys.get("ANTHROPIC_API_KEY"):
                self.keys["ANTHROPIC_API_KEY"] = keys["ANTHROPIC_API_KEY"]
            else:
                stop("settings.json says \"provider\": \"claude\" but keys.env has no ANTHROPIC_API_KEY. "
                     "Add a line  ANTHROPIC_API_KEY=sk-ant-...  to keys.env.", "C501")
        else:
            for name in ("GEMINI_KEY_1", "GEMINI_KEY_2"):
                if keys.get(name):
                    self.keys[name] = keys[name]
            if not self.keys:
                stop("No Gemini key found. Paste at least GEMINI_KEY_1 into keys.env.", "C501")
        self.claude_model = settings.get("claude_model", "claude-haiku-5-5")
        self.claude_effort = settings.get("claude_effort", "high")
        self.claude_max_tokens = int(settings.get("claude_max_tokens", 16000))
        self.gap = float(settings["claude_seconds_between_calls"] if self.provider == "claude"
                         else settings["seconds_between_calls_per_key"])
        fb = settings.get("fallback_models", "auto")
        self.auto_chain = fb == "auto"
        self.allow_lite = bool(settings.get("allow_lite_models", False))
        self.fallbacks = [] if self.auto_chain else list(fb or [])
        self.chain_ready = not self.auto_chain
        if self.provider == "claude":
            self.fallbacks = list(settings.get("claude_fallback_models") or [])
            self.chain_ready = True
        self.last_model = ""
        self.minute_hits = {}       # (key, model) -> 429s in a row, in case Google's daily 429 isn't labelled
        self.reasoning = bool(settings.get("log_reasoning", True))
        self.last_call = {k: 0.0 for k in self.keys}
        self.daily_out = set()      # (key, model) pairs that hit the daily limit
        self.bad_models = set()     # models that don't exist / aren't free
        self.no_thinking = set()    # models that refuse reasoning summaries
        self.calls = 0
        self.tokens = {"in": 0, "out": 0, "thinking": 0, "cached": 0, "cache_write": 0}
        self.last_thoughts = ""

    def _wait(self, key):
        delta = time.time() - self.last_call[key]
        if delta < self.gap:
            time.sleep(self.gap - delta)
        self.last_call[key] = time.time()

    def _post(self, key, model, body):
        self._wait(key)
        t = time.time()
        try:
            if self.provider == "claude":
                r = requests.post(CLAUDE_URL, json=body, timeout=300, headers={
                    "x-api-key": self.keys[key], "anthropic-version": "2023-06-01",
                    "content-type": "application/json"})
            else:
                r = requests.post(
                    GEMINI_URL.format(model=model),
                    headers={"x-goog-api-key": self.keys[key], "Content-Type": "application/json"},
                    json=body, timeout=180)
        except requests.RequestException as e:
            return 0, {"error": {"message": str(e)}}, time.time() - t
        self.calls += 1
        try:
            data = r.json()
        except ValueError:
            data = {"error": {"message": r.text[:300]}}
        return r.status_code, data, time.time() - t

    @staticmethod
    def classify(status, data):
        msg = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
        low = msg.lower()
        blob = json.dumps(data).lower()
        if status == 0:
            return "G107"
        if status in (400, 401, 403) and ("api key" in low or "permission" in low or "unauthenticated" in low):
            return "G101"
        if status == 400 and "think" in low:
            return "G111"
        if status == 404 or "is not found for api version" in low or "not supported for generatecontent" in low:
            return "G102"
        if status == 429:
            if "limit: 0" in blob:
                return "G103"
            if "perday" in blob or "per day" in blob:
                return "G105"
            return "G104"
        if status >= 500:
            return "G106"
        return "G110"

    @staticmethod
    def classify_claude(status, data):
        err = (data.get("error") or {}) if isinstance(data, dict) else {}
        low = (err.get("message", "") or "").lower()
        etype = err.get("type", "")
        if status == 0:
            return "G107"
        if status in (401, 403) or etype in ("authentication_error", "permission_error"):
            return "G101"
        if "credit balance" in low or "billing" in low:
            return "G112"
        if status == 404 or etype == "not_found_error":
            return "G102"
        if status == 429 or etype == "rate_limit_error":
            return "G104"
        if status == 400 and ("thinking" in low or "effort" in low):
            return "G111"
        if status >= 500 or etype in ("overloaded_error", "api_error"):
            return "G106"
        return "G110"

    @staticmethod
    def json_schema(s):
        """Gemini-style schema (OBJECT/STRING...) -> standard JSON Schema for Claude."""
        out = {"type": s["type"].lower()}
        if "enum" in s:
            out["enum"] = s["enum"]
        if out["type"] == "object":
            props = s.get("properties", {})
            out["properties"] = {k: Gemini.json_schema(v) for k, v in props.items()}
            out["required"] = list(props)
            out["additionalProperties"] = False
        if out["type"] == "array":
            out["items"] = Gemini.json_schema(s["items"])
        return out

    def _claude_body(self, parts, system, schema, model):
        content = []
        for p in parts:
            if "inlineData" in p:
                content.append({"type": "image", "source": {"type": "base64",
                                "media_type": p["inlineData"]["mimeType"], "data": p["inlineData"]["data"]}})
            else:
                content.append({"type": "text", "text": p["text"]})
        body = {"model": model, "max_tokens": self.claude_max_tokens,
                "messages": [{"role": "user", "content": content}]}
        if system:   # rulebook + examples: identical every call, so cache it (much cheaper after the first call)
            body["system"] = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        oc = {}
        if model not in self.no_thinking:
            body["thinking"] = {"type": "adaptive", "display": "summarized" if self.reasoning else "omitted"}
            oc["effort"] = self.claude_effort
        if schema:
            oc["format"] = {"type": "json_schema", "schema": self.json_schema(schema)}
        if oc:
            body["output_config"] = oc
        return body

    def _body(self, parts, system, schema, model):
        if self.provider == "claude":
            return self._claude_body(parts, system, schema, model)
        gemma = model.startswith("gemma")
        if gemma and system:
            # Gemma on the API doesn't take a separate system instruction: put it in front of the message
            parts = [{"text": system + "\n\n===== AKHIR INSTRUKSI =====\nJawab HANYA dengan JSON."}] + list(parts)
        body = {"contents": [{"role": "user", "parts": parts}]}
        if system and not gemma:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        gc = {}
        if schema and not gemma:
            gc["responseMimeType"] = "application/json"
            gc["responseSchema"] = schema
        if self.reasoning and model not in self.no_thinking:
            gc["thinkingConfig"] = {"includeThoughts": True}
        if gc:
            body["generationConfig"] = gc
        return body

    @staticmethod
    def _describe(parts, system):
        texts = [p["text"] for p in parts if "text" in p]
        imgs = [{"mime": p["inlineData"]["mimeType"],
                 "bytes": len(p["inlineData"]["data"]) * 3 // 4,
                 "sha1": hashlib.sha1(p["inlineData"]["data"].encode()).hexdigest()[:12]}
                for p in parts if "inlineData" in p]
        sysinfo = None
        if system:
            sysinfo = {"chars": len(system), "sha1": hashlib.sha1(system.encode()).hexdigest()[:12],
                       "note": "rulebook + examples (not repeated in the log to keep it small)"}
        return {"prompt": "\n".join(texts), "images": imgs, "system_instruction": sysinfo}

    @staticmethod
    def _extract_claude(data):
        u = data.get("usage", {}) or {}
        usage = {"promptTokenCount": (u.get("input_tokens", 0) or 0) + (u.get("cache_read_input_tokens", 0) or 0)
                 + (u.get("cache_creation_input_tokens", 0) or 0),
                 "candidatesTokenCount": u.get("output_tokens", 0) or 0, "thoughtsTokenCount": 0,
                 "cachedTokenCount": u.get("cache_read_input_tokens", 0) or 0,
                 "cacheWriteTokenCount": u.get("cache_creation_input_tokens", 0) or 0}
        blocks = data.get("content") or []
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
        thoughts = "\n\n".join(b.get("thinking", "") for b in blocks if b.get("type") == "thinking").strip()
        finish = data.get("stop_reason", "")
        return {"blocked": (not text) and finish == "refusal", "finish": finish, "text": text,
                "thoughts": thoughts, "usage": usage}

    @staticmethod
    def _extract(data):
        if "usageMetadata" not in data and data.get("type") == "message":
            return Gemini._extract_claude(data)
        usage = data.get("usageMetadata", {}) or {}
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "no answer")
            return {"blocked": True, "finish": reason, "text": "", "thoughts": "", "usage": usage}
        c = cands[0]
        parts = (c.get("content") or {}).get("parts", []) or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
        thoughts = "\n\n".join(p.get("text", "") for p in parts if p.get("thought")).strip()
        finish = c.get("finishReason", "")
        blocked = (not text) and finish in ("SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII")
        return {"blocked": blocked, "finish": finish, "text": text, "thoughts": thoughts, "usage": usage}

    @staticmethod
    def _json(text):
        t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
        try:
            return json.loads(t)
        except json.JSONDecodeError:
            m = re.search(r"\{.*\}", t, re.S)
            if m:
                return json.loads(m.group(0))
            raise ValueError("not JSON")

    def _log(self, step, code, label, dur, key, model, status, req, out=None, err=""):
        usage = (out or {}).get("usage", {}) or {}
        tin = usage.get("promptTokenCount", 0) or 0
        tout = usage.get("candidatesTokenCount", 0) or 0
        tthink = usage.get("thoughtsTokenCount", 0) or 0
        tcached = usage.get("cachedTokenCount", 0) or usage.get("cachedContentTokenCount", 0) or 0
        if code == "OK":
            self.tokens["in"] += tin
            self.tokens["out"] += tout
            self.tokens["thinking"] += tthink
            self.tokens["cached"] += tcached
            self.tokens["cache_write"] += usage.get("cacheWriteTokenCount", 0) or 0
        short_key = key.replace("GEMINI_", "")
        summary = {"service": self.provider, "model": model, "key_used": short_key, "http": status,
                   "tokens": {"in": tin, "out": tout, "thinking": tthink, "cached": tcached}, "error": (err or "")[:300]}
        detail = {"request": req,
                  "finish_reason": (out or {}).get("finish", ""),
                  "response_text": (out or {}).get("text", ""),
                  "reasoning_summary": (out or {}).get("thoughts", ""),
                  "error_message": err}
        note = f"{model} {short_key} http={status} tokens in={tin} (cached {tcached}) out={tout} think={tthink}"
        if err:
            note += f" | {err[:140]}"
        LOG.call(step, code, label, dur, summary, detail, note)

    def _attempt(self, key, m, parts, system, schema, step, label, req):
        err = GeminiError("unknown error", "G110")
        for _ in range(2):
            status, data, dur = self._post(key, m, self._body(parts, system, schema, m))
            if status == 200:
                out = self._extract(data)
                if out["blocked"]:
                    self._log(step, "G108", label, dur, key, m, status, req, out, f"blocked: {out['finish']}")
                    raise GeminiError(f"Gemini returned nothing ({out['finish']}).", "G108")
                if schema:
                    try:
                        value = self._json(out["text"])
                    except ValueError:
                        self._log(step, "G109", label, dur, key, m, status, req, out, "answer was not valid JSON")
                        return "next_key", GeminiError("Gemini's answer was not valid JSON.", "G109")
                else:
                    value = out["text"]
                self._log(step, "OK", label, dur, key, m, status, req, out)
                self.last_thoughts = out["thoughts"]
                self.last_model = m
                self.minute_hits[(key, m)] = 0
                return "ok", value
            code = self.classify_claude(status, data) if self.provider == "claude" else self.classify(status, data)
            msg = (data.get("error") or {}).get("message", "") if isinstance(data, dict) else ""
            self._log(step, code, label, dur, key, m, status, req, None, msg or f"HTTP {status}")
            err = GeminiError(msg[:200] or f"HTTP {status}", code)
            if code == "G111" and m not in self.no_thinking:
                self.no_thinking.add(m)       # retry the same model without reasoning summaries
                continue
            if code in ("G101", "G110", "G111", "G112"):
                raise err
            if code in ("G102", "G103"):
                self.bad_models.add(m)
                return "next_model", err
            if code == "G104":
                self.minute_hits[(key, m)] = self.minute_hits.get((key, m), 0) + 1
                if self.minute_hits[(key, m)] >= 3:     # 3 rate-limits in a row, even after waiting
                    LOG.event("QUOTA", "G105", f"{m} on {key}: treated as used up for today", label)
                    code, err = "G105", GeminiError(err.args[0], "G105")
            if code == "G105":
                self.daily_out.add((key, m))
                say(f"      (G105: {m} on {key.replace('GEMINI_', '')} used up for today -> trying the next one)")
                return "next_model", err
            if code == "G104":
                say(f"      (G104: {m} on {key.replace('GEMINI_', '')} hit the per-minute limit)")
            if code == "G106":
                return "next_model", err        # server overloaded: try the backup model right away
            return "next_key", err              # G104 rate limit, G107 network
        return "next_key", err

    @staticmethod
    def rank_models(names, allow_lite):
        """Every stable Gemini Flash model, newest first; Lite models (weaker) after all Flash ones."""
        found = []
        for n in names:
            mt = re.fullmatch(r"gemini-(\d+(?:\.\d+)?)-flash(-lite)?", n)
            if not mt:
                continue
            lite = bool(mt.group(2))
            if lite and not allow_lite:
                continue
            found.append((1 if lite else 0, -float(mt.group(1)), n))
        return [n for _, _, n in sorted(set(found))]

    def _build_chain(self):
        self.chain_ready = True
        names = set()
        for key in self.keys:
            got, _ = self.list_models(key)
            names |= set(got or [])
        self.fallbacks = self.rank_models(names, self.allow_lite)
        if not self.fallbacks:
            self.fallbacks = ["gemini-2.5-flash"] + (["gemini-2.5-flash-lite"] if self.allow_lite else [])
        LOG.event("MODELS", "OK", "fallback order: " + ", ".join(self.fallbacks))
        say(f"   (model order when one runs out: {', '.join(self.fallbacks)})")

    def call(self, parts, prefer="GEMINI_KEY_1", model=None, system=None, schema=None, step="GEMINI", label=""):
        if self.provider == "claude":
            model = self.claude_model
        if not self.chain_ready:
            self._build_chain()
        key_order = [prefer] + [k for k in self.keys if k != prefer]
        key_order = [k for k in key_order if k in self.keys]
        models = [model] + [m for m in self.fallbacks if m != model]
        req = self._describe(parts, system)
        self.last_thoughts = ""
        last = GeminiError("no usable key or model", "G105")

        # Best model first on BOTH keys (= both Google projects), then the next model down.
        for attempt in range(5):
            minute_limited = False
            for m in models:
                if m in self.bad_models:
                    continue
                for key in key_order:
                    if (key, m) in self.daily_out:
                        continue
                    what, val = self._attempt(key, m, parts, system, schema, step, label, req)
                    if what == "ok":
                        return val
                    last = val
                    if val.code == "G104":
                        minute_limited = True
                    if val.code == "G106" or m in self.bad_models:
                        break           # overloaded / unusable model: the other key won't help
                if minute_limited:
                    break               # per-minute limit: wait instead of dropping to a weaker model
            usable = [(k, m) for k in key_order for m in models
                      if m not in self.bad_models and (k, m) not in self.daily_out]
            if not usable:
                code = last.code if last.code in ("G102", "G103", "G105") else "G105"
                raise GeminiError("Every model on both keys hit today's free limit. "
                                  "Try again after the daily reset (about 14:00-15:00 Bangkok time).", code)
            wait = 60 if minute_limited else [20, 30, 60, 90, 120][attempt]
            say(f"      ({last.code}: AI busy or rate-limited, waiting {wait}s...)")
            LOG.event(step, last.code, f"waiting {wait}s before retry {attempt + 2}/5", label)
            time.sleep(wait)
        raise last

    def list_models(self, key):
        t = time.time()
        if self.provider == "claude":
            try:
                r = requests.get(CLAUDE_LIST_URL, params={"limit": 100}, timeout=60, headers={
                    "x-api-key": self.keys[key], "anthropic-version": "2023-06-01"})
                status, data = r.status_code, r.json()
            except Exception as e:
                LOG.call("TEST", "G107", key, time.time() - t, {"service": "claude", "http": 0,
                         "error": str(e)[:300]}, {}, f"network: {e}")
                return None, str(e)
            if "error" in data:
                code, msg = self.classify_claude(status, data), data["error"].get("message", "")
                LOG.call("TEST", code, key, time.time() - t, {"service": "claude", "http": status,
                         "error": msg[:300]}, {"response": data}, f"http={status} {msg[:140]}")
                return None, msg
            names = [m.get("id", "") for m in data.get("data", [])]
            LOG.call("TEST", "OK", key, time.time() - t, {"service": "claude", "http": status,
                     "models": len(names)}, {"models": names}, f"http={status} {len(names)} models")
            return names, ""
        try:
            r = requests.get(GEMINI_LIST_URL, headers={"x-goog-api-key": self.keys[key]},
                             params={"pageSize": 200}, timeout=60)
            status, data = r.status_code, r.json()
        except Exception as e:
            LOG.call("TEST", "G107", key, time.time() - t, {"service": "gemini", "endpoint": "models.list",
                     "http": 0, "error": str(e)[:300]}, {}, f"network: {e}")
            return None, str(e)
        if "error" in data:
            code = self.classify(status, data)
            msg = data["error"].get("message", "")
            LOG.call("TEST", code, key, time.time() - t, {"service": "gemini", "endpoint": "models.list",
                     "http": status, "error": msg[:300]}, {"response": data}, f"http={status} {msg[:140]}")
            return None, msg
        names = [m["name"].replace("models/", "") for m in data.get("models", [])
                 if "generateContent" in m.get("supportedGenerationMethods", [])]
        LOG.call("TEST", "OK", key, time.time() - t, {"service": "gemini", "endpoint": "models.list",
                 "http": status, "models": len(names)}, {"models": names}, f"http={status} {len(names)} models")
        return names, ""


def image_part(img_bytes, mime):
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(img_bytes).decode()}}


# --------------------------------------------------------------------------- #
# Step prompts
# --------------------------------------------------------------------------- #

READ_PROMPT = """Kamu adalah alat OCR yang sangat teliti untuk tugas pemeriksaan ejaan bahasa Indonesia.

Salin SEMUA teks yang tercetak DI DALAM gambar unggahan, persis seperti tertulis:
- JANGAN memperbaiki ejaan, kapitalisasi, spasi, atau tanda baca apa pun. Kesalahan harus tetap terlihat.
- Pertahankan spasi sebelum tanda baca (misalnya "Info :" atau "Rp 1.700.000"), dan bedakan tanda hubung (-), en dash (–), dan em dash (—) sesuai gambar.
- Pertahankan huruf kapital persis (teks kapital semua tetap kapital semua).
- Tandai kata yang JELAS dicetak miring pada gambar dengan *bintang* di kiri-kanannya.
- Satu baris teks per baris. Pisahkan blok/kolom yang berbeda dengan baris kosong.
- Sertakan teks kecil (catatan kaki, keterangan izin OJK, alamat situs).
- ABAIKAN antarmuka aplikasi Instagram jika gambar berupa tangkapan layar: nama akun di bagian atas, tombol Follow/Ikuti, ikon suka/komentar, jumlah suka, keterangan (caption) di bawah gambar, penanda halaman seperti "1/2". Ambil hanya teks yang tercetak pada desain unggahan.
- Abaikan teks yang terlalu kecil atau buram untuk dibaca dengan yakin.

Isi juga:
- akun_terlihat: jika gambar berupa tangkapan layar Instagram dan nama akun terlihat di bagian atas, tulis nama akun itu (tanpa @); jika tidak terlihat, kosongkan.
- ada_teks_indonesia: true jika ada kalimat atau frasa bahasa Indonesia yang bisa diperiksa.
- jumlah_kata: perkiraan jumlah kata."""

READ_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "teks": {"type": "STRING"},
        "akun_terlihat": {"type": "STRING"},
        "ada_teks_indonesia": {"type": "BOOLEAN"},
        "jumlah_kata": {"type": "INTEGER"},
    },
    "required": ["teks", "ada_teks_indonesia", "jumlah_kata"],
}

CHECK_SYSTEM = """Kamu adalah dosen bahasa Indonesia yang memeriksa teks unggahan Instagram akun resmi berdasarkan EYD Edisi V. Standarmu ketat, sama seperti contoh jawaban yang sudah dinilai.

Gunakan HANYA buku kaidah di bawah. Setiap temuan wajib:
1. "salah": kutipan PERSIS dari teks (salin karakter demi karakter, termasuk spasi dan tanda baca). Kutip sependek mungkin, cukup untuk menunjukkan kesalahannya (biasanya 1–6 kata).
2. "benar": bentuk perbaikannya. Tulis kata asing yang harus miring dengan *bintang*.
3. "kaidah": satu ID kaidah dari buku kaidah (misalnya KAP-13, MIR-01, PIS-01).
4. "alasan": satu kalimat bahasa Indonesia baku yang menjelaskan kaidahnya, gaya seperti contoh jawaban.
5. "keyakinan": "tinggi" jika kaidahnya jelas dan pasti, "sedang" jika masih bisa diperdebatkan.

Temukan SEMUA kesalahan, dari yang ringan sampai berat; teks bisa memiliki satu atau belasan kesalahan. Laporkan setiap kesalahan terpisah. Jangan melaporkan hal yang sudah benar, nama diri, tagar, mention, atau URL. Jika tidak ada kesalahan, kembalikan daftar kosong.

===== BUKU KAIDAH =====
{rulebook}

===== CONTOH JAWABAN YANG SUDAH DINILAI =====
{examples}"""

CHECK_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "temuan": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "salah": {"type": "STRING"},
                    "benar": {"type": "STRING"},
                    "kaidah": {"type": "STRING"},
                    "alasan": {"type": "STRING"},
                    "keyakinan": {"type": "STRING", "enum": ["tinggi", "sedang", "rendah"]},
                },
                "required": ["salah", "benar", "kaidah", "alasan", "keyakinan"],
            },
        }
    },
    "required": ["temuan"],
}

COMBINED_EXTRA = """

===== TUGAS (SATU LANGKAH) =====
Gambar unggahan terlampir. Kerjakan dua hal sekaligus dalam satu jawaban:

LANGKAH 1, salin teks ke kolom "teks":
- Salin SEMUA teks yang tercetak DI DALAM desain gambar, persis seperti tertulis. JANGAN memperbaiki ejaan, kapitalisasi, spasi, atau tanda baca apa pun; kesalahan harus tetap terlihat.
- Pertahankan spasi sebelum tanda baca, bedakan tanda hubung (-), en dash (–), dan em dash (—), dan pertahankan huruf kapital persis.
- Tandai kata yang JELAS dicetak miring dengan *bintang*.
- Satu baris teks per baris; pisahkan blok berbeda dengan baris kosong. Sertakan teks kecil (catatan kaki, izin OJK, alamat situs).
- ABAIKAN antarmuka aplikasi (nama akun di atas, tombol Follow, ikon suka/komentar, jumlah suka, caption di bawah gambar, penanda halaman) dan teks yang terlalu kecil atau buram.
- "akun_terlihat": nama akun jika terlihat di tangkapan layar (tanpa @), jika tidak kosongkan.
- "ada_teks_indonesia": true jika ada kalimat atau frasa bahasa Indonesia yang bisa diperiksa. "jumlah_kata": perkiraan jumlah kata.

LANGKAH 2, periksa HANYA teks yang kamu salin di langkah 1 dan isi "temuan" mengikuti aturan di atas. Kutipan "salah" harus persis ada pada kolom "teks". Jika teks terlalu sedikit atau tidak ada kesalahan, "temuan" berisi daftar kosong."""

COMBINED_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "teks": {"type": "STRING"},
        "akun_terlihat": {"type": "STRING"},
        "ada_teks_indonesia": {"type": "BOOLEAN"},
        "jumlah_kata": {"type": "INTEGER"},
        "temuan": CHECK_SCHEMA["properties"]["temuan"],
    },
    "required": ["teks", "ada_teks_indonesia", "jumlah_kata", "temuan"],
}

VERIFY_PROMPT = """Periksa ulang setiap temuan di bawah secara kritis, seolah-olah kamu dosen yang akan menilai jawaban mahasiswa.

Untuk setiap nomor, tentukan "valid": true hanya jika SEMUA benar:
- bentuk "salah" memang ada pada teks dan memang melanggar kaidah yang dirujuk;
- bentuk "benar" sesuai kaidah itu;
- bukan nama diri, merek, tagar, mention, atau URL;
- bukan kata asing yang sudah dicetak miring (ditandai *...* pada teks).
Jika "benar" perlu diperbaiki sedikit, isi "benar_diperbaiki"; jika tidak, kosongkan.

TEKS:
<<<
{text}
>>>

TEMUAN:
{findings}"""

VERIFY_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "hasil": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "nomor": {"type": "INTEGER"},
                    "valid": {"type": "BOOLEAN"},
                    "benar_diperbaiki": {"type": "STRING"},
                    "alasan_cek": {"type": "STRING"},
                },
                "required": ["nomor", "valid"],
            },
        }
    },
    "required": ["hasil"],
}

ACCOUNTS_PROMPT = """Buat daftar {n} akun Instagram RESMI milik lembaga di Indonesia yang sering mengunggah gambar berisi teks berbahasa Indonesia (poster promo, pengumuman, infografik).

Sebar ke kategori berikut: {categories}.
Utamakan akun daerah atau cabang (misalnya bank daerah, BPR, kampus swasta, pemkab, kantor wilayah) karena lebih sering memuat kesalahan ejaan, ditambah beberapa akun besar.

DILARANG: akun pribadi, selebritas, influencer, dan media/portal berita.
Tulis username persis seperti di Instagram (tanpa @). Jika tidak yakin dengan username-nya, jangan dimasukkan."""

ACCOUNTS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "akun": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "username": {"type": "STRING"},
                    "nama": {"type": "STRING"},
                    "kategori": {"type": "STRING"},
                },
                "required": ["username", "nama", "kategori"],
            },
        }
    },
    "required": ["akun"],
}

MESSAGE_PROMPT = """Tulis pesan untuk dosen mata kuliah Bahasa Indonesia yang melaporkan temuan kesalahan ejaan pada unggahan Instagram akun resmi.

Ketentuan:
- Bahasa Indonesia baku dan sopan, dan pesan itu sendiri harus mematuhi EYD V.
- Pembuka: salam, sapaan "{lecturer}", perkenalan "{student}".
- Untuk setiap unggahan: nama akun (@...), tautan unggahan (jika ada), tanggal unggah (jika ada), lalu daftar bernomor dengan format:
  "tertulis ... → seharusnya ..." diikuti penjelasan singkat dan rujukan kaidahnya.
- Gunakan HANYA temuan pada data di bawah; jangan menambah, mengurangi, atau mengubah isinya.
- Penutup: ucapan terima kasih dan salam.
- Teks polos tanpa format Markdown (tanpa **, tanpa #), siap disalin ke WhatsApp atau surel.

DATA:
{data}"""


# --------------------------------------------------------------------------- #
# Core: read one image, check it, verify, filter
# --------------------------------------------------------------------------- #

CEK_ID = {
    "quote not found on one line": "kutipan tidak ada dalam satu baris",
    "one-word line, style cannot be told from the text": "baris satu kata, gayanya tidak terlihat dari teks",
    "unit after a number, needs a human decision": "satuan setelah angka, perlu diputuskan sendiri",
    "line is mixed or the quote is in more than one kind of line": "baris bercampur antara judul dan kalimat",
}


WORD = re.compile(r"[^\W\d_]+")


def _recase(target, source):
    """target with each word written the way it is in source (same words, other case)."""
    words = iter(WORD.findall(source))
    return WORD.sub(lambda m: next(words), target)


def headline_test(res, rb, label):
    """Capital changes are decided by code, not by the model (uji_judul.py).
    On a title-case headline the capitals are right (KAP-14), so that part of a
    finding is taken out.  Where the text cannot tell, it becomes a separate
    'perlu dicek' finding: in the report, not in the message.  Anything else a
    finding corrects (a slash, italics) is kept with the capitals as printed."""
    text, kept, dropped = res.get("text", ""), [], 0
    for f in [f for f in res.get("findings") or [] if not f.get("cek")]:
        s, benar = f["salah"].replace("*", ""), f["benar"]
        ws, wb = WORD.findall(s), WORD.findall(benar)
        if ws == wb or [w.lower() for w in ws] != [w.lower() for w in wb]:
            kept.append(f)          # no capital change, or the words themselves change
            continue
        only_caps = _recase(s, benar)
        dec, why, hits = uji_judul.judge_capital_finding(text, s, only_caps)
        if dec == uji_judul.SIMPAN:
            kept.append(f)
            continue
        desc = f'"{f["salah"]}" -> "{f["benar"]}" [{f.get("kaidah", "?")}]'
        if dec == uji_judul.BUANG:
            LOG.event("FILTER", "P408", f"capitals kept (headline): {desc} | line: {hits[0][0][:80]}", label)
        else:
            LOG.event("FILTER", "P409", f"perlu dicek ({why}): {desc}", label)
            kept.append({**f, "salah": s, "benar": only_caps, "kaidah": "KAP-13", "rujukan": rb.ref("KAP-13"),
                         "cek": CEK_ID.get(why, why)})
        rest = _recase(benar, s)
        if rest.replace("*", "") != s or "*" in rest:
            kept.append({**f, "benar": rest})     # the part that is not about capitals
        elif dec == uji_judul.BUANG:
            dropped += 1
    res["findings"], res["uji_judul"] = kept, 1
    return dropped


def check_image(gem, rb, settings, img_bytes, mime, label):
    """Returns dict(text, findings, skipped, seen_account, reasoning)."""
    single = bool(settings.get("single_call", True))
    if single:
        say(f"   - reading + checking in one call ({label})")
        system = CHECK_SYSTEM.format(rulebook=rb.text, examples=rb.examples) + COMBINED_EXTRA
        res = gem.call([image_part(img_bytes, mime), {"text": "Kerjakan LANGKAH 1 dan LANGKAH 2 untuk gambar ini."}],
                       prefer="GEMINI_KEY_2", model=settings["model_check"], system=system,
                       schema=COMBINED_SCHEMA, step="CHECK1", label=label)
        text = (res.get("teks") or "").strip()
        seen_account = (res.get("akun_terlihat") or "").strip().lstrip("@")
        words = len(text.split())
        reasoning = gem.last_thoughts
        raw = res.get("temuan", []) or []
        say(f"     (answered by {gem.last_model})")
        if not res.get("ada_teks_indonesia") or words < int(settings["min_words_in_image"]):
            say("     (P401 skipped: too little Indonesian text)")
            LOG.event("IMAGE", "P401", f"skipped, {words} words, indonesian={res.get('ada_teks_indonesia')}", label)
            return {"text": text, "findings": [], "skipped": "too little Indonesian text",
                    "seen_account": seen_account, "reasoning": ""}
    else:
        say(f"   - reading text ({label})")
        read = gem.call([image_part(img_bytes, mime), {"text": READ_PROMPT}],
                        prefer="GEMINI_KEY_1", model=settings["model_read"], schema=READ_SCHEMA,
                        step="READ", label=label)
        text = (read.get("teks") or "").strip()
        seen_account = (read.get("akun_terlihat") or "").strip().lstrip("@")
        words = len(text.split())
        if not read.get("ada_teks_indonesia") or words < int(settings["min_words_in_image"]):
            say("     (P401 skipped: too little Indonesian text)")
            LOG.event("IMAGE", "P401", f"skipped, {words} words, indonesian={read.get('ada_teks_indonesia')}", label)
            return {"text": text, "findings": [], "skipped": "too little Indonesian text",
                    "seen_account": seen_account, "reasoning": ""}

        say(f"   - checking against EYD V ({words} words)")
        system = CHECK_SYSTEM.format(rulebook=rb.text, examples=rb.examples)
        res = gem.call([{"text": f"TEKS YANG DIPERIKSA:\n<<<\n{text}\n>>>"}],
                       prefer="GEMINI_KEY_2", model=settings["model_check"], system=system, schema=CHECK_SCHEMA,
                       step="CHECK", label=label)
        reasoning = gem.last_thoughts
        raw = res.get("temuan", []) or []

    # Hard filters: real quote, real rule, actually different. Every drop is logged with its reason.
    ntext = norm(text)
    kept, seen = [], set()
    for f in raw:
        salah = (f.get("salah") or "").strip()
        benar = (f.get("benar") or "").strip()
        rid = (f.get("kaidah") or "").strip().upper().split()[0] if f.get("kaidah") else ""
        rid = re.sub(r"[^A-Z0-9-]", "", rid)
        desc = f'"{salah}" -> "{benar}" [{rid or "?"}]'
        if not salah or not benar or salah == benar or (salah.replace("*", "") == benar and "*" not in benar):
            LOG.event("FILTER", "P404", f"dropped (empty or no change): {desc}", label)
            continue
        if rid not in rb.refs:
            LOG.event("FILTER", "P403", f"dropped (unknown rule): {desc}", label)
            continue
        if norm(salah) not in ntext:
            LOG.event("FILTER", "P402", f"dropped (not in image text): {desc}", label)
            continue
        k = (norm(salah), norm(benar))
        if k in seen:
            LOG.event("FILTER", "P404", f"dropped (duplicate): {desc}", label)
            continue
        seen.add(k)
        f["kaidah"] = rid
        f["rujukan"] = rb.ref(rid)
        kept.append(f)
    dropped = len(raw) - len(kept)

    if kept and settings.get("double_check", False) and not single:
        say(f"   - double-checking {len(kept)} finding(s)")
        listing = "\n".join(
            f'{i}. salah: "{f["salah"]}" | benar: "{f["benar"]}" | kaidah: {f["kaidah"]} | alasan: {f["alasan"]}'
            for i, f in enumerate(kept, 1))
        try:
            ver = gem.call([{"text": VERIFY_PROMPT.format(text=text, findings=listing)}],
                           prefer="GEMINI_KEY_2", model=settings["model_check"],
                           system=CHECK_SYSTEM.format(rulebook=rb.text, examples=""), schema=VERIFY_SCHEMA,
                           step="VERIFY", label=label)
            if gem.last_thoughts:
                reasoning = (reasoning + "\n\n--- double-check ---\n" + gem.last_thoughts).strip()
            verdict = {int(v.get("nomor", 0)): v for v in ver.get("hasil", [])}
            confirmed = []
            for i, f in enumerate(kept, 1):
                v = verdict.get(i)
                if v is None or v.get("valid"):
                    fix = (v.get("benar_diperbaiki") or "").strip() if v else ""
                    if fix and fix != f["salah"]:
                        LOG.event("FILTER", "OK", f'double-check adjusted "{f["benar"]}" -> "{fix}"', label)
                        f["benar"] = fix
                    f["dicek_ulang"] = v is not None
                    confirmed.append(f)
                else:
                    LOG.event("FILTER", "P405", f'rejected by double-check: "{f["salah"]}" -> "{f["benar"]}" '
                              f'[{f["kaidah"]}] reason: {(v.get("alasan_cek") or "")[:160]}', label)
            dropped += len(kept) - len(confirmed)
            kept = confirmed
        except GeminiError as e:
            say(f"     ({e.code} double-check skipped: {e})")
            LOG.event("VERIFY", "P407", f"double-check failed ({e.code}); {len(kept)} finding(s) kept unverified", label)

    out = {"text": text, "findings": kept, "skipped": "", "seen_account": seen_account, "reasoning": reasoning,
           "model": gem.last_model}
    titles = headline_test(out, rb, label)
    kept = out["findings"]
    need = sum(1 for f in kept if f.get("cek"))
    if dropped:
        say(f"     dropped {dropped} weak/unsupported finding(s)")
    if titles:
        say(f"     dropped {titles} capital finding(s) on a headline (KAP-14)")
    say(f"     => {len(kept) - need} error(s) found" + (f", {need} perlu dicek" if need else ""))
    LOG.event("IMAGE", "OK", f"{len(kept)} finding(s) kept ({need} perlu dicek), {dropped + titles} dropped: "
              + "; ".join(f'{f["salah"]}->{f["benar"]} [{f["kaidah"]}]' for f in kept)[:600], label)
    return out


# --------------------------------------------------------------------------- #
# Instagram
# --------------------------------------------------------------------------- #

class IGError(Exception):
    def __init__(self, msg, code=None, ecode="I206"):
        super().__init__(msg)
        self.code = code      # Facebook's own error number
        self.ecode = ecode    # our error code (I201...I206)


IG_USAGE = {"percent": 0, "calls": 0, "reported": False}


def note_ig_usage(headers):
    """Instagram reports on every response how much of the allowance is used
    (percent).  Keeps the highest of the figures it gives; None if it gave none."""
    IG_USAGE["calls"] += 1
    worst = None
    for name in ("x-app-usage", "x-business-use-case-usage"):
        try:
            data = json.loads(headers.get(name) or "")
            rows = [data] if name == "x-app-usage" else [r for v in data.values() for r in v]
            for r in rows:
                for k in ("call_count", "total_time", "total_cputime"):
                    if isinstance(r.get(k), (int, float)):
                        worst = max(worst or 0, r[k])
        except (ValueError, AttributeError, TypeError):
            continue
    if worst is not None:
        IG_USAGE.update(percent=worst, reported=True)
    return worst


def ig_get(settings, path, params, token, step="IG", label=""):
    url = f"https://graph.facebook.com/{settings['graph_api_version']}/{path}"
    shown = redact(dict(params))
    t = time.time()
    try:
        r = requests.get(url, params={**params, "access_token": token}, timeout=60)
        status = r.status_code
        try:
            data = r.json()
        except ValueError:
            data = {"error": {"message": r.text[:300]}}
    except requests.RequestException as e:
        LOG.call(step, "I205", label, time.time() - t,
                 {"service": "instagram", "endpoint": path, "http": 0, "error": str(e)[:300]},
                 {"params": shown}, f"network problem: {str(e)[:140]}")
        raise IGError(f"network problem: {e}", None, "I205")
    dur = time.time() - t
    used = note_ig_usage(r.headers)
    used_note = "" if used is None else f" usage={used}%"
    if "error" in data:
        err = data["error"]
        fb = err.get("code")
        code = ("I201" if fb == 190 else "I202" if fb in (4, 17, 32, 613) else
                "I203" if fb in (100, 110) else "I204" if fb in (10, 200) else "I206")
        msg = err.get("message", "unknown error")
        LOG.call(step, code, label, dur,
                 {"service": "instagram", "endpoint": path, "http": status, "fb_error_code": fb,
                  "fb_error_subcode": err.get("error_subcode"), "error": msg[:300]},
                 {"params": shown, "response": data}, f"http={status}{used_note} fb_code={fb} {msg[:140]}")
        raise IGError(msg, fb, code)
    LOG.call(step, "OK", label, dur, {"service": "instagram", "endpoint": path, "http": status,
                                      "usage_percent": used},
             {"params": shown, "response": data}, f"http={status}{used_note}")
    return data


def ig_fetch_account(settings, ig_user_id, token, username, limit, after=None):
    """One page of an account's posts, newest first. 'after' is the cursor of the page before."""
    page = f".after({after})" if after else ""
    fields = (f"business_discovery.username({username})"
              f"{{username,name,media_count,"
              f"media{page}.limit({limit}){{id,media_type,media_url,permalink,timestamp,"
              f"children{{id,media_type,media_url}}}}}}")
    data = ig_get(settings, ig_user_id, {"fields": fields}, token, step="IG_FETCH", label="@" + username)
    return data.get("business_discovery", {})


def download_image(url, label):
    """Download one post image. Returns (bytes, mime) or (None, None); every attempt is logged."""
    t = time.time()
    try:
        r = requests.get(url, timeout=60)
    except requests.RequestException as e:
        LOG.call("DOWNLOAD", "D302", label, time.time() - t,
                 {"service": "instagram-cdn", "http": 0, "error": str(e)[:300]}, {"url": url},
                 f"network problem: {str(e)[:140]}")
        return None, None
    dur = time.time() - t
    if r.status_code != 200 or not r.content:
        LOG.call("DOWNLOAD", "D301", label, dur, {"service": "instagram-cdn", "http": r.status_code},
                 {"url": url}, f"http={r.status_code}")
        return None, None
    mime = r.headers.get("Content-Type", "image/jpeg").split(";")[0]
    LOG.call("DOWNLOAD", "OK", label, dur,
             {"service": "instagram-cdn", "http": 200, "bytes": len(r.content), "mime": mime},
             {"url": url}, f"http=200 {len(r.content) // 1024} KB {mime}")
    return r.content, mime


def image_items_from_media(media, max_slides=10):
    """Feed images only: IMAGE posts and the image slides of carousels. No videos/reels."""
    items = []
    mtype = media.get("media_type")
    if mtype == "IMAGE" and media.get("media_url"):
        items.append((media["id"], media["media_url"], ""))
    elif mtype == "CAROUSEL_ALBUM":
        kids = (media.get("children") or {}).get("data", [])
        for n, ch in enumerate(kids, 1):
            if ch.get("media_type") == "IMAGE" and ch.get("media_url"):
                items.append((ch.get("id") or f"{media['id']}_{n}", ch["media_url"], f"slide {n}"))
            if n >= max_slides:
                break
    return items


def read_accounts():
    if not ACCOUNTS_FILE.exists():
        return []
    out = []
    for line in ACCOUNTS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(line.split()[0].lstrip("@").strip())
    return out


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #

def write_reports(run_dir, posts, rb, title, collapse_from=3):
    posts_with = [p for p in posts if p["findings"]]
    posts_with.sort(key=lambda p: -len(p["findings"]))
    (run_dir / "hasil.json").write_text(json.dumps(posts, indent=1, ensure_ascii=False), encoding="utf-8")

    # Markdown
    md = [f"# {title}", "", f"Gambar diperiksa: {len(posts)}  |  Gambar dengan kesalahan: {len(posts_with)}", ""]
    for p in posts_with:
        md += [f"## @{p['account']} {p.get('slide','')}".rstrip(), ""]
        if p.get("permalink"):
            md.append(f"Tautan: {p['permalink']}")
        if p.get("timestamp"):
            md.append(f"Tanggal: {p['timestamp'][:10]}")
        md += [f"Gambar: {p['image_file']}", "", "| Salah | Benar | Kaidah |", "|---|---|---|"]
        for f in p["findings"]:
            md.append(f"| {f['salah']} | {f['benar']} | {f['kaidah']} ({f['rujukan']})"
                      + (f" · PERLU DICEK: {f['cek']}" if f.get("cek") else "") + " |")
        md.append("")
        for f in p["findings"]:
            md.append(f"- {f['alasan']}")
        md.append("")
    (run_dir / "laporan.md").write_text("\n".join(md), encoding="utf-8")

    # HTML (same layout as the group's slides: image left, findings right)
    def esc(s):
        e = html.escape(s or "")
        return re.sub(r"\*([^*]+)\*", r"<i>\1</i>", e)

    def pair(f, extra=""):
        cek = f'<div class="why">PERLU DICEK: {esc(f["cek"])}</div>' if f.get("cek") else ""
        unsure = " · model kurang yakin" if f.get("keyakinan") != "tinggi" else ""
        return (f'<div class="pair{" cek" if cek else ""}"><div class="bad">{esc(f["salah"])} <span>✗</span></div>'
                f'<div class="good">{esc(f["benar"])} <span>✓</span></div>'
                f'<div class="rule">{esc(f["kaidah"])} · {esc(f["rujukan"])}{unsure}{extra}</div>{cek}</div>')

    # The same correction on many images of one account (a footer, a button)
    # is shown once at the top instead of on every card.
    def rkey(p, f):
        return (p["account"], f["salah"].lower(), f["benar"])

    seen_on = {}
    for p in posts_with:
        for f in p["findings"]:
            seen_on.setdefault(rkey(p, f), []).append(f)
    repeated = {k: v for k, v in seen_on.items() if collapse_from > 0 and len(v) >= collapse_from}
    by_count = sorted(repeated.items(), key=lambda kv: -len(kv[1]))
    rep_rows = "".join(pair(v[0], f" · @{html.escape(k[0])} · {len(v)} gambar") for k, v in by_count)
    rep_notes = "".join(f"<li>{esc(v[0]['alasan'])}</li>" for _, v in by_count)
    rep_box = (f'<div class="card" style="display:block"><h2 style="font-size:18px">Temuan berulang</h2>'
               f'<div class="meta">Muncul di {collapse_from} gambar atau lebih dari akun yang sama, '
               f'jadi hanya ditulis sekali di sini.</div><div class="pairs">{rep_rows}</div>'
               f'<ul>{rep_notes}</ul></div>') if repeated else ""

    cards = []
    for p in posts_with:
        own = [f for f in p["findings"] if rkey(p, f) not in repeated]
        again = [f for f in p["findings"] if rkey(p, f) in repeated]
        pairs = "".join(pair(f) for f in own)
        if again:
            pairs += ('<div class="again">Berulang (lihat di atas): '
                      + ", ".join(esc(f["salah"]) for f in again) + "</div>")
        notes = "".join(f"<li>{esc(f['alasan'])}</li>" for f in own)
        bits = [f"@{html.escape(p['account'])} {html.escape(p.get('slide', ''))}".strip()]
        if p.get("permalink"):
            bits.append(f'<a href="{html.escape(p["permalink"])}" target="_blank">{html.escape(p["permalink"])}</a>')
        if p.get("timestamp"):
            bits.append(html.escape(p["timestamp"][:10]))
        cards.append(f"""
<section class="card">
  <div class="left"><img src="{html.escape(p['image_file'])}" alt="unggahan @{html.escape(p['account'])}"></div>
  <div class="right">
    <div class="meta">{' · '.join(bits)}</div>
    <h2>TEMUAN KESALAHAN</h2>
    <div class="pairs">{pairs}</div>
    <ul>{notes}</ul>
    <details><summary>Teks hasil baca</summary><pre>{html.escape(p['text'])}</pre></details>
    {('<details><summary>Ringkasan penalaran Gemini</summary><pre>' + html.escape(p.get('reasoning', '')) + '</pre></details>') if p.get('reasoning') else ''}
  </div>
</section>""")

    link_rows = []
    for p in posts_with:
        if p.get("permalink"):
            link_rows.append(f'<li>@{html.escape(p["account"])} {html.escape(p.get("slide", ""))} · '
                             f'{len(p["findings"])} kesalahan · <a href="{html.escape(p["permalink"])}" target="_blank">'
                             f'{html.escape(p["permalink"])}</a></li>')
    links_box = (f'<div class="card" style="display:block"><h2 style="font-size:18px">Tautan unggahan</h2>'
                 f'<ol>{"".join(link_rows)}</ol></div>') if link_rows else ""
    page = f"""<!doctype html><html lang="id"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#ebe9e5;color:#222;margin:0;padding:24px}}
h1{{font-size:22px;margin:0 0 4px}} .sub{{color:#555;margin-bottom:24px}}
.card{{display:flex;gap:28px;background:#f4f3f0;border-radius:10px;padding:24px;margin-bottom:28px;flex-wrap:wrap}}
.left{{flex:0 0 360px;max-width:100%}} .left img{{width:100%;border-radius:6px;border:1px solid #ccc}}
.right{{flex:1;min-width:280px}} .meta{{font-size:13px;color:#666;margin-bottom:6px}}
h2{{font-size:26px;letter-spacing:.5px;margin:0 0 12px;font-weight:800}}
.pairs{{display:flex;flex-wrap:wrap;gap:10px;margin-bottom:12px}}
.pair{{border:2px solid #222;border-radius:12px;padding:8px 14px;background:#fff}}
.bad,.good{{font-weight:600;padding:2px 0}} .bad span{{color:#d33}} .good span{{color:#2a2}}
.rule{{font-size:11px;color:#777;margin-top:4px}} ul{{line-height:1.6}}
.pair.cek{{border-color:#b97a00;border-style:dashed;background:#fff8e6}}
.why{{font-size:12px;color:#8a5a00;font-weight:600;margin-top:4px}}
.again{{flex-basis:100%;font-size:13px;color:#666}}
pre{{white-space:pre-wrap;background:#fff;padding:10px;border-radius:6px;font-size:13px}}
</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="sub">Gambar diperiksa: {len(posts)} · Gambar dengan kesalahan: {len(posts_with)} ·
Periksa ulang setiap temuan sebelum dikirim. Temuan bertanda "PERLU DICEK" (garis putus-putus)
harus diputuskan sendiri dan tidak masuk ke pesan_dosen.txt.</div>
{links_box}
{rep_box}
{''.join(cards) or '<p>Tidak ada kesalahan yang ditemukan.</p>'}
</body></html>"""
    (run_dir / "laporan.html").write_text(page, encoding="utf-8")
    return posts_with


def write_message(gem, settings, run_dir, posts_with):
    """pesan_dosen.txt: per post, the link (Instagram previews it in the DM) and
    the numbered 'salah -> benar' lines in the lecturer's format, ready to paste.
    A correction that keeps recurring (same word on every post of an account) is
    not removed, only spread out: it comes back after a random number of posts."""
    if not posts_with:
        return
    # One number per post: slides of the same carousel share a link.
    grouped = {}
    for p in posts_with:
        if p.get("lama"):     # checked in an earlier run: already in that run's message
            continue
        key = p.get("permalink") or p.get("image_file", "")
        g = grouped.setdefault(key, {"tautan": p.get("permalink", ""), "temuan": []})
        for f in p["findings"]:
            if f.get("cek"):     # needs a human decision first: report only
                continue
            salah, benar = f["salah"].replace("*", ""), f["benar"].replace("*", "")
            # A DM is plain text, so italics are written out in words.
            if "*" in f["benar"] and "*" not in f["salah"]:
                part = " ".join(re.findall(r"\*([^*]+)\*", f["benar"]))
                benar += " (dicetak miring)" if part == benar else f" ({part} dicetak miring)"
            if salah.lower() not in [s.lower() for s, _, _ in g["temuan"]]:
                g["temuan"].append((salah, benar, p.get("slide", "")))
    posts = list(grouped.values())
    random.shuffle(posts)
    limit = int(settings.get("posts_in_message", 0))

    history = {"next_number": 1, "not_before": {}}
    if MESSAGE_HISTORY.exists():
        history.update(json.loads(MESSAGE_HISTORY.read_text(encoding="utf-8")))
    number = int(settings.get("message_start_number", 0)) or int(history["next_number"])
    not_before = history["not_before"]
    gap_min = int(settings.get("repeat_gap_min", 4))
    gap_max = max(gap_min, int(settings.get("repeat_gap_max", 9)))
    lines, written, held = [], 0, 0
    for g in posts:
        if limit > 0 and written >= limit:
            break
        now = [t for t in g["temuan"] if not_before.get(t[0].lower(), 0) <= number]
        held += len(g["temuan"]) - len(now)
        if not now:
            continue
        for salah, _, _ in now:
            not_before[salah.lower()] = number + 1 + random.randint(gap_min, gap_max)
        many = len(now) > 1
        multi_slide = len({s for _, _, s in now}) > 1
        lines += [g["tautan"] or "(tangkapan layar, tautan belum ada: isi sendiri)", ""]
        for i, (salah, benar, slide) in enumerate(now):
            head = (f"{number}. " if i == 0 else "") + (f"{chr(97 + i)}) " if many else "")
            where = f" ({slide})" if slide and multi_slide else ""
            lines.append(f"{head}{salah} -> {benar}{where}")
        lines += ["", ""]
        number += 1
        written += 1
    history["next_number"] = number
    MESSAGE_HISTORY.parent.mkdir(parents=True, exist_ok=True)
    MESSAGE_HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    LOG.event("DRAFT", "OK", f"wrote {written} post(s) to pesan_dosen.txt; "
                             f"{held} repeated correction(s) held back for later posts")
    (run_dir / "pesan_dosen.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def new_run_dir(prefix):
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    d = RESULTS_DIR / f"{stamp}_{prefix}"
    (d / "gambar").mkdir(parents=True, exist_ok=True)
    return d

CHECKED_CSV = BASE / "sudah_dicek.csv"


def append_checked_csv(run_dir, posts):
    """Permanent list of every checked image across all runs (open in Excel)."""
    import csv
    cols = ["tanggal_cek", "akun", "tautan", "tanggal_unggah", "slide", "jumlah_kesalahan",
            "kesalahan", "model", "gambar"]
    seen = set()
    if CHECKED_CSV.exists():
        with CHECKED_CSV.open(encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                seen.add((row.get("tautan", ""), row.get("slide", ""), row.get("gambar", "")
                          if not row.get("tautan") else ""))
    new = []
    for p in posts:
        img = f"{run_dir.name}/{p['image_file']}"
        k = (p.get("permalink", ""), p.get("slide", ""), "" if p.get("permalink") else img)
        if k in seen:
            continue
        seen.add(k)
        new.append({"tanggal_cek": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "akun": "@" + p["account"],
                    "tautan": p.get("permalink", ""), "tanggal_unggah": (p.get("timestamp") or "")[:10],
                    "slide": p.get("slide", ""), "jumlah_kesalahan": len(p.get("findings") or []),
                    "kesalahan": "; ".join(f"{f['salah']} -> {f['benar'].replace('*', '')} [{f['kaidah']}]"
                                           + (" (perlu dicek)" if f.get("cek") else "")
                                           for f in p.get("findings") or []),
                    "model": p.get("model", ""), "gambar": img})
    if not new:
        return 0
    write_head = not CHECKED_CSV.exists()
    with CHECKED_CSV.open("a", encoding="utf-8-sig" if write_head else "utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        if write_head:
            w.writeheader()
        w.writerows(new)
    return len(new)


def estimate_cost(settings, model, tk):
    """USD for one run, or None when the model has no price in settings.json.
    An estimate from a price table: the Claude Console shows what was charged."""
    price = (settings.get("prices_usd_per_million") or {}).get(model)
    if not price:
        return None
    write = tk.get("cache_write", 0)
    fresh = tk["in"] - tk["cached"] - write
    return (fresh * price["input"] + tk["cached"] * price["cached_input"]
            + write * price["input"] * float(price.get("cache_write_factor", 1.25))
            + tk["out"] * price["output"]) / 1e6


def record_cost(settings, gem, command, images):
    """Adds this run to cache\\biaya.json and returns (usd, total_usd), or (None, None)."""
    model = settings["claude_model"] if gem.provider == "claude" else gem.last_model
    usd = estimate_cost(settings, model, gem.tokens)
    if usd is None:
        return None, None
    book = {"total_usd": 0.0, "runs": []}
    if COST_FILE.exists():
        book.update(json.loads(COST_FILE.read_text(encoding="utf-8")))
    book["runs"].append({"time": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "command": command,
                         "model": model, "images": images, "calls": gem.calls,
                         "tokens": dict(gem.tokens), "usd": round(usd, 5)})
    book["total_usd"] = round(sum(r["usd"] for r in book["runs"]), 5)
    COST_FILE.parent.mkdir(parents=True, exist_ok=True)
    COST_FILE.write_text(json.dumps(book, ensure_ascii=False, indent=1), encoding="utf-8")
    return usd, book["total_usd"]


def finish(gem, settings, run_dir, posts, rb, title):
    for p in posts:     # results saved before the headline test existed
        if not p.get("uji_judul"):
            headline_test(p, rb, f"{p.get('account', '')} {p.get('slide', '')}".strip())
    posts_with = write_reports(run_dir, posts, rb, title, int(settings.get("collapse_repeats_from", 3)))
    write_message(gem, settings, run_dir, posts_with)
    try:
        added = append_checked_csv(run_dir, posts)
        LOG.event("REPORT", "OK", f"{added} row(s) added to sudah_dicek.csv")
    except OSError as e:     # e.g. the CSV is open in Excel
        added = 0
        say(f"   (could not update sudah_dicek.csv: {e}. Close it in Excel and it will be updated next run.)")
    need = sum(1 for p in posts for f in p["findings"] if f.get("cek"))
    total = sum(len(p["findings"]) for p in posts) - need
    LOG.event("REPORT", "OK", f"{len(posts)} image(s), {len(posts_with)} with errors, {total} finding(s)")
    usd, usd_total = (None, None)
    if gem.calls:
        usd, usd_total = record_cost(settings, gem, getattr(LOG, "command", ""), len(posts))
    LOG.close({"tokens": dict(gem.tokens), "estimated_usd": None if usd is None else round(usd, 5)})
    say("")
    say("=" * 64)
    say(f"Done. {len(posts)} image(s) checked, {len(posts_with)} with errors, {total} error(s) total"
        + (f", {need} more marked 'perlu dicek' (in laporan.html only)." if need else "."))
    tin, tcached = gem.tokens["in"], gem.tokens["cached"]
    share = f", {round(100 * tcached / tin)}% of input" if tin else ""
    say(f"{gem.provider.capitalize()} calls: {gem.calls}  |  tokens in {tin:,}, out {gem.tokens['out']:,}, "
        f"thinking {gem.tokens['thinking']:,}")
    say(f"Cached input tokens: {tcached:,}{share} (read from the cache, billed at the cheaper rate)")
    if usd is not None:
        say(f"Estimated cost: ${usd:.4f} this run (${usd / max(1, gem.calls):.4f} per call)  |  "
            f"${usd_total:.4f} over all runs")
        say("  (an estimate from the prices in settings.json; the Claude Console shows the real charge)")
    lines = LOG.summary_lines()
    if lines:
        say("Codes in this run:")
        for line in lines:
            say(line)
    say(f"Open this folder: {run_dir}")
    say("  laporan.html     -> all findings, slide-style (open in your browser)")
    say("  pesan_dosen.txt  -> message for your lecturer (check it before sending!)")
    say(f"  sudah_dicek.csv  -> permanent list of checked posts with links (+{added} this run)")
    say("  log\\run.log      -> every step and API call with its code")
    say("=" * 64)


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_test_keys(args):
    keys, settings = load_keys(), load_settings()
    start_log(LOGS_DIR / f"{stamp()}_test-keys", "test-keys", keys)
    gem = Gemini(keys, settings)
    for name in gem.keys:
        say(f"{name}:")
        names, err = gem.list_models(name)
        if names is None:
            say(f"   FAILED: {err}")
            continue
        if gem.provider == "claude":
            say(f"   key works. Claude models available: {', '.join(names[:12])}")
        else:
            flash = sorted(n for n in names if "flash" in n and "image" not in n
                           and "tts" not in n and "audio" not in n and "live" not in n)
            say(f"   key works. Flash models available: {', '.join(flash[:12])}")
        try:
            ans = gem.call([{"text": "Balas dengan satu kata: siap"}], prefer=name, model=settings["model_read"],
                           step="TEST", label=name)
            say(f"   test answer from {gem.last_model}: {ans[:40]}")
        except GeminiError as e:
            say(f"   model test failed ({e.code}): {e}")
    if gem.bad_models:
        say(f"\nThese models didn't work and were skipped: {', '.join(gem.bad_models)}")
        say("Pick one from the 'available' list above and put it in settings.json (model_read / model_check).")
    LOG.close()
    say(f"\nLog saved in: {LOG.dir}")


def cmd_folder(args):
    keys, settings = load_keys(), load_settings()
    folder = Path(args.path)
    if not folder.is_absolute():
        folder = BASE / folder
    if not folder.exists():
        folder.mkdir(parents=True)
        stop(f"Created folder '{folder.name}'. Put your screenshots in it and run again.", "C505")
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT)
    if not files:
        stop(f"No .jpg/.png/.webp images in {folder}", "C505")
    run_dir = new_run_dir("folder")
    start_log(run_dir / "log", "folder", keys)
    gem, rb = Gemini(keys, settings), Rulebook()
    LOG.event("FOLDER", "OK", f"{len(files)} image(s) in {folder}")
    cache = load_cache()
    posts = []
    for i, path in enumerate(files, 1):
        b = path.read_bytes()
        h = hashlib.sha1(b).hexdigest()
        say(f"[{i}/{len(files)}] {path.name}")
        dest = run_dir / "gambar" / path.name
        dest.write_bytes(b)
        if h in cache and not args.recheck:
            say("   (P406 already checked before, using saved result; add --recheck to redo)")
            LOG.event("CACHE", "P406", "reused saved result", path.name)
            res = cache[h]
        else:
            mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
            try:
                res = check_image(gem, rb, settings, b, mime, path.name)
            except GeminiError as e:
                say(f"   ERROR {e.code}: {e}")
                LOG.event("IMAGE", e.code, f"image not checked: {e}", path.name)
                if e.code in ("G105", "G101", "G112"):
                    break
                continue
            cache[h] = res
            save_cache(cache)
        posts.append({"account": res.get("seen_account") or path.stem, "slide": "", "permalink": "",
                      "timestamp": "", "image_file": f"gambar/{path.name}", **res})
    finish(gem, settings, run_dir, posts, rb, "Temuan Kesalahan EYD V — Tangkapan Layar")


def cmd_accounts(args, gem=None, settings=None):
    keys = load_keys()
    settings = settings or load_settings()
    standalone = gem is None
    if standalone:
        start_log(LOGS_DIR / f"{stamp()}_accounts", "accounts", keys)
    gem = gem or Gemini(keys, settings)
    say("Asking Gemini for official Indonesian Instagram accounts...")
    res = gem.call([{"text": ACCOUNTS_PROMPT.format(
        n=settings["accounts_to_suggest"], categories="; ".join(settings["account_categories"]))}],
        prefer="GEMINI_KEY_1", model=settings["model_read"], schema=ACCOUNTS_SCHEMA,
        step="ACCOUNTS", label="suggest")
    accs = res.get("akun", [])
    old = set(read_accounts())
    lines = ["# One Instagram username per line. Lines starting with # are ignored.",
             "# Made by Gemini; wrong usernames are removed automatically during 'run'.",
             "# You can add or delete accounts freely.", ""]
    n = 0
    for a in accs:
        u = (a.get("username") or "").lstrip("@").strip()
        if not re.fullmatch(r"[A-Za-z0-9._]{2,30}", u):
            LOG.event("ACCOUNTS", "P404", f"invalid username skipped: {u!r}")
            continue
        lines.append(f"{u:<32} # {a.get('nama','')} | {a.get('kategori','')}")
        n += 1
    if args and getattr(args, "keep", False):
        new = {l.split()[0] for l in lines[4:] if l.strip()}
        lines += [u for u in old if u not in new]
    ACCOUNTS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    LOG.event("ACCOUNTS", "OK", f"saved {n} accounts to accounts.txt")
    say(f"Saved {n} accounts to accounts.txt:")
    for a in accs:
        say(f"   @{(a.get('username') or '').lstrip('@')}  ({a.get('nama','')} | {a.get('kategori','')})")
    if standalone:
        LOG.close()
        say(f"Log saved in: {LOG.dir}")


def cmd_ig_token(args):
    keys, settings = load_keys(), load_settings()
    start_log(LOGS_DIR / f"{stamp()}_ig-token", "ig-token", keys)
    app_id, secret = keys.get("META_APP_ID"), keys.get("META_APP_SECRET")
    if not app_id or not secret:
        stop("Put META_APP_ID and META_APP_SECRET into keys.env first "
             "(developers.facebook.com -> your app -> App settings -> Basic).", "C504")
    say("Paste the token from Graph API Explorer (it is only saved in keys.env, never in logs):")
    short = input("> ").strip()
    if not short:
        stop("No token pasted.", "C504")
    LOG.secrets.append(short)
    try:
        data = ig_get(settings, "oauth/access_token", {
            "grant_type": "fb_exchange_token", "client_id": app_id,
            "client_secret": secret, "fb_exchange_token": short}, token=short,
            step="IG_TOKEN", label="exchange")
    except IGError as e:
        stop(f"Meta refused the token exchange: {e}", e.ecode)
    long_token = data.get("access_token")
    if not long_token:
        stop("Meta did not return a token.", "I206")
    LOG.secrets.append(long_token)
    try:
        pages = ig_get(settings, "me/accounts",
                       {"fields": "name,instagram_business_account{id,username}"}, long_token,
                       step="IG_PAGES", label="me/accounts")
    except IGError as e:
        stop(f"Could not read your Pages: {e}", e.ecode)
    linked = [p for p in pages.get("data", []) if p.get("instagram_business_account")]
    if not linked:
        stop("None of the Pages you allowed has an Instagram professional account linked. "
             "Link the throwaway IG to your Page, then generate the Explorer token again.", "I204")
    page = linked[0]
    if len(linked) > 1:
        for i, p in enumerate(linked, 1):
            say(f"  {i}. {p['name']} -> @{p['instagram_business_account'].get('username')}")
        choice = input("Which one? Number: ").strip()
        if choice.isdigit() and 1 <= int(choice) <= len(linked):
            page = linked[int(choice) - 1]
    ig = page["instagram_business_account"]
    save_key("IG_ACCESS_TOKEN", long_token)
    save_key("IG_USER_ID", ig["id"])
    expires = data.get("expires_in")
    days = f"{int(expires) // 86400} days" if expires else "about 60 days"
    LOG.event("IG_TOKEN", "OK", f"saved token for @{ig.get('username')} via Page '{page['name']}', valid {days}")
    LOG.close()
    say(f"Saved. Using @{ig.get('username')} via Page '{page['name']}'. Token valid for {days}.")
    say(f"Log saved in: {LOG.dir}")


def cmd_run(args):
    keys, settings = load_keys(), load_settings()
    token, ig_user = keys.get("IG_ACCESS_TOKEN"), keys.get("IG_USER_ID")
    if not token or not ig_user:
        stop("Instagram isn't set up yet (IG_ACCESS_TOKEN / IG_USER_ID empty). "
             "Run 'python cek_ejaan.py ig-token' first, or use the 'folder' command with screenshots.", "C504")
    run_dir = new_run_dir("instagram")
    start_log(run_dir / "log", "run", keys)
    gem, rb = Gemini(keys, settings), Rulebook()
    if not read_accounts() or args.new_accounts:
        cmd_accounts(None, gem, settings)
    accounts = read_accounts()
    if settings.get("shuffle_accounts", True):
        random.shuffle(accounts)
    LOG.event("RUN", "OK", f"{len(accounts)} account(s) in accounts.txt")
    say(f"\nAccounts to check ({len(accounts)}):")
    for n_, a_ in enumerate(accounts, 1):
        say(f"   {n_:>2}. @{a_}")
    date_from = (settings.get("posts_from") or "").strip()
    date_until = (settings.get("posts_until") or "").strip()
    for d_ in (date_from, date_until):
        if d_ and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", d_):
            stop(f'settings.json: write dates as "2026-09-30" (got "{d_}").', "C502")
    span = (f", only posts dated {date_from or 'the start'} to {date_until or 'today'}"
            if date_from or date_until else "")
    say(f"Plan: up to {settings['max_images_per_run']} images, at most "
        f"{settings.get('max_posts_per_account', 3) or 'all'} new post(s) per account{span}.")
    acc_summary = []

    cache = load_cache()
    posts, bad_accounts = [], []
    budget = int(settings["max_images_per_run"])
    limit = int(settings["posts_per_account"])
    cap = int(settings.get("max_posts_per_account", 3))
    max_pages = max(1, int(settings.get("ig_max_pages_per_account", 6)))
    usage_stop = int(settings.get("ig_usage_stop_percent", 70))
    slides = int(settings.get("carousel_max_slides", 10))
    checked = 0
    stop_run = False

    for acc_no, acc in enumerate(accounts, 1):
        if checked >= budget or stop_run:
            break
        if IG_USAGE["percent"] >= usage_stop:
            say(f"\n   I207 Instagram API usage is at {IG_USAGE['percent']}% (stop at {usage_stop}%). "
                f"Stopping here and saving what we have; run again in an hour.")
            LOG.event("IG_FETCH", "I207", f"usage {IG_USAGE['percent']}% >= {usage_stop}%, no more accounts fetched")
            break
        say(f"\n[{acc_no}/{len(accounts)}] @{acc}   (images checked so far: {checked}/{budget})")
        new_posts, kinds = set(), {}
        after, name, pages, n_posts, n_items = None, "", 0, 0, 0
        acc_done = failed = False
        while pages < max_pages and not acc_done and checked < budget:
            try:
                bd = ig_fetch_account(settings, ig_user, token, acc, limit, after)
            except IGError as e:
                if e.ecode == "I201":
                    stop("Instagram token expired or invalid. Run 'python cek_ejaan.py ig-token' again.", "I201")
                if e.ecode == "I202":
                    say("   I202 Instagram rate limit reached. Stopping here and saving what we have.")
                    stop_run = True
                    break
                say(f"   {e.ecode} skipped: {str(e)[:120]}")
                if e.ecode == "I203" and pages == 0:
                    bad_accounts.append(acc)
                failed = pages == 0
                break
            pages += 1
            name = bd.get("name", "")
            block = bd.get("media") or {}
            media = block.get("data", [])
            after = ((block.get("paging") or {}).get("cursors") or {}).get("after")
            n_posts += len(media)
            past_start = False
            for m in media:
                day = (m.get("timestamp") or "")[:10]
                if date_from and day and day < date_from:
                    past_start = True       # newest first: everything after this is older still
                    continue
                if date_until and day and day > date_until:
                    continue
                kinds[m.get("media_type", "?")] = kinds.get(m.get("media_type", "?"), 0) + 1
                items = image_items_from_media(m, slides)
                n_items += len(items)
                if cap > 0 and len(new_posts) >= cap:
                    acc_done = True
                    break
                for item_id, url, slide in items:
                    if checked >= budget:
                        break
                    label = f"{acc} {slide}".strip()
                    fname = f"{acc}_{item_id}.jpg"
                    if item_id in cache and not args.recheck:
                        LOG.event("CACHE", "P406", "reused saved result", label)
                        res = cache[item_id]
                        if res.get("findings"):
                            img, _ = download_image(url, label)
                            if img:
                                (run_dir / "gambar" / fname).write_bytes(img)
                            posts.append({"account": acc, "slide": slide, "permalink": m.get("permalink", ""),
                                          "timestamp": m.get("timestamp", ""), "image_file": f"gambar/{fname}",
                                          "lama": True, **res})
                        continue
                    img, mime = download_image(url, label)
                    if img is None:
                        say("   could not download image (see log)")
                        continue
                    (run_dir / "gambar" / fname).write_bytes(img)
                    try:
                        res = check_image(gem, rb, settings, img, mime, label)
                    except GeminiError as e:
                        say(f"   ERROR {e.code}: {e}")
                        LOG.event("IMAGE", e.code, f"image not checked: {e}", label)
                        if e.code in ("G105", "G101", "G112"):
                            checked = budget
                            break
                        continue
                    checked += 1
                    new_posts.add(m["id"])
                    say(f"   done: image {checked}/{budget}")
                    cache[item_id] = res
                    save_cache(cache)
                    posts.append({"account": acc, "slide": slide, "permalink": m.get("permalink", ""),
                                  "timestamp": m.get("timestamp", ""), "image_file": f"gambar/{fname}", **res})
            if past_start or not after or not media:
                break
            if IG_USAGE["percent"] >= usage_stop:
                break
        if failed or not pages:
            continue
        say(f"   {name}: read {n_posts} post(s) on {pages} page(s), {n_items} feed image(s) in range, "
            f"{len(new_posts)} new post(s) checked" + (f" (cap {cap})" if cap > 0 else ""))
        acc_summary.append((acc, n_items))
        LOG.event("IG_FETCH", "OK", f"{name}: {n_posts} posts on {pages} page(s) {kinds} -> {n_items} feed image(s) "
                  f"in range (videos/reels skipped), {len(new_posts)} new post(s) checked", "@" + acc)

    used = f"{IG_USAGE['percent']}% of the allowance used" if IG_USAGE["reported"] else "Instagram gave no usage figure"
    say(f"\nInstagram API calls this run: {IG_USAGE['calls']}  |  {used}")
    LOG.event("RUN", "OK", f"instagram api calls={IG_USAGE['calls']} usage_percent="
              f"{IG_USAGE['percent'] if IG_USAGE['reported'] else 'n/a'}")
    say(f"\nAccounts reached: {len(acc_summary)}/{len(accounts)}")
    for a_, n_ in acc_summary:
        say(f"   @{a_}: {n_} feed image(s)")
    if bad_accounts:
        say(f"\nRemoved {len(bad_accounts)} account(s) that don't exist or aren't business accounts.")
        LOG.event("ACCOUNTS", "I203", "removed from accounts.txt: " + ", ".join(bad_accounts))
        bad = set(bad_accounts)
        keep = []
        for line in ACCOUNTS_FILE.read_text(encoding="utf-8").splitlines():
            tok = line.split("#", 1)[0].strip().lstrip("@").split()
            if tok and tok[0] in bad:
                continue
            keep.append(line)
        ACCOUNTS_FILE.write_text("\n".join(keep) + "\n", encoding="utf-8")
    finish(gem, settings, run_dir, posts, rb, "Temuan Kesalahan EYD V — Unggahan Instagram Akun Resmi")



def cmd_compare(args):
    """Check the same images with several models/efforts and put the answers side by side."""
    keys, base = load_keys(), load_settings()
    folder = Path(args.path)
    if not folder.is_absolute():
        folder = BASE / folder
    files = sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_EXT) if folder.exists() else []
    if not files:
        stop(f"No .jpg/.png/.webp images in {folder}", "C505")
    configs = [c.strip() for c in args.models.split(",") if c.strip()]
    run_dir = new_run_dir("compare")
    start_log(run_dir / "log", "compare", keys)
    rb = Rulebook()
    results = {}      # config -> {file: res or error}
    stats = {}
    for cfg in configs:
        model, _, effort = cfg.partition(":")
        s2 = dict(base)
        s2["fallback_models"] = []          # no fallback: we want THIS model's answer
        s2["single_call"], s2["double_check"] = True, False
        if model.startswith("claude"):
            s2.update({"provider": "claude", "claude_model": model, "claude_effort": effort or "high",
                       "claude_fallback_models": []})
        else:
            s2.update({"provider": "gemini", "model_check": model, "model_read": model})
        say(f"\n===== {cfg} =====")
        gem = Gemini(keys, s2)
        gem.chain_ready, gem.fallbacks = True, []
        t0, results[cfg] = time.time(), {}
        for i, path in enumerate(files, 1):
            say(f"[{i}/{len(files)}] {path.name}")
            mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
            try:
                results[cfg][path.name] = check_image(gem, rb, s2, path.read_bytes(), mime, f"{cfg} {path.name}")
            except GeminiError as e:
                say(f"   ERROR {e.code}: {e}")
                results[cfg][path.name] = {"error": f"{e.code}: {e}"}
                if e.code in ("G101", "G112"):
                    break
        tk = gem.tokens
        cost = ""
        usd = estimate_cost(s2, model, tk)
        if usd is not None:
            cost = f"${usd:.4f} total, ${usd / max(1, len(files)):.4f}/image"
        stats[cfg] = {"seconds": round(time.time() - t0), "tokens": dict(tk), "cost": cost}
        say(f"   tokens in {tk['in']:,} (cached {tk['cached']:,}), out {tk['out']:,}  {cost}")

    # side-by-side page
    def key(f):
        return (norm(f["salah"]), norm(f["benar"].replace("*", "")))
    head = "".join(f"<th>{html.escape(c)}<br><small>{stats[c]['seconds']}s · out {stats[c]['tokens']['out']:,} tok"
                   f"<br>{html.escape(stats[c]['cost'])}</small></th>" for c in configs)
    rows = []
    for path in files:
        allf = {}
        for c in configs:
            for f in results[c].get(path.name, {}).get("findings", []) or []:
                allf.setdefault(key(f), set()).add(c)
        cells = []
        for c in configs:
            r = results[c].get(path.name, {})
            if "error" in r:
                cells.append(f"<td class=err>{html.escape(r['error'])}</td>")
                continue
            items = []
            for f in r.get("findings", []) or []:
                n = len(allf.get(key(f), ()))
                cls = "solo" if n == 1 and len(configs) > 1 else ""
                items.append(f"<li class='{cls}'><b>{html.escape(f['salah'])}</b> → {html.escape(f['benar'])} "
                             f"<small>[{html.escape(f['kaidah'])}] {n}/{len(configs)}</small></li>")
            note = f"<p><small>{html.escape(r.get('skipped',''))}</small></p>" if r.get("skipped") else ""
            cells.append(f"<td><b>{len(r.get('findings') or [])}</b> temuan{note}<ul>{''.join(items)}</ul></td>")
        missing = []
        for k, who in allf.items():
            if len(who) < len(configs):
                missing.append(k)
        rows.append(f"<tr><th class=img><img src='gambar/{html.escape(path.name)}'><br>{html.escape(path.name)}"
                    f"<br><small>{len(allf)} different findings in total</small></th>{''.join(cells)}</tr>")
        (run_dir / "gambar" / path.name).write_bytes(path.read_bytes())
    page = f"""<!doctype html><html><head><meta charset=utf-8><title>Perbandingan model</title><style>
body{{font-family:system-ui,sans-serif;margin:16px}} table{{border-collapse:collapse}}
td,th{{border:1px solid #ccc;padding:8px;vertical-align:top;font-size:14px;min-width:220px}}
th.img img{{max-width:240px}} li{{margin:3px 0}} li.solo{{background:#fff3c4}} .err{{color:#b00}}
</style></head><body><h2>Perbandingan model</h2>
<p>Each column = one model/effort, same images, one call per image, no fallback. "2/3" = how many columns found that same error.
Yellow = only this column found it (either a real catch the others missed, or a false alarm: check it).</p>
<table><tr><th>Gambar</th>{head}</tr>{''.join(rows)}</table></body></html>"""
    (run_dir / "perbandingan.html").write_text(page, encoding="utf-8")
    (run_dir / "perbandingan.json").write_text(json.dumps({"stats": stats, "results": results},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    LOG.close()
    say(f"\nOpen {run_dir / 'perbandingan.html'}")


def main():
    ap = argparse.ArgumentParser(description="EYD V checker for Instagram post images.")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("test-keys", help="check that your Gemini keys work")
    f = sub.add_parser("folder", help="check screenshots in a folder")
    f.add_argument("path", nargs="?", default="gambar")
    f.add_argument("--recheck", action="store_true", help="ignore saved results and check again")
    a = sub.add_parser("accounts", help="ask Gemini for a fresh account list")
    a.add_argument("--keep", action="store_true", help="keep the old accounts too")
    sub.add_parser("ig-token", help="save a 60-day Instagram token")
    r = sub.add_parser("run", help="full automatic Instagram run")
    r.add_argument("--recheck", action="store_true", help="ignore saved results and check again")
    r.add_argument("--new-accounts", action="store_true", help="ask Gemini for a new account list first")
    c = sub.add_parser("compare", help="same images, several models side by side")
    c.add_argument("path", nargs="?", default="gambar")
    c.add_argument("--models", default="claude-haiku-5-5:low,claude-haiku-5-5:medium,claude-haiku-5-5:high",
                   help="comma list, e.g. claude-haiku-5-5:low,claude-sonnet-5-5:high,gemini-3.7-flash")
    args = ap.parse_args()
    try:
        if args.cmd == "test-keys":
            cmd_test_keys(args)
        elif args.cmd == "folder":
            cmd_folder(args)
        elif args.cmd == "accounts":
            cmd_accounts(args)
        elif args.cmd == "ig-token":
            cmd_ig_token(args)
        elif args.cmd == "run":
            cmd_run(args)
        elif args.cmd == "compare":
            cmd_compare(args)
        else:
            ap.print_help()
    except GeminiError as e:
        stop(str(e), e.code)
    except KeyboardInterrupt:
        stop("Cancelled. Results checked so far are saved in the cache and won't be re-checked.", "STOP")


if __name__ == "__main__":
    main()

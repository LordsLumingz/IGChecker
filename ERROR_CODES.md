# Error codes

Every line in `run.log` and every record in `calls.jsonl` has one of these codes.

## General

| Code | Meaning | What to do |
|---|---|---|
| OK | Success |  |

## AI: Gemini or Claude (G)

The G codes are used for both providers ("provider" in settings.json). With Claude there is no daily quota: G104 is waited out and never turns into G105.

| Code | Meaning | What to do |
|---|---|---|
| G101 | Gemini key rejected (invalid key or no permission) | Check the key in keys.env (no spaces, whole key). Make a new key in AI Studio if needed. |
| G102 | Gemini model not found; trying the next model | Nothing; the next model is tried automatically. To stop it, set model_read/model_check in settings.json to a model from test-keys. |
| G103 | Gemini model not available on the free tier; trying the next model | Nothing; the next model is tried automatically. |
| G104 | Gemini per-minute rate limit; switching key or waiting | Nothing; it switches key or waits. Raise seconds_between_calls_per_key if it happens a lot. |
| G105 | Gemini daily quota used up for this key and model | Wait until tomorrow (quota resets daily), or use another key. |
| G106 | Gemini server busy or error (5xx); retrying | Nothing; it retries. If it keeps happening, try later. |
| G107 | Network problem or timeout talking to Gemini | Check your internet connection. |
| G108 | Gemini refused to answer (safety block) or returned nothing | That image is skipped. Usually harmless. |
| G109 | Gemini's answer was not valid JSON; retrying | Nothing; it retries with the other key. |
| G110 | Gemini rejected the request (bad request) | Send the log line to Claude. |
| G111 | Model doesn't support reasoning summaries; retried without them | Nothing; it retries without reasoning summaries for that model. |
| G112 | Claude credit balance too low | Top up at console.anthropic.com (Billing), then run again. |
| G113 | Answer cut off at the token limit (not retried) | Raise claude_max_tokens or lower claude_effort in settings.json. That image is skipped. |

## Instagram (I)

| Code | Meaning | What to do |
|---|---|---|
| I201 | Instagram token expired or invalid (run ig-token again) | Run: python cek_ejaan.py ig-token |
| I202 | Instagram rate limit reached | Wait an hour and run again. Already-checked images are cached. |
| I203 | Instagram account not found or not a business/creator account | Nothing; the account is removed from accounts.txt automatically. |
| I204 | Instagram permission missing on the token | Regenerate the Explorer token with all five permissions, then run ig-token. |
| I205 | Network problem talking to Instagram | Check your internet connection. |
| I206 | Other Instagram API error | Send the log line to Claude. |
| I207 | Instagram API usage near the limit; stopped fetching early | Nothing is lost. Run again in an hour. The stop point is "ig_usage_stop_percent" in settings.json. |

## Image download (D)

| Code | Meaning | What to do |
|---|---|---|
| D301 | Image download failed (bad HTTP status) | Nothing; the image is skipped. The image link may have expired. |
| D302 | Image download failed (network or timeout) | Check your internet connection. |

## Pipeline / filter (P)

| Code | Meaning | What to do |
|---|---|---|
| P401 | Image skipped: too little Indonesian text | Nothing; the image had no checkable Indonesian text. |
| P402 | Finding dropped: quoted text is not in the image | Nothing; this protects you from errors Gemini invented. |
| P403 | Finding dropped: rule ID not in the rulebook | Nothing; Gemini cited a rule that doesn't exist. |
| P404 | Finding dropped: empty, no real change, or duplicate | Nothing. |
| P405 | Finding rejected by the double-check | Nothing; the double-check judged the finding wrong. See the reason in run.log. |
| P406 | Saved result reused from cache (no API call) | Nothing. Use --recheck to force a fresh check. |
| P407 | Double-check failed; findings kept unverified | Review those findings yourself; they weren't double-checked. |
| P408 | Capital change taken out: the line is a title-case headline (KAP-14) | Nothing. Capitals on a headline, label or button are correct. |
| P409 | Capital change marked "PERLU DICEK": code cannot tell headline from running text | Look at the picture and decide; it is in laporan.html, not in pesan_dosen.txt. |
| P410 | Finding dropped: it sits in the account's header/footer (`boilerplate` in settings.json) | Nothing. If a real error was dropped, shorten or remove that entry in `boilerplate`. |
| P411 | A line repeats at the top/bottom of most images of one account | Check `boilerplate_saran.json` in the run folder; copy real header/footer lines into `boilerplate`. Set `boilerplate_auto_drop` to true to drop them automatically. |
| P412 | Foreign-word finding dropped: the word is already italic (read text or the italic check) | Nothing. Unsure answers stay in the report as "perlu dicek". Set `italic_check` to false to skip the extra call. |
| P413 | The italic check call failed | Nothing; the foreign-word findings are kept unchecked. |

## Setup / config (C)

| Code | Meaning | What to do |
|---|---|---|
| C501 | keys.env missing or has no Gemini key | Open keys.env and paste your Gemini keys. |
| C502 | settings.json has a typo | Fix the typo in settings.json, or delete it to restore defaults. |
| C503 | eydv_rulebook.md missing | Put eydv_rulebook.md back in the folder. |
| C504 | Instagram not set up (no token) | Follow README step 5 (Instagram setup). |
| C505 | Folder or images missing | Put screenshots in the gambar folder. |

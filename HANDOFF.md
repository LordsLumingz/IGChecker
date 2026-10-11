# Handoff: cek-ejaan-ig (EYD V checker for Instagram post images)

Paste this file into a new chat to continue. Project folder on my laptop: `C:\Users\USER\Desktop\Bu Hanny API Calls\cek-ejaan-ig`

## The assignment
- Course: Bahasa Indonesia (MKWK 15), group "Kelompok 6".
- Task: find Instagram FEED POST IMAGES (not captions, not stories) from official accounts (corporate, bank, university, government; no personal accounts, no news outlets), find spelling/usage errors against EYD V, and send the corrections to the lecturer.
- Needed output per post: (1) the image(s), (2) the LINK to the post, (3) corrections for each image.
- Group's graded slides use a STRICT standard (all non-italic foreign words, colloquial words, spacing before punctuation, dash/quote types, etc.).

## What the program does (cek_ejaan.py, Python, Windows)
1. `accounts`: Gemini suggests ~40 official Indonesian IG accounts -> `accounts.txt` (editable; bad usernames removed automatically during runs).
2. `run`: for each account (shuffled), Instagram Graph API Business Discovery (1 API call per account) fetches the newest `posts_per_account` posts. IMAGE posts -> 1 image; CAROUSEL -> each image slide separately (up to `carousel_max_slides`), same post link; videos/reels skipped.
3. Per image: ONE AI call reads the text exactly as printed AND checks it against the rulebook (`single_call` mode). Skipped if fewer than 6 words of Indonesian text.
4. Code filters every finding: quoted text must really be in the read text, rule ID must exist in the rulebook, no duplicates/no-change. (It cannot check that the cited rule is the *right* one, or catch missed errors.)
5. Cache (`cache\sudah_dicek.json`, keyed by image ID): already-checked images are never re-checked.
6. Outputs in `hasil\<time>_<mode>\`: `laporan.html` (slide-style cards: image left, findings right; full post link on each card + link list at top), `laporan.md`, `hasil.json`, `gambar\`, `pesan_dosen.txt` (lecturer message from a LOCAL TEMPLATE, no AI call; includes link + slide; screenshots say "isi sendiri" for the link), `log\`.
7. `sudah_dicek.csv` in the project folder: permanent list across all runs, one row per checked image: check date, account, post link, post date, slide, number of errors, errors, model, image file. Keep it closed in Excel while a run finishes.
- Other commands: `test-keys`, `folder gambar [--recheck]` (screenshots), `ig-token` (exchanges Graph API Explorer token for a 60-day token, saves IG_ACCESS_TOKEN + IG_USER_ID), `compare gambar --models a:effort,b,...` (same images, several models side by side -> `perbandingan.html`, with $ cost for claude-haiku-5-5).
- Shortcuts: 1_install.bat, 2_test_keys.bat, 3_check_screenshots.bat, 4_run_instagram.bat, 5_compare_models.bat.

## Files
- `eydv_rulebook.md`: condensed EYD V rules with IDs (KAP, MIR, IMB, CAK, KOM, SPS, LMB, APO, ELP, SRP, KBBI-01 table...) and EYD V references.
- `contoh_jawaban.md`: worked examples from the group's graded slides (calibration). WARNING: Bank Jatim "Mellow File Fest" is Example 1, so models look good on it by copying. Always test on posts NOT in the slides.
- `keys.env`: GEMINI_KEY_1, GEMINI_KEY_2, ANTHROPIC_API_KEY (empty for now), META_APP_ID, META_APP_SECRET, IG_ACCESS_TOKEN, IG_USER_ID. Never share.
- `settings.json` (settings_version 4), `ERROR_CODES.md`, `README.txt`.

## Logs and error codes
- `hasil\<run>\log\` or `logs\<time>_<command>\`: run.log (time | step | code | seconds | item | details), calls.jsonl, calls\ (full result per API call incl. reasoning summary), summary.json. Keys/tokens are redacted.
- Gemini/AI: G101 key rejected, G102 model not found, G103 model not free, G104 per-minute limit (waits 60s; 3 in a row -> treated as daily used up), G105 daily quota used up (moves to next model), G106 server overloaded 5xx (moves to next model, then waits 20/30/60/90/120s, max 5 rounds; image skipped after that and retried next run), G107 network, G108 blocked, G109 bad JSON, G110 bad request, G111 no reasoning support, G112 Claude credit too low (run stops).
- Instagram: I201 token expired (redo ig-token), I202 rate limit (run stops and saves), I203 account not found / not business (removed from accounts.txt).
- P401 too little text, P402 quote not in text, P403 unknown rule, P404 empty/duplicate, P405 rejected by double-check, P406 cached, P407 double-check failed.

## Setup status
- Gemini: two keys from two DIFFERENT Google accounts = two projects = separate quotas. Working.
- Instagram: throwaway professional IG @jogjaovershared linked to old Facebook Page "Looming's Gaming Zone" (a new Page was blocked with "Linking isn't available"). Meta app "Tugas Bahasa Indonesia Post". `ig-token` succeeded on 2026-10-08, token valid ~59 days (until about early December 2026).
- Not yet done: first live Instagram run; Claude API key + top-up.

## Gemini free tier facts (from my AI Studio rate-limit page)
- Limits are per PROJECT, reset at midnight Pacific (about 14:00-15:00 Bangkok).
- Flash models (3.8, 3.7, 3.6, 3.5, 3, 2.5): 5 requests/min, 20 requests/day EACH, 250K tokens/min.
- Lite: 3.5 Flash Lite and 3.1 Flash Lite 500/day, 15/min; 2.5 Flash Lite 20/day.
- Gemma 4 26B/31B: 14.4K/day, 30/min, but only 16K tokens/min (one check is ~17-22K tokens, so the API probably rejects it; untested via API).
- Program's "auto" chain: newest Flash on BOTH keys first, then the next model down. Lite off by default (`allow_lite_models`).
- Capacity: about 240 images/day with Flash only (2 projects x 6 models x 20), 1 call per image.
- 503 "high demand" errors are Google-side; no queue, each retry is a new request.

## Model test results (one sample: Bank Jatim post, counting only errors NOT in the answer key)
- 3.7 Flash 7/7 (best). Gemma 4 31B about 5/7 (only one to catch "by"; misread a hashtag). 3.1 Flash Lite 4/7. 3.5 Flash Lite 2/7.
- All missed "by" (English word, should be italic) except Gemma.
- Conclusion: Flash for checking; Lite too weak; 3.1 Lite better than 3.5 Lite as overflow.

## Claude option (built, not yet tested live)
- settings.json: `"provider": "claude"`, `"claude_model": "claude-haiku-5-5"`, `"claude_effort": "high"` (low/medium/high/xhigh/max), `"claude_max_tokens": 16000`, 1 s between calls. keys.env: `ANTHROPIC_API_KEY=sk-ant-...`.
- Uses Messages API with adaptive thinking (summarized), output_config.effort, output_config.format JSON schema, and prompt caching on the rulebook/examples.
- Haiku 5.5 price (Console): $0.10/M input, $0.01/M cached, $0.50/M output -> about $0.002 per image (~$0.20 per 100).
- Plan: top up, then `5_compare_models.bat` (Haiku low/medium/high + Sonnet 5.5 high) on 3-5 posts NOT in the slides; pick the cheapest that matches Sonnet.
- With Claude, consider `"single_call": false, "double_check": true` (3 calls/image, still cheap, more careful).

## Settings to set by hand before the live run
```
"posts_per_account": 25,        (Meta doesn't document a max page size; 25 is a safe common default)
"carousel_max_slides": 3,       (3 = more posts per quota; 10 = every slide)
"max_images_per_run": 15,       (raise for Claude, e.g. 100)
"student_name": "...", "student_id": "...", "lecturer_name": "...",
```
- Meta rate limit for Business Discovery: about 200 calls/hour for one user; the program uses 1 call per account, so a 40-account run is about 40 calls.

## Ideas not built yet
- Paging to older posts / random older posts beyond the first page ("scroll down randomly").
- Gemma as a cheap pre-filter ("does this image have Indonesian text?") to save Flash quota.
- Explicit fallback list example to use 3.1 Lite after all Flash models and never 3.5 Lite:
  `"allow_lite_models": true, "fallback_models": ["gemini-3.8-flash","gemini-3.7-flash","gemini-3.6-flash","gemini-3.5-flash","gemini-3-flash","gemini-2.5-flash","gemini-3.1-flash-lite"]`

## Next steps
1. Today after the Gemini reset: run `4_run_instagram.bat` with the settings above; check laporan.html, pesan_dosen.txt, sudah_dicek.csv; send run.log if anything fails.
2. Read every finding before sending to the lecturer ("perlu dicek" = less certain).
3. Later: top up Claude, run the compare, switch `provider` to claude if Haiku is good enough.

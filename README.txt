CEK EJAAN IG: EYD V checker for Instagram post images
=======================================================

WHAT'S IN THIS FOLDER
  cek_ejaan.py          the program
  eydv_rulebook.md      condensed EYD V rules Gemini checks against (87 rules)
  contoh_jawaban.md     17 worked examples from your group's slides (calibration)
  settings.json         options (created on first run)
  keys.env              your keys (created on first run, NEVER share it)
  gambar\               put screenshots here for "folder" mode
  hasil\                results appear here after each run
  1_install.bat, 2_test_keys.bat, 3_check_screenshots.bat, 4_run_instagram.bat
                        double-click shortcuts for the commands below


STEP 1: INSTALL PYTHON (one time)
  1. Go to python.org/downloads and install Python 3.
  2. IMPORTANT: on the first installer screen, tick "Add python.exe to PATH".
  3. Double-click 1_install.bat (it installs the one library this needs).


STEP 2: ADD YOUR GEMINI KEYS (one time)
  1. keys.env is already in this folder.
  2. Open keys.env with Notepad, paste your keys after the = signs:
        GEMINI_KEY_1=AIza....
        GEMINI_KEY_2=AIza....
     Save and close.
  3. Double-click 2_test_keys.bat. Both keys should say "key works".
     If it says a model didn't work, copy a name from the "available" list
     into settings.json (model_read and model_check), e.g. "gemini-2.5-flash".


STEP 3: TEST WITH SCREENSHOTS (works tonight, no Instagram needed)
  1. Put a few IG post screenshots into the "gambar" folder.
     Good test: screenshots of the posts from your group's slides, so you
     can compare Gemini's answers with your group's answers.
  2. Double-click 3_check_screenshots.bat.
  3. Open the newest folder inside "hasil":
       laporan.html     all findings, same layout as your slides
       pesan_dosen.txt  the message for your lecturer
       laporan.md       same findings as plain text


STEP 4: THE MESSAGE FOR YOUR LECTURER (optional)
  pesan_dosen.txt lists each post as: the Instagram link, then the numbered
  "salah -> benar" lines (1. a) ... b) ...), as in the lecturer's handbook.
  Share the post into the DM so the picture shows, then paste the lines.
  Open settings.json in Notepad to change:
    "message_start_number": 0   0 = continue from the last run; 8 = start at 8
    "posts_in_message": 0       0 = every post with errors; 3 = only 3 posts
    "repeat_gap_min": 4         a correction that keeps recurring (the same
    "repeat_gap_max": 9         word on every post) comes back only after a
                                random 4 to 9 other posts, so it is spread out
  Italics are written in words: "Download -> Download (dicetak miring)".
  The numbering and the spacing are remembered in cache\pesan_riwayat.json.

  CAPITAL LETTERS ARE DECIDED BY CODE (uji_judul.py), not by the model:
    - line is a title-case headline, label or button -> capitals are right
      (KAP-14), that part of the finding is taken out          (log code P408)
    - line is running text -> the finding stays (KAP-13)
    - the text cannot tell ("15 Hari", a one-word line) -> "PERLU DICEK":
      dashed box in laporan.html, NOT in pesan_dosen.txt        (log code P409)
      Look at the picture; if it is an error, add the line to the message yourself.
  If a finding also fixes something else (a slash, italics), that part is kept.

  REPEATED FINDINGS IN LAPORAN.HTML
    "collapse_repeats_from": 3   a correction found on 3 or more images of the
                                 same account (footer, button) is shown once in
                                 "Temuan berulang" at the top; 0 = show on every card


STEP 5: INSTAGRAM (when your Facebook Page and throwaway IG are linked)
  1. In developers.facebook.com -> your app -> App settings -> Basic,
     copy App ID and App Secret into keys.env (META_APP_ID, META_APP_SECRET).
  2. In Graph API Explorer: pick your app, "Get User Access Token", the five
     permissions, Generate Access Token, allow your Page + the throwaway IG.
     Copy the token.
  3. Open a terminal in this folder and run:   python cek_ejaan.py ig-token
     Paste the token when asked. It saves a 60-day token to keys.env.
  4. Double-click 4_run_instagram.bat. It will:
       - ask Gemini for ~40 official accounts (saved in accounts.txt, edit freely)
       - drop usernames that don't exist or aren't business accounts
       - download recent FEED IMAGES ONLY (no reels, stories, or captions)
       - read, check, double-check, and write the report + message


WHICH POSTS A RUN TAKES (settings.json)
  Instagram gives each account's posts newest first, 25 per page.
    "max_posts_per_account": 3    at most 3 NEW posts per account per run, then
                                  the next account (0 = no cap). Posts checked in
                                  an earlier run do not count, so every run goes
                                  further down the account.
    "posts_from": "2026-09-01"    only posts from this date ...
    "posts_until": "2026-09-30"   ... up to this date. "" = no limit. Older posts
                                  need extra pages, one Instagram call each.
    "ig_max_pages_per_account": 6 never read more than 6 pages (150 posts) of
                                  one account in one run
    "ig_usage_stop_percent": 70   Instagram reports how much of the hourly
                                  allowance is used. At 70% the run stops asking
                                  for more accounts and saves what it has (I207).
  The end of the run shows "Instagram API calls this run" and the usage percent;
  every call's usage is in logun.log (usage=N%).
  Posts already checked in an earlier run still appear in laporan.html, but are
  NOT numbered again in pesan_dosen.txt.


IMPORTANT
  - Always read the findings before sending. The model can still be wrong;
    "model kurang yakin" means it was less certain, "PERLU DICEK" means you decide.
  - The end of every run shows "Cached input tokens": the part of the input
    (rulebook + examples) read from the cache at the cheaper rate.
  - It also shows "Estimated cost" for the run and over all runs. Every run is
    added to cache\biaya.json. This is an ESTIMATE from "prices_usd_per_million"
    in settings.json (USD per 1 million tokens; check them against Anthropic's
    price page). The real charge and your balance are in the Claude Console.
  - Every finding is auto-checked: if Gemini quotes text that isn't really in
    the image, or cites a rule that isn't in the rulebook, it is thrown out.
  - Images already checked are remembered (cache folder), so re-running
    doesn't waste your free quota. Add --recheck to force a fresh check.
  - Free tier limits: if both keys run out for the day, the program saves what
    it has and tells you. Try again tomorrow.
  - The Instagram token lasts 60 days. If it expires, repeat step 5.2–5.3.


COMMANDS (if you prefer typing)
  python cek_ejaan.py test-keys
  python cek_ejaan.py folder gambar
  python cek_ejaan.py folder gambar --recheck
  python cek_ejaan.py accounts
  python cek_ejaan.py ig-token
  python cek_ejaan.py run
  python cek_ejaan.py run --new-accounts

LOGS (every API call is recorded)
  folder / run commands:   hasil\<run>\log\
  other commands:          logs\<time>_<command>\

  run.log        one line per step or API call:
                 time | step | code | seconds | item | details
                 e.g. 2026-10-07 08:01:02 | CHECK | OK | 6.2s | dbs.png | gemini-2.5-flash KEY_2 http=200 tokens in=14210 out=388 think=912
  calls.jsonl    the same calls as JSON, one per line (for Excel/scripts)
  calls\        one file per API call with the full result:
                 Instagram responses, download info, Gemini's answer,
                 and Gemini's reasoning summary
  summary.json   how many times each code happened

  Steps: CHECK1 (read + EYD V check in ONE call, default), READ / CHECK / VERIFY
         (the old 3-call mode), DRAFT (lecturer message, off by default), ACCOUNTS, IG_FETCH, IG_TOKEN, IG_PAGES,
         DOWNLOAD, FILTER (why a finding was dropped), CACHE, TEST
  Codes: see ERROR_CODES.md (OK = success, G = Gemini, I = Instagram,
         D = download, P = pipeline/filter, C = setup)

  Your keys and tokens are never written to any log.
  Gemini's reasoning summaries can be turned off in settings.json:
    "log_reasoning": false


FREE-TIER MODE (default since settings_version 2)
  Free Gemini allows only ~20 requests/day and 5/minute per model per key.
  So by default: 1 Gemini call per image (read + check together), no double-check,
  13 seconds between calls, max 15 images per run, and the lecturer message is
  written by the program itself (no Gemini call). Edit settings.json to change:
    "single_call": false, "double_check": true      -> old 3-call mode (more careful, 3x quota)
    "draft_with_gemini": true                       -> let Gemini write the message (1 call)

MODEL CHAIN ("fallback_models": "auto")
  Every free Gemini model has its OWN daily quota, and each Google account
  (project) has its own too. The program asks Google which Flash models your
  keys can use, then uses the newest first on BOTH keys; when that one hits its
  daily limit it moves to the next (3.8 -> 3.7 -> 3.6 -> 3.5 -> 3 -> 2.5 Flash).
  "allow_lite_models": true also adds the Lite models (500/day each, weaker).
  The console shows "(answered by <model>)" for every image.

USING CLAUDE INSTEAD OF GEMINI (paid, no daily walls)
  1. console.anthropic.com -> API keys -> create a key, and add credit under Billing.
  2. Add this line to keys.env:   ANTHROPIC_API_KEY=sk-ant-...
  3. In settings.json set:        "provider": "claude",
     Model and effort:            "claude_model": "claude-haiku-5-5", "claude_effort": "high"
  4. Double-click 2_test_keys.bat, then run as usual.
  The rulebook + examples are cached, so after the first call each image is cheap.
  Error G112 = credit balance too low (top up in the Console).
  Set "provider": "gemini" to switch back. Everything else works the same.

COMPARE MODELS (pick the cheapest one that is good enough)
  Put 3-5 cropped posts that are NOT in your group's slides into "gambar", then
  double-click 5_compare_models.bat, or type e.g.:
    python cek_ejaan.py compare gambar --models claude-haiku-5-5:low,claude-haiku-5-5:high,gemini-3.7-flash
  Open hasil\<time>_compare\perbandingan.html: one column per model, same images.
  "2/3" = how many columns found that error. Yellow = only that column found it.

SUDAH_DICEK.CSV (permanent list, open in Excel)
  One row per checked image, across ALL runs: check date, account, post LINK,
  post date, slide, number of errors, the errors, model used, image file.
  Post links are also in laporan.html (list at the top + on every card)
  and in pesan_dosen.txt.
  Keep the CSV closed in Excel while a run finishes, or that run can't add its rows.

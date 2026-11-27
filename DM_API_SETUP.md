# Sending Instagram DMs through the API: setup log and reproduction guide

Written: **2026-11-21** (Saturday). Times below are UTC; the local clock (UTC+7) showed about 20:38 to 20:46 at the end.
The Meta developer dashboard changes often. Menu names and screens below are as they were on this date and may have moved.

Result: DMs sent from `@jogjaovershared` to `@azimmuzakki` through the Instagram API with Instagram Login, using `kirim_dm.py`. Ten DMs (one per post, from `pesan_dosen.txt`) went through with no errors.

Never paste tokens or `keys.env` into chat, screenshots or git. A Graph Explorer screenshot showed part of a token during this session.

---

## 0. Starting point (about 13:20 UTC)

- App: "Tugas Bahasa Indonesia Post" (Meta app, Development mode, "Unpublished").
- Instagram account that sends: `@jogjaovershared` (professional account, type MEDIA_CREATOR, IG ID `17841475209570123`), linked to the Facebook Page "Looming's Gaming Zone".
- Facebook account "Azim Mu": app Administrator, also the login behind `@azimmuzakki`.
- Existing token `IG_ACCESS_TOKEN` (Facebook Login) in `keys.env`, valid, but with these scopes only: `pages_show_list`, `business_management`, `instagram_basic`, `instagram_manage_insights`, `pages_read_engagement`, `public_profile`. No messaging scope.
- `kirim_dm.py` already existed: it takes `--to` (recipient ID), splits text into messages of up to 1000 characters, and sends them. The first version used `graph.facebook.com` with `IG_ACCESS_TOKEN`.

## 1. First attempts and why they failed (Facebook Login route)

1. Dry run `python kirim_dm.py --to 123 --dry-run` worked (3 messages from the newest `pesan_dosen.txt`).
2. Listing conversations returned `(#1) An unknown error occurred`. Cause: the token had no `instagram_manage_messages`.
3. Meta app dashboard, Use cases, Instagram API, **Permissions and features**: two similar entries exist.
   - `instagram_business_manage_messages`: belongs to the Instagram Login route. Already "Ready for testing".
   - `instagram_manage_messages`: belongs to the Facebook Login route. Clicked **Add** on it.
4. Graph API Explorer (https://developers.facebook.com/tools/explorer/): ticked `instagram_manage_messages` in the "Add a Permission" dropdown (the search box under "User or Page" is for Page tokens, not permissions). Generated a new token, then ran `python cek_ejaan.py ig-token` and pasted it. This saves `IG_ACCESS_TOKEN`. A token only has the scopes it had when generated, so you must regenerate after adding a permission.
5. Verified: token valid, scopes included `instagram_manage_messages`, conversation listing worked and showed `@azimmuzakki` (ID `1640564397548766`).
6. Sending failed anyway: `(#10) This message is sent outside of allowed window` (error subcode 2534022). The recipient had just DMed within the window, so this was not the 24-hour rule. Tried and failed the same way: user token against `/{ig-id}/messages`, Page token against `/{page-id}/messages`, Page token against `/me/messages`, API v26.0 and v21.0.
7. Things checked that were not the cause: the "Allow access to messages" toggle on `@jogjaovershared` (already on); `azimmuzakki` roles (Azim Mu was already Administrator). Adding "Instagram Tester" for `azimmuzakki` did not fix the Facebook route.

Conclusion: stop on the Facebook Login route. Use the Instagram Login route.

## 2. The route that worked (Instagram API with Instagram Login)

Meta dashboard, Use cases, Instagram API, Customize, left menu **API setup with Instagram login** (not "Unified login", which is a different flow with system-user tokens). Meta marks it as legacy but it still works.

1. **Permissions** (step 1 on that page): `instagram_business_basic`, `instagram_business_manage_comments`, `instagram_business_manage_messages` were already added.
2. **App roles** (App roles, Roles, Add People, "Additional roles": **Instagram Tester**): add `jogjaovershared` and `azimmuzakki`. Each account must accept the invite in Instagram: Settings, Apps and websites, Tester invites.
3. **Generate access tokens** (step 2): click **Add account** and approve as `@jogjaovershared`. Both accounts then appear in the list. Click **Generate token** on the `jogjaovershared` row.
4. Put the token in `keys.env` on its own line:
   ```
   IG_MESSAGING_TOKEN=<the token>
   ```
   Do not overwrite `IG_ACCESS_TOKEN`; it is still used for fetching posts. (During this session `IG_ACCESS_TOKEN` was briefly overwritten by mistake and restored with undo.)
5. **Webhook Subscription**: turn the toggle **On** for `jogjaovershared` in the same table. No callback URL is needed for sending. Before this, `/me/conversations` returned an empty list; the toggle only affects messages that arrive after it is on.
6. The recipient (`@azimmuzakki`) sends a DM to `@jogjaovershared`. This opens the 24-hour window.
7. Send. The send succeeded at about 13:5x UTC. The send call accepts the old recipient ID even though `--list` returned nothing.

## 3. Code changes in `kirim_dm.py`

- `api_host(keys)`: if `IG_MESSAGING_TOKEN` exists, use `https://graph.instagram.com` with it; otherwise `https://graph.facebook.com` with `IG_ACCESS_TOKEN`.
- `send_text(host, token, recipient, text, version)`: POST `{host}/{version}/me/messages` with the token in the `Authorization: Bearer` header and body `{"recipient": {"id": ...}, "message": {"text": ...}}`.
- `--list`: lists recent conversations with participant IDs. On the Instagram Login route it returned an empty list during this session even though sending worked, so do not rely on it.
- `--to` is only required when sending.

Commands:
```powershell
python kirim_dm.py --to 1640564397548766 --dry-run
python kirim_dm.py --to 1640564397548766 --text "test"
python kirim_dm.py --to 1640564397548766 --file hasil\<run>\pesan_dosen.txt
```
`--to` is the recipient's Instagram-scoped ID, not a username.

## 4. Results

| What | Outcome |
|---|---|
| Test message | delivered |
| Reply in ChatGPT style | delivered |
| One post (link + one correction) | delivered |
| 10 posts, one DM per post, 2 s pause | all delivered |

`pesan_dosen.txt` of that run had 19 posts.

## 5. Limits to remember

- You can only message someone who messaged the account within the last **24 hours**. No cold DMs.
- While the app is in **Development mode**, only accounts with a role on the app (here, Instagram Tester) can receive DMs. To message ordinary users the app must go Live, which needs Meta App Review for the messaging permission (advanced access), and often Business Verification.
- No published number marks the point where an account is flagged as spam; behavior counts (many identical messages, many recipients, reports). Documented API limits are far above what this uses.
- Error codes seen: `#10` / `2534022` "outside of allowed window" (see section 1 for causes ruled out; on the working route it appeared until the tester roles, webhook toggle and a fresh recipient DM were all in place), `#1` unknown error (missing permission), `401 Cannot parse access token` (a Facebook token sent to `graph.instagram.com`).

## 6. Reproduce from scratch, short version

1. Add `instagram_business_manage_messages` under Permissions and features.
2. Give `jogjaovershared` (sender) and the recipient the **Instagram Tester** role. Accept both invites inside Instagram.
3. API setup with Instagram login, Add account (`jogjaovershared`), Generate token, save as `IG_MESSAGING_TOKEN` in `keys.env`.
4. Turn the Webhook Subscription toggle on for `jogjaovershared`.
5. Recipient DMs `@jogjaovershared`.
6. `python kirim_dm.py --to <recipient IGSID> --text "test"`.

The token's lifetime was not checked in this session. If sends start failing with a token error, generate a new one the same way in step 3.

## 7. Optional: send after each run (added 2026-11-21)

`cek_ejaan.py` now calls `offer_dm()` at the end of a run.
- Needs `IG_MESSAGING_TOKEN` and `IG_DM_TO` (the recipient's IGSID) in `keys.env`.
- It asks `Send now? [y/N]` before sending; it never sends on its own.
- Any failure (window closed, token expired, no input) is printed and logged as code `DM`, and never breaks the finished run.
- Turn it off with `"dm_after_run": "off"` in `settings.json`. Leaving `IG_DM_TO` empty also disables it.
- Test status: syntax and the prompt were checked; a full end-to-end run with a send at the end was not run.

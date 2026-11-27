# Finance Report

Income from the **cek-ejaan-ig-v2** project (EYD V spelling check for Instagram post images).

| # | Client     | Amount (IDR) | Pcs | IDR / pc |
|---|------------|-------------:|----:|---------:|
| 1 | Rama Dugen |      105,000 | 115 |      913 |
| 2 | Dilla      |       30,000 |  30 |    1,000 |
| 3 | Alya       |      100,000 | 110 |      909 |
| 4 | Nopal      |       10,000 |  10 |    1,000 |
| 5 | Nora       |       20,000 |  20 |    1,000 |
|   | **Total**  |  **265,000** | **285** | **930** |

## Summary

- **Total income:** IDR 265,000
- **Costs:** IDR 0 (no paid API calls used)
- **Net profit:** IDR 265,000
- **Total pieces:** 285
- **Average rate:** ~IDR 930 per piece
- **Top client:** Rama Dugen (IDR 105,000 — 39.6% of income)
- Rama Dugen and Alya got bulk rates (~IDR 910/pc); the others paid IDR 1,000/pc.

Raw data: [income.csv](income.csv)

---

## Project Narrative (for CV)

### What I built

I built **Cek Ejaan IG**, a specialized AI tool that checks the text inside Instagram post images against **EYD V** (the official Indonesian spelling rules). It covers the whole job, from finding the accounts to sending the result:

1. **Account discovery:** AI suggests official Indonesian institution accounts, and the Instagram Graph API verifies them (30 accounts tracked).
2. **Image collection:** the tool fetches feed images through the Instagram API, or reads screenshots from a folder, and skips posts that were already checked (4,600+ images logged).
3. **AI spelling check:** a vision model (Gemini or Claude) reads the text in each image and checks it against a **92-rule EYD V rulebook** with worked examples. An optional second call double-checks the findings.
4. **Hallucination filter:** code keeps only findings that quote the real text and cite a real rule. It then runs its own checks: a headline vs. running-text capitalization test, italics, and removal of repeated header/footer text.
5. **Reports:** each run produces an HTML report with images, a Markdown report and a ready-to-send correction message, all in one shared format.
6. **Human review loop:** the reviewer ticks the findings to keep and types in any the AI missed. The script then rebuilds the message from the AI's untouched original, so running it again is always safe.
7. **Merging and delivery:** all runs merge into one deduplicated full report and one condensed report. Results can be sent as Instagram DMs, split to fit the 1,000-character limit.

It also includes per-call error codes and logs, a model comparison mode, and a manual mode that runs with **zero API cost**.

### Problems it solves

| # | Pain point | How the tool solves it |
|---|------------|------------------------|
| 1 | Instagram is made for leisure scrolling, not for systematic work. | Uses the Instagram Graph API directly, so nobody has to open the app to scroll. |
| 2 | There are so many posts that you don't know where to start, so you end up collecting them by hand. | The program does the brute-force collection: it verifies accounts, downloads feed images and skips the ones already checked. |
| 3 | Finding the posts that actually need corrections means reading every image. That's more screen time and a lot of mental fatigue. | A vision AI does the first pass. It can run through the API (Gemini/Claude) or in a local AI session (manual mode, no API cost). |
| 4 | Without caching, AI checking is expensive and hits rate limits quickly, even on the cheapest model (Haiku). | Prompt caching of the fixed rulebook, a result cache that never re-checks the same image, and a strict 92-rule EYD V rulebook so the model answers consistently. |
| 5 | Corrections have to be sent to the lecturer in a specific format. | Each run writes a ready-to-send message in that exact format. When the review is done, it can go out as an Instagram DM in one step. |

### Impact

- Takes the repetitive parts off people's hands: collecting posts, reading every image and formatting the corrections.
- People move from searching for errors to **reviewing and verifying** what the AI found. My rough estimate is that this cuts the time by about 80%; a client survey to measure it is planned.
- A practical example of **AI–human collaboration**: the AI does the repetitive detection, and the human makes the final call.

### Product–market fit

- Started as a hobby project with no plan to sell it, then got organic demand.
- **5 paying clients, 285 pieces delivered, IDR 265,000 income at zero cost (100% margin).**
- Repeat-scale orders: two clients ordered more than 100 pieces each.

### Conclusion

Built for fun, this project grew into a working product that people paid for. It made my system design and logical thinking stronger: breaking a messy manual task into a reliable pipeline, guarding against AI mistakes with code checks, and designing a review flow where humans and AI each do what they're best at.

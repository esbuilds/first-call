# Submission checklist

Every requirement from the live rules page and the overview's submission checklist, with where First Call meets it or what Eric still has to do. Both pages were fetched on 2026-11-26: https://relate.devpost.com/rules (headed "Updated Nov 24, 2026") and https://relate.devpost.com/ . Quotes are exact. Recheck both pages on Dec 7 before submitting.

Status: **met**, **Eric** (his to do), or **flag** (missing or needs a decision).

## Dates

| Requirement (quoted) | Status | Where |
|---|---|---|
| "The Contest runs from 6:00 PM PST on Wednesday, November 11, 2026 to 6:00 PM PST on Friday, December 11, 2026" | **Eric** | Plan: go public and submit Dec 7, freeze Dec 9 (HANDOFF). |
| "Entries must be submitted, and must have been started, within the Contest Period." | **met** | First commit `62d48a7`, 2026-11-12. |
| "Judging will take place from Saturday, December 12 to Wednesday, December 16, 2026. Winners will be announced on Thursday, December 17, 2026." | **Eric** | The repo, the page and the video link have to keep working through Dec 17. |

## Section 3: eligibility and the project

| Requirement (quoted) | Status | Where |
|---|---|---|
| "New projects only. The project must be started on or after Wednesday, November 11, 2026. Pre-existing projects will not be accepted. You may reuse your own earlier code or open-source libraries if you disclose them in your submission, and only work done during the Contest Period will be judged." | **met** | docs/sources.md "Prior research" and the Devpost draft's "AI use and earlier code" name the pre-contest spikes and say no code was copied. The overview says "New projects and extensions of existing ones are both welcome"; the rules are stricter, and First Call meets the stricter one. |
| "Original work. ... Third-party libraries, datasets, models, and assets are allowed if you have the right to use them and comply with their licenses." | **met** | docs/sources.md "Data sources and licenses"; vendored libraries keep their licenses (README "Sources and license"). |
| "Use of the Product. The project must make meaningful use of Relate, for example through the CLI, embedded use, WebAssembly, MCP, Bolt or HTTP, hybrid retrieval, or a connection to Neo4j or Aura." | **met** | README "How Relate is used": relate-wasm in the page, relate-db in the pipeline, the CLI, MCP, and Bolt (docs/relate.md "Explore the store with Relate" and "Open it in Neo4j's tools"). |
| "Public repository. The project must be posted as a public GitHub repository, tagged with the GitHub topic relate (required), and must remain public with that tag through the end of judging and the winner announcement." | **flag** | `esbuilds/first-call` is **private** today. The topic `relate` is already set (checked with `gh repo view` on 2026-11-26). Eric makes it public through the `publish` flow on Dec 7 and leaves it public through Dec 17. |
| "We also recommend adding the topic relate-neo4j-hackathon." | **met** | Already set, with `relate-hackathon`. |
| "We encourage you to include an open-source license, such as MIT or Apache-2.0, in your repository." | **met** | `LICENSE` (MIT); GitHub reads it as MIT. |
| "Team size and prizes. Entries may work as individuals or on a team of 1 to 4 participants." | **met** | Eric enters alone. |
| "AI-assisted development. You may use AI coding tools and models. You remain responsible for the result, including its originality and license compliance, and must describe any significant AI use in your submission." | **met** | README "AI use"; the Devpost draft's "AI use and earlier code" (the agent in the product, Claude Code in the build). |
| Section 2: age of majority, not in an embargoed region, not on a restricted-party list. | **Eric** | Eric confirms on Devpost. |

## Section 4: a complete submission

"A complete submission includes:"

| Requirement (quoted) | Status | Where |
|---|---|---|
| "A project title and description of what it does and why it is useful." | **met** | `DEVPOST-DRAFT-2026-11-26.md` (name, tagline, "What it does"). Copy it into Devpost. |
| "A link to the public GitHub repository described in Section 3, tagged with the topic relate." | **Eric** | https://github.com/esbuilds/first-call goes in the Devpost draft's "Links" once public (marked `[VERIFY` there). |
| "Setup instructions that let a judge install and run the project." | **met** | README "Setup and run" (the hosted page, or `make demo` from a clone), docs/relate.md "Explore the store with Relate", "Open it in Neo4j's tools", "Rebuild and test". |
| "A demo: a video of up to 2 minutes or a link to a working demo, plus screenshots if useful." | **flag** | The working demo is https://esbuilds.github.io/first-call/, which 404s until the repo is public and Pages deploys. The video isn't recorded yet (the dated shot list and script are `docs/video-checklist.md`). Screenshots: `docs/img/devpost/`. |
| "A statement of which Product capabilities, third-party tools, and AI tools the project uses." | **met** | Devpost draft "Built with" (Relate versions and surfaces, other tools, data) and "AI use and earlier code". |
| "If you submit a video, it must be your own work, including filming, editing, and graphic design. Music, images, and other third-party material in the video must be used with permission. The video must be accessible to judges without a login or payment." | **Eric** | Record it himself; no third-party music; upload as public or unlisted (not private) and open the link signed out. |
| "If your repository is missing the required relate topic tag, Neo4j may notify you and give you a reasonable period to a[dd it]" | **met** | Already tagged. |
| "A team submits one entry, through one team member who lists the other members." | **met** | One entry, Eric's. |

## The overview's "SUBMISSION CHECKLIST"

| Item (quoted) | Status | Where |
|---|---|---|
| "Project description: the use case, and what connects to what." | **met** | Devpost draft "What it does": a "What connects to what" paragraph and the mode line; README "How Relate is used" for the model. |
| "Public GitHub repo with a README on how to set up and use it." | **flag** | README is ready; the repo is private until Dec 7. |
| "GitHub topic tag "relate" added to your repo (required). Adding "relate-neo4j-hackathon" is recommended." | **met** | Both set. |
| "Persistent Relate store: a directory or single file judges can inspect." | **met** | `store/first-call.rl`, committed. Judges can query it from its raw URL with no clone (docs/relate.md "Open it in Neo4j's tools"). |
| Store size. The organizer (Ari Neo4j, Manager, [forum 45915](https://relate.devpost.com/forum_topics/45915-a-few-clarifications-on-judging-stores-and-running-entries), fetched 2026-11-27): "There's no hard limit, but judges need to load stores into memory locally, so please stay under 500 MB." | **met** | `store/first-call.rl` is 987,136 bytes (`ls -l`, 2026-11-27), about 1 MB, so no Git LFS or download step. Recheck after any `make store`. |
| "Working code (or the prompts you used) with Relate actually running." | **met** | The page runs relate-wasm in the tab; `make demo`; pytest and npm suites. |
| "Demo video, 1-2 minutes. A screen share or presentation is fine." | **flag** | Not recorded. Keep it under 2:00 (the rules say "up to 2 minutes"). |

## Section 5: judging (for reference)

| Criterion (quoted from the rules) | Where First Call answers it |
|---|---|
| "Relate and connected context (30 points): How effectively the project uses Relate's graph relationships to support its main use case. This includes how easily judges can follow the instructions, run the project, and explore it, with Relate working as described." | README "Where each criterion is answered"; the hosted page; `docs/pages-rehearsal.md`; docs/relate.md "Open it in Neo4j's tools". |
| "Functionality and completeness (25 points): How much of the project's core use case works." | Same README table. |
| "Usefulness (20 points)" | Same README table. |
| "Documentation and reproducibility (15 points): How clearly the README explains the project and how to try it." | Same README table; `tests/pipeline/test_oracle.py`. |
| "Creativity (10 points)" | Same README table. |

## Popular Choice voting

The Updates page has Devpost's post "Public voting is now open": "It's your turn to pick the Popular Choice award winner! Browse 'Relate by Neo4j Hackathon' submission gallery, click on your favorite, and vote." (https://relate.devpost.com/updates, fetched 2026-11-27). Votes come from the gallery, so they only start once First Call is submitted. The rules (fetched 2026-11-27) never mention voting: section 6 says "There are three prizes, one for each winning entry," and section 5 says "All decisions about the Contest, including winner selection, are made by Neo4j and are final." So the vote doesn't decide a prize. Sharing the Devpost link is fine; the same post says not to tamper with the vote or compensate voters.

## Section 8: brand

The rules' change note says "Section 8 now links to the Neo4j brand guidelines and states that the Relate logo and mascot may not be modified." **met**: neither the page nor the README uses the Relate logo or mascot (grep of `web/` outside `vendor/` and of `README.md` for "logo" and "mascot", 2026-11-26). If the video or Devpost thumbnail uses either, use it unmodified.

## Still to do on publish day (Eric)

1. Settings > Pages > Source: "GitHub Actions", before the first push of `publish` to GitHub's main (`docs/pages-rehearsal.md`).
2. Make `esbuilds/first-call` public; then check the required `relate` topic is still on it (`gh repo view esbuilds/first-call --json repositoryTopics`). It was set on 2026-11-26 while private; recheck once public.
3. (Done 2026-12-07: public commit 0db7edd, same store blob as local main.) Fill in `PUBLISH_COMMIT` and `PUBLISH_SHA256` in docs/relate.md "Open it in Neo4j's tools", and `PUBLISH_COMMIT` in docs/neo4j.md's no-clone `relate serve --load` line ("Your own Neo4j in the any-graph page"). The commit is the one on GitHub's main (the squashed `publish` branch), not the local main sha. Then run `python3 tools/check_neo4j_tools.py`, and try the docs/neo4j.md line once: Copy in on the hosted anygraph.html in Chrome, allowing the local-network prompt.
4. Open https://esbuilds.github.io/first-call/?tour=1 in a clean browser at desktop width and on a phone.
5. Record and upload the video (under 2:00, public or unlisted), and put its URL in the Devpost draft.
6. Update the test counts in the Devpost draft's "For judges" row (it says 171 pytest and 164 Node; both have grown since B's merge) and clear every `[VERIFY` in the draft.
7. Recheck the rules and overview pages for changes since 2026-11-26.
8. Once public: Settings > General > Social preview, upload `docs/img/link-card.png` (1200 x 630, drawn by `tools/link_card.py`; the page's `og:image` serves the same file from Pages). Then paste https://esbuilds.github.io/first-call/ into a Slack DM and a LinkedIn post box and check the card unfurls (10 named in the notice, 77 on the call list, 1,322,885 people served). `og:image` is an absolute URL, so nothing can check the unfurl before the site is live.

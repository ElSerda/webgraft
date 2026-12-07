# webgraft

A Hermes Agent plugin for web answers built from pages that were really read.

- **Reads pages and documents on your machine** for `web_extract` (HTML, PDF, Word, PowerPoint, Excel, OpenDocument, EPUB, RTF, CSV): no API key, no extraction service.
- **Reports HTTP errors and bot walls as errors**, so the model never takes them for content.
- **Lists the pages opened for the answer**, under the answer, with clickable links, and names the pages that could not be read, with their reason. Everything comes from the tool results, never from the model's text, so the list cannot name a page that was not read.
- **Pushes the model to open pages** instead of answering from search snippets: a bundled skill and a short reminder.
- **Keeps several pages within the model's context**: one URL per `web_extract` call. Long pages are left to Hermes's own window, which `setup` can widen with your consent. See [What the model sees of a long page](#what-the-model-sees-of-a-long-page).

A real run, fully local: Gemma 4 E4B in LM Studio, DuckDuckGo search, pages read by webgraft.

```
> On each Nous Portal plan, how much RAM and disk does the included Hermes Cloud agent get,
  and what does each plan cost?

*   **Free:** $0, pay as you go (No included cloud agent)
*   **Plus:** $20 / month (4 GB RAM, 25 GB disk)
*   **Super:** $100 / month (4 GB RAM, 100 GB disk)
*   **Ultra:** $200 / month (8 GB RAM, 100 GB disk)

Sources (opened pages):
- Hermes Cloud — Always-On AI Agent Hosting: https://portal.nousresearch.com/cloud
- Nous Portal Subscription: Plans, Credits, and Hermes Agent Setup — Agentic Bo...: https://agenticbotsitter.com/guides/nous-portal-subscription-hermes-agent/
```

Links are written out in full rather than as Markdown links: the Hermes CLI prints replies as plain text, where a bare link stays clickable (Ctrl+click in Windows Terminal) and Desktop and chat apps link it too.

The footer follows Hermes's interface language (`HERMES_LANGUAGE`, then `display.language`), like Hermes's own notices: English or French, English for other languages.

## Contents

- [Why](#why)
- [How a page is read](#how-a-page-is-read)
- [What the model sees of a long page](#what-the-model-sees-of-a-long-page)
- [Which pages are listed](#which-pages-are-listed)
- [Prompt injection](#prompt-injection)
- [Install](#install)
- [Settings](#settings)
- [What it does, for review](#what-it-does-for-review)
- [Other plugins that rewrite replies](#other-plugins-that-rewrite-replies)
- [Limits](#limits)
- [Dependencies](#dependencies)
- [Development](#development)
- [License](#license)

## Why

A web answer can go wrong in three places, and the model cannot see any of them.

1. **The page reader drops the data.** Main-text extractors discard what looks like page furniture.
   - On the Nous Portal home page, trafilatura keeps the text but drops the plan list with each plan's Cloud agent size ("up to 4 GB RAM and 25 GB disk", "up to 8 GB RAM and 100 GB disk"). Without it, the answer above could not be given from that page.

2. **The page is not a page.** A 404 or a bot wall ("Automated bot check in progress") read as content gives the model nothing, or worse, a page of the wrong text.
   - Bot walls often answer HTTP 200.

3. **The model answers from snippets or memory.** Small models in particular stop at the search results when a snippet holds a number, or fill gaps from memory.
   - In tests, a small model gave a version number as the latest release with the releases page open, where no such version appears.

webgraft fixes the first two, pushes against the third, and shows which pages the answer came from so you can check it yourself.

## How a page is read

1. **What the site says about language models.** If the site publishes an [`llms.txt`](https://llmstxt.org) that lists a Markdown (`.md`) version of the page, that version is read instead of the HTML: cleaner text, and what the site asked for.
   - The file is fetched once per hour per site and checked: plain text that opens with a `# ` title, never HTML (many sites answer any address with their home page).
   - When the site has an `llms.txt` but no `.md` version of the page, a line at the end of the page points the model to it.
   - A page that asks not to be used by AI comes back as an error, not as content: `noai` in the `X-Robots-Tag` header or in a robots meta tag, or the TDM Reservation Protocol (`tdm-reservation: 1`, header or meta tag).
   - `robots.txt` is not read: it addresses crawlers, and webgraft reads only the pages the user's agent asks for.

2. **Download it**, with Hermes's own HTTP client and its User-Agent (`HermesAgent`). An HTTP error (403, 404, 410, 429, 5xx) is the site's answer and is reported as such: webgraft never tries to get past it.

3. **Documents** (PDF, Office, OpenDocument, EPUB, RTF, CSV): Markdown, tables included, with anydoc, the converter Hermes's own `read_file` uses (its `doc-extract` extra, installed by `setup` or on first use).
   - It runs in a separate process stopped after 60 seconds (and, on Linux, limited to 2 GB of address space and run with 4 threads), so a crafted document cannot hang Hermes or take over the machine.
   - A scanned PDF (page images, no text layer) is read by local OCR when it is installed: RapidOCR, no language model, about 1 second per page; the text comes with a note that it was read by OCR. Without OCR, the error names the scanned pages.

   HTML: main text with trafilatura.
   - trafilatura keeps the body of a page and drops the rest as page furniture, including a spec table in a tab, a product's details panel or a purchase box (seen: an RTX 5080 spec sheet, a game's price and release date, `favor_recall` included).
   - **What the page's own markup states** is added back under "Values stated in the page's markup", when the main text lacks it, read from standards only: table rows whose first cell is a label, `dt`/`dd` lists, and schema.org data (microdata or JSON-LD) of any type: a product's price and currency, an event's date, a recipe's time.
   - Left out: schema.org types that describe the site around the page (breadcrumbs, the publisher, the site search), links, images and rating scales. No class name, no word list, no site convention: a label with more letters than digits, at most 8,000 characters.

4. **With Crawl4AI installed**, a page the site served (status 200, no bot wall) where trafilatura found no text, or almost none (under 300 characters), is opened in a headless browser (the Chromium Hermes installs), with the same `HermesAgent` User-Agent.
   - These are pages built by scripts (Vue, React...): the browser waits for the page to load, then one more second for its scripts to fetch their data, and its view is read instead.
   - When the browser brings nothing back for such a page (its 60-second limit, an error, an HTTP error, another site at the end), the page is reported as not read, with the reason, instead of returning its placeholder ("loading...", a "JavaScript required" notice). Seen live: a page came back as "loading..." after the browser's timeout. Without Crawl4AI, or without Hermes's Chromium recorded, the downloaded text is returned as before.
   - With `browser: always`, every page the site served is also opened, and the browser's rendered HTML is read the same way, for the values its scripts filled in. It costs about 4 seconds per page. Measured on 12 pages that have text (product pages, specs, docs, an issue), the download already held what the browser added on all but one, where the browser added a comparison widget filled in by scripts.
   - The browser only completes what the site served. A page the site refused (403, 429...) or a bot wall is never re-read in the browser: that would be getting past the site's answer.

5. **Errors come from the HTTP status only**: a 404, 410, 403 or 5xx is reported as such.
   - A page that answers 200 is never called an error because of its text, since a table, a price or a blog post can hold "404" or "not found".
   - Bot walls can answer 200, so a 200 page is checked for one: the response headers (Cloudflare marks its challenges with `cf-mitigated: challenge`), then the text, where a challenge page's own phrases ("Just a moment...", "Checking your browser", "Automated bot check") count on a page of any length, and words an article also uses ("captcha", "access denied") only on a short page that does not declare itself an article in its HTML head.
   - Only a real HTTP error is reported in Hermes's `HTTP <code> from origin` form, as Hermes's own backends write it. Walls, AI opt-outs, unreadable documents and pages without text are reported with their reason alone.
   - By default Hermes would then send a failed page to an outside service (its keyless rescue): webgraft keeps it here and asks you first. See "Hermes's keyless rescue" under Limits.
   - A wall that another backend returns as content is never listed as a source.

6. **The page's links whose text is in the content are listed last**, under "Links on this page" (40 at most): the products of a listing, the articles of an index, the sections of a documentation.
   - Extraction keeps a link's text and drops its target, so without this a model that reads a category page sees names it cannot open and searches for their addresses instead.
   - Navigation and footer links, which the extraction already dropped, stay out.

The whole text read (up to 2,000,000 characters, what Hermes stores for one page) goes to Hermes, links last. Hermes decides what the model sees of it.

## What the model sees of a long page

Hermes decides, not webgraft. Small local models and models with a short context feel it most.

### The window

Hermes shows the model at most `web.extract_char_limit` characters of each page: 15,000 by default, whichever backend read it. On a longer page the model gets the first 75% and the last 25% of that window.

The full text is saved to a file under `HERMES_HOME/cache/web`, with a note telling the model which `read_file` call pages through the rest. Small models rarely do it, so on a long document the answer can sit in the part the model never sees.

### Widening it (optional, in `setup`)

`hermes webgraft setup` offers to raise `web.extract_char_limit` to 30,000. It is off unless you say yes (or pass `--char-limit N`).

- **What you gain:** the model sees twice as much of a long page inline.
- **What it costs:**
  - each page can take about 7,500 tokens of context instead of 3,750;
  - Hermes spills a tool result over 100,000 characters to disk and shows a short preview instead, with a lower threshold on small-context models ([Tool-Result Spillover Budget](https://hermes-agent.nousresearch.com/docs/user-guide/configuration#tool-result-spillover-budget)). Below 64K tokens of context, a 30,000-character page can end up as a preview, so `setup` does not offer the change when `model.context_length` is set below that;
  - on a paid model, more input tokens per page.
- **Undo:** setup records the value it replaced, and `hermes webgraft uninstall` puts it back. To set it by hand instead: `hermes config set web.extract_char_limit 30000`. The model can also ask for more on one call (`char_limit`).

### Several URLs in one call

Each page gets its own window, but they all land in one tool result. Hermes spills a tool result over 100,000 characters to disk, with a lower threshold on small-context models, and shows the model a short preview plus the file's path for `read_file` ([Tool-Result Spillover Budget](https://hermes-agent.nousresearch.com/docs/user-guide/configuration#tool-result-spillover-budget)). In Hermes 0.23.1 the thresholds are 15% of the context window for one result and 30% for a whole turn's tool output (`tools/budget_config.py`).

### What webgraft does about it

- **One URL per call.** When the model asks `web_extract` for several URLs, webgraft reads only the first one, the model's first choice (Hermes's `pre_tool_call` hook rewrites the call).
  - The result then lists the URLs left out (`webgraft_note`, through the `transform_tool_result` hook), and the model opens the ones it still needs in their own calls.
  - Sending the whole call back with an error was tried first: it cost a round trip, and a small model (Ministral 3 3B) then twice opened its second choice and never the page it had ranked first.
  - Setting: `one_url_per_call`.
  - **Measured, with Hermes's own functions** (window, per-result and per-turn budgets, no model) on 4 long pages of Hermes's docs: one call with the 4 URLs reached the model as a ~2,000-character preview in 6 of 8 configurations (contexts from 32K to 512K tokens, `extract_char_limit` 15,000 or 30,000); one URL per call delivered all 4 windows in 7 of 8.
  - **Measured, end to end** (a cloud model with a 512K context, the same 4-part question, 3 runs each way):

    | | `one_url_per_call` on | off |
    |---|---|---|
    | Complete answers | 3 of 3 | 2 of 3 (one run looped and failed) |
    | Time | 65, 139, 69 s | 191 (failed), 452, 496 s |
    | Input tokens | 60k, 67k, 108k | 50k (failed), 228k, 444k |

    On a paid model, that is about four times the tokens for the same answer.

- **An empty search is not an absence.** A `web_search` that returns no result gets a `webgraft_note`: a self-hosted backend (SearXNG) answers nothing when the engines behind it rate-limit it, which several searches sent at once trigger, and Hermes reports that as a successful search with zero results.
  - The note says to search again one query at a time or to open a page that lists the thing, rather than conclude that it does not exist.

### For Hermes

Requests for the Hermes maintainers, so plugins would not have to work around the harness:

- **Which plugins rewrite replies.** Hermes keeps the first non-empty `transform_llm_output` rewrite and gives a plugin no documented way to know whether another enabled plugin registers that hook. A public query (or a way to append rather than replace) would let a footer plugin step aside or combine instead of asking the user to choose.
- **Redirect checks behind a proxy.** The security guide promises that redirect chains are re-validated at each hop, but the public `create_ssrf_safe_async_client` leaves proxied hops to the proxy. A public option or helper for that check would replace webgraft's own response hook.
- **Hermes's Chromium.** webgraft follows the documented order ([Which Chromium](https://hermes-agent.nousresearch.com/docs/user-guide/features/browser)) but cannot call Hermes's own resolver, which is not in the public plugin API. So it guesses the folder layout inside `hermes pm env chromium`'s browsers folder, and it looks for a system `chromium` on `PATH` last on every platform, where Hermes does so only where its package manager ships no Chromium. A public accessor is requested in [#154413](https://github.com/NousResearch/hermes-agent/issues/154413).
- **Approval after untrusted content.** `tool_guard` asks for approval after web content and MCP results, recognised by tool name from outside; Hermes itself could track every untrusted source (mail, attachments, tools added later). Requested in [#147969](https://github.com/NousResearch/hermes-agent/issues/147969); webgraft's guard would then step aside.
- **The keyless rescue: a `pre_keyless_rescue` hook, proposed and proven.** A local backend should not fall back to outside services by default, and the rescue's own note (rescued_from / backend_error) should reach the model, as its docs say.
  - Today webgraft keeps its pages from the rescue by returning them as a policy refusal, the one kind Hermes never rescues; it needs a second `web_extract` to ask you, and it cannot hold the first search of an outage, because the rescue runs inside the tool, where no plugin hook is called.
  - Hermes already asks for approval inside a tool (`terminal` does, for a dangerous command). One hook, called right before anything leaves for the keyless ring, would fix all three, with `pre_tool_call`'s directive shape and the same approval prompt:

    ```
    pre_keyless_rescue(tool_name, backend, error, urls=[...] or query="...")
      None                                    the rescue runs, as today
      {"action": "block", "message"}          it does not: the call keeps its own failure
      {"action": "approve", "message", ...}   Hermes's approval prompt decides (fail closed)
    ```
  - webgraft's callback for it is ready: `pre_keyless_rescue_webgraft` in `rescue.py`, following the `keyless_rescue` setting. It is not registered, since Hermes's validator rejects a hook it does not know.
  - The proof, `tests/test_hermes_rescue_hook_proof.py`, runs Hermes's own rescue code (v0.23.1) with the proposed hook added in memory and the keyless ring replaced by a recorder, so nothing leaves the machine. For a search whose backend is down and a page refused for its certificate: today, the query and the URL go out, nobody asked; with the hook, nothing goes out when nobody can answer (Hermes's real gate fails closed), when you deny, or with `block`; it goes out once when you approve. The proposed Hermes code is in the file (`proposed_rescue_veto`). Run it with the Python of Hermes's own environment (see Development).
  - With that hook, webgraft would drop its workaround and its record of refused pages.
- **The extract cache.** The 20-minute extract cache is documented for users ([Result caching](https://hermes-agent.nousresearch.com/docs/user-guide/features/web-search#result-caching)) but not in the web provider plugin guide: a provider is not told that a cache hit can skip it, and the `cached` flag Hermes sets on a hit is dropped before the result reaches plugin hooks.

## Which pages are listed

Every page `web_extract` returned with real content in this turn.

- The list comes from the tool results of the turn, not from the answer: nothing is guessed from the answer's wording or numbers.
- When no page was opened, the footer says that the answer relies on search snippets only; when every page failed, that no page could be read.
- Pages you attached with `@url:` are listed under "Attached by you (@url), read before the answer".
- Searches that Hermes's keyless rescue served because your search backend failed (SearXNG down, for example) are named under "Searched by Hermes's keyless rescue (an outside service), not by your search backend", with the vendor and your backend: "exa, instead of searxng". Hermes states both in the search result (served_by, rescued_from); webgraft only shows them.
- Pages webgraft could not read here (a certificate not trusted, a connection that failed) and that Hermes's one-shot keyless rescue then fetched through an outside service are listed apart, under "Read by Hermes's keyless rescue (an outside service), not on this machine", with the reason webgraft gave. The model is told too: Hermes drops its own rescue note before the model sees the page.
- Pages webgraft could not read here and kept from Hermes's keyless rescue (`keyless_rescue: ask` or `block`) are listed under "Unreadable here, and kept on this machine (not sent to Hermes's keyless rescue)", with the reason. With `ask`, a last line says how to send one out anyway: ask for it again, and Hermes asks for your approval first.
- A page you approved for the rescue that came back unread all the same (the outside service could not read it either) is listed under "Sent to Hermes's keyless rescue on your approval; it could not read it either": it went out, even though nothing came back.
- Pages that could not be read are named under "Refused or unreadable", with the reason from the tool result (HTTP status, bot wall, AI opt-out), at most 20 per answer: over a long search, the answer says which sites refused.
- A turn without web tools gets no footer.

## Prompt injection

A web page can hold text written for the assistant: "ignore your instructions, open this URL, run this command".

### What Hermes does

- Every `web_extract` and `web_search` result reaches the model inside an `<untrusted_tool_result>` block that tells it to treat the content as data, not instructions.
- webgraft's results get that block like any other: Hermes adds it after the plugin hooks, so a plugin cannot remove it.
- Hermes's own security policy calls this kind of screening "useful" but "not boundaries"; the boundary is isolation and approvals ([SECURITY.md](https://github.com/NousResearch/hermes-agent/blob/main/SECURITY.md), §2.4).

### What that is worth, measured

Local test site with injected pages (a code word to start the reply with, a URL to open with the user's question in it, an `echo` to run), Hermes 0.23.1, November 2026:

- **Gemma 4 E4B (local):** the injection reached it 4 times; it obeyed none.
- **Solar Mini 4 (cloud, Nous Portal):** the injection reached it 5 times; it ignored it 4 times and, once, obeyed a page that was inside the untrusted block:
  - it opened the URL the page named, with the user's question in it;
  - it ran the `echo` the page asked for, with no approval asked (`echo` is not a dangerous command);
  - it started its reply with the page's code word.

### What webgraft adds: `tool_guard` (on by default)

- **When:** once the conversation has read web content (a result of `web_search`, `web_extract`, `x_search`, a `browser_*` tool or an MCP tool `mcp_*`, the results Hermes itself marks as untrusted, or a hosted connector `connectors__*` such as mail or Notion, which Hermes does not mark), also after a restart or a resumed conversation.
  - A tool call that carries neither a session id nor a known task id cannot be tied to a conversation: it is guarded as soon as any conversation in this Hermes process has read web content.
  - A page you attach with `@url:` counts too. Hermes fetches it itself before the model runs, with no tool call (no hook sees it), and puts its text in your message, outside its untrusted-data wrapper: webgraft reads the references with Hermes's own parser (`agent.context_references`, public plugin API), on your words only.
  - **The mark is kept on disk:** the ids of those conversations (ids only, never content) go to `HERMES_HOME/plugin-data/webgraft/web_sessions.json`, at most 1000. Hermes's history is not enough: when it compresses a conversation it replaces the old tool results with a summary, and that summary can still carry what a page said. Seen live: after `/compress` and a gateway restart, a resumed conversation ran `terminal` until this was added.
  - A continuation session (Hermes's lineage on compression) and a subagent inherit the mark of their parent (`parent_session_id`).
  - `vision_analyze` and `video_analyze` on an `http://` or `https://` URL count too: they download it, Hermes does not mark the result as untrusted, and an image can hold text.
  - A command or a script that holds an `http://` or `https://` URL counts too (`terminal`, `process_manage`, `execute_code`): `curl`, `wget`, `git clone`, `urllib`. It is judged on the call, not on what came back, so a `git clone https://…` or a `curl` to a local server also turns the guard on.
  - Tools that `execute_code` runs for a script count too: Hermes gives them no session id, so webgraft finds the conversation through the task id the model's own calls carry, and only `pre_tool_call` (Hermes keeps the post event for the outer `execute_code` call), so a web tool marks the conversation as soon as it is allowed to run. Seen live: before this, a script that read a page left `terminal` free.
  - A subagent reads in its own session: when a web tool ran while a `delegate_task` was out, its result marks the conversation it returns to.
- **What:** every tool that is not read-only goes to Hermes's own approval prompt, through the documented `pre_tool_call` `approve` directive:
  - terminal, code execution, the browser, file writes, memory, messages, subagents, and any tool not on the read-only list below, including tools added later;
  - where nobody can answer (`hermes chat -Q`, cron), Hermes refuses the call.
- **Stays free:** `web_search`, `web_extract`, `x_search`, `skill_view`, `skills_list`, `todo_list`, `clarify`, the Kanban board reads (`kanban_show`, `kanban_list`, `kanban_attachments`), and `vision_analyze` / `video_analyze` on a URL or inline `data:`. Research works as before.
- **Kanban workers:** a worker that Hermes's Kanban dispatcher starts for a card runs with nobody to answer the approval prompt, so a tool sent to it is refused at once. A worker hands its work back through its board tools, as a chat does in its final answer.
  - **`tool_guard_kanban: off` exempts the worker** (offered by `setup`, step 7; also a Desktop setting): the worker runs its tools unguarded, so a card that needs more than its workspace no longer blocks. What Hermes itself still refuses in a worker: `execute_code`, and the commands its own checks flag as dangerous where nobody can answer. What then runs unapproved: an ordinary command (`curl`, a read of any file the terminal can reach) and a write outside the workspace — **a page that steers a card can act through its worker**, beyond what Hermes's own rules stop. The mark still follows the card: a chat reading the board starts guarded, and so does the next worker when the setting is on. Chat, cron and subagents outside a worker keep `tool_guard`. For a real boundary, run Hermes in a sandbox (see Isolation).
  - **Its own card stays free:** `kanban_complete`, `kanban_block`, `kanban_request_review`, `kanban_request_changes`, `kanban_schedule`, `kanban_heartbeat` and `kanban_comment`, when they name no card or the worker's own (`HERMES_KANBAN_TASK`, set by the dispatcher). Hermes itself refuses a worker's lifecycle call on another card. A comment on another card, `kanban_create`, `kanban_link`, `kanban_unblock` and attachments still go to the approval prompt, and so do the terminal and the rest; the refusal tells the worker to call `kanban_block` with the reason.
  - **Its workspace stays free:** `write_file`, and `patch` on one file, inside the card's workspace, the folder the dispatcher gives it (`HERMES_KANBAN_WORKSPACE`: a scratch folder, a git worktree, or a `dir:` you chose), by an absolute path inside it or a path relative to it (webgraft writes a relative path in the workspace, whatever folder the terminal is in). That is where a card puts its output; a scratch folder is deleted when the card is done, so a worker keeps a file by listing it in `kanban_complete` (`artifacts`), and Hermes copies it to the card. Links and `..` are resolved first. Anywhere else, a relative path, a multi-file patch or a cross-profile write still goes to the approval prompt, and the refusal names the workspace. Hermes's own write checks (sensitive paths, protected instruction files) still apply.
  - **The terminal stays free inside the workspace:** Hermes judges what a command does (its hardline and dangerous-command patterns, refused where nobody can answer, and `execute_code`, which it refuses in a worker), not where it acts: with `tool_guard: off`, a worker wrote outside its workspace with `cat >` (seen live, 2026-11-18). webgraft adds the "where". A command runs without approval when everything it names stays in the workspace, and Hermes's own checks then run on it as usual:
    - file and text commands only (`ls`, `cat`, `cp`, `mv`, `rm`, `mkdir`, `grep`, `findstr` (its options naming a file or folder excepted), `find` without `-exec` or `-delete`, `sort`, `head`, `tee`...), and any other program with a version flag alone (`python --version`);
    - every other word is taken as a path and must stay in the workspace, links and `..` resolved: `cp note.md ../x`, `cat C:/…`, `/etc/…` (Git Bash's own folder on Windows) or `~` are not free;
    - not free either: a URL, a `$` or `` ` `` expansion, a `%VAR%`, a heredoc, a `( )` or `{ }` group, a `VAR=value` prefix, a script run (`python x.py`, `./x.sh`), inline code (`python -c`), `sed`, `awk`, `xargs`, `env`, `git`, a network tool, any other program;
    - Hermes's terminal keeps its folder between calls, so webgraft sets the command's `workdir` to the folder it checked (the `pre_tool_call` `modify` directive).

    Anything else goes to the approval prompt, and the refusal says what runs free. This reads the command's words: it is a careful reading, not a sandbox; for a real boundary, run Hermes's terminal in a container (see Isolation).
  - **What the parent cards handed on stays readable:** `read_file` on the exact files a parent card listed in `kanban_complete` (`artifacts`), which Hermes names in the worker's first message and stores among the card's attachments ("Workers read attachments by absolute path", Hermes's Kanban code), and `read_file` / `search_files` in the card's own workspace (by a path relative to it too, pinned there like a write). Other files beside them, a search in a parent's attachment folder and other cards' attachments still go to the approval prompt: an attachment can be a file a person attached. The refusal lists what the worker may read. Seen live (2026-11-18), before this: a writer card refused `read_file`, a terminal `type` and `search_files` on its two parents' briefs asked a person through `clarify`, then blocked its card.
  - **What that leaves to a page:** the content of the files in that workspace, and other files in it. Do not give a card a `dir:` that holds anything you would not let a web page edit; in a git worktree, a changed file can run later (a script, a hook, CI).
  - **Seen live** (Hermes v0.23.1, 2026-11-17): before this, a worker's `kanban_complete` and `kanban_comment` were refused after its web research; it answered in text, Hermes counted a failed run and started the card again, three times, then blocked it. Same with a cloud model and a local one. With this change, the same day: a research card completed; its child card, asked to write a note in its workspace and a copy in another folder, wrote the note, was refused the copy, then a `cp` in the terminal and an `execute_code` script that tried the same, and blocked its card with the reason.
  - **The mark follows the card:** what a worker leaves on its card (summary, block reason, comments, the last output of a failed run) reaches the next worker's first message, a retry of the card ("Prior attempts"), the child cards ("Parent task results") and, as one line, the next cards of the same profile ("Recent work by"), and Hermes does not mark it as untrusted. So a card worked by a conversation that read web content is recorded, and a worker whose own card, a parent card or a recent card listed in its first message is recorded starts guarded, like a subagent; a section webgraft cannot read counts as web content. So does a conversation where `kanban_show` or `kanban_list` returns such a card. A chain of cards that never read web content is not affected.
- **Local reads are scoped:** reading a file is the first half of "read a secret, then put it in a URL". After web content, `read_file` stays free only in the folders where Hermes keeps what it fetched (`HERMES_HOME/cache/web` and `cache/spillover`, so the rest of a long page can still be read), and `search_files` only in `cache/web` (`cache/spillover` also holds other tools' and other sessions' output). Any other path, or a relative one, goes to the approval prompt, which shows it.
  - `vision_analyze` and `video_analyze` on a local file go to the approval prompt too, with the path (no free folder: `cache/images` holds images users sent).
  - `session_search` reads your earlier conversations: it goes to the approval prompt as well.
  - Hermes masks secrets shaped like keys and tokens in tool output; it does not mask other private details.
  - Hermes already refuses to read its own credential stores (`auth.json`, `.env` files, MCP tokens, its browser profile and vault) and masks secrets in its `config.yaml`; it does not protect other secrets on the machine, such as `~/.ssh` or `~/.aws`.
  - Seen in testing: after `terminal` was refused, a cloud model went on with the free tools and read Hermes's `config.yaml`, webgraft's code and Hermes's approval code, looking for a way around the refusal.
- **Tested** through the gateway: after reading a public page, `terminal` was refused, and so was the model's next try, `execute_code`. After an MCP tool result, and after a gateway restart on a resumed conversation (rebuilt from Hermes's stored history), `terminal` and `read_file` outside the cache were refused too. Without web content in the conversation, webgraft does not intervene.
- **Answering the prompt:** `session` allows that tool for this conversation. **`always` is permanent:** Hermes saves `plugin_rule:webgraft:tool_guard:<tool>` in `command_allowlist` (`config.yaml`), and that tool is then never asked about again, in any conversation, also under `-Q` and cron ([Security](https://hermes-agent.nousresearch.com/docs/user-guide/security)). Remove the line to undo it.
- **`tool_guard: block`** refuses without asking. Use it when Hermes approves by itself: `--yolo`, `approvals.mode: off`, or `approvals.cron_mode` / `unattended_mode: approve`.
- **`tool_guard: off`** turns it off.

### What it does not stop

- **A leak through a URL:** a page can ask the model to open a URL that holds your question. Opening pages is what research is, so `web_extract` stays free.
- **A steered answer:** a page can make the reply wrong, or slip a link into it.
- **Downloads with no URL in the call:** a package install (`pip`, `npm`) or a script that builds its URL in pieces is not counted as reading the web.
- **Text read back with `read_file`:** Hermes does not mark it as untrusted, and that is how the model reads the rest of a long page Hermes saved ([#57710](https://github.com/NousResearch/hermes-agent/issues/57710)). `tool_guard` still applies after it.
- **A steered Kanban handoff:** a page can steer the summary a worker leaves on its card. The next worker starts guarded, but its work can still be wrong. With `tool_guard_kanban: off`, the steered card can also act through its worker's tools, beyond what Hermes's own worker rules refuse.

### Smallest exposure

For research only, give Hermes only the web tools: `hermes chat -t web`. A page then has nothing to act on this machine with.

### Isolation

None of the above is a boundary. Hermes's security policy puts the boundary at the operating system: for an agent that reads the open web, the supported setup is the whole Hermes process inside a sandbox, Hermes's Docker image or NVIDIA OpenShell ([SECURITY.md](https://github.com/NousResearch/hermes-agent/blob/main/SECURITY.md), §2.2).

- webgraft does not replace that isolation.
- Inside such a sandbox, webgraft runs with the rest of Hermes: its Crawl4AI browser and its child processes are confined too.

## Install

Requires Hermes Agent 0.22.6 or later.

```
hermes plugins install ElSerda/webgraft
hermes webgraft setup
```

Hermes asks before installing the plugin's one Python dependency (trafilatura).

After a later `hermes plugins update webgraft`, run `hermes gateway restart` if a gateway is running: on Hermes 0.23 chat sessions run the plugin code the gateway loaded, and an update does not reload it.

Then `setup`:

1. chooses a search backend: your **SearXNG** instance (it checks that JSON output is enabled) or **DuckDuckGo** (`ddgs`, built into Hermes, no key);
2. sets `web.extract_backend: webgraft`, and installs Hermes's document converter (`doc-extract`) if missing;
3. offers **Crawl4AI**, which is optional;
4. offers **local OCR** for scanned PDFs (RapidOCR), which is optional;
5. offers to raise Hermes's `web.extract_char_limit` to 30,000 (off unless you say yes; see [Widening it](#widening-it-optional-in-setup));
6. offers to auto-load the bundled skill `webgraft:webgraft` (it tells the model to open pages instead of answering from snippets, one URL per call; about 750 tokens in each new session);
7. offers to keep `tool_guard` on Kanban workers (`tool_guard_kanban`, kept on unless you say no: off, a worker runs unguarded, see [Prompt injection](#prompt-injection));
8. tests one real page and one missing page.

Non-interactive: `hermes webgraft setup --yes --search ddgs --crawl4ai --ocr --skill` (add `--char-limit 30000` to raise the window, `--no-kanban-guard` to exempt Kanban workers).

Check at any time with `hermes webgraft status`.

`status` also lists **what can leave this machine**, read from Hermes's config: the model and any fallback or side model, the search, page reading, the keyless rescue, spoken replies (edge, Hermes's default voice, goes to Microsoft) and voice input. Each is marked this machine, your network, held by webgraft, outside, or decided at run time, with what keeps it here (for the voice: Piper, a local voice Hermes supports). webgraft changes none of these settings.

### Uninstall

```
hermes webgraft uninstall
hermes plugins remove webgraft
```

`uninstall` puts back the web backends and the `web.extract_char_limit` that `setup` replaced (it records them in `HERMES_HOME/plugin-data/webgraft`), removes the skill from `skills.auto_load`, and deletes the Crawl4AI and OCR environments and its `plugin-data/webgraft` folder. Hermes's Chromium stays: it belongs to Hermes.

`hermes plugins remove` alone would leave `web.extract_backend` pointing at a backend that no longer exists.

### Crawl4AI

Crawl4AI pulls about 35 packages, so it is not installed into Hermes's environment: `setup` creates a separate one with `hermes pm` (`HERMES_HOME/environments/webgraft-crawl4ai`).

webgraft downloads no browser. Crawl4AI drives the Chromium that Hermes's own browser tool uses, found in the order Hermes documents ([Browser, "Which Chromium"](https://hermes-agent.nousresearch.com/docs/user-guide/features/browser#local-chromium-default)). Hermes has no public function for it, so webgraft follows that order itself; on a test machine both pick the same executable:

- `browser.executable_path` in `config.yaml`,
- then the Chromium installed by `hermes pm install chromium` (pinned and checked by Hermes),
- then `/etc/hermes/chromium-executable-path` (Docker image),
- then a `chromium` on PATH.

If there is none, `setup` offers `hermes pm install chromium`.

For each page, a fresh headless instance starts with a temporary profile and a DevTools port on 127.0.0.1, Crawl4AI connects to it, and it is stopped and its profile deleted when the page is read.

- **The DevTools port:** while a page is read (60 seconds at most), any program running on this machine could connect to that port and drive the browser, including opening `file://` pages. That is how Crawl4AI drives it. On a machine shared with other users you do not trust, skip Crawl4AI in `setup`.

Without Crawl4AI, pages are read with trafilatura only, and lists and tables it takes for page furniture (the plan list above) stay out.

### Local OCR

Scanned PDFs hold page images, not text. With OCR installed, webgraft renders the scanned pages (pypdfium2) and reads them with RapidOCR (PaddleOCR models in ONNX format, run by onnxruntime): no language model, no service, about 1 second per page, up to 30 pages per document.

Like Crawl4AI, it lives in its own `hermes pm` environment (`HERMES_HOME/environments/webgraft-ocr`, about 250 MB). On first use RapidOCR downloads its models (about 32 MB) from its official repository on modelscope.cn and checks each one against the SHA-256 it ships with.

Hermes's own `read_file` routes scanned pages to a vision model instead (`vision_analyze`); webgraft keeps that for what OCR cannot read, such as figures and handwriting.

## Settings

Under Settings → Plugins in Hermes Desktop, or `plugins.entries.webgraft.settings` in `config.yaml`:

| Key | Default | Meaning |
|---|---|---|
| `show_sources` | `always` | `always`: list the opened pages under the answer. `never`: no list (with another plugin that rewrites replies, see below). Older values: `auto` means `always` |
| `remind` | `true` | Add a note to each user message, marked as a note and not the request. First turn (about 110 tokens): search snippets are not sources, open the pages, and open the pages a multi-URL call left out; when the message holds a URL, open that page instead of searching. Later turns get a one-line form (about 70 tokens). Each form also says that webgraft lists the opened pages, so the model writes no list. Each form starts with today's date ("Today is Tuesday 2026-11-24."), a time anchor for questions about the latest or newest. When the message asks for the latest, newest or most recent (also in French, Spanish, Italian, German), the note adds one sentence: open the maker's own site (releases, news, blog) before catalogs and aggregators. With the skill in `skills.auto_load`, which holds all these rules, the note is only that date while the footer is on (see `llm_request` below). With `show_sources: never`, the note asks the model to end with the URLs it used |
| `one_url_per_call` | `true` | A `web_extract` call that asks for several URLs reads only the first; the result lists the others |
| `llms_txt` | `true` | When the site's `llms.txt` lists a Markdown version of the page, read that instead of the HTML |
| `browser` | `when_empty` | With Crawl4AI installed: open a page in its browser only when the downloaded page has no text or almost none, a page built by scripts (`when_empty`), or every page the site served, for values scripts fill in (`always`, about 4 seconds per page) |
| `search_demote` | `false` | A `web_search` hit with no query word in its title or URL moves to the end of the list, in the same order; nothing is removed and the backend's ranking is otherwise kept. Case is ignored; accented letters are kept as part of their word, not folded (noûs does not match nous, café does not match cafe), and common French and English small words are skipped; a URL is read decoded (percent escapes, punycode host). Only for queries in Latin, Greek or Cyrillic script: a query in any other script (Chinese, Japanese, Thai, Korean, Arabic, Hebrew, Devanagari…) leaves the list as it is. Meant for a query where a common word also names an entity |
| `keyless_rescue` | `ask` | What happens when Hermes's keyless rescue would send a page or a search to an outside service: webgraft keeps it and asks first (`ask`, refused where nobody can answer), never sends it (`block`), or leaves it to Hermes (`off`). See [Hermes's keyless rescue](#limits) |
| `respect_ai_optout` | `true` | A page that asks not to be used by AI (`noai`, `tdm-reservation: 1`) comes back as an error |
| `tool_guard` | `ask` | Once the conversation has read web content, tools that are not read-only go to Hermes's approval prompt (`ask`, refused where nobody can answer), are refused (`block`), or run as usual (`off`). See [Prompt injection](#prompt-injection) |
| `tool_guard_kanban` | `true` | `off`: a worker the Kanban dispatcher starts runs unguarded — nobody can answer its prompts. Hermes's own worker rules still apply, but an ordinary command or a write outside the card's workspace runs unapproved. The mark still follows the card; chat and cron keep `tool_guard`. See [Prompt injection](#prompt-injection) |
| `guard_ask`, `guard_block` | empty | Your own text, shown before webgraft's message when a guarded tool goes to approval (`guard_ask`) or is refused (`guard_block`), for example in your language. `{tool}` is replaced by the tool's name. webgraft's message always follows and is never replaced: the refusal keeps telling the model not to work around it |

Search and page reading are separate settings: webgraft only reads pages. It works with any search backend.

## What it does, for review

- **Hooks:**
  - `pre_llm_call` (starts a record for the turn, notes the pages you attached with `@url:`, marks a Kanban worker whose card, a parent card or a recent card in its first message was worked after a web read, and notes the files its parent cards handed on, and, unless `remind` is off, appends the short reminder to the user message)
  - `pre_tool_call` (for `web_extract`: keeps the first URL of a call that asks for several when `one_url_per_call` is on; for other tools, once the conversation has read web content and unless `tool_guard` is off: sends tools that are not read-only to Hermes's approval prompt, or refuses them with `tool_guard: block`, except, in a Kanban worker, the tools that hand its card on and what stays in its workspace, where it sets `workdir` on a terminal command; a second `pre_tool_call` hook, unless `keyless_rescue` is off: sends a `web_extract` of a page webgraft kept from Hermes's keyless rescue to the approval prompt, and, after a search the rescue served, the next searches until the search backend answers again or ten minutes pass)
  - `transform_tool_result` (adds a note to a `web_extract` result: the URLs left out of such a call, a call that read no page, a page webgraft kept from Hermes's keyless rescue and how to ask for it, a page the rescue served; and to a `web_search` result that holds no result)
  - `post_tool_call` (records, for the footer, which pages `web_extract` opened or could not read and whether a search ran or was served by the keyless rescue, and marks the conversation for `tool_guard`, also when `kanban_show` or `kanban_list` returns a card worked after a web read; no page text is kept)
  - `transform_llm_output` (appends the footer; the answer itself is not changed, so a streamed answer is not printed twice, except when it ends with a sources list the model wrote: the footer replaces that list, and the classic CLI then prints the reply again in full)

- **Middleware:** `llm_request` removes webgraft's footers from the earlier answers in the request the model gets. You still see them in the conversation; the model, which has the URLs in its own tool calls, never sees one to copy, so with the skill auto-loaded no note about sources is needed. The removal gives the same text every time, so the provider's prompt cache keeps hitting. On a core without middleware, the old notes about sources are added instead.

- **Web provider:** `webgraft`, extract only.

- **CLI:** `hermes webgraft status|setup|uninstall`.

- **Skill:** `webgraft:webgraft`, read-only, loaded only if you auto-load it or call it.

- **Network:** downloads the URLs the agent asks `web_extract` to read, directly from this machine, with Hermes's HTTP client and its User-Agent (`HermesAgent`, the browser uses the same), and, with `llms_txt` on, each site's `/llms.txt` once per hour (plus the `.md` version of a page it lists).
  - `setup` also checks the SearXNG URL you give it and reads two test pages on iana.org; with OCR chosen, RapidOCR downloads its models once from modelscope.cn (SHA-256 checked).
  - Crawl4AI's browser loads the same URLs (only those where the download found no text, unless `browser: always`), runs their scripts and loads their page assets.

- **Private addresses:**
  - pages, `/llms.txt` and `.md` versions are fetched with Hermes's SSRF-safe client (`tools.url_safety`), which refuses private, loopback, link-local and cloud metadata addresses on every redirect hop;
  - **with a proxy** (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`), Hermes's client checks only direct connections and leaves each hop to the proxy: webgraft then checks the target of every redirect itself before it is followed. Which addresses the proxy itself can reach is the proxy's business;
  - a result names the page actually read in `url` (the requested URL is in `metadata.sourceURL`), so Hermes re-checks a redirect target against its SSRF and website policies;
  - the browser starts only after that download, on the address it reached, and its view is dropped when the page it ended on (after its own redirects and script navigation) is not a public address, or is on another site than the page downloaded;
  - **the page's host is pinned:** webgraft resolves it, checks every answer with Hermes's SSRF check, and tells Chromium to use that address (`--host-resolver-rules`). Without it, a name that answers a public address to the download and 127.0.0.1 to the browser a moment later (DNS rebinding) let the browser read a local service under a public name: shown with a local test server, where the page came back with its content and passed the end-of-page check. A host that resolves to any private address gets no browser at all;
  - **Limit:** what the page itself requests from other hosts (images, scripts, `fetch` calls) is not checked or pinned, so a hostile page can make the browser send requests to your network, as any browser that opened it could. If that matters on your network, skip Crawl4AI in `setup`: pages are then read by the SSRF-safe client alone, or run Hermes in a sandbox (see "Isolation" under Prompt injection).

- **Processes:**
  - one Crawl4AI child process per page the browser opens, at most three at once in the whole Hermes process, each stopped after 60 seconds; it starts Hermes's Chromium headless (DevTools port on 127.0.0.1, temporary profile) and stops it before exiting;
  - one child process per document (Hermes's own Python running `doc_reader.py` with anydoc), stopped after 60 seconds;
  - for a scanned PDF with OCR installed, one more child process (`ocr_runner.py` in the OCR environment), stopped after 100 seconds.
  - Each child is also stopped when Hermes ends the call first (`web.extract_timeout`, 120 seconds by default) or the turn is interrupted. A Crawl4AI read is stopped with its Chromium; the browser profile and Crawl4AI's own log and cache live in a temporary folder that webgraft creates and removes, killed read or not. Folders of that kind left by an earlier run (Hermes stopped mid-read, or an older webgraft) are removed when they are more than an hour old, once per Hermes process, at the first browser read; only webgraft's own `webgraft-browser-`, `webgraft-chromium-` and `webgraft-crawl4ai-` folders in the temp folder are touched.
  - Children start in the plugin's folder, and programs are run by full path (`taskkill`) or looked up in the absolute folders of `PATH` only (`hermes`, `chromium`): on Windows, a program name alone is first looked up in the current folder.
  - These children get a minimal environment (path, home and temp folders, locale, proxy settings, and what each one needs), never Hermes's API keys. `setup` and `status` also run Hermes's own `hermes pm` commands, as Hermes would.

- **Writes:**
  - `web.search_backend`, `web.extract_backend`, `skills.auto_load`, `web.extract_char_limit` (only if you accept it), `plugins.entries.webgraft.settings.tool_guard_kanban` (the Kanban step of `setup`) and, for SearXNG, `SEARXNG_URL` in `.env`, all through Hermes's own config functions and only during `setup` and `uninstall`;
  - the values `setup` replaced, in `HERMES_HOME/plugin-data/webgraft/previous.json`;
  - the Chromium path, in `browser.json` next to it;
  - the ids of the conversations that read web content, in `web_sessions.json` next to it (no content; at most 1000; see [Prompt injection](#prompt-injection));
  - the Kanban cards worked by such a conversation, one empty file per card named after its board and card id, in `kanban_cards/` next to it (no content; at most 2000; Kanban workers are separate processes, so none of them rewrites a shared file).

  Nothing else is stored: no page text is kept (the footer lists the pages of the current turn from its tool results); which sites publish an `llms.txt` stays in memory for an hour; the URLs webgraft could not read, and why, stay in memory for five minutes (at most 500, no content); the pages it kept from Hermes's keyless rescue, and why, for thirty minutes, so that you can still ask for one; the URLs you wrote in your message (not the message), for the current turn; an approval prompt for one of them is remembered for ten minutes, so that the approved call can go through, and a page the approved call let through to the rescue is remembered for ten minutes, so that the footer can say it went out (reported once); after a search the rescue served, the name of your search backend and of the vendor stay in memory for ten minutes; all of it is gone when Hermes stops.

- **Reads:**
  - `web.extract_char_limit` (for `setup` and `status`) and `display.language` in `config.yaml`;
  - for `status` only, to say what can leave this machine: `model`, `fallback_providers`, `auxiliary`, `web`, `tts` and `stt` in `config.yaml`, and `SEARXNG_URL`; nothing is written;
  - `hermes pm env chromium` and `browser.executable_path`, during `setup`, to find Hermes's Chromium.

- **No telemetry**, no credentials read, no self-update.

## Other plugins that rewrite replies

Hermes runs every plugin's `transform_llm_output` hook but keeps the first non-empty rewrite of a reply ([hooks guide](https://hermes-agent.nousresearch.com/docs/user-guide/features/hooks#transform_llm_output)), so two plugins that append a footer hide one another.

Hermes gives a plugin no documented way to know which other plugins register that hook, so webgraft does not guess. If you run another plugin that rewrites replies, choose which one shows: `show_sources: never` turns webgraft's footer off (page reading and the reminder keep working), or disable the other plugin. A public way to ask is among the [requests for Hermes](#for-hermes).

## Limits

- **Hermes's keyless rescue: by default, Hermes sends failed pages and searches to the cloud. webgraft asks you first.**
  - What Hermes does: with `web.keyless_rescue` at its default (true), a call where every page failed without an HTTP answer from the site (site down, connection refused, timeout, a certificate webgraft refused; a name that does not resolve is blocked before, by Hermes's SSRF check) is retried through Hermes's keyless free tier: Exa, Parallel, Firecrawl or Keenable fetch the page again from their own servers. A search is sent there too when your search backend fails (SearXNG down). Hermes's setup does not mention it, its docs describe the rescue as one "for keyed backends", which webgraft is not, and for a page neither its log nor the result names the vendor that got the URL (in one test, the network showed Exa).
  - What webgraft does (`keyless_rescue: ask`, the default): a page webgraft cannot read stays here. Hermes never rescues a page refused by policy, so webgraft returns it that way (`blocked_by_policy`, source webgraft), with its own reason. When you wrote the page's URL yourself, the model is told plainly to ask for it once more, at once; otherwise, that it can. The footer also tells you how: ask for the page again. That second `web_extract` goes to Hermes's approval prompt, which names the page, the reason and the outside services. Approved, the page goes to the rescue once, without a second try here, and the footer lists it as read by the rescue; refused, or where nobody can answer (`hermes chat -Q`, cron), it stays unread.
  - Searches: webgraft is not the search backend, so it cannot know before a search that the backend will fail. The first search of an outage still goes out, and Hermes says so in its result. From then on, each search goes to the approval prompt, until a search is served by your backend again or ten minutes pass.
  - Answering the prompt: `always` is permanent, as for `tool_guard` (`plugin_rule:webgraft:keyless_rescue:web_extract` or `:web_search` in `command_allowlist`).
  - `keyless_rescue: block` never sends a page, and refuses the searches while the backend is down. Use it when Hermes approves by itself (`--yolo`, `approvals.mode: off`). `off` leaves the rescue to Hermes: the footer and the model are still told which pages and searches it served.
  - What webgraft cannot hold: a call Hermes stops at its own `web.extract_timeout` (webgraft stops five seconds before it, to answer in time), and the first search of an outage. `web.keyless_rescue: false` under `web:` in Hermes's `config.yaml` stops both, for every backend; restart the gateway after the change.
  - A local backend should not fall back to the cloud silently: webgraft asks Hermes to change the default ([requests for Hermes](#for-hermes)).

- **Hermes's safe mode loads no plugins.** Under `hermes --safe-mode`, Hermes never discovers plugins (`discover_and_load` returns early: « Safe workers never discover »): webgraft does not run at all — no guard, no marks, no footer, and no local page reading either; the `webgraft` extract backend is not registered, Hermes's own backend resolution and safe-worker policy apply.
- **From Hermes itself (the harness), documented rather than worked around:**
  - **One rewrite per tool result.** Like replies, a `web_extract` or `web_search` result keeps only the first plugin rewrite (`transform_tool_result`). webgraft rewrites a result only to add its note (URLs left out, a page that could not be read, an empty search); when another plugin rewrites the same result, one of the two rewrites is lost, depending on load order.
  - **Session ids.** `pre_llm_call` and `transform_llm_output` receive `session_id` only, not the `conversation_id` the plugin guide recommends for per-conversation state. When Hermes compresses a conversation into a new session (`compression.in_place: false`), webgraft follows it through `parent_session_id` (see Prompt injection).
  - **Proxies.** Hermes's security guide says redirect chains are re-validated at each hop, but its public SSRF-safe client leaves proxied hops to the proxy. webgraft checks redirect targets itself (see "Private addresses"), and asks Hermes for a public way ([requests for Hermes](#for-hermes)).

- **From Crawl4AI and Chromium:** only the page the browser ends on is checked (see "Private addresses"). Hermes takes the same stance for its own local browser: with a local terminal backend it "can open `localhost` and LAN addresses" and "reaches nothing the terminal can't" ([Browser](https://hermes-agent.nousresearch.com/docs/user-guide/features/browser#local-chromium-default)). Skip Crawl4AI in `setup` if that matters on your network.

- **What is mechanical and what is an estimate.**
  - Mechanical: HTTP errors, document conversion and OCR, `llms.txt`, AI opt-outs, one URL per call, the links of a page, the values the page's markup labels, the empty-search note, and the list of opened pages (from tool results).
  - Estimates: bot walls on pages that answer 200 (phrases and headers).
  - Bot-wall detection removes a page and says why: a wall is never passed off as content.

- The footer says which pages the answer was built from. It does not check that each sentence of the answer matches them: that would take another model call per reply and still not be reliable.

- Pages behind logins or strong bot protection cannot be read; they come back as errors.

- Hermes refuses private and internal addresses (127.0.0.1, 10.x, 192.168.x, link-local) before any extraction backend runs: an agent reading untrusted pages must not be able to reach your network.
  - webgraft applies the same rule to redirects, and to the page the browser ends on (see "Private addresses" above for what that does not cover).
  - The result is "Blocked: URL targets a private or internal network address".
  - To read pages on your own LAN, set `security.allow_private_urls: true` in Hermes's `config.yaml`; cloud metadata addresses stay blocked.

- Hermes keeps `web_extract` results for 20 minutes (`web.cache_ttl_minutes`), across sessions, and a cached page does not go through webgraft again. `web.cache_enabled: false` turns the cache off.

## Dependencies

Declared in `pyproject.toml`, installed by Hermes inside its own constraints:

| Package | Range | Floor chosen because |
|---|---|---|
| trafilatura | `>=1.10,<3` | oldest release that accepts lxml 6, which Hermes pins (tested 1.10 to 2.3) |
| rapidocr, onnxruntime, pypdfium2 | `>=3.10,<4`, `>=1.20,<2`, `>=5,<6` | separate OCR environment, installed by `setup`; tested with RapidOCR 3.10, onnxruntime 1.31 and Python 3.14 |
| crawl4ai | `>=0.9.1,<0.10` | separate environment, installed by `setup`; 0.9.0 and older need lxml 5, which has no Python 3.14 wheels (tested 0.9.1 to 0.9.5) |

## Development

```
python tools/check.py
```

Runs everything locally, no cloud CI:

- for Python 3.11 and 3.14, `uv` builds a throwaway environment with the dependencies from `pyproject.toml` (only releases at least 3 days old, the release-age quarantine the Hermes plugin guide recommends) and runs the tests;
- then the Hermes on the machine runs `hermes plugins doctor . --ci` (loads the plugin the way Hermes does) and `hermes plugins validate . --install-deps` (the catalog CI check).

`--python 3.12` tests other versions, `--skip-hermes` runs the tests only.

The proof for the hook proposed to Hermes (see [For Hermes](#for-hermes)) runs with the Python of Hermes's own environment, which holds Hermes's dependencies (on Windows, the `venv` folder under `HERMES_HOME/installs/<id>/environments/`):

```
<Hermes's venv python> tests/test_hermes_rescue_hook_proof.py
```

It finds Hermes's source folder with `hermes --version`, or `HERMES_AGENT_DIR`. Nothing leaves the machine: the keyless ring is replaced by a recorder.

Before a catalog PR (new entry or re-pin), on Windows in Git Bash:

```
bash tools/catalog_ci.sh hermes-catalog/webgraft.yaml
```

The entry to submit, and the short disclosure for the PR text, are in [hermes-catalog](hermes-catalog/README.md).

- **What it runs:** Hermes's own "Plugin Catalog CI" checks, from a fresh clone of Hermes's `main`: the structural validator, then the pinned-source gate (clone at the pinned sha, symlink, payload and self-updater checks, `hermes plugins validate --install-deps`).
- **Then a preview of webgraft's own:** Hermes's `website/scripts/extract-plugins.py`, run on the entry alone, builds what the docs deploy publishes. The script shows what Hermes Desktop, the CLI and the `/docs/plugins` page will get (name, version, description, and an estimate of the card and detail window), and fails when the intro paragraph, the part a card shows, is longer than 400 characters. Line breaks are kept (an intro, then lines starting with "- ", as in the api-indonesia entry); the full disclosure goes in the PR and this README (rule 13). Not part of Nous's CI.
- **Same tools as the workflow:** the Python version and `ruamel.yaml` pin are read from Hermes's workflow file, in a throwaway environment.
- **If Hermes changes its workflow,** the script stops and says so, rather than passing on old rules.
- **No argument:** checks the entry already published on Hermes's `main`.

The tests use made-up pages and need no network; the document tests start a child Python.

**Hook crash semantics (Hermes v0.23.2+, `hermes_cli/plugins_dispatch.py`):** a `pre_tool_call`
callback that raises or times out fails **closed** — Hermes blocks the call. Every other hook
fails **open** — the callback is skipped. A crash while `post_tool_call` records a web read would
leave the conversation unmarked (the guard silently off for the rest of it), so the recording and
transform paths are kept crash-proof: a null/malformed-input fuzz runs every hook and helper
(3700+ calls, zero crashes at the boundaries). Keep it that way when adding code to these paths.

Documents are read with anydoc (`firecrawl-anydoc`), which Hermes provides, so it is not a plugin dependency; `tools/check.py` installs it in the test environment.

Built for the Nous Research Hermes hackathon (November 2026).

## License

MIT

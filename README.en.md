# humanizer-ru

> [Русская версия: основная](README.md) · [中文](https://github.com/ilyautov/humanizer-ru/blob/main/README.zh.md)

**Humanizer RU helps AI agents write natural Russian in your voice.** Turn your notes into a first draft or edit an existing one. Check for clichés and changes to facts, deadlines and promises.

Review edits individually on the website or in Chrome. On the website you can save a personal dictionary, exceptions and a voice profile in your browser. Download `humanizer-profile.md` and give it to your agent along with your notes. The website never sends your draft to a model.

[Install the skill](#install) · [Check text online](https://humanizer-ru.aifrontier.tech/#audit) · [Chrome extension](#chrome-extension) · [Usage](#usage)

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-3.35.0-blueviolet)](https://github.com/ilyautov/humanizer-ru/blob/main/CHANGELOG.md)
[![Stars](https://img.shields.io/github/stars/ilyautov/humanizer-ru?style=social)](https://github.com/ilyautov/humanizer-ru/stargazers)
[![skills.sh](https://skills.sh/b/ilyautov/humanizer-ru)](https://skills.sh/ilyautov/humanizer-ru/humanizer-ru)
[![npm](https://img.shields.io/npm/v/humanizer-ru?label=npm%20%C2%B7%20dsh)](https://www.npmjs.com/package/humanizer-ru)
[![HOL](https://img.shields.io/endpoint?url=https%3A%2F%2Fhol.org%2Fapi%2Fregistry%2Fbadges%2Fplugin%3Fslug%3Dilya-utov%252Fhumanizer-ru%26metric%3Dstatus%26style%3Dflat)](https://hol.org/registry/plugins/ilya-utov%2Fhumanizer-ru)

> **Before** «Стоит отметить, что мы планируем открыть офис в мае».
>
> **After** «Мы планируем открыть офис в мае».

The edit drops “It is worth noting that” and keeps “we plan to”. If you also cut “планируем”, a plan could become a promise. Compare that version with the original and the scanner will flag the change for review.

**Install the skill** for Claude Code, Cursor, Codex or another supported agent.

```
npx skills add ilyautov/humanizer-ru
```

The CLI detects your installed agents and asks where to put the skill. In Claude Code you can also install it as a plugin, then updates arrive via `/plugin`:

```
/plugin marketplace add ilyautov/humanizer-ru
/plugin install humanizer-ru@ilyautov-plugins
```

Claude.ai, DeepSeek Harness and team rollout are covered in [Install](#install).

📖 **Docs & write-ups (RU):** [humanizer-ru.aifrontier.tech](https://humanizer-ru.aifrontier.tech/): do AI detectors work on Russian, the catalog of markers, plagiarism vs AI detection.

## What you get

The [Russian editing guide](skills/humanizer-ru/references/catalog.md) covers 67 patterns in 16 categories. The scanner applies 21 hard bans with exceptions for different genres. An agent can also review the context, flag unsupported claims and use samples of your writing to guide edits.

See the [comparison of editing methods](https://github.com/ilyautov/humanizer-ru/blob/main/eval/LOCAL_EDIT_CHECK.md) and [research notes](https://github.com/ilyautov/humanizer-ru/blob/main/SOURCES.md).

<p align="center">
  <a href="https://humanizer-ru.aifrontier.tech/">
    <img src="https://raw.githubusercontent.com/ilyautov/humanizer-ru/main/assets/readme-banner.jpg" alt="Humanizer RU editorial workshop" width="720">
  </a>
</p>

## Try it without installing

The [web scanner](https://humanizer-ru.aifrontier.tech/#audit) runs in your browser. It highlights phrases and scores style from 0 to 100. It lists unfilled fields and editorial notes separately. A high score cannot establish authorship or confirm that a message is ready to send.

## Chrome extension

Select Russian text on a page and choose “Проверить на шаблонные обороты” from the context menu. You can review edits in place, accept a suggestion, keep your wording or undo an edit. The extension only needs context menu and storage permissions. The latest text and comparison draft stay on your device.

[Chrome Web Store](https://chromewebstore.google.com/detail/iaelpnagdohdahkcahippeadohpgobad) · [Latest extension ZIP](https://github.com/ilyautov/humanizer-ru/releases/latest/download/humanizer-ru-extension.zip) · [Installation and usage in Russian](https://github.com/ilyautov/humanizer-ru/blob/main/extension/README.md)

## Install

Three deployment channels: upload to Claude.ai web UI, roll out across an organization, or install into local agents (Claude Code, Cowork, API).

### 1. Claude.ai (Web UI)

1. Download the packaged skill:
   [humanizer-ru.zip](https://github.com/ilyautov/humanizer-ru/releases/latest/download/humanizer-ru.zip)
2. Open Claude.ai → **Settings** → **Capabilities** → **Skills**.
3. Click **Upload skill** and select the ZIP.

Do not use `archive/refs/heads/main.zip`: the uploader expects the skill folder at the top level of the archive, and in the repo archive it sits inside `humanizer-ru-main/skills/humanizer-ru/`. To build the archive yourself, zip the skill folder itself:

```bash
git clone https://github.com/ilyautov/humanizer-ru.git
cd humanizer-ru/skills
zip -r ../../humanizer-ru.zip humanizer-ru -x '*/__pycache__/*'
```

### 2. Organizations (Enterprise & Team)

Workspace admins can roll the skill out to the whole team via **Admin Console → Workspace Skills → Add skill**. Upload the same ZIP, no per-user installation needed.

### 3. Claude Code, Cowork, API (local agents)

**Plugin marketplace** (recommended):

```
/plugin marketplace add ilyautov/humanizer-ru
/plugin install humanizer-ru@ilyautov-plugins
```

**skills.sh CLI** (universal across Claude agents):

```bash
npx skills add https://github.com/ilyautov/humanizer-ru/tree/main/skills/humanizer-ru
```

The CLI drops `SKILL.md` into `~/.claude/skills/humanizer-ru/` and registers the skill on [skills.sh](https://skills.sh/ilyautov/humanizer-ru/humanizer-ru). The short form works too: `npx skills add ilyautov/humanizer-ru` discovers the skill inside the repository and offers it for install; add `--skill humanizer-ru` to install without prompts.

**API (`/v1/messages` and equivalents):** pass the skill via the `container.skills` parameter. See your client's docs.

**Manual:**

```bash
git clone --depth 1 https://github.com/ilyautov/humanizer-ru /tmp/humanizer-ru
mkdir -p ~/.claude/skills
cp -r /tmp/humanizer-ru/skills/humanizer-ru ~/.claude/skills/
```

Copy the whole folder, not just SKILL.md: the skill ships with a deterministic
scanner, `scripts/scan.py` (the machine half of Audit mode). It needs `razdel`
and `pymorphy3`. If the scanner is unavailable, the agent reviews the text manually. It reports the missing measurement when you request an audit or a score.

How to install the dependencies. On macOS with Homebrew Python and on
Debian/Ubuntu a bare `pip install` fails with `externally-managed-environment`
(PEP 668), so use any of three ways:

```bash
uvx ru-humanizer file.txt                       # no install, needs uv
pipx install ru-humanizer                       # the ru-humanizer command in PATH
python3 -m venv ~/.humanizer-ru && ~/.humanizer-ru/bin/pip install razdel pymorphy3
~/.humanizer-ru/bin/python ~/.claude/skills/humanizer-ru/scripts/scan.py file.txt
```

Check that the scanner is alive: `python3 ~/.claude/skills/humanizer-ru/scripts/scan.py --help`
prints no `[ошибка]` line.

### Package install smoke

Before a release, build the ZIP with the same script used by CI, then run the
install smoke against that archive. The smoke check copies `skills/humanizer-ru`
into a clean temporary skills directory, runs the scanner from the installed
copy, and checks that the ZIP has no `.DS_Store`, `__pycache__`, or `*.pyc`
files:

```bash
python3 scripts/build_release_zip.py --output dist/humanizer-ru.zip .
python3 scripts/install_smoke.py . --zip dist/humanizer-ru.zip
```

Expected result:

```text
RESULT: PASS build-release-zip
RESULT: PASS install-smoke
```

### 4. Codex CLI (OpenAI)

From a local checkout, run these commands at the repository root.

```bash
mkdir -p ~/.agents/skills
cp -R skills/humanizer-ru ~/.agents/skills/
```

You can also ask `$skill-installer` to install the skill from [GitHub](https://github.com/ilyautov/humanizer-ru/tree/main/skills/humanizer-ru). For one project, copy the skill folder into that repository’s `.agents/skills/` directory.

Mention `$humanizer-ru` in your prompt. If the skill does not appear in the list, restart Codex. See [where Codex loads local skills](https://learn.chatgpt.com/docs/build-skills#where-codex-loads-local-skills).

### 5. Gemini CLI and Cursor

**Gemini CLI.** The repository root holds the extension manifest `gemini-extension.json` and the skill lives in `skills/`, so the extension installs straight from the repository:

```bash
gemini extensions install https://github.com/ilyautov/humanizer-ru
```

**Cursor.** The plugin manifest is `.cursor-plugin/plugin.json`. The `npx skills add` command detects installed agents, Cursor included, and asks where to put the skill:

```bash
npx skills add ilyautov/humanizer-ru
```

If the extension or plugin does not install, copy `skills/humanizer-ru` into the agent's skills directory, as in "Other agents".

### 6. Other agents (shared SKILL.md standard)

The Agent Skills format is now cross-platform, so humanizer-ru runs beyond the packaged stacks. Officially packaged and verified: Claude Code, Codex CLI, Cursor, Gemini CLI, DeepSeek Harness. Other agents read the same `SKILL.md`, no separate build needed.

| How it connects | Agents | What to do |
|---|---|---|
| Read `SKILL.md` natively | GitHub Copilot, Cline, Roo Code, Kilo Code, Goose, OpenCode, OpenWork, Kimi Code CLI, OpenClaw, OpenHuman, Hermes | Copy the `skills/humanizer-ru` folder into the agent's skills dir (e.g. `~/.hermes/skills/`, `~/.kimi/skills/`, `.agents/skills/`) |
| Installer conversion | Windsurf, Trae, Junie | Install via their skill installer, pointing at `ilyautov/humanizer-ru` |
| Manual paste | Zed, Aider, Continue.dev | Paste the `SKILL.md` body into the agent's rules or instructions file |

Generic path for native readers: drop the skill folder into the directory the agent scans (usually `<project root>/.agents/skills/` or `~/.config/agents/skills/`) and restart it. Same activation triggers.

> Several of these agents (OpenClaw, Kimi, Hermes) have public skill registries (ClawHub and similar). Listing there adds reach with no extra code: the format is shared.

### 7. DeepSeek Harness (dsh)

DeepSeek Harness reads the same Agent Skills format. Two ways to install.

As an npm bundle, one command into the profile you use (`web`, `tui` or `headless`):

```bash
dsh plugin --profile web add humanizer-ru
```

The same bundle straight from GitHub, for a specific branch or the freshest main: `dsh plugin --profile web add github:ilyautov/humanizer-ru`.

The bundle includes the skill and its Python scanner. The `cordis.patch.yml` file mounts the package’s `skills/` directory through `dsh-skill-filesystem`. Installation requires no build step. To verify it without running a model, look for `# == humanizer-ru` in the output of `dsh --profile web --dump-config`. To remove it, run `dsh plugin --profile web remove humanizer-ru`.

As a copy into the user skill root:

```bash
cp -r humanizer-ru/skills/humanizer-ru ~/.agents/skills/
```

dsh scans `~/.agents/skills` and `~/.dsh/skills` on its own, no restart needed. It ignores the `allowed-tools` frontmatter key and resolves `references/` relative to the skill folder, so the catalog and the edit log open the same way as in Claude Code.

### 8. Scanner on its own: pip, MCP server, GitHub Action

The scanner also ships without the skill, as the [`ru-humanizer`](https://pypi.org/project/ru-humanizer/) package on PyPI (the `humanizer-ru` name on PyPI is taken). Same `scan.py`, as a command:

```bash
pipx install ru-humanizer   # or with no install: uvx ru-humanizer article.md
ru-humanizer article.md --genre academic
ru-humanizer edited.md --before original.md
```

A bare `pip install ru-humanizer` fails with `externally-managed-environment` (PEP 668) on macOS with Homebrew and on Debian/Ubuntu: use `uvx`, `pipx` or a virtual environment (`python3 -m venv .venv && .venv/bin/pip install ru-humanizer`).

Add `--strict` to `--before` to return exit code 2 whenever `facts.status` is `review_required`. A missing condition may need review even with `facts.ok=true`. The scanner counts cues such as “планируем”. If the revised sentence still contains that word, a change from opening an office to closing it can go unnoticed.

The package includes an MCP server. Use `scan_text` to check style and unfilled fields or `compare_texts` to review changes between drafts. To connect it to Claude Code, run

```bash
claude mcp add humanizer-ru -- uvx ru-humanizer mcp
```

In CI the scanner is a GitHub Action: a cleanliness gate over Markdown and text files that fails below the threshold.

```yaml
- uses: ilyautov/humanizer-ru@main
  with:
    files: "docs/**/*.md"
    genre: marketing
    min-score: 60
```

One-time publishing setup for PyPI and the MCP registry lives in `PUBLISHING.md`.

## Modes

- **Edit** (default): scanner diagnosis, local fixes by priority, verification against the source, "was N, now M" report.
- **Audit**: diagnosis only, returns detected patterns with priority A-D.
- **Targeted fix**: works on a specific category only.
- **Own draft** (silent, unprompted): while the skill is installed, the agent runs the Russian prose it writes itself past the 21 hard bans before you ever see it. No report, no ask. Text that is not the agent's own (your message, a file, a quote, someone's code) is never edited silently: it goes through the three modes above, where the edit is visible. Saying «не правь» turns the mode off for the rest of the conversation.

## Usage

Ask the agent in Russian:

```
Очеловечь этот текст: [paste text]
Перепиши, звучит как робот: [paste text]
```

Triggers: "очеловечь", "убери следы нейросети", "сделай живым", "звучит искусственно", "перепиши как человек", "убери канцелярит", "слишком формально".

Audit mode (diagnosis only, no rewriting):

```
Проверь этот текст на AI-маркеры: [paste text]
```

Targeted fix of one category:

```
Убери канцелярит из текста: [paste text]
```

With the plugin installed in Claude Code you also get slash commands:

```
/humanize <text or file path>   # local editing
/audit <text or file path>      # audit without editing (scanner + review)
/profile <request and samples>  # voice, dictionary and exceptions
/from-notes <notes or path>     # draft from your facts
```

The scanner knows about genre. By default it is strict, tuned for marketing and blog text; for other registers it mutes markers that are legitimate there. `--before` prints the cleanliness score before and after plus the fact lock:

```bash
python skills/humanizer-ru/scripts/scan.py article.txt --genre academic  # also legal, fiction, news
python skills/humanizer-ru/scripts/scan.py after.txt --before before.txt  # score before/after + fact lock
```

Why the genre switch exists: on the external labeled corpus AINL-Eval 2025 (35,158 Russian scientific abstracts) the strict mode left hard bans in 35.9% of human texts against 26.1-35.8% of machine ones, so on academic text the catalog could not tell the author at all. With the genre correction the false positives on humans fall to 4.2% ([eval/AINL-CALIBRATION.md](https://github.com/ilyautov/humanizer-ru/blob/main/eval/AINL-CALIBRATION.md)). Two more corpora, M4 and LLMTrace (14,763 texts, 30 generators, GigaChat and YandexGPT included), confirmed the limits: [eval/M4-CALIBRATION.md](https://github.com/ilyautov/humanizer-ru/blob/main/eval/M4-CALIBRATION.md), [eval/LLMTRACE-CALIBRATION.md](https://github.com/ilyautov/humanizer-ru/blob/main/eval/LLMTRACE-CALIBRATION.md).

## Before / After

Before:
> Стоит отметить, что данная скидка действует только по будням. С 1 мая мы планируем распространить её и на выходные.

After:
> Скидка действует только по будням. С 1 мая мы планируем распространить её и на выходные.

The revision keeps the weekday restriction and the plan to extend the discount to weekends from May 1. The scanner flagged 2 of the 21 hard-ban phrases in the draft. Here is an excerpt from `scan.py`.

```text
ЧИСТОТА: 72/100  [правка]
  -24  хард-баны (фразы): 2
  -4  маркеры: 1 (5.3/100 слов)

HARD BANS:
  ⛔ Стоит отметить, что ×1 (стр. 1)
  ⛔ Данный/Данная/Данное ×1 (стр. 1)
```

CI checks the score and flagged phrases against the scanner output in [check_examples.py](https://github.com/ilyautov/humanizer-ru/blob/main/scripts/check_examples.py).

## Do AI detectors work on Russian?

A detector can flag human writing or miss generated text. Genre, sample selection and thresholds affect the result. In our [June 12, 2026 test](https://github.com/ilyautov/humanizer-ru/blob/main/eval/README.md), a local detector using `gemma3:27b` scored all three human control texts above 0.5. Three examples are too few to estimate a false positive rate.

## FAQ

**Will it get past an AI detector?** There is no such guarantee. Detectors and their thresholds change, and a study of one detector says nothing about your text. Humanizer RU helps you edit a draft. It cannot establish who wrote it.

**Does the long dash have to go?** You can ask the agent to keep your punctuation. In the extension, choose “Оставить все” to keep every remaining dash in the group. The style score stays the same.

**Can I use it without the plugin?** Yes. Download `SKILL.md` and use it as a checklist, or paste it into the system prompt of any LLM.

**Where are the detector benchmarks and calibration tables?** In the Russian [README.md](README.md) and in [`eval/`](https://github.com/ilyautov/humanizer-ru/blob/main/eval/).

## Sources

The guide draws on Wikipedia's WikiProject AI Cleanup, Russian examples and [published research](https://github.com/ilyautov/humanizer-ru/blob/main/SOURCES.md). We checked the rules against 35,158 Russian scientific abstracts from [AINL-Eval 2025](https://github.com/ilyautov/humanizer-ru/blob/main/eval/AINL-CALIBRATION.md), 5,759 pairs of human texts and machine rewrites from [M4](https://github.com/ilyautov/humanizer-ru/blob/main/eval/M4-CALIBRATION.md), and 14,763 Russian documents from [LLMTrace](https://github.com/ilyautov/humanizer-ru/blob/main/eval/LLMTRACE-CALIBRATION.md).

[Changelog](https://github.com/ilyautov/humanizer-ru/blob/main/CHANGELOG.md) · [Evaluation reports](https://github.com/ilyautov/humanizer-ru/blob/main/eval/README.md) · [Russian documentation](README.md)

## Author

[Ilya Utov](https://github.com/ilyautov), the [AI Frontier](https://aifrontier.tech) lab. I write about how these tools work inside on [Telegram](https://t.me/gorilla_under_hood) and [LinkedIn](https://www.linkedin.com/in/ilyautov).

## Contributors

- **Filipp Zarubin**: category N "Discourse layer", patterns 59-64 from StoryScope (COLM 2026). Signals that survive a style rewrite. Plus Russian numeral agreement in the release gate.
- **iKonushok** ([@ikonushok](https://github.com/ikonushok)): install smoke for the installed surface and release ZIP packaging. It checks what actually reaches the user, not the folder in the repo.

Full list, including bug reports that changed the code: [CONTRIBUTORS.md](https://github.com/ilyautov/humanizer-ru/blob/main/CONTRIBUTORS.md). How to get on it: [CONTRIBUTING.md](https://github.com/ilyautov/humanizer-ru/blob/main/CONTRIBUTING.md).

## License

MIT

---

## Other projects

- [doc2md](https://github.com/ilyautov/doc2md) converts office documents and PDFs to Markdown for agents.
- [humanizer-it](https://github.com/ilyautov/humanizer-it) helps edit AI clichés out of Italian text.
- [not-a-blogger](https://github.com/ilyautov/not-a-blogger) helps agents script and produce short videos.
- [inn-check-ru](https://github.com/ilyautov/inn-check-ru) looks up Russian companies by tax ID and links to the sources.
- [LLMs](https://github.com/ilyautov/llm-manual-lab), [Agent Engineering](https://github.com/ilyautov/agents-manual-lab) and [RAG](https://github.com/ilyautov/rag-manual-lab) are Russian-language books with hands-on labs.
- [**marketplaces-mcp-ru**](https://github.com/ilyautov/marketplaces-mcp-ru): Wildberries, Ozon, Yandex Market and Avito straight from the agent
- [**small-business-ru**](https://github.com/ilyautov/small-business-ru): 34 skills for Russian small business, the numbers computed in code
- [**consilium-principis**](https://github.com/ilyautov/consilium-principis): a board of thinkers where every quote is checked word for word
- [**hefest**](https://github.com/ilyautov/hefest): chemical safety for an industrial plant, kept inside the plant's own network
- [**cordon**](https://github.com/ilyautov/cordon): a deterministic layer between untrusted content and agent actions

Everything else: [github.com/ilyautov](https://github.com/ilyautov). Useful? Star it, that is how other people find it.

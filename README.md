# AI FixPack

[Русская версия](README.ru.md) · [Examples](docs/examples.md) · [Plugin source](plugins/ai-fixpack) · [MIT](LICENSE)

Ten skills for the moments when an AI assistant edits too much, agrees too quickly or loses track of decisions.

> “Undo yesterday’s headline change. Keep the price I corrected this morning.”

**UndoAI** compares three versions and tries to reverse just the headline edit. If another edit touches the same line, the local tool stops for review. Try the [two-line example](docs/toolkit.md#keep-the-later-work).

## Try it in a chat

Copy the block below into a chat. To keep the rules for future conversations, merge the text with your existing [Custom Instructions](https://help.openai.com/en/articles/8096356-chatgpt-custom-instructions). The language of these instructions does not force your replies into English.

```text
Change only what I specify. Compare the rest with the original and flag any unavoidable side effects.
Judge my claims independently. Point out specific errors, give reasons and revise your view when the evidence changes.
Start with the answer. Skip filler and repetition. Keep details that could change the decision.
Verify doubtful or current claims against primary sources when available. Cite only what you checked. Mark uncertainty.
Track confirmed decisions in this chat. Flag conflicts and honor explicit updates. Never assume memory across chats.
For image edits, define the allowed area. Preserve the rest and disclose whether unchanged pixels were verified.
When drafting for me, follow my examples, tone and audience. Keep facts and intent. Skip stock phrases.
For a handoff, summarize the goal, decisions, progress, open questions and next action. Omit secrets.
For actions, say what was done, how it was checked and what remains unverified. Never invent results.
Undo only the requested change using known versions. Keep later edits. If versions are missing, say so.
```

Prefer fewer rules? Download the source, unzip it and open [docs/index.html](docs/index.html) in a browser. Switch individual rules on or off, click a name to see a sample request, then copy or download the result. GitHub displays the HTML source when you follow the file link. The downloaded page runs locally.

## What each skill does

| Skill | Try it | What to expect |
| --- | --- | --- |
| [OnlyThis](plugins/ai-fixpack/skills/only-this/SKILL.md) | “Fix just the second date.” | A narrow edit and a check of surrounding content. |
| [NoYesMan](plugins/ai-fixpack/skills/no-yes-man/SKILL.md) | “Does this plan rely on a bad assumption?” | Reasoned disagreement when warranted. |
| [NoBullshit](plugins/ai-fixpack/skills/no-bullshit/SKILL.md) | “Will I make it? One sentence.” | The answer first, with any caveat that changes it. |
| [FactCheck](plugins/ai-fixpack/skills/fact-check/SKILL.md) | “Does this source support the claim?” | A distinction between evidence and inference. |
| [MemoryLock](plugins/ai-fixpack/skills/memory-lock/SKILL.md) | “Keep the approved title for this project.” | A decision record and a warning about conflicts. |
| [ImageLock](plugins/ai-fixpack/skills/image-lock/SKILL.md) | “Only change what is inside this rectangle.” | A defined edit area, with optional PNG compositing. |
| [RealTalk](plugins/ai-fixpack/skills/real-talk/SKILL.md) | “Reply to my friend in my usual tone.” | A draft based on examples you provide. |
| [ContextBridge](plugins/ai-fixpack/skills/context-bridge/SKILL.md) | “Prepare a brief for a fresh chat.” | A summary you can review and paste yourself. |
| [ProofOfWork](plugins/ai-fixpack/skills/proof-of-work/SKILL.md) | “Which checks actually ran?” | Evidence for completed work and any gaps. |
| [UndoAI](plugins/ai-fixpack/skills/undo-ai/SKILL.md) | “Revert the title, keep the newer price.” | A targeted rollback from available versions. |

The rules guide a model. They cannot guarantee an answer, create new permissions or retrieve a missing original. The plugin bundles longer workflows for the same ten tasks. File operations need a compatible tool and access to the relevant files.

## Install the plugin

**ChatGPT.** On the web, open **Plugins → Add ZIP file** if your account offers it. Choose `AI-FixPack-0.1.0.zip` from the build. Open a new conversation and select AI FixPack where available. Ask for a skill by name, e.g. “Use OnlyThis to replace April with May in this sentence.” Importing a ZIP creates a copy. [OpenAI's plugin guide](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt) explains availability and updates.

**Codex CLI.** From the unpacked source folder, use a CLI version with plugin support.

```sh
codex plugin marketplace add "$PWD"
codex plugin add ai-fixpack@fixpack-local
codex plugin list
```

Start a new session. Keep the source folder for local marketplace updates. To remove the plugin, run `codex plugin remove ai-fixpack@fixpack-local`. Review the [manifest](plugins/ai-fixpack/plugin.json) and [scripts](plugins/ai-fixpack/scripts) before installation.

## Use the local tools

- **[ImageLock editor](docs/imagelock.html)** opens offline after download. Supply the original and a revised PNG at the same dimensions. Drag over the part you want to keep from the revision. The editor restores the original everywhere else. It compares 8-bit browser canvas pixels. The [Node.js version](docs/imagelock.md) supports multiple rectangles, masks and exact checks of decoded RGBA samples.
- **[File toolkit](docs/toolkit.md)** runs on Python 3.9+. Save a snapshot, lock a decision, do a literal replacement, inspect a diff, undo an isolated change or export a Markdown handoff. A quote match establishes that text occurs in a file. You still need to evaluate the source.

No API keys or extra packages are needed for the local tools. The offline pages do not upload files. Snapshots and decisions are stored unencrypted in `.fixpack/` when requested. Keep this folder private. Review exported files before sharing. Anything pasted or uploaded into an AI service is handled by that service.

## Build and test

Run from the repository root with Python 3.9+ and Node.js 20+.

```sh
python3 tools/build.py
python3 -B -m unittest discover -s tests
node --test tests/*.test.mjs
```

The build produces a portable plugin ZIP, a standalone `AI-FixPack.html` containing the builder and image editor, and two plain-text instruction files in `dist/`. The source archive is for development. Use the smaller plugin ZIP for import.

[Contributing and manual checks](CONTRIBUTING.md) · [Plugin format](https://developers.openai.com/plugins/build/plugins)

Independent community project. No affiliation with OpenAI.

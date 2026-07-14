# Using Claude Code Efficiently for the Resolve Project

A practical guide to slash commands, mapped to the Resolve build order in `SPEC.md`.

Anthropic has merged custom slash commands into **skills**: files in `.claude/commands/*.md` still work (legacy format), but the recommended format is `.claude/skills/<name>/SKILL.md`. Both are invoked the same way, with `/name`. This guide uses skills for anything you'll reuse, and built-in commands for session control. Your exact menu may vary by version — type `/` in a session to see what's actually available to you, or `/help` for the full list.

---

## 1. Day-zero setup (run these once per machine / once per repo)

**`/init`**
Scans the project and auto-generates a `CLAUDE.md` file with directory structure, common commands, and conventions. Run this **first**, before anything else, in the empty `resolve/` repo — right after you drop `SPEC.md` in the root.

```
/init
```

Follow it immediately with a pointer prompt so Claude actually reads your spec:

```
Read SPEC.md fully before doing anything else. Use it as the source of truth
for architecture, the Stage 0–6 pipeline, and the repo layout in Section 10.
```

**`/memory`**
Opens an editor for `CLAUDE.md`. Use this once `/init` has run to hand-tune what Claude should always remember — e.g. "always use the adapter interfaces in `adapters/base.py`, never hardcode a specific tracker or code host," "the tri-state outcome contract (`AUTONOMOUS_FIX` / `DRAFT_UNVERIFIED` / `HUMAN_HANDOFF`) must never be violated," "run `pytest tests/unit` before considering any stage done." This is the single highest-leverage thing you'll do — it prevents Claude from re-deriving your architecture decisions every session.

You can also add quick memory notes mid-session without opening the editor, using the `#` prefix:

```
# always keep MCP adapter calls behind the TrackerAdapter/CodeHostAdapter interfaces, never call an MCP server directly from pipeline code
```

**`/permissions`**
Set up tool trust once, up front, so you're not confirming every `Bash`/file-write call. For this project, pre-approve read/write in the repo directory and safe `git`/`pytest`/`docker` subcommands; leave anything that touches real credentials or pushes to a remote gated.

---

## 2. The core loop for each build step

Work through `SPEC.md` Section 14 (Build Order) one numbered step at a time. For each step:

**`/plan`**
Enter plan mode before letting Claude touch files. For a multi-file step (e.g. "build the adapter interfaces"), this makes Claude lay out its approach and the files it intends to create/edit before writing any code — you approve or redirect before it acts. This is the single best habit for keeping an agentic session aligned with your spec instead of drifting.

```
/plan
Implement Section 14, step 1: the TrackerAdapter and CodeHostAdapter
abstract base classes from SPEC.md Section 5.3, plus LocalTracker and
LocalCode fixture-backed adapters for testing.
```

**Let it execute, then verify with `/diff`**
`/diff` shows you the actual file changes before you accept them mentally — cheaper than reading through terminal scrollback.

**`/code-review`** (or `/review`, depending on your version)
Run this after any non-trivial step, especially Stage 4 (patch generation) and Stage 5 (sandboxed verification) — these are your highest-risk components per the spec. It checks quality, security issues, and test coverage against the diff.

```
/code-review
```

**Commit, then `/clear`**
Once a step is done and committed, `/clear` wipes conversational context so the next step starts clean — this matters a lot in a project with 6+ distinct pipeline stages, since stale context from Stage 1 work can otherwise bleed into how Claude approaches Stage 4. If you might want to return to the old context, note the session first (Claude Code keeps prior sessions resumable via `/resume`), then clear.

For long single-step sessions that are running fine but filling up context, use **`/compact`** instead of `/clear` — it summarizes history and keeps working rather than wiping it. Use **`/context`** any time to check how full you are before deciding which one you need.

---

## 3. Mapping Claude Code features to specific SPEC.md sections

| SPEC.md section | Recommended Claude Code approach |
|---|---|
| §5.3 Adapter interfaces | `/plan` → implement → `/code-review`. Keep this step isolated; everything else depends on it being clean. |
| §6 Stage 0–6 pipeline | One `/plan` + implement + `/code-review` cycle **per stage**, not all at once. Six small, verifiable steps beat one giant one. |
| §6 Stage 5 (Docker verify) | Flagged as highest-risk in the spec — build it as its own isolated session. Use `/permissions` to allow `Bash(docker *)` explicitly rather than broad Bash access. |
| §9 LLM prompts (`llm/prompts/*.md`) | Iterate on these directly as files — ask Claude to draft, then test against 2–3 example tickets before moving on. Don't let prompt-tuning block pipeline wiring; stub with a fixed response first. |
| §11 Evaluation harness | Good candidate for a **custom skill** (`.claude/skills/eval/SKILL.md`) since you'll invoke it constantly: `/eval` → runs the harness against fixtures and prints the resolution/false-fix/handoff table. See §5 below. |
| §12 Security constraints | Add these as permanent rules in `CLAUDE.md` via `/memory` (e.g. "never auto-merge PRs," "PRs are always opened as drafts") so Claude self-enforces them across every session, not just when reminded. |

---

## 4. Parallelizing work with `/batch`

Once the adapter interfaces and pipeline skeleton exist (build-order steps 1–2 done), several remaining stages are largely independent of each other — e.g. Stage 2 (classify) and Stage 3 (locate) don't depend on each other's internals, only on the shared interfaces.

`/batch` researches the codebase, decomposes work into independent units, presents a plan, and — once you approve — spawns one background agent per unit in an isolated git worktree, each running tests and opening a PR.

```
/batch Implement Stage 2 (classify) and Stage 3 (locate) from SPEC.md
Section 6, independently. Both depend only on the pipeline interfaces
already merged in main.
```

Use this once you trust the codebase's test coverage — it's most valuable in the back half of the build, not on day one while interfaces are still shifting.

---

## 5. Building your own Resolve-specific commands (skills)

Anything you'll type more than twice belongs in `.claude/skills/<name>/SKILL.md`. Two worth building early:

**`/eval`** — runs the evaluation harness from SPEC.md §11 and prints the report table.

```markdown
---
name: eval
description: Run the Resolve evaluation harness against all fixtures and report resolution/false-fix/handoff rates
allowed-tools: Bash(pytest *), Read
---
Run the evaluation harness:
1. Execute `pytest src/resolve/eval/harness.py -v`
2. Parse the results and print a markdown table with resolution rate,
   partial rate, handoff rate, and false-fix rate
3. Flag if false-fix rate is above 10% (SPEC.md §15 success criteria)
```

**`/new-adapter`** — scaffolds a new tracker or code-host adapter from the interface contract, so adding a fifth tracker later (per SPEC.md's platform-agnostic goal) is a one-liner instead of a fresh explanation each time.

```markdown
---
name: new-adapter
description: Scaffold a new TrackerAdapter or CodeHostAdapter implementation
argument-hint: [tracker|code] [name]
---
Create a new adapter for $ARGUMENTS following the interface contract in
SPEC.md Section 5.3. Implement all required methods, add it to the
adapters/ directory per Section 10's repo layout, and add a matching
unit test using a mocked MCP response.
```

Once these exist, invoking `/eval` after every pipeline change becomes second nature — which is exactly the discipline SPEC.md §11 asks for ("the harness should exist by the time you have Stages 0–6 working end-to-end on even a single fixture").

---

## 6. MCP-specific commands

Since Resolve's entire architecture is MCP-based (SPEC.md §5), you'll use:

**`/mcp`**
Manage MCP server connections and auth from inside a session. Once a server is connected, its own prompts become available as `/mcp__[server]__[prompt]` commands. Use this when wiring up real adapters in build-order step 6 — connect one real tracker (e.g. GitHub Issues, since it doubles as both tracker and code host and needs only one MCP connection to test both roles) before adding others.

```
/mcp
```

Recommended sequence per SPEC.md's build order: get the **local filesystem adapters** fully working first (no `/mcp` needed at all), and only reach for `/mcp` once Stages 0–6 pass against local fixtures end-to-end. This avoids debugging MCP auth issues and pipeline logic bugs at the same time.

---

## 7. Cost and model control

**`/model`** and **`/effort`**
Not every step needs your top-tier model at maximum reasoning. Reasonable defaults for this project:
- Interface/scaffolding work, adapter boilerplate, test-writing → lighter model, lower effort
- Stage 2 (classify) and Stage 4 (generate patch) prompt design, and the Stage 5 Docker sandbox logic → higher effort, since these are the parts SPEC.md flags as highest-risk

**`/cost`**
Check token usage periodically, especially once `/batch` is spawning multiple parallel agents — worth a glance before and after any batch run.

---

## 8. Quick-reference: the 90%-of-the-time set

For a project this size, you'll live in a small subset day-to-day:

```
/init            once, at the start
/memory          whenever an architecture decision needs to become a permanent rule
/plan             before any multi-file change
/diff             before accepting a change
/code-review      after any stage implementation
/clear            between build-order steps
/compact          mid-step, if context is filling up
/eval             (your custom skill) after any pipeline-affecting change
/mcp              only once local-fixture testing is solid
/batch            only once interfaces are stable and test coverage exists
```

Everything else — `/context`, `/cost`, `/rewind`, `/branch`, `/security-review`, `/doctor` — is there for the moments you need it, not the default loop.
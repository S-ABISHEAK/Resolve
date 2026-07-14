# Resolve — Autonomous Cross-Platform Issue Resolver

**Project specification (v1.0)**

---

## 1. One-line summary

Resolve is a terminal-first agentic CLI that takes a ticket from any supported issue tracker, autonomously resolves a well-defined class of engineering tickets end-to-end — from ticket to verified draft pull request — and reports its work back to the tracker, using the Model Context Protocol (MCP) to stay platform-agnostic.

---

## 2. Problem statement

Engineering teams lose significant time to context-switching between customer-facing ticket systems (Jira, Zendesk, Linear, GitHub Issues, GitLab Issues, ServiceNow, etc.) and developer environments (GitHub, GitLab, Bitbucket, local repositories). A single bug ticket typically forces an engineer to:

1. Read the customer-facing report in the ticket tracker
2. Copy or reformat logs, stack traces, and reproduction steps
3. Locate the right repository and file
4. Reproduce the issue locally
5. Draft a fix and write a regression test
6. Open a pull request
7. Update the ticket status and post a link back

This happens across four or five disconnected tools. Multiplied over hundreds of tickets per sprint, the friction is enormous, and it remains one of the least-automated parts of the modern SDLC.

---

## 3. Core design principle: honest autonomy

Resolve does not claim to fix arbitrary bugs. It targets a deliberately scoped set of ticket categories where autonomous resolution is realistically achievable and measurable. Every run terminates in one of three transparent outcomes:

1. **`AUTONOMOUS_FIX`** — full pipeline succeeded, verified draft PR opened, ticket updated.
2. **`DRAFT_UNVERIFIED`** — patch was generated but verification was inconclusive; PR is opened as draft, ticket is commented on but not transitioned. Requires human review.
3. **`HUMAN_HANDOFF`** — ticket falls outside the supported scope or confidence was too low at some stage. No code changes are made. A structured triage summary is posted back to the ticket.

This tri-state contract is a first-class part of the design. It is what makes the "autonomous" claim defensible.

---

## 4. Supported ticket categories (MVP scope)

Resolve v1 handles four categories where pattern-based resolution is tractable:

1. **Dependency and version bumps** — updating a library version in a manifest file, verified by the existing test suite. (e.g. Dependabot-style bumps that need a small code adjustment.)
2. **Config and environment drift** — corrections to YAML, JSON, TOML, `.env`, or infrastructure config files where the ticket description or logs point to a specific misconfiguration.
3. **Flaky-test triage** — identifying intermittently failing tests via CI history, then either quarantining them with a linked ticket or applying a straightforward fix (e.g. removing timing dependencies).
4. **Log-linked null-reference / type errors with existing test coverage** — bugs where the ticket contains a stack trace pointing at a specific file and line, and the surrounding function has existing tests that can validate the fix.

Any ticket not classified into one of these four categories with sufficient confidence is handed off to a human. This is a feature, not a limitation.

---

## 5. Platform-agnostic architecture

Resolve is designed so that no core logic depends on a specific ticket tracker or code hosting platform. All external systems are accessed through the Model Context Protocol (MCP). The agent speaks MCP; adapters translate between MCP and the underlying platform.

### 5.1 Ticket tracker adapters (any one or more can be enabled)

- Atlassian (Jira / Confluence / Opsgenie) via the official Atlassian MCP Server
- Zendesk via the Swifteq enterprise Zendesk MCP Server or equivalent
- Linear via a Linear MCP server
- GitHub Issues via the GitHub MCP Server (dual role — see below)
- GitLab Issues via the GitLab MCP Server
- ServiceNow, Freshdesk, or others via community/custom MCP servers

### 5.2 Code hosting adapters (any one or more can be enabled)

- GitHub via the GitHub MCP Server
- GitLab via the GitLab MCP Server
- Bitbucket via a Bitbucket MCP server
- Local filesystem (for testing, development, or air-gapped use)

### 5.3 Required capabilities (contract)

Every ticket tracker adapter must expose, via MCP tool calls:
- `get_ticket(ticket_id)` — returns structured ticket data (title, description, comments, attachments, custom fields, status)
- `add_comment(ticket_id, body)` — posts a comment
- `transition_ticket(ticket_id, target_status)` — moves the ticket in its workflow
- `search_tickets(query)` — for batch mode

Every code hosting adapter must expose:
- `clone_or_fetch_repo(repo_ref, ref)` — makes the repo contents available
- `get_file(repo_ref, path, ref)` — reads a specific file
- `search_code(repo_ref, query)` — literal and/or semantic code search
- `open_pull_request(repo_ref, branch, title, body, draft)` — opens a PR
- `list_ci_runs(repo_ref, branch)` — for flaky-test triage

Adapters that don't yet support a capability degrade gracefully (e.g. flaky-test category disabled if `list_ci_runs` is unavailable).

---

## 6. The agent pipeline (Stage 0 – Stage 6)

Every ticket flows through this seven-stage pipeline. Each stage has a defined input, output, and confidence signal.

### Stage 0 — Repo resolution

**Goal:** Determine which repository the ticket maps to.

**Strategy, in order:**
1. Explicit mapping from `resolve.config.yaml` (ticket project/component → repo)
2. Ticket metadata (component field, custom "affected service" field, linked wiki/architecture page)
3. Org-wide code search fallback via the code hosting MCP server, using error strings or symbol names from the ticket
4. If confidence < threshold, prompt for human confirmation

**Output:** `{repo_ref, confidence, resolution_method}`

### Stage 1 — Fetch

**Goal:** Pull all relevant ticket data via the ticket tracker MCP adapter.

**Actions:** Call `get_ticket`, parse title, description, comments, and attachments. Separate free-form human text from raw logs/stack traces using regex + a lightweight LLM classifier pass.

**Output:** `{ticket_meta, human_context, log_content, attachments}`

### Stage 2 — Classify

**Goal:** Decide whether the ticket falls into one of the four supported categories, and with what confidence.

**Actions:** LLM call with a fixed rubric. Returns a category label and a confidence score in `[0.0, 1.0]`.

**Gate:** If `confidence < CLASSIFICATION_THRESHOLD` (default 0.75) → `HUMAN_HANDOFF` with structured triage summary.

**Output:** `{category, confidence}`

### Stage 3 — Locate

**Goal:** Isolate the exact code location(s) implicated by the ticket.

**Strategy:**
- If a stack trace with file/line is present → go directly to it via `get_file`.
- Otherwise → hybrid retrieval: literal search (ripgrep-style) for error strings and symbol names, plus embedding-based semantic search over function signatures and docstrings. Rerank and pick top candidates.

**Output:** `{files: [{path, line_range, evidence}], confidence}`

### Stage 4 — Generate

**Goal:** Produce a minimal patch and a regression test.

**Constraints:**
- Prompt is scoped and includes only the relevant function(s), the exception/error, and the ticket description.
- LLM is instructed to produce the smallest correct diff, plus at least one new test case that would have caught the original bug.
- Output is validated as a well-formed unified diff before proceeding.

**Output:** `{diff, new_tests, rationale}`

### Stage 5 — Verify

**Goal:** Prove the patch works in an isolated environment.

**Actions:**
1. Spin up a Docker container with the repo checked out.
2. Detect the project's build/test tooling from manifest files (`package.json`, `pyproject.toml`, `pom.xml`, `Cargo.toml`, `go.mod`, etc.).
3. Run the existing test suite → must pass.
4. Run the new regression test → must pass.
5. If any step fails: one retry with failure output fed back to Stage 4. Second failure → downgrade to `DRAFT_UNVERIFIED`.

**Output:** `{verification_status: PASS | FAIL, test_results, container_log_url}`

### Stage 6 — Finalize

**Goal:** Land the result back on both platforms.

**Actions:**
- Open a draft pull request via the code hosting MCP adapter, linked to the ticket ID, with the diff, regression test, and a summary of what was changed and why.
- Post a comment on the ticket via the ticket tracker MCP adapter with the PR link and a one-paragraph summary.
- If `AUTONOMOUS_FIX`: transition the ticket to the configured "in review" status.
- If `DRAFT_UNVERIFIED`: leave the ticket in its current status, comment noting human review is required.

**Output:** `{outcome, pr_url, ticket_updated}`

---

## 7. User experience

### 7.1 Installation and setup

```bash
# Install
pip install resolve-cli
# or
npm install -g @yourname/resolve

# Configure MCP connections (interactive)
resolve init

# Set up ticket-tracker-to-repo mappings
resolve config set-mapping CHECKOUT github.com/org/checkout-service
resolve config set-mapping PAYMENTS github.com/org/payments-api
```

### 7.2 Single-ticket resolution

```bash
resolve issue --ticket=PROJ-4022
```

Streams staged progress to the terminal:

```
[0/6] Resolving target repository...
      ✓ Ticket project: CHECKOUT
      ✓ Mapped repo: github.com/org/checkout-service (from config)

[1/6] Fetching ticket from tracker...
      ✓ PROJ-4022: "Null pointer on checkout when cart is empty"
      ✓ Logs attached (3 stack traces found)

[2/6] Classifying ticket...
      ✓ Category: log-linked-null-reference (confidence: 0.91)
      → Within supported scope, proceeding autonomously

[3/6] Locating relevant code...
      ✓ Candidate file: src/checkout/CartValidator.java:142

[4/6] Generating fix...
      ✓ Patch drafted (1 file, 6 lines changed)

[5/6] Verifying...
      ✓ 12/12 tests passed
      ✓ New regression test added

[6/6] Finalizing...
      ✓ Pull request drafted: github.com/org/checkout-service/pull/1842
      ✓ Ticket PROJ-4022 updated → status: "In Review"

Done in 47s. Resolution: AUTONOMOUS_FIX (verified)
```

### 7.3 Other modes

```bash
# Dry-run — generates diff and classification, does not open PR or touch tracker
resolve issue --ticket=PROJ-4022 --dry-run

# Batch mode — process a backlog
resolve batch --project=CHECKOUT --status="To Do"

# Explain mode — surface the agent's reasoning at each stage
resolve issue --ticket=PROJ-4022 --explain

# Show a run's full trace
resolve show PROJ-4022
```

### 7.4 Structured output

Every run also emits a machine-readable JSON record (stored in the local SQLite run history, and optionally streamed to stdout with `--json`):

```json
{
  "ticket_id": "PROJ-4022",
  "tracker": "jira",
  "repo": "github.com/org/checkout-service",
  "category": "log-linked-null-reference",
  "classification_confidence": 0.91,
  "outcome": "AUTONOMOUS_FIX",
  "files_changed": ["src/checkout/CartValidator.java"],
  "tests_run": 12,
  "tests_passed": 12,
  "new_tests_added": 1,
  "pr_url": "github.com/org/checkout-service/pull/1842",
  "duration_seconds": 47,
  "human_handoff": false,
  "handoff_reason": null,
  "stage_timings": { ... }
}
```

---

## 8. Configuration

Single YAML file at `~/.resolve/config.yaml` (or `./resolve.config.yaml` for project-local overrides):

```yaml
version: 1

# Ticket tracker adapters (one or more)
trackers:
  - name: primary-jira
    type: atlassian
    mcp_server: https://mcp.atlassian.com/...
    default: true
  - name: support-zendesk
    type: zendesk
    mcp_server: https://mcp.zendesk.example/...

# Code hosting adapters (one or more)
repos:
  - name: primary-github
    type: github
    mcp_server: https://mcp.github.com/...
    default: true

# Ticket-project-or-component → repo mappings
mappings:
  - match:
      tracker: primary-jira
      project: CHECKOUT
    repo:
      host: primary-github
      slug: org/checkout-service
  - match:
      tracker: primary-jira
      component: payments
    repo:
      host: primary-github
      slug: org/payments-api

# Behavior tuning
policy:
  classification_threshold: 0.75
  locate_confidence_threshold: 0.60
  auto_open_pr: true
  auto_transition_ticket: true
  in_review_status: "In Review"
  max_retry_on_verify_fail: 1

# Which categories are enabled
enabled_categories:
  - dependency-bump
  - config-drift
  - flaky-test
  - log-linked-null-reference
```

---

## 9. Tech stack

**Language and CLI**
- Python 3.12+
- `typer` for the CLI framework (subcommands: `init`, `config`, `issue`, `batch`, `show`, `eval`)
- `rich` for terminal output (staged progress, tables, colored status)

**Agent / LLM layer**
- `anthropic` Python SDK (Claude) for classification, generation, and reasoning
- Native tool use for MCP integration
- JSON-schema-constrained outputs for classification results and patch metadata

**MCP layer**
- `mcp` Python SDK for MCP client work
- Ticket adapters connect to whichever MCP server(s) the user configures (Atlassian, Zendesk, Linear, GitHub Issues, GitLab Issues, ServiceNow, custom)
- Code hosting adapters connect to GitHub / GitLab / Bitbucket / local-filesystem MCP servers

**Code retrieval**
- `ripgrep` (subprocess) for literal search
- `sentence-transformers` or Claude embeddings for semantic search
- `chromadb` or `sqlite-vss` for the local embedding index (per-repo, cached)

**Sandboxed verification**
- Docker via the `docker` Python SDK
- Language detection from manifest files (Node, Python, Java/Maven/Gradle, Rust, Go)
- Runs the project's real build/test tooling — no simulation

**Config, state, and logging**
- YAML for configuration (`ruamel.yaml`)
- SQLite for run history and the evaluation harness dataset
- Structured JSON logs (via `structlog`) written per run

**Evaluation harness**
- `pytest` with a fixture set of 40–50 known tickets (synthetic + anonymized real)
- GitHub Actions runs the harness on every push
- Outputs a Markdown report to the repo README with resolution rate, false-fix rate, average time-to-PR, and handoff rate

**Testing (of Resolve itself)**
- `pytest` for unit tests
- Mock MCP servers for CLI/agent unit tests
- Small throwaway repos + a mock tracker for integration tests

---

## 10. Repository layout

```
resolve/
├── README.md
├── SPEC.md                          # This file
├── pyproject.toml
├── resolve.config.example.yaml
├── src/
│   └── resolve/
│       ├── __init__.py
│       ├── cli.py                   # Typer entry point
│       ├── config.py                # Config loader + validation
│       ├── pipeline/
│       │   ├── stage0_repo.py
│       │   ├── stage1_fetch.py
│       │   ├── stage2_classify.py
│       │   ├── stage3_locate.py
│       │   ├── stage4_generate.py
│       │   ├── stage5_verify.py
│       │   └── stage6_finalize.py
│       ├── adapters/
│       │   ├── tracker/
│       │   │   ├── base.py          # TrackerAdapter interface
│       │   │   ├── atlassian.py
│       │   │   ├── zendesk.py
│       │   │   ├── linear.py
│       │   │   ├── github_issues.py
│       │   │   └── gitlab_issues.py
│       │   └── code/
│       │       ├── base.py          # CodeHostAdapter interface
│       │       ├── github.py
│       │       ├── gitlab.py
│       │       ├── bitbucket.py
│       │       └── local.py
│       ├── retrieval/
│       │   ├── ripgrep.py
│       │   └── embeddings.py
│       ├── verify/
│       │   ├── docker_runner.py
│       │   └── language_detect.py
│       ├── llm/
│       │   ├── client.py
│       │   └── prompts/
│       │       ├── classify.md
│       │       ├── generate_patch.md
│       │       └── triage_summary.md
│       ├── storage/
│       │   └── sqlite.py
│       └── eval/
│           ├── harness.py
│           └── fixtures/            # Synthetic + anonymized real tickets
├── tests/
│   ├── unit/
│   └── integration/
└── .github/
    └── workflows/
        └── eval.yml                 # Runs the harness on every push
```

---

## 11. Evaluation harness — the proof artifact

The harness is a fixed benchmark of 40–50 tickets, each with:
- A ticket payload (mimicking real tracker JSON)
- The associated repo state (as a git ref or archived tarball)
- A known-correct fix (or a known "should hand off" outcome)

On every push, GitHub Actions runs the entire agent against every fixture and produces a Markdown report:

| Metric | Value |
|---|---|
| Resolution rate (correct autonomous fix) | e.g. 62% |
| Partial rate (draft, unverified) | e.g. 18% |
| Handoff rate (correctly deferred) | e.g. 15% |
| False-fix rate (PR passed tests but did not fix the issue) | e.g. 5% |
| Average time-to-PR | e.g. 41s |

The false-fix rate is the most important number. It is what proves the tri-state contract is honest.

---

## 12. Security and safety

- The agent runs verification in isolated Docker containers with no network egress by default.
- PRs are always opened as drafts. Human approval is required before merge — Resolve never merges.
- Ticket transitions are limited to the configured `in_review_status`. Resolve does not close tickets.
- Secrets (MCP server tokens, API keys) are read from environment variables or the OS keyring, never stored in config files.
- Every action taken by the agent is logged with a full audit trail per run.

---

## 13. Non-goals (v1)

Explicitly out of scope for the first version:
- General-purpose bug fixing outside the four supported categories
- Merging pull requests
- Closing tickets or making customer-facing communications
- Fixes that require cross-repository changes
- Fixes that require new tests where none exist for the affected module
- Real-time monitoring / event-driven triggering (v1 is CLI-invoked; a webhook mode is a v2 candidate)

---

## 14. Build order

Recommended sequence for development:

1. **Interfaces first.** Define the `TrackerAdapter` and `CodeHostAdapter` abstract base classes and their contracts. Write a `LocalTracker` and `LocalCode` adapter that reads from filesystem fixtures — this unblocks all downstream work without needing any real MCP connection.
2. **Pipeline skeleton.** Wire Stages 0–6 with stub implementations that pass mock data through. Get the CLI streaming output working with `rich`.
3. **Stage 5 (verify) early.** The sandboxed Docker runner is the highest-risk component. Build it against a single language (Python or Node) first.
4. **Stage 2 and Stage 4 (LLM stages).** Implement the classifier and patch generator with careful prompt design and JSON-schema-constrained outputs.
5. **Stage 3 (locate).** Start with the easy path (stack trace present). Add hybrid retrieval only when needed.
6. **Real MCP adapters.** Wire up one real tracker (Atlassian or GitHub Issues) and one real code host (GitHub). Everything else follows the same interface.
7. **Evaluation harness.** Build the fixture set and the CI job. This should exist by the time you have Stages 0–6 working end-to-end on even a single fixture.
8. **Second tracker + second code host.** Prove the platform-agnostic claim by adding one more of each and running the harness against both.

---

## 15. Success criteria for v1

- End-to-end resolution works on at least two ticket trackers and two code hosts, with no code-level coupling to any specific platform.
- Evaluation harness reports on at least 40 fixtures.
- False-fix rate is below 10%.
- The tri-state outcome contract holds in every case — no run silently corrupts a repo or ticket.
- README documents the harness results honestly, including failure modes.

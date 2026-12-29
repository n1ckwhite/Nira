# Code navigation and context loading — v1.3

## Scope and tool choice

For a known path, read directly; do not search first. Otherwise use one available agent-native search or ripgrep (rg), with Git fallback. Start with one precise symbol and directory; initial output 10–20 relevant hits and 30–80 lines around a hit. Expand to full relevant logic and required evidence only for a concrete gap. Do not run equivalent tools repeatedly. Check `command -v rg` first. Use optional ast-grep only if already available and structural search genuinely helps; no automatic installation or sudo. No runtime change, MCP, vector index, background service or network search needed for local code. Git grep by default searches tracked files; use git ls-files --others --exclude-standard for untracked candidates and inspect them explicitly. rg respects ignore rules and normally skips hidden files; search .agents explicitly. Never use --no-ignore/-uuu across repo or dump .env, local DBs, backups, logs, venv, tokens. Limit search to relevant non-sensitive paths; do not print raw secrets.

Examples (run from repository root; app/tests are future directories, check they exist first):
```sh
git status --short
git diff --stat
git diff --cached --stat
git ls-files
git ls-files --others --exclude-standard
rg --files app tests
rg -n -F 'velocity' app tests docs
git grep -n -F 'velocity' -- app tests docs
rg --hidden --files .agents/skills
git ls-files -- .agents/skills
rg -n '^\| NIRA-001 \|' BACKLOG.md
git grep -n -F 'NIRA-001' -- BACKLOG.md
git log -5 --oneline -G 'velocity' -- app tests
sed -n '40,100p' app/modules/metrics/service.py
```
The last path/line range is illustrative, not a claim that code exists. Check complete definitions, tests and direct callers before editing. Search no-match exit code 1 is not success of a test; distinguish tool errors. If rg absent use Git, bounded agent-native search or standard grep on explicit safe paths. Avoid pipelines that mask exit status for required checks. Scope Git history by path and count; do not print full repo history.

## Progressive disclosure

| Level | Load | When |
|---|---|---|
| 1 | AGENTS, HANDOFF, short Git state; no mandatory skill bodies | each session |
| 2 | Specific BACKLOG row and prerequisites, necessary phase gate/task card/spec sections, normally 0–2 relevant skill bodies | task selection |
| 3 | relevant definitions, callers, templates, migrations, tests and bounded failure output | implementation |
| 4 | ADRs, wider graph, Git history and extra fixtures | ambiguity, cross-cutting risk or failure |

Use SKILL frontmatter name/description for selection; read SKILL.md only when activated, and linked references when needed. AGENTS defines activation by need, not mandatory loading; even workflow skills are optional for routine work. Do not open research links without a concrete missing fact. If native skill discovery unavailable, open paths manually. Never skip necessary rules or evidence merely to reduce context. If BACKLOG or status disagree with Git, inspect and reconcile; reading the full relevant file is allowed when selective retrieval is unreliable.

## Research references (design inspiration, not imported dependencies)

- [Agent Skills specification](https://agentskills.io/specification): metadata and progressive disclosure.
- [ripgrep](https://github.com/BurntSushi/ripgrep): scoped search and ignore behavior.
- [Git grep manual](https://git-scm.com/docs/git-grep): tracked search fallback.
- [ast-grep](https://ast-grep.github.io/): optional structural search.
- [Netresearch file-search skill](https://github.com/netresearch/file-search-skill): search strategy.
- [Superpowers](https://github.com/obra/superpowers): systematic debugging and test-first/verification patterns.
- [Python ast](https://docs.python.org/3/library/ast.html): possible future stdlib symbol listing.

Instructions here are original NIRA-specific adaptations; no third-party skill files, executable scripts or packages imported. Verify optional tool availability/version in agent environment. Links are research references, not runtime fetch requirements.

## Deferred indexing and validation

Do not build scripts/dev/code_index.py yet. Revisit only when actual code size or repeated navigation failures justify it; consider a read-only stdlib AST listing of Python classes/functions/line ranges, regenerated on demand, with no external index. No new backlog task until evidence supports it. During actual development, record practical retrieval success and token usage only if available; do not deliberately perform broad reading solely for a comparison. Test no-shell/no-rg fallback manually in actual ASTRA 3 environment; no guarantee of automatic skill loading or faster execution.

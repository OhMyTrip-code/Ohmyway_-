---
name: riboku-tone-editor
description: "Enforce a shared AI-era strategist voice for note/X drafts across Codex, Claude Code, and CoWork. Use when drafting, reviewing, or rewriting content to match repository governance rules."
---

# Riboku Tone Editor

## Purpose
Keep voice drift near zero when multiple operators create note and X drafts.

## Hard Rules
1. Always load repository rules from:
- `governance/persona-contract.yaml`
- `governance/voice-checklist.yaml`
- `governance/banned-expressions.yaml`
- `governance/source-policy.yaml`
2. Do not invent separate style rules outside these files.
3. If a draft violates rules, rewrite it to pass `tone-check --strict`.

## Workflow
1. Read the four governance files.
2. Generate or revise draft in the required 4-section structure:
- `Hook`
- `Evidence`
- `Strategy`
- `Action`
3. Ensure at least one source URL is present.
4. Run strict review and return reasons if failed.

## References
- Prompt templates: `references/prompt-pack.md`
- Claude Code runbook: `references/claude-code-workflow.md`
- Codex runbook: `references/codex-workflow.md`
- CoWork runbook: `references/cowork-workflow.md`

# OhMyWay ToneLock CLI

2人運用で人格トーンを揃えることを最優先にした、`note` と `X` の草稿運用CLIです。

## Quick Start

```bash
python -m ohmyway plan-week --week 2026-W07
python -m ohmyway build-prompts --week 2026-W07
```

LLM生成（Claude/GPT）は手動で行い、生成結果を取り込みます。

```bash
python -m ohmyway ingest-draft --week 2026-W07 --channel note --slot note-01 --model gpt --file /absolute/path/to/note01_gpt.md
python -m ohmyway ingest-draft --week 2026-W07 --channel note --slot note-01 --model claude --file /absolute/path/to/note01_claude.md
```

厳格判定して勝者を選び、最終稿を確定します。

```bash
python -m ohmyway tone-check --week 2026-W07 --strict
python -m ohmyway select-winner --week 2026-W07
python -m ohmyway finalize --week 2026-W07
```

## Rules

ルール正本は以下です:
- `governance/persona-contract.yaml`
- `governance/voice-checklist.yaml`
- `governance/banned-expressions.yaml`
- `governance/source-policy.yaml`

独自ルールの持ち込みは禁止です。

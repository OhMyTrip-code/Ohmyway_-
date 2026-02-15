# CoWork Workflow

1. Pull latest repository state.
2. Read `governance/*.yaml`.
3. Execute CLI flow:
   - `plan-week`
   - `build-prompts`
   - `ingest-draft`
   - `tone-check --strict`
   - `select-winner`
   - `finalize`
4. If any draft fails strict checks, rewrite and re-ingest until pass.

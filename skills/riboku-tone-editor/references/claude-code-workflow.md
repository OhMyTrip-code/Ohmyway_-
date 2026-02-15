# Claude Code Workflow

1. Run:
```bash
python -m ohmyway plan-week --week <YYYY-Www>
python -m ohmyway build-prompts --week <YYYY-Www>
```
2. Open prompt files under `content/prompts/<YYYY-Www>/`.
3. Generate drafts with Claude and GPT, then save each result locally.
4. Ingest both drafts:
```bash
python -m ohmyway ingest-draft --week <YYYY-Www> --channel note --slot note-01 --model claude --file <path>
python -m ohmyway ingest-draft --week <YYYY-Www> --channel note --slot note-01 --model gpt --file <path>
```
5. Run strict check:
```bash
python -m ohmyway tone-check --week <YYYY-Www> --strict
python -m ohmyway select-winner --week <YYYY-Www>
python -m ohmyway finalize --week <YYYY-Www>
```

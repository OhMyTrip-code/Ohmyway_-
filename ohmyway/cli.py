from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


WEEK_PATTERN = re.compile(r"^\d{4}-W\d{2}$")
URL_PATTERN = re.compile(r"https?://[^\s)\]>]+", re.IGNORECASE)
CHANNELS = {"note", "x"}
MODELS = {"gpt", "claude"}
DEFAULT_ANGLES = [
    "危機提起",
    "意思決定の再設計",
    "優先順位の見直し",
    "行動計画",
    "失敗回避",
]
FALLBACK_TOPICS = [
    {
        "title": "AI時代の就活で評価される再現性の高い行動設計",
        "url": "https://example.com/fallback-reproducibility",
    },
    {
        "title": "外資ITとコンサルを比較する時に見るべき3つの指標",
        "url": "https://example.com/fallback-comparison",
    },
    {
        "title": "戦略的休学を選ぶ判断軸と失敗パターン",
        "url": "https://example.com/fallback-gapyear",
    },
]


class CLIError(RuntimeError):
    pass


@dataclass(frozen=True)
class Paths:
    base: Path
    governance_dir: Path
    skills_dir: Path
    content_dir: Path
    data_dir: Path
    reports_dir: Path


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _extract_urls(text: str) -> list[str]:
    urls = [m.group(0).rstrip(".,)") for m in URL_PATTERN.finditer(text)]
    deduped: list[str] = []
    seen: set[str] = set()
    for url in urls:
        if url not in seen:
            deduped.append(url)
            seen.add(url)
    return deduped


def _validate_week(week: str) -> None:
    if not WEEK_PATTERN.match(week):
        raise CLIError("Week must be in YYYY-Www format, e.g., 2026-W07.")


def _ensure_repo_layout(paths: Paths) -> None:
    required = [
        paths.governance_dir,
        paths.skills_dir,
        paths.content_dir / "ideas" / "inbox",
        paths.content_dir / "prompts",
        paths.content_dir / "drafts",
        paths.content_dir / "final",
        paths.data_dir / "topics",
        paths.data_dir / "rss_raw",
        paths.reports_dir / "tone-check",
        paths.base / "src" / "ohmyway",
        paths.base / "tests",
    ]
    for directory in required:
        directory.mkdir(parents=True, exist_ok=True)


def _paths(base_dir: Path) -> Paths:
    return Paths(
        base=base_dir,
        governance_dir=base_dir / "governance",
        skills_dir=base_dir / "skills",
        content_dir=base_dir / "content",
        data_dir=base_dir / "data",
        reports_dir=base_dir / "reports",
    )


def _load_json_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise CLIError(f"Required file not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CLIError(f"Failed to parse JSON-compatible YAML file: {path}") from exc


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _load_governance(paths: Paths) -> dict[str, dict[str, Any]]:
    files = {
        "persona": paths.governance_dir / "persona-contract.yaml",
        "checklist": paths.governance_dir / "voice-checklist.yaml",
        "banned": paths.governance_dir / "banned-expressions.yaml",
        "source": paths.governance_dir / "source-policy.yaml",
    }
    return {key: _load_json_yaml(file_path) for key, file_path in files.items()}


def _discover_ideas(paths: Paths) -> list[dict[str, Any]]:
    inbox = paths.content_dir / "ideas" / "inbox"
    ideas: list[dict[str, Any]] = []
    for file_path in sorted(inbox.glob("*.md")):
        text = file_path.read_text(encoding="utf-8")
        title = file_path.stem
        for line in text.splitlines():
            candidate = line.strip()
            if not candidate:
                continue
            title = candidate.lstrip("#").strip() or title
            break
        ideas.append(
            {
                "id": file_path.stem,
                "title": title,
                "url": (_extract_urls(text) or [""])[0],
                "source": "idea",
                "idea_file": str(file_path.relative_to(paths.base)),
            }
        )
    return ideas


def _load_seed_topics(paths: Paths) -> list[dict[str, str]]:
    topic_file = paths.data_dir / "rss_raw" / "default_topics.json"
    if topic_file.exists():
        data = _load_json_yaml(topic_file)
        raw_topics = data.get("topics", [])
        topics: list[dict[str, str]] = []
        for item in raw_topics:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            url = str(item.get("url", "")).strip()
            if title:
                topics.append({"title": title, "url": url, "source": "rss_seed"})
        if topics:
            return topics
    return [{**topic, "source": "fallback"} for topic in FALLBACK_TOPICS]


def _load_top_themes(paths: Paths) -> list[dict[str, str]]:
    metrics_file = paths.data_dir / "metrics" / "weekly.csv"
    if not metrics_file.exists():
        return []
    scored: list[tuple[float, str]] = []
    with metrics_file.open(encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            theme = (row.get("theme") or "").strip()
            if not theme:
                continue
            try:
                score = float(row.get("note_readthrough", "0"))
            except ValueError:
                continue
            scored.append((score, theme))
    scored.sort(reverse=True, key=lambda item: item[0])
    top = []
    for _, theme in scored[:3]:
        top.append(
            {
                "title": f"{theme}をAI時代のキャリア戦略として再設計する",
                "url": "https://example.com/high-readthrough-theme",
                "source": "high_readthrough",
            }
        )
    return top


def _expected_slots() -> list[dict[str, str]]:
    slots: list[dict[str, str]] = []
    for idx in range(1, 5):
        slots.append({"channel": "note", "slot": f"note-{idx:02d}"})
    for idx in range(1, 8):
        slots.append({"channel": "x", "slot": f"x-{idx:02d}"})
    return slots


def _unique_topics(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: list[dict[str, Any]] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = candidate["title"].strip()
        if key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique


def command_plan_week(paths: Paths, week: str) -> None:
    _validate_week(week)
    _ensure_repo_layout(paths)

    ideas = _discover_ideas(paths)
    candidates = ideas + _load_top_themes(paths) + _load_seed_topics(paths)
    candidates = _unique_topics(candidates)
    if not candidates:
        candidates = [{**topic, "source": "fallback"} for topic in FALLBACK_TOPICS]

    slots = _expected_slots()
    selected: list[dict[str, Any]] = []
    for idx, slot in enumerate(slots):
        topic = candidates[idx % len(candidates)]
        selected.append(
            {
                "id": f"{week}:{slot['slot']}",
                "week": week,
                "slot": slot["slot"],
                "channel": slot["channel"],
                "topic": topic["title"],
                "angle": DEFAULT_ANGLES[idx % len(DEFAULT_ANGLES)],
                "evidence_urls": [topic.get("url", "")] if topic.get("url") else [],
                "source": topic.get("source", "unknown"),
                "idea_file": topic.get("idea_file"),
            }
        )

    payload = {
        "week": week,
        "generated_at": _now_iso(),
        "slots": selected,
        "summary": {
            "note_slots": 4,
            "x_slots": 7,
            "ideas_used": len([c for c in selected if c["source"] == "idea"]),
        },
    }
    _write_json(paths.data_dir / "topics" / f"{week}.json", payload)
    print(f"Planned week {week}: note=4, x=7")


def _load_week_plan(paths: Paths, week: str) -> dict[str, Any]:
    plan_file = paths.data_dir / "topics" / f"{week}.json"
    if not plan_file.exists():
        raise CLIError(f"Week plan not found: {plan_file}. Run plan-week first.")
    return _load_json_yaml(plan_file)


def command_build_prompts(paths: Paths, week: str) -> None:
    _validate_week(week)
    _ensure_repo_layout(paths)
    governance = _load_governance(paths)
    plan = _load_week_plan(paths, week)

    persona = governance["persona"]
    checklist = governance["checklist"]
    source_policy = governance["source"]
    required_sections = checklist.get("required_sections", ["Hook", "Evidence", "Strategy", "Action"])
    section_block = "\n".join(f"{section}:" for section in required_sections)
    rule_block = (
        f"- Persona: {persona.get('persona', 'AI時代の戦略家')}\n"
        f"- Honorific required: {persona.get('style', {}).get('honorific_required', True)}\n"
        f"- Energy level: {persona.get('style', {}).get('energy_level', 'high')}\n"
        f"- Source required: {source_policy.get('source_required', True)}\n"
    )

    written: list[dict[str, str]] = []
    for slot in plan.get("slots", []):
        channel = slot["channel"]
        slot_id = slot["slot"]
        slot_dir = paths.content_dir / "prompts" / week / channel
        slot_dir.mkdir(parents=True, exist_ok=True)
        evidence = ", ".join(slot.get("evidence_urls", [])) or "none"

        for model in sorted(MODELS):
            model_hint = "Short, sharp, and concrete." if channel == "x" else "Detailed and structured."
            prompt = (
                f"# Task\n"
                f"Draft one {channel} post in Japanese.\n\n"
                f"# Governance (must follow)\n{rule_block}\n"
                f"# Slot\n"
                f"- Week: {week}\n"
                f"- Slot: {slot_id}\n"
                f"- Topic: {slot['topic']}\n"
                f"- Angle: {slot['angle']}\n"
                f"- Evidence URLs: {evidence}\n"
                f"- Model target: {model}\n"
                f"- Extra guidance: {model_hint}\n\n"
                f"# Output format (exact labels)\n"
                f"{section_block}\n"
            )
            file_path = slot_dir / f"{slot_id}_{model}.txt"
            file_path.write_text(prompt, encoding="utf-8")
            written.append(
                {
                    "slot": slot_id,
                    "channel": channel,
                    "model": model,
                    "path": str(file_path.relative_to(paths.base)),
                }
            )

    _write_json(paths.content_dir / "prompts" / week / "index.json", {"week": week, "prompts": written})
    print(f"Built prompts for week {week}: {len(written)} files")


def _manifest_path(paths: Paths, week: str) -> Path:
    return paths.content_dir / "drafts" / week / "manifest.json"


def _load_manifest(paths: Paths, week: str) -> dict[str, Any]:
    manifest = _manifest_path(paths, week)
    if not manifest.exists():
        return {"week": week, "generated_at": _now_iso(), "drafts": []}
    return _load_json_yaml(manifest)


def _upsert_manifest_draft(manifest: dict[str, Any], draft_record: dict[str, Any]) -> None:
    drafts = manifest.setdefault("drafts", [])
    for idx, draft in enumerate(drafts):
        if draft.get("id") == draft_record["id"]:
            drafts[idx] = draft_record
            return
    drafts.append(draft_record)


def command_ingest_draft(paths: Paths, week: str, channel: str, slot: str, model: str, source_file: Path) -> None:
    _validate_week(week)
    if channel not in CHANNELS:
        raise CLIError("Channel must be one of: note, x")
    if model not in MODELS:
        raise CLIError("Model must be one of: gpt, claude")
    if not source_file.exists():
        raise CLIError(f"Draft file not found: {source_file}")

    _ensure_repo_layout(paths)
    text = source_file.read_text(encoding="utf-8")
    urls = _extract_urls(text)
    draft_dir = paths.content_dir / "drafts" / week / channel
    draft_dir.mkdir(parents=True, exist_ok=True)
    destination = draft_dir / f"{slot}_{model}.md"
    destination.write_text(text, encoding="utf-8")

    draft_id = f"{week}:{channel}:{slot}:{model}"
    record = {
        "id": draft_id,
        "week": week,
        "channel": channel,
        "slot": slot,
        "model": model,
        "path": str(destination.relative_to(paths.base)),
        "source_urls": urls,
        "char_count": len(text.replace("\n", "")),
        "score": None,
        "status": "ingested",
        "updated_at": _now_iso(),
    }
    manifest = _load_manifest(paths, week)
    _upsert_manifest_draft(manifest, record)
    manifest["updated_at"] = _now_iso()
    _write_json(_manifest_path(paths, week), manifest)
    print(f"Ingested draft: {draft_id}")


def _has_section(text: str, section: str) -> bool:
    pattern = re.compile(rf"(?im)^\s*{re.escape(section)}\s*:")
    return bool(pattern.search(text))


def _contains_any(text: str, words: list[str]) -> bool:
    return any(word in text for word in words)


def _heuristic_semantic_score(
    text: str,
    checklist: dict[str, Any],
    urls: list[str],
    deterministic_reasons: list[str],
) -> int:
    required_sections = checklist.get("required_sections", ["Hook", "Evidence", "Strategy", "Action"])
    score = 10
    if all(_has_section(text, section) for section in required_sections):
        score += 20
    if urls:
        score += 10

    polite_markers = checklist.get("polite_markers", [])
    polite_count = sum(text.count(marker) for marker in polite_markers)
    if polite_count >= int(checklist.get("polite_marker_min_count", 2)):
        score += 10

    if _contains_any(text, checklist.get("required_strategy_markers", [])):
        score += 15
    if _contains_any(text, checklist.get("required_risk_markers", [])):
        score += 15
    if _contains_any(text, checklist.get("required_action_markers", [])):
        score += 15

    compact_len = len(text.replace("\n", "").strip())
    if 180 <= compact_len <= 2400:
        score += 5

    score -= min(20, len(deterministic_reasons) * 5)
    return max(0, min(100, score))


def _load_manual_semantic_scores(paths: Paths, week: str) -> dict[str, int]:
    score_file = paths.content_dir / "drafts" / week / "semantic_scores.json"
    if not score_file.exists():
        return {}
    payload = _load_json_yaml(score_file)
    raw_scores = payload.get("scores", payload)
    scores: dict[str, int] = {}
    if isinstance(raw_scores, dict):
        for key, value in raw_scores.items():
            try:
                scores[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
    return scores


def _run_deterministic_checks(
    draft: dict[str, Any],
    text: str,
    checklist: dict[str, Any],
    source_policy: dict[str, Any],
    banned: dict[str, Any],
) -> tuple[list[str], list[str]]:
    reasons: list[str] = []
    urls = _extract_urls(text)
    required_sections = checklist.get("required_sections", ["Hook", "Evidence", "Strategy", "Action"])
    for section in required_sections:
        if not _has_section(text, section):
            reasons.append(f"MISSING_SECTION_{section.upper()}")

    polite_markers = checklist.get("polite_markers", [])
    polite_count = sum(text.count(marker) for marker in polite_markers)
    if polite_count < int(checklist.get("polite_marker_min_count", 2)):
        reasons.append("POLITE_STYLE_LOW")

    if bool(source_policy.get("source_required", True)):
        min_urls = int(source_policy.get("min_source_urls", 1))
        if len(urls) < min_urls:
            reasons.append("MISSING_SOURCE_URL")

    strategy_markers = checklist.get("required_strategy_markers", [])
    if strategy_markers and not _contains_any(text, strategy_markers):
        reasons.append("MISSING_STRATEGY_MARKER")

    risk_markers = checklist.get("required_risk_markers", [])
    if risk_markers and not _contains_any(text, risk_markers):
        reasons.append("MISSING_RISK_MARKER")

    action_markers = checklist.get("required_action_markers", [])
    if action_markers and not _contains_any(text, action_markers):
        reasons.append("MISSING_ACTION_MARKER")

    x_max = int(checklist.get("x_max_chars", 280))
    if draft["channel"] == "x":
        compact_len = len(text.replace("\n", ""))
        if compact_len > x_max:
            reasons.append("X_CHAR_LIMIT_EXCEEDED")

    for expression in banned.get("banned_expressions", []):
        if expression and expression in text:
            reasons.append("BANNED_EXPRESSION_DETECTED")
            break

    return reasons, urls


def command_tone_check(paths: Paths, week: str, strict: bool) -> None:
    _validate_week(week)
    _ensure_repo_layout(paths)
    governance = _load_governance(paths)
    manifest = _load_manifest(paths, week)
    drafts = manifest.get("drafts", [])
    if not drafts:
        raise CLIError("No drafts found. Ingest drafts before running tone-check.")

    persona = governance["persona"]
    checklist = governance["checklist"]
    source_policy = governance["source"]
    banned = governance["banned"]
    thresholds = persona.get("semantic_threshold", {})
    threshold = int(thresholds.get("strict" if strict else "relaxed", 85 if strict else 75))
    manual_scores = _load_manual_semantic_scores(paths, week)

    results: list[dict[str, Any]] = []
    index: dict[str, dict[str, Any]] = {}
    for draft in drafts:
        draft_path = paths.base / draft["path"]
        if not draft_path.exists():
            result = {
                "id": draft["id"],
                "week": week,
                "channel": draft["channel"],
                "slot": draft["slot"],
                "model": draft["model"],
                "deterministic_pass": False,
                "semantic_score": 0,
                "pass": False,
                "reasons": ["DRAFT_FILE_NOT_FOUND"],
                "path": draft["path"],
            }
            results.append(result)
            index[draft["id"]] = result
            continue

        text = draft_path.read_text(encoding="utf-8")
        deterministic_reasons, urls = _run_deterministic_checks(draft, text, checklist, source_policy, banned)
        deterministic_pass = len(deterministic_reasons) == 0

        manual_score = manual_scores.get(draft["id"])
        if manual_score is None:
            semantic_score = _heuristic_semantic_score(text, checklist, urls, deterministic_reasons)
            semantic_source = "heuristic"
        else:
            semantic_score = manual_score
            semantic_source = "manual"

        reasons = list(deterministic_reasons)
        if semantic_score < threshold:
            reasons.append("SEMANTIC_SCORE_BELOW_THRESHOLD")

        passed = deterministic_pass and semantic_score >= threshold
        result = {
            "id": draft["id"],
            "week": week,
            "channel": draft["channel"],
            "slot": draft["slot"],
            "model": draft["model"],
            "deterministic_pass": deterministic_pass,
            "semantic_score": semantic_score,
            "semantic_source": semantic_source,
            "pass": passed,
            "reasons": reasons,
            "path": draft["path"],
        }
        results.append(result)
        index[draft["id"]] = result

    for draft in drafts:
        result = index.get(draft["id"])
        if result is None:
            continue
        draft["score"] = result["semantic_score"]
        draft["status"] = "pass" if result["pass"] else "fail"
        draft["review_reasons"] = result["reasons"]
        draft["updated_at"] = _now_iso()

    manifest["updated_at"] = _now_iso()
    _write_json(_manifest_path(paths, week), manifest)

    summary = {
        "total": len(results),
        "pass": len([r for r in results if r["pass"]]),
        "fail": len([r for r in results if not r["pass"]]),
    }
    report = {
        "week": week,
        "strict": strict,
        "threshold": threshold,
        "generated_at": _now_iso(),
        "results": results,
        "summary": summary,
    }
    _write_json(paths.reports_dir / "tone-check" / f"{week}.json", report)
    print(f"Tone check complete: pass={summary['pass']} fail={summary['fail']}")


def _load_tone_report(paths: Paths, week: str) -> dict[str, Any]:
    report_path = paths.reports_dir / "tone-check" / f"{week}.json"
    if not report_path.exists():
        raise CLIError(f"Tone check report not found: {report_path}. Run tone-check first.")
    return _load_json_yaml(report_path)


def command_select_winner(paths: Paths, week: str) -> None:
    _validate_week(week)
    _ensure_repo_layout(paths)
    plan = _load_week_plan(paths, week)
    report = _load_tone_report(paths, week)
    results = report.get("results", [])

    winners: list[dict[str, Any]] = []
    for slot in plan.get("slots", []):
        channel = slot["channel"]
        slot_id = slot["slot"]
        slot_results = [r for r in results if r["channel"] == channel and r["slot"] == slot_id]

        if not slot_results:
            winners.append(
                {
                    "week": week,
                    "channel": channel,
                    "slot": slot_id,
                    "status": "missing_drafts",
                    "winner_model": None,
                    "draft_id": None,
                    "semantic_score": None,
                    "path": None,
                }
            )
            continue

        pass_candidates = [r for r in slot_results if r["pass"]]
        if not pass_candidates:
            winners.append(
                {
                    "week": week,
                    "channel": channel,
                    "slot": slot_id,
                    "status": "no_pass",
                    "winner_model": None,
                    "draft_id": None,
                    "semantic_score": None,
                    "path": None,
                }
            )
            continue

        if len(pass_candidates) == 1:
            winner = pass_candidates[0]
            winners.append(
                {
                    "week": week,
                    "channel": channel,
                    "slot": slot_id,
                    "status": "selected",
                    "winner_model": winner["model"],
                    "draft_id": winner["id"],
                    "semantic_score": winner["semantic_score"],
                    "path": winner["path"],
                }
            )
            continue

        sorted_candidates = sorted(pass_candidates, key=lambda item: item["semantic_score"], reverse=True)
        top = sorted_candidates[0]
        second = sorted_candidates[1]
        if top["semantic_score"] == second["semantic_score"]:
            winners.append(
                {
                    "week": week,
                    "channel": channel,
                    "slot": slot_id,
                    "status": "manual_review",
                    "winner_model": None,
                    "draft_id": None,
                    "semantic_score": top["semantic_score"],
                    "path": None,
                    "candidates": [top["id"], second["id"]],
                }
            )
            continue

        winners.append(
            {
                "week": week,
                "channel": channel,
                "slot": slot_id,
                "status": "selected",
                "winner_model": top["model"],
                "draft_id": top["id"],
                "semantic_score": top["semantic_score"],
                "path": top["path"],
            }
        )

    payload = {
        "week": week,
        "generated_at": _now_iso(),
        "winners": winners,
        "summary": {
            "selected": len([w for w in winners if w["status"] == "selected"]),
            "blocked": len([w for w in winners if w["status"] != "selected"]),
        },
    }
    _write_json(paths.content_dir / "final" / week / "winners.json", payload)
    print(
        f"Winners selected for week {week}: selected={payload['summary']['selected']} blocked={payload['summary']['blocked']}"
    )


def _load_winners(paths: Paths, week: str) -> dict[str, Any]:
    winner_file = paths.content_dir / "final" / week / "winners.json"
    if not winner_file.exists():
        raise CLIError(f"Winner file not found: {winner_file}. Run select-winner first.")
    return _load_json_yaml(winner_file)


def command_finalize(paths: Paths, week: str) -> None:
    _validate_week(week)
    _ensure_repo_layout(paths)
    plan = _load_week_plan(paths, week)
    winners = _load_winners(paths, week)
    by_slot = {entry["slot"]: entry for entry in winners.get("winners", [])}

    errors: list[str] = []
    for slot in plan.get("slots", []):
        slot_id = slot["slot"]
        winner = by_slot.get(slot_id)
        if winner is None:
            errors.append(f"{slot_id}: winner entry missing")
            continue
        if winner.get("status") != "selected":
            errors.append(f"{slot_id}: status={winner.get('status')}")
            continue
        winner_path = winner.get("path")
        if not winner_path:
            errors.append(f"{slot_id}: winner path missing")
            continue
        if not (paths.base / winner_path).exists():
            errors.append(f"{slot_id}: winner file missing ({winner_path})")

    if errors:
        joined = "\n".join(f"- {item}" for item in errors)
        raise CLIError(f"Finalize blocked. Resolve these issues first:\n{joined}")

    exported: list[dict[str, Any]] = []
    for slot in plan.get("slots", []):
        slot_id = slot["slot"]
        channel = slot["channel"]
        winner = by_slot[slot_id]
        src = paths.base / winner["path"]
        target = paths.content_dir / "final" / week / channel / f"{slot_id}.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        exported.append(
            {
                "slot": slot_id,
                "channel": channel,
                "winner_model": winner["winner_model"],
                "semantic_score": winner["semantic_score"],
                "source_path": winner["path"],
                "final_path": str(target.relative_to(paths.base)),
            }
        )

    payload = {"week": week, "generated_at": _now_iso(), "exports": exported}
    _write_json(paths.content_dir / "final" / week / "manifest.json", payload)
    print(f"Finalized week {week}: exported={len(exported)}")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ohmyway", description="ToneLock-first content operation CLI")
    sub = parser.add_subparsers(dest="command")

    plan_week = sub.add_parser("plan-week", help="Build weekly slot plan")
    plan_week.add_argument("--week", required=True)

    build_prompts = sub.add_parser("build-prompts", help="Generate GPT/Claude prompts per slot")
    build_prompts.add_argument("--week", required=True)

    ingest = sub.add_parser("ingest-draft", help="Register generated draft")
    ingest.add_argument("--week", required=True)
    ingest.add_argument("--channel", required=True, choices=sorted(CHANNELS))
    ingest.add_argument("--slot", required=True)
    ingest.add_argument("--model", required=True, choices=sorted(MODELS))
    ingest.add_argument("--file", required=True, type=Path)

    tone_check = sub.add_parser("tone-check", help="Run deterministic + semantic checks")
    tone_check.add_argument("--week", required=True)
    tone_check.add_argument("--strict", action="store_true")

    select = sub.add_parser("select-winner", help="Choose winner between GPT and Claude")
    select.add_argument("--week", required=True)

    finalize = sub.add_parser("finalize", help="Export selected drafts")
    finalize.add_argument("--week", required=True)
    return parser


def main(argv: list[str] | None = None, base_dir: Path | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 1

    paths = _paths(base_dir or Path.cwd())
    try:
        if args.command == "plan-week":
            command_plan_week(paths, args.week)
        elif args.command == "build-prompts":
            command_build_prompts(paths, args.week)
        elif args.command == "ingest-draft":
            command_ingest_draft(paths, args.week, args.channel, args.slot, args.model, args.file)
        elif args.command == "tone-check":
            command_tone_check(paths, args.week, strict=args.strict)
        elif args.command == "select-winner":
            command_select_winner(paths, args.week)
        elif args.command == "finalize":
            command_finalize(paths, args.week)
        else:
            raise CLIError(f"Unknown command: {args.command}")
    except CLIError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0

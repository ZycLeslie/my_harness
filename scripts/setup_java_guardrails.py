#!/usr/bin/env python3
"""Configure OpenHarness guardrails for Java development.

This script updates ~/.openharness/settings.json to make OpenHarness safer
for Java coding workflows:
1. keep permission mode at "default"
2. block risky tools and commands
3. add path deny rules for common generated/system folders
4. add pre_tool_use prompt hooks for read/write/bash checks

It also creates a timestamped backup before changes.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


CONFIG_DIR = Path.home() / ".openharness"
SETTINGS_PATH = CONFIG_DIR / "settings.json"
BACKUP_GLOB = "settings.backup.*.json"


DENIED_TOOLS = [
    "agent",
    "send_message",
    "team_create",
    "team_delete",
    "task_create",
    "task_update",
    "task_stop",
    "remote_trigger",
    "cron_create",
    "cron_toggle",
    "cron_delete",
    "web_search",
    "web_fetch",
    "notebook_edit",
]

DENIED_COMMAND_PATTERNS = [
    "*rm -rf*",
    "*sudo *",
    "*curl *",
    "*wget *",
    "*ssh *",
    "*scp *",
    "*nc *",
    "*telnet *",
]

PATH_DENY_RULES = [
    {"pattern": "*/.git/*", "allow": False},
    {"pattern": "*/target/*", "allow": False},
    {"pattern": "*/build/*", "allow": False},
    {"pattern": "*/node_modules/*", "allow": False},
]


@dataclass(frozen=True)
class HookSpec:
    matcher: str
    prompt: str


def _hook_specs(repo_path: Path) -> list[HookSpec]:
    repo = str(repo_path)
    json_contract = 'Only return strict JSON: {"ok":true} or {"ok":false,"reason":"..."}'
    return [
        HookSpec(
            matcher="read_file",
            prompt=(
                f"You are a security policy checker. Repo root is {repo}. "
                "Allow only when the target path is inside repo root. "
                + json_contract
            ),
        ),
        HookSpec(
            matcher="edit_file",
            prompt=(
                f"You are a security policy checker. Repo root is {repo}. "
                "Allow edits only for .java, pom.xml, build.gradle, settings.gradle, "
                "gradle.properties, and only inside repo root. "
                + json_contract
            ),
        ),
        HookSpec(
            matcher="write_file",
            prompt=(
                f"You are a security policy checker. Repo root is {repo}. "
                "Allow writes only for .java, pom.xml, build.gradle, settings.gradle, "
                "gradle.properties, and only inside repo root. "
                + json_contract
            ),
        ),
        HookSpec(
            matcher="bash",
            prompt=(
                "You are a security policy checker. Allow only Java development commands: "
                "mvn, ./mvnw, gradle, ./gradlew, git status, git diff, git log, ls, pwd, "
                "rg, grep, cat, find. Block download, privilege escalation, and destructive commands. "
                + json_contract
            ),
        ),
    ]


def _merge_unique(existing: list[Any], additions: list[Any]) -> list[Any]:
    merged = list(existing)
    for item in additions:
        if item not in merged:
            merged.append(item)
    return merged


def _load_settings(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"settings.json is not valid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise RuntimeError("settings.json root must be a JSON object")
    return raw


def _write_settings(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _backup_settings(path: Path) -> Path | None:
    if not path.exists():
        return None
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.parent / f"settings.backup.{ts}.json"
    shutil.copy2(path, backup)
    return backup


def _latest_backup(config_dir: Path) -> Path | None:
    backups = sorted(config_dir.glob(BACKUP_GLOB), reverse=True)
    return backups[0] if backups else None


def _restore_latest(config_dir: Path, settings_path: Path) -> None:
    latest = _latest_backup(config_dir)
    if latest is None:
        raise RuntimeError("No backup file found.")
    shutil.copy2(latest, settings_path)
    print(f"Restored from backup: {latest}")


def _upsert_prompt_hook(pre_hooks: list[dict[str, Any]], matcher: str, prompt: str) -> None:
    hook = {
        "type": "prompt",
        "matcher": matcher,
        "timeout_seconds": 30,
        "block_on_failure": True,
        "prompt": prompt,
    }
    for idx, existing in enumerate(pre_hooks):
        if (
            isinstance(existing, dict)
            and existing.get("type") == "prompt"
            and existing.get("matcher") == matcher
        ):
            pre_hooks[idx] = hook
            return
    pre_hooks.append(hook)


def _apply_guardrails(repo_path: Path, settings_path: Path) -> None:
    data = _load_settings(settings_path)
    backup = _backup_settings(settings_path)

    permission = data.get("permission")
    if not isinstance(permission, dict):
        permission = {}
    permission["mode"] = "default"

    denied_tools = permission.get("denied_tools")
    if not isinstance(denied_tools, list):
        denied_tools = []
    permission["denied_tools"] = _merge_unique(denied_tools, DENIED_TOOLS)

    denied_commands = permission.get("denied_commands")
    if not isinstance(denied_commands, list):
        denied_commands = []
    permission["denied_commands"] = _merge_unique(denied_commands, DENIED_COMMAND_PATTERNS)

    path_rules = permission.get("path_rules")
    if not isinstance(path_rules, list):
        path_rules = []
    permission["path_rules"] = _merge_unique(path_rules, PATH_DENY_RULES)
    data["permission"] = permission

    hooks = data.get("hooks")
    if not isinstance(hooks, dict):
        hooks = {}
    pre_hooks = hooks.get("pre_tool_use")
    if not isinstance(pre_hooks, list):
        pre_hooks = []

    for spec in _hook_specs(repo_path):
        _upsert_prompt_hook(pre_hooks, matcher=spec.matcher, prompt=spec.prompt)

    hooks["pre_tool_use"] = pre_hooks
    data["hooks"] = hooks

    _write_settings(settings_path, data)

    print(f"Guardrails applied to: {settings_path}")
    if backup is not None:
        print(f"Backup created: {backup}")
    print(f"Repo root in policy: {repo_path}")


def _status(settings_path: Path) -> None:
    data = _load_settings(settings_path)
    permission = data.get("permission", {})
    hooks = data.get("hooks", {})
    pre_hooks = hooks.get("pre_tool_use", [])
    print(f"Config file: {settings_path}")
    print(f"Permission mode: {permission.get('mode', '(unset)')}")
    print(f"Denied tools count: {len(permission.get('denied_tools', []))}")
    print(f"Denied command patterns count: {len(permission.get('denied_commands', []))}")
    print(f"Path rules count: {len(permission.get('path_rules', []))}")
    print(f"pre_tool_use hooks count: {len(pre_hooks) if isinstance(pre_hooks, list) else 0}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Set up OpenHarness guardrails for Java development."
    )
    parser.add_argument(
        "--repo",
        help="Absolute path to your Java repository.",
    )
    parser.add_argument(
        "--config",
        default=str(SETTINGS_PATH),
        help=f"OpenHarness settings file path (default: {SETTINGS_PATH})",
    )
    parser.add_argument(
        "--restore-latest",
        action="store_true",
        help="Restore settings.json from the latest backup and exit.",
    )
    parser.add_argument(
        "--status",
        action="store_true",
        help="Print current guardrail-related status and exit.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings_path = Path(args.config).expanduser().resolve()
    config_dir = settings_path.parent
    config_dir.mkdir(parents=True, exist_ok=True)

    if args.status:
        _status(settings_path)
        return 0

    if args.restore_latest:
        _restore_latest(config_dir, settings_path)
        return 0

    if not args.repo:
        print("ERROR: --repo is required unless using --status or --restore-latest", file=sys.stderr)
        return 2

    repo_path = Path(args.repo).expanduser().resolve()
    if not repo_path.is_absolute():
        print("ERROR: --repo must be an absolute path", file=sys.stderr)
        return 2
    if not repo_path.exists():
        print(f"ERROR: repo path does not exist: {repo_path}", file=sys.stderr)
        return 2
    if not repo_path.is_dir():
        print(f"ERROR: repo path is not a directory: {repo_path}", file=sys.stderr)
        return 2

    _apply_guardrails(repo_path=repo_path, settings_path=settings_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

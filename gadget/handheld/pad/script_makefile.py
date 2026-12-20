"""Manage /scripts executable permissions and /scripts/Makefile button bindings.

Ties GPi Case 2W buttons [A, B, X, Y, R, L] to Makefile targets (`btn-A` .. `btn-L`),
where every script in `/scripts` is ensured `chmod +x` and given its own `make` entry.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import shlex
import stat


BUTTON_SLOTS: tuple[str, ...] = ("A", "B", "X", "Y", "R", "L")
DEFAULT_SCRIPTS_DIR = Path("/scripts")

_BIND_RE = re.compile(r"^\s*BIND_([ABXYRL])\s*:?=\s*(.*?)\s*$")
_SAFE_TARGET_RE = re.compile(r"[^A-Za-z0-9_.-]+")
_CUSTOM_MARKER = "# --- Custom Targets ---"

_RESERVED_TARGETS = {
    "all",
    "list",
    "chmod-scripts",
    "btn-A",
    "btn-B",
    "btn-X",
    "btn-Y",
    "btn-R",
    "btn-L",
}


def _is_script_candidate(path: Path) -> bool:
    if not path.is_file():
        return False
    name = path.name
    if name.startswith("."):
        return False
    low = name.lower()
    if low in ("makefile", "gnumakefile") or low.endswith((".mk", ".md", ".txt", ".swp", "~")):
        return False
    if path.suffix.lower() not in ('', '.sh', '.py'):
        return False
    return True


def script_target_name(filename: str) -> str:
    stem = Path(filename).stem if "." in filename else filename
    cleaned = _SAFE_TARGET_RE.sub("_", stem).strip("._-")
    if not cleaned or cleaned in _RESERVED_TARGETS:
        cleaned = f"script_{cleaned or 'run'}"
    return cleaned


def ensure_executable(path: Path) -> None:
    try:
        mode = path.stat().st_mode
        wanted = mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
        if mode != wanted:
            os.chmod(path, wanted)
    except OSError:
        pass


def discover_scripts(scripts_dir: Path = DEFAULT_SCRIPTS_DIR) -> list[tuple[str, str]]:
    """Return sorted `(make_target, filename)` pairs and `chmod +x` every script."""
    if not scripts_dir.is_dir():
        return []
    raw_files = sorted((p for p in scripts_dir.iterdir() if _is_script_candidate(p)), key=lambda p: p.name.lower())
    used_targets: set[str] = set()
    entries: list[tuple[str, str]] = []
    for p in raw_files:
        ensure_executable(p)
        base_target = script_target_name(p.name)
        target = base_target
        suffix = 2
        while target in used_targets:
            target = f"{base_target}_{suffix}"
            suffix += 1
        used_targets.add(target)
        entries.append((target, p.name))
    return entries


def parse_makefile_bindings(text: str) -> dict[str, str]:
    bindings = {slot: "" for slot in BUTTON_SLOTS}
    for line in text.splitlines():
        match = _BIND_RE.match(line)
        if match:
            slot, val = match.group(1), match.group(2).strip()
            bindings[slot] = val
    return bindings


def _extract_custom_section(text: str) -> str:
    if _CUSTOM_MARKER not in text:
        return ""
    return text.split(_CUSTOM_MARKER, 1)[1].lstrip("\r\n")


def render_makefile(
    scripts_dir: Path,
    entries: list[tuple[str, str]],
    bindings: dict[str, str],
    custom_tail: str = "",
) -> str:
    valid_targets = {t for t, _ in entries}
    clean_bind: dict[str, str] = {}
    for slot in BUTTON_SLOTS:
        chosen = bindings.get(slot, "").strip()
        # Keep binding if it matches a discovered script target (or custom section defines it)
        if chosen and (chosen in valid_targets or (custom_tail and f"{chosen}:" in custom_tail)):
            clean_bind[slot] = chosen
        else:
            clean_bind[slot] = ""

    phony_parts = ["list", "chmod-scripts", *(f"btn-{s}" for s in BUTTON_SLOTS), *(t for t, _ in entries)]
    lines = [
        "# Gadget Terminal Gamepad Script Deck (/scripts/Makefile)",
        "# Button bindings map [A, B, X, Y, R, L] to script make targets below.",
        "",
        "SHELL := /bin/bash",
        f"SCRIPTS_DIR := {scripts_dir}",
        "",
        "# --- Button Bindings ---",
    ]
    for slot in BUTTON_SLOTS:
        val = clean_bind[slot]
        lines.append(f"BIND_{slot} := {val}" if val else f"BIND_{slot} :=")

    lines.extend([
        "",
        f".PHONY: {' '.join(phony_parts)}",
        "",
        "list:",
        '\t@printf "A=%s\\nB=%s\\nX=%s\\nY=%s\\nR=%s\\nL=%s\\n" '
        '"$(BIND_A)" "$(BIND_B)" "$(BIND_X)" "$(BIND_Y)" "$(BIND_R)" "$(BIND_L)"',
        "",
        "chmod-scripts:",
        '\t@find "$(SCRIPTS_DIR)" -maxdepth 1 -type f ! -name Makefile ! -name \'.*\' -exec chmod +x {} +',
        "",
    ])
    for slot in BUTTON_SLOTS:
        lines.append(f"btn-{slot}: $(BIND_{slot})")

    lines.extend(["", "# --- Script Targets ---"])
    for target, filename in entries:
        lines.append(f"{target}:")
        lines.append(f'\t@"$(SCRIPTS_DIR)/{filename}"')
        lines.append("")

    if custom_tail.strip():
        lines.append(_CUSTOM_MARKER)
        lines.append(custom_tail.rstrip())
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def sync_makefile(
    scripts_dir: Path = DEFAULT_SCRIPTS_DIR,
    bindings_override: dict[str, str] | None = None,
) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Ensure `/scripts` scripts are `chmod +x` and `/scripts/Makefile` is up to date."""
    scripts_dir.mkdir(parents=True, exist_ok=True)
    entries = discover_scripts(scripts_dir)
    makefile_path = scripts_dir / "Makefile"

    existing_text = ""
    if makefile_path.is_file():
        try:
            existing_text = makefile_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            existing_text = ""

    if existing_text:
        bindings = parse_makefile_bindings(existing_text)
    else:
        bindings = {slot: "" for slot in BUTTON_SLOTS}
        if any(t == "hello_gadget" for t, _ in entries):
            bindings["B"] = "hello_gadget"
        if any(t == "qwen_chat" for t, _ in entries):
            bindings["Y"] = "qwen_chat"

    if bindings_override is not None:
        for slot in BUTTON_SLOTS:
            if slot in bindings_override:
                bindings[slot] = bindings_override[slot].strip()

    custom_tail = _extract_custom_section(existing_text)
    rendered = render_makefile(scripts_dir, entries, bindings, custom_tail)
    effective = parse_makefile_bindings(rendered)

    if rendered != existing_text:
        tmp_path = scripts_dir / ".Makefile.tmp"
        try:
            tmp_path.write_text(rendered, encoding="utf-8")
            tmp_path.replace(makefile_path)
        except OSError:
            try:
                makefile_path.write_text(rendered, encoding="utf-8")
            except OSError:
                pass

    return entries, effective


def set_button_binding(
    slot: str,
    target: str,
    scripts_dir: Path = DEFAULT_SCRIPTS_DIR,
) -> tuple[list[tuple[str, str]], dict[str, str]]:
    if slot not in BUTTON_SLOTS:
        raise ValueError(f"Unsupported button slot: {slot}")
    _entries, current = sync_makefile(scripts_dir)
    current[slot] = target.strip()
    return sync_makefile(scripts_dir, bindings_override=current)


def bound_make_command(slot: str, scripts_dir: Path = DEFAULT_SCRIPTS_DIR) -> str | None:
    """Return shell command `make -s -C /scripts btn-<slot>` if bound, else None."""
    if slot not in BUTTON_SLOTS or not scripts_dir.is_dir():
        return None
    _entries, bindings = sync_makefile(scripts_dir)
    target = bindings.get(slot, "").strip()
    if not target:
        return None
    return f"make -s -C {shlex.quote(str(scripts_dir))} btn-{slot}"

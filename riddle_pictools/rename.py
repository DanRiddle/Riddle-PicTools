"""Batch renaming with preview, conflict checks, safe swaps and undo."""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass

_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
             *(f"lpt{i}" for i in range(1, 10))}


@dataclass
class RenameRules:
    remove_text: str = "_resized"
    find: str = ""
    replace: str = ""
    regex: bool = False
    case_sensitive: bool = True
    prefix: str = ""
    suffix: str = ""
    spaces: str = "keep"        # keep _ - remove
    case: str = "keep"          # keep lower upper title
    numbering: bool = False
    template: str = "{name}_{n}"
    start: int = 1
    step: int = 1
    pad: int = 3
    ext_case: str = "keep"      # keep lower upper

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "RenameRules":
        return cls(**{k: v for k, v in (data or {}).items() if k in cls.__dataclass_fields__})


@dataclass
class RenamePlan:
    old: str
    new: str
    status: str = "ok"

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def new_stem(stem: str, rules: RenameRules, index: int) -> str:
    s = stem
    if rules.remove_text:
        if rules.case_sensitive:
            s = s.replace(rules.remove_text, "")
        else:
            s = re.sub(re.escape(rules.remove_text), "", s, flags=re.IGNORECASE)
    if rules.find:
        flags = 0 if rules.case_sensitive else re.IGNORECASE
        pattern = rules.find if rules.regex else re.escape(rules.find)
        repl = rules.replace if rules.regex else rules.replace.replace("\\", "\\\\")
        s = re.sub(pattern, repl, s, flags=flags)
    if rules.spaces != "keep":
        s = re.sub(r"\s+", {"_": "_", "-": "-", "remove": ""}.get(rules.spaces, " "), s)
    if rules.case == "lower":
        s = s.lower()
    elif rules.case == "upper":
        s = s.upper()
    elif rules.case == "title":
        s = s.title()
    s = rules.prefix + s + rules.suffix
    if rules.numbering:
        n = rules.start + index * rules.step
        num = str(n).zfill(max(0, rules.pad))
        tpl = rules.template or "{name}_{n}"
        s = tpl.replace("{name}", s).replace("{n}", num).replace("{orig}", stem)
    return s.strip()


def _new_ext(ext: str, rules: RenameRules) -> str:
    if rules.ext_case == "lower":
        return ext.lower()
    if rules.ext_case == "upper":
        return ext.upper()
    return ext


def _invalid_reason(name: str) -> str | None:
    stem = os.path.splitext(name)[0]
    if not stem:
        return "name would be empty"
    if _INVALID.search(name):
        return "name has characters Windows does not allow"
    if name.endswith((" ", ".")):
        return "name cannot end with a space or dot"
    if stem.lower() in _RESERVED:
        return "reserved Windows name"
    return None


def plan_renames(files: list[str], rules: RenameRules) -> list[RenamePlan]:
    """Work out new names for the given files without touching anything.

    Files are numbered per folder, in the order given. Renames that only
    swap names between files in the list are allowed (they are done in two
    steps); a new name that belongs to a file outside the list is skipped.
    """
    if rules.regex and rules.find:
        re.compile(rules.find)  # raises re.error for the UI to show
    plans: list[RenamePlan] = []
    per_folder: dict[str, int] = {}
    for old in files:
        folder, name = os.path.split(old)
        stem, ext = os.path.splitext(name)
        idx = per_folder.get(folder, 0)
        per_folder[folder] = idx + 1
        stem_new = new_stem(stem, rules, idx)
        new_name = stem_new + _new_ext(ext, rules)
        plan = RenamePlan(old, os.path.join(folder, new_name))
        if not stem_new:
            plan.status = "skipped: name would be empty"
        plans.append(plan)

    moving = {os.path.normcase(p.old) for p in plans if p.old != p.new}
    taken: set[str] = set()
    for p in plans:
        if not p.ok:
            continue
        if p.old == p.new:
            p.status = "unchanged"
            continue
        reason = _invalid_reason(os.path.basename(p.new))
        if reason:
            p.status = "skipped: " + reason
            continue
        key = os.path.normcase(p.new)
        same_file = key == os.path.normcase(p.old)  # case-only change
        if key in taken:
            p.status = "skipped: two files would get the same name"
        elif os.path.exists(p.new) and not same_file and key not in moving:
            p.status = "skipped: " + os.path.basename(p.new) + " already exists"
        else:
            taken.add(key)
    # a target that belongs to a file that is itself skipped stays occupied
    changed = True
    while changed:  # repeat: one skip can block a chain of renames
        changed = False
        blocked = {os.path.normcase(p.old) for p in plans if not p.ok}
        for p in plans:
            key = os.path.normcase(p.new)
            if p.ok and key in blocked and key != os.path.normcase(p.old):
                p.status = "skipped: " + os.path.basename(p.new) + " already exists"
                changed = True
    return plans


def apply_renames(plans: list[RenamePlan]) -> tuple[list[tuple[str, str]], list[str]]:
    """Rename all ok plans. Two steps (old -> temp -> new) so swaps and
    case-only changes work. Returns (journal of (old, new), errors)."""
    todo = [p for p in plans if p.ok]
    temps, errors, journal = [], [], []
    tag = uuid.uuid4().hex[:8]
    for i, p in enumerate(todo):
        folder = os.path.dirname(p.old)
        tmp = os.path.join(folder, f".riddle-rename-{tag}-{i}")
        try:
            os.rename(p.old, tmp)
            temps.append((p, tmp))
        except OSError as exc:
            errors.append(f"{os.path.basename(p.old)}: {exc}")
    for p, tmp in temps:
        try:
            if os.path.exists(p.new):
                raise FileExistsError("target appeared during rename")
            os.rename(tmp, p.new)
            journal.append((p.old, p.new))
        except OSError as exc:
            errors.append(f"{os.path.basename(p.old)}: {exc}")
            try:
                os.rename(tmp, p.old)
            except OSError:
                errors.append(f"{os.path.basename(p.old)}: left as {os.path.basename(tmp)}")
    return journal, errors


def undo(journal: list[tuple[str, str]]) -> tuple[int, list[str]]:
    plans = [RenamePlan(new, old) for old, new in journal if os.path.exists(new)]
    done, errors = apply_renames(plans)
    missing = len(journal) - len(plans)
    if missing:
        errors.append(f"{missing} file(s) were moved or deleted since, not restored")
    return len(done), errors


def save_journal(path: str, journal: list[tuple[str, str]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(journal, fh, ensure_ascii=False, indent=1)


def load_journal(path: str) -> list[tuple[str, str]]:
    try:
        with open(path, encoding="utf-8") as fh:
            return [tuple(x) for x in json.load(fh)]
    except (OSError, ValueError):
        return []

import argparse
import json
import re
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
TRANS_DIR = REPO_DIR / "translations"
GLOSSARY_PATH = REPO_DIR / "GLOSSARY.json"

# RGSS3 control codes that must stay balanced between JP and CN
CTRL_CODE_RE = re.compile(r"\\[CcVvNnPpGgIi]\[\d+\]|\\[.|!><^$]")
NOTE_TAG_RE = re.compile(r"<([^:>：]+)[:：]")


def lint_file(jsonl_path: Path, glossary: dict[str, str], check_glossary: bool) -> list[str]:
    issues: list[str] = []
    for lineno, raw in enumerate(jsonl_path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            rec = json.loads(raw)
        except json.JSONDecodeError as exc:
            issues.append(f"{jsonl_path.name}:{lineno} invalid JSON: {exc}")
            continue

        jp = rec.get("jp", "")
        cn = rec.get("cn", "")
        path = rec.get("path", "")

        if not cn.strip():
            issues.append(f"{jsonl_path.name}:{lineno} empty cn ({rec.get('id')})")
            continue

        # Check RGSS control code count parity (ignore \n)
        jp_codes = sorted(CTRL_CODE_RE.findall(jp))
        cn_codes = sorted(CTRL_CODE_RE.findall(cn))
        if jp_codes != cn_codes:
            issues.append(
                f"{jsonl_path.name}:{lineno} control code mismatch ({rec.get('id')}): jp={jp_codes} cn={cn_codes}"
            )

        # Check @note tag keys weren't corrupted
        if path.endswith(".@note"):
            jp_tags = NOTE_TAG_RE.findall(jp)
            cn_tags = NOTE_TAG_RE.findall(cn)
            if jp_tags != cn_tags:
                issues.append(
                    f"{jsonl_path.name}:{lineno} @note tag key altered ({rec.get('id')}): jp={jp_tags[:3]} cn={cn_tags[:3]}"
                )

        if check_glossary:
            for jp_term, cn_term in glossary.items():
                if jp_term in jp and cn_term not in cn and jp_term in cn:
                    issues.append(
                        f"{jsonl_path.name}:{lineno} untranslated glossary term '{jp_term}' -> '{cn_term}'"
                    )
    return issues


def main() -> None:
    parser = argparse.ArgumentParser(description="Lint pure-text translation JSONL corpus.")
    parser.add_argument("--filter", help="Only lint JSONL files matching substring")
    parser.add_argument("--glossary", action="store_true", help="Also check untranslated glossary terms")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if any issue is found")
    args = parser.parse_args()

    glossary = {}
    if GLOSSARY_PATH.exists():
        glossary = json.loads(GLOSSARY_PATH.read_text(encoding="utf-8")).get("terms", {})

    files = sorted(TRANS_DIR.rglob("*.jsonl"))
    if args.filter:
        files = [f for f in files if args.filter.lower() in f.as_posix().lower()]

    all_issues: list[str] = []
    for jf in files:
        all_issues.extend(lint_file(jf, glossary, args.glossary))

    print(f"Linted {len(files)} JSONL files: {len(all_issues)} issues found.")
    for item in all_issues[:30]:
        print(" ", item)
    if len(all_issues) > 30:
        print(f"  ... and {len(all_issues) - 30} more.")

    if args.strict and all_issues:
        sys.exit(1)


if __name__ == "__main__":
    main()

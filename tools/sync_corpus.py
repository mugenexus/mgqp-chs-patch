import argparse
import json
import re
from pathlib import Path
from typing import Any

from rubymarshal.classes import RubyObject

from rvdata_io import as_str, load_rvdata2

REPO_DIR = Path(__file__).resolve().parent.parent
CONFIG = json.loads((REPO_DIR / "patch_config.json").read_text(encoding="utf-8"))
TRANS_DIR = REPO_DIR / "translations"

SKIP_FILES = {
    "Animations.rvdata2",
    "Tilesets.rvdata2",
    "Scripts.rvdata2",
    "ExScriptUpdate.rvdata2",
    "ExVersionID.rvdata2",
    "DataEx.rvdata2",  # Derived merged cache of core DB + CommonEvents; generated at build time
}

CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]")


def walk_strings(obj: Any, path: str, out: list[tuple[str, str]]) -> None:
    s = as_str(obj)
    if s is not None:
        if s.strip() and CJK_RE.search(s):
            out.append((path, s))
        return

    if isinstance(obj, list):
        for i, item in enumerate(obj):
            if item is not None:
                walk_strings(item, f"{path}[{i}]", out)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            walk_strings(v, f"{path}{{{k}}}", out)
    elif isinstance(obj, RubyObject):
        for attr, v in obj.attributes.items():
            if v is not None:
                walk_strings(v, f"{path}.{attr}", out)


def bucket_path(rel: Path) -> Path:
    name = rel.name.lower()
    if name in {
        "actors.rvdata2",
        "armors.rvdata2",
        "classes.rvdata2",
        "enemies.rvdata2",
        "items.rvdata2",
        "skills.rvdata2",
        "system.rvdata2",
        "weapons.rvdata2",
    }:
        return TRANS_DIR / "db" / rel.with_suffix(".jsonl").name
    if name == "commonevents.rvdata2":
        return TRANS_DIR / "common_events" / "CommonEvents.jsonl"
    return TRANS_DIR / "maps" / rel.with_suffix(".jsonl")


def load_existing_memory(trans_dir: Path) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    by_loc: dict[tuple[str, str], str] = {}
    by_jp: dict[str, str] = {}
    if not trans_dir.exists():
        return by_loc, by_jp
    for jf in trans_dir.rglob("*.jsonl"):
        for line in jf.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            cn = rec.get("cn", "")
            if cn:
                by_loc[(rec["file"], rec["path"])] = cn
                by_jp.setdefault(rec["jp"], cn)
    return by_loc, by_jp


def export_one(
    rel: Path,
    jp_dir: Path,
    cn_dir: Path,
    changed_only: bool,
    migrate: bool,
    mem_loc: dict[tuple[str, str], str],
    mem_jp: dict[str, str],
) -> dict[str, Any]:
    jp_obj = load_rvdata2(jp_dir / rel)
    jp_items: list[tuple[str, str]] = []
    walk_strings(jp_obj, "$", jp_items)

    cn_map: dict[str, str] = {}
    cn_file = cn_dir / rel
    if cn_file.exists():
        cn_obj = load_rvdata2(cn_file)
        cn_items: list[tuple[str, str]] = []
        walk_strings(cn_obj, "$", cn_items)
        cn_map = dict(cn_items)

    rows = []
    migrated = 0
    for idx, (spath, jp_text) in enumerate(jp_items):
        cn_text = cn_map.get(spath, "")
        if migrate and (not cn_text or cn_text == jp_text):
            prev = mem_loc.get((rel.as_posix(), spath)) or mem_jp.get(jp_text)
            if prev:
                cn_text = prev
                migrated += 1
        if changed_only and (not cn_text or cn_text == jp_text):
            continue
        rows.append(
            {
                "id": f"{rel.as_posix()}#{idx}",
                "file": rel.as_posix(),
                "path": spath,
                "jp": jp_text,
                "cn": cn_text,
            }
        )

    out_path = bucket_path(rel)
    if rows:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if rel.name.lower() == "commonevents.rvdata2":
            # Shard CommonEvents by event index (200 events per file) to stay well under GitHub 50MB limit
            shards: dict[int, list[dict[str, Any]]] = {}
            for r in rows:
                m = re.match(r"^\$\[(\d+)\]", r["path"])
                ev_id = int(m.group(1)) if m else 0
                bucket = (ev_id // 200) * 200
                shards.setdefault(bucket, []).append(r)
            for start_id, shard_rows in sorted(shards.items()):
                end_id = start_id + 199
                shard_file = out_path.parent / f"CommonEvents_{start_id:04d}-{end_id:04d}.jsonl"
                with shard_file.open("w", encoding="utf-8", newline="\n") as f:
                    for r in shard_rows:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
        else:
            with out_path.open("w", encoding="utf-8", newline="\n") as f:
                for r in rows:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")

    return {
        "file": rel.as_posix(),
        "out": out_path.relative_to(REPO_DIR).as_posix() if rows else None,
        "total_jp_strings": len(jp_items),
        "exported": len(rows),
        "migrated": migrated,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or migrate pure-text JP/CN JSONL corpus.")
    parser.add_argument("--jp-dir", default=CONFIG["default_jp_dir"])
    parser.add_argument("--cn-dir", default=CONFIG["default_cn_dir"])
    parser.add_argument("--filter", help="Only process files matching substring")
    parser.add_argument("--changed-only", action="store_true", help="Only export entries where cn != jp")
    parser.add_argument("--migrate", action="store_true", help="Inherit existing translations from translations/")
    args = parser.parse_args()

    jp_dir = Path(args.jp_dir)
    cn_dir = Path(args.cn_dir)
    mem_loc, mem_jp = load_existing_memory(TRANS_DIR) if args.migrate else ({}, {})

    manifest = []
    tot_exported = 0
    errors = []

    for fp in sorted(jp_dir.rglob("*.rvdata2")):
        rel = fp.relative_to(jp_dir)
        if rel.name in SKIP_FILES:
            continue
        if args.filter and args.filter.lower() not in rel.as_posix().lower():
            continue
        try:
            info = export_one(rel, jp_dir, cn_dir, args.changed_only, args.migrate, mem_loc, mem_jp)
            if info["exported"] > 0:
                manifest.append(info)
                tot_exported += info["exported"]
        except Exception as exc:
            errors.append({"file": rel.as_posix(), "error": str(exc)})

    TRANS_DIR.mkdir(parents=True, exist_ok=True)
    summary = {
        "game_version": CONFIG["game_version"],
        "files_exported": len(manifest),
        "total_entries": tot_exported,
        "errors": errors,
        "files": manifest,
    }
    (TRANS_DIR / "manifest.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Exported {len(manifest)} files, {tot_exported} entries, errors={len(errors)}")
    if errors:
        for e in errors[:10]:
            print("  ERR:", e)


if __name__ == "__main__":
    main()

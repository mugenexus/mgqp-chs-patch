import argparse
import hashlib
import json
import zipfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
CONFIG = json.loads((REPO_DIR / "patch_config.json").read_text(encoding="utf-8"))
DIST_DIR = REPO_DIR / "dist"
INSTALLER_DIR = REPO_DIR / "installer"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build GitHub Release zip package for players.")
    parser.add_argument("--jp-dir", default=CONFIG["default_jp_dir"], help="Original JP Data_JP directory")
    parser.add_argument("--cn-dir", default=CONFIG["default_cn_dir"], help="Proofread CN Data directory")
    parser.add_argument("--version", default=CONFIG["patch_version"], help="Release version tag (e.g. v1.0.0)")
    args = parser.parse_args()

    jp_dir = Path(args.jp_dir)
    cn_dir = Path(args.cn_dir)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    changed_files: list[dict[str, str | int]] = []
    for jp_file in sorted(jp_dir.rglob("*.rvdata2")):
        rel = jp_file.relative_to(jp_dir)
        cn_file = cn_dir / rel
        if not cn_file.exists():
            continue
        jp_hash = sha256_file(jp_file)
        cn_hash = sha256_file(cn_file)
        if jp_hash != cn_hash:
            changed_files.append(
                {
                    "rel": rel.as_posix(),
                    "jp_sha256": jp_hash,
                    "cn_sha256": cn_hash,
                    "size": cn_file.stat().st_size,
                }
            )

    manifest = {
        "project": CONFIG["project"],
        "game_title": CONFIG["game_title"],
        "game_version": CONFIG["game_version"],
        "patch_version": args.version,
        "file_count": len(changed_files),
        "files": changed_files,
    }

    zip_name = f"{CONFIG['project']}-{CONFIG['game_version']}-{args.version}.zip"
    zip_path = DIST_DIR / zip_name

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_LZMA) as zf:
        zf.writestr("patch_manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        for f in INSTALLER_DIR.iterdir():
            if f.is_file():
                zf.write(f, f.name)
        readme = REPO_DIR / "README.md"
        if readme.exists():
            zf.write(readme, "README.md")
        for item in changed_files:
            rel_str = str(item["rel"])
            zf.write(cn_dir / rel_str, f"payload/Data/{rel_str}")

    size_mb = zip_path.stat().st_size / (1024 * 1024)
    print(f"Built Release package: {zip_path} ({size_mb:.2f} MB, {len(changed_files)} changed files)")


if __name__ == "__main__":
    main()

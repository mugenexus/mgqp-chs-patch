import argparse
import hashlib
import json
import shutil
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def decrypt_chunk(buf: bytes, file_key: int) -> bytes:
    out = bytearray(buf)
    k = file_key & 0xFFFFFFFF
    n = len(out)
    for i in range(0, n, 4):
        kb = struct.pack("<I", k)
        for j in range(min(4, n - i)):
            out[i + j] ^= kb[j]
        k = (k * 7 + 3) & 0xFFFFFFFF
    return bytes(out)


def unpack_rgss3a_data(archive: Path, out_data_dir: Path) -> int:
    with archive.open("rb") as f:
        if f.read(8) != b"RGSSAD\x00\x03":
            raise ValueError("Not a valid RGSS3A archive.")
        key = (struct.unpack("<I", f.read(4))[0] * 9 + 3) & 0xFFFFFFFF
        entries = []
        while True:
            off = struct.unpack("<I", f.read(4))[0] ^ key
            if off == 0:
                break
            size = struct.unpack("<I", f.read(4))[0] ^ key
            fkey = struct.unpack("<I", f.read(4))[0] ^ key
            nlen = struct.unpack("<I", f.read(4))[0] ^ key
            name = bytes(
                b ^ ((key >> ((i % 4) * 8)) & 0xFF) for i, b in enumerate(f.read(nlen))
            ).decode("utf-8", errors="replace").replace("\\", "/")
            if name.lower().startswith("data/"):
                entries.append((name[5:], off, size, fkey))
        for rel, off, size, fkey in entries:
            target = out_data_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            f.seek(off)
            target.write_bytes(decrypt_chunk(f.read(size), fkey))
    return len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply MGQP v3.06 CHS patch to game directory.")
    parser.add_argument("--game-dir", default=".", help="Path to MGQP v3.06 root directory")
    parser.add_argument("--dry-run", action="store_true", help="Verify only without writing files")
    args = parser.parse_args()

    game_dir = Path(args.game_dir).resolve()
    manifest_path = HERE / "patch_manifest.json"
    payload_dir = HERE / "payload" / "Data"

    if not manifest_path.exists() or not payload_dir.exists():
        raise FileNotFoundError("Missing patch_manifest.json or payload/Data next to apply_patch.py")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_dir = game_dir / "Data"
    rgss3a = game_dir / "Game.rgss3a"
    rgss3a_bak = game_dir / "Game.rgss3a.bak"

    # Step 1: If game is still packed as Game.rgss3a, unpack Data/ and back up archive
    if rgss3a.exists() and not data_dir.exists():
        print(f"[1/3] Unpacking Data/ from {rgss3a.name} ...")
        if not args.dry_run:
            n = unpack_rgss3a_data(rgss3a, data_dir)
            rgss3a.rename(rgss3a_bak)
            print(f"      Unpacked {n} files; backed up archive to {rgss3a_bak.name}")

    # Step 2: Backup existing Data/ once before patching
    backup_dir = game_dir / "Data_PrePatch_BAK"
    if data_dir.exists() and not backup_dir.exists() and not args.dry_run:
        print(f"[2/3] Backing up existing Data/ to {backup_dir.name} ...")
        shutil.copytree(data_dir, backup_dir)

    # Step 3: Copy verified payload files
    applied = 0
    for item in manifest["files"]:
        rel = item["rel"]
        src = payload_dir / rel
        dst = data_dir / rel
        if not src.exists():
            raise FileNotFoundError(f"Missing payload file: {src}")
        if sha256_file(src) != item["cn_sha256"]:
            raise ValueError(f"Corrupted payload file: {rel}")
        if not args.dry_run:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
        applied += 1

    mode = "DRY-RUN" if args.dry_run else "DONE"
    print(f"[3/3] [{mode}] Applied {applied} files ({manifest['game_version']} {manifest['patch_version']}).")


if __name__ == "__main__":
    main()

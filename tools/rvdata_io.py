import struct
import zlib
from pathlib import Path
from typing import Any

from rubymarshal.classes import RubyObject, RubyString, Symbol
from rubymarshal.reader import loads as _rm_loads
from rubymarshal.writer import writes as _rm_writes

# Compatibility patch for Ruby 1.9+ UTF-8 Symbol encoding attributes in RGSS3 (e.g. Enemies/DataEx)
if not hasattr(Symbol, "set_attributes"):
    def _symbol_set_attributes(self: Symbol, attrs: Any) -> None:
        self._attributes = attrs
    Symbol.set_attributes = _symbol_set_attributes  # type: ignore[attr-defined]


def load_rvdata2(path: Path) -> Any:
    return _rm_loads(path.read_bytes())


def save_rvdata2(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_rm_writes(obj))


def decrypt_rgss_chunk(buf: bytes, file_key: int) -> bytes:
    out = bytearray(buf)
    k = file_key & 0xFFFFFFFF
    n = len(out)
    for i in range(0, n, 4):
        kb = struct.pack("<I", k)
        for j in range(min(4, n - i)):
            out[i + j] ^= kb[j]
        k = (k * 7 + 3) & 0xFFFFFFFF
    return bytes(out)


def extract_rgss3a_data(archive_path: Path, out_dir: Path) -> int:
    with archive_path.open("rb") as f:
        header = f.read(8)
        if header != b"RGSSAD\x00\x03":
            raise ValueError(f"Unsupported RGSS archive header: {header!r}")

        key = (struct.unpack("<I", f.read(4))[0] * 9 + 3) & 0xFFFFFFFF
        entries: list[tuple[str, int, int, int]] = []

        while True:
            offset = struct.unpack("<I", f.read(4))[0] ^ key
            if offset == 0:
                break
            size = struct.unpack("<I", f.read(4))[0] ^ key
            file_key = struct.unpack("<I", f.read(4))[0] ^ key
            name_len = struct.unpack("<I", f.read(4))[0] ^ key
            raw_name = f.read(name_len)
            name = bytes(
                b ^ ((key >> ((i % 4) * 8)) & 0xFF) for i, b in enumerate(raw_name)
            ).decode("utf-8", errors="replace")
            norm = name.replace("\\", "/")
            if norm.lower().startswith("data/"):
                entries.append((norm[5:], offset, size, file_key))

        for rel, offset, size, file_key in entries:
            target = out_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            f.seek(offset)
            target.write_bytes(decrypt_rgss_chunk(f.read(size), file_key))

    return len(entries)


def as_str(val: Any) -> str | None:
    if isinstance(val, RubyString):
        return str(val)
    if isinstance(val, str):
        return val
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8")
        except UnicodeDecodeError:
            return None
    return None


def decompress_script_entry(raw_bytes: bytes) -> str:
    return zlib.decompress(raw_bytes).decode("utf-8", errors="replace")


def compress_script_entry(text: str) -> bytes:
    return zlib.compress(text.encode("utf-8"))

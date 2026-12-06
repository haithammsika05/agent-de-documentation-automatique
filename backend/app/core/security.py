"""Safe ZIP extraction. Imported projects are only ever read, never executed."""

from __future__ import annotations

import stat
import zipfile
from pathlib import Path


class UnsafeArchiveError(ValueError):
    """Raised when an archive tries to escape the target folder or is otherwise unsafe."""


MAX_MEMBERS = 20000
MAX_UNCOMPRESSED_BYTES = 500 * 1024 * 1024
MAX_RATIO = 200  # zip-bomb guard


def safe_extract_zip(zip_path: Path, target_dir: Path) -> list[str]:
    """Extract ``zip_path`` into ``target_dir`` after validating every member.

    Rejects absolute paths, ``..`` traversal (Zip Slip), symbolic links, too many members
    and suspicious compression ratios. Returns the list of extracted relative paths.
    """
    target = target_dir.resolve()
    target.mkdir(parents=True, exist_ok=True)
    try:
        zf = zipfile.ZipFile(zip_path)
    except zipfile.BadZipFile as exc:
        raise UnsafeArchiveError("Invalid or corrupted ZIP archive.") from exc
    with zf:
        members = zf.infolist()
        if len(members) > MAX_MEMBERS:
            raise UnsafeArchiveError(f"Archive has too many entries ({len(members)}).")
        total = 0
        for m in members:
            name = m.filename.replace("\\", "/")
            if name.startswith("/") or (len(name) > 1 and name[1] == ":"):
                raise UnsafeArchiveError(f"Absolute path in archive: {m.filename}")
            mode = (m.external_attr >> 16) & 0o170000
            if stat.S_ISLNK(mode):
                raise UnsafeArchiveError(f"Symbolic link in archive: {m.filename}")
            dest = (target / name).resolve()
            if dest != target and not dest.is_relative_to(target):
                raise UnsafeArchiveError(f"Path traversal attempt: {m.filename}")
            total += m.file_size
            if m.compress_size and m.file_size / max(m.compress_size, 1) > MAX_RATIO and m.file_size > 10_000_000:
                raise UnsafeArchiveError(f"Suspicious compression ratio: {m.filename}")
        if total > MAX_UNCOMPRESSED_BYTES:
            raise UnsafeArchiveError("Archive is too large once uncompressed.")
        extracted: list[str] = []
        for m in members:
            if m.is_dir():
                continue
            name = m.filename.replace("\\", "/")
            dest = (target / name).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(m) as src, open(dest, "wb") as out:
                out.write(src.read())
            extracted.append(name)
    return extracted


def strip_single_root(folder: Path) -> Path:
    """If an extracted archive contains a single top-level folder, return that folder."""
    entries = [p for p in folder.iterdir() if p.name not in {"__MACOSX"}]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return folder

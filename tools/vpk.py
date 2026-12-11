"""Read compiled resources directly from a stock VPK."""

import struct
from dataclasses import dataclass


MAGIC = 0x55AA1234
INLINE_ARCHIVE = 0x7FFF
ENTRY = struct.Struct("<IHHIIH")


@dataclass(frozen=True)
class Entry:
    crc: int
    archive: int
    offset: int
    size: int
    preload: bytes = b""


def directory(path):
    with path.open("rb") as stream:
        magic, version, tree_size = struct.unpack("<III", stream.read(12))
        if magic != MAGIC or version not in (1, 2):
            raise ValueError(f"Unsupported VPK header: {path}")
        if version == 2:
            stream.read(16)
        tree = stream.read(tree_size)
        inline_offset = stream.tell()
    cursor = 0

    def string():
        nonlocal cursor
        end = tree.index(b"\0", cursor)
        value = tree[cursor:end].decode()
        cursor = end + 1
        return value

    entries = {}
    while extension := string():
        while folder := string():
            while stem := string():
                crc, preload_size, archive, offset, size, terminator = ENTRY.unpack_from(tree, cursor)
                if terminator != 0xFFFF:
                    raise ValueError(f"Invalid VPK entry in {path}")
                cursor += ENTRY.size
                preload = tree[cursor:cursor + preload_size]
                cursor += preload_size
                name = f"{stem}.{extension}" if extension != " " else stem
                if folder != " ":
                    name = f"{folder}/{name}"
                entries[name] = Entry(crc, archive, offset, size, preload)
    if cursor != tree_size:
        raise ValueError(f"Invalid VPK directory length: {path}")
    return entries, inline_offset


def chunk_path(directory_path, archive):
    return directory_path.with_name(f"{directory_path.name.removesuffix('_dir.vpk')}_{archive:03d}.vpk")


def read_at(stream, offset, size):
    stream.seek(offset)
    data = stream.read(size)
    if len(data) != size:
        raise ValueError(f"Truncated VPK entry in {stream.name}")
    return data


def read_entry(directory_path, entry, inline_offset):
    archive = directory_path
    offset = entry.offset + inline_offset
    if entry.archive != INLINE_ARCHIVE:
        archive = chunk_path(directory_path, entry.archive)
        offset = entry.offset
    with archive.open("rb") as stream:
        return entry.preload + read_at(stream, offset, entry.size)

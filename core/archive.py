"""Read only Dify single-file ZIP exports. Never extract a path."""

import io
import stat
import struct
import zlib
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile

from core.errors import KnowledgeError
from core.fingerprint import MAX_TEXT_BYTES

MAX_ARCHIVE_BYTES = MAX_TEXT_BYTES + 64 * 1024
MAX_RATIO = 1024
MAX_DIRECTORY = 8192


def require(ok: bool) -> None:
    if not ok:
        raise KnowledgeError("invalid_archive")


def read_original(blob: bytearray, declared_size: int) -> bytes:
    if len(blob) > MAX_ARCHIVE_BYTES:
        raise KnowledgeError("original_too_large")
    try:
        # Bound central-directory parsing before ZipFile allocates any ZipInfo objects.
        require(len(blob) >= 98)
        sig, disk, first, count, total, size, offset, comment = struct.unpack_from("<4s4H2IH", blob, len(blob) - 22)
        require(sig == b"PK\x05\x06" and disk == first == comment == 0 and count == total == 1)
        require(46 <= size <= MAX_DIRECTORY and offset + size == len(blob) - 22)
        require(blob[offset : offset + 4] == b"PK\x01\x02")
        require(46 + sum(struct.unpack_from("<HHH", blob, offset + 28)) == size)
        with ZipFile(io.BytesIO(blob)) as archive:
            require(len(archive.infolist()) == 1)
            member = archive.infolist()[0]
            name = member.orig_filename
            require(bool(name.strip()) and name not in (".", "..") and len(name.encode()) <= 1024)
            require(not any(c in "/\\:" or ord(c) < 32 or ord(c) == 127 for c in name))
            require(member.header_offset == 0 and not member.is_dir())
            require(stat.S_IFMT(member.external_attr >> 16) in (0, stat.S_IFREG) and not member.external_attr & 16)
            require(member.compress_type in (ZIP_STORED, ZIP_DEFLATED) and not member.flag_bits & ~0x80E)
            if member.file_size > MAX_TEXT_BYTES:
                raise KnowledgeError("original_too_large")
            require(member.file_size <= max(1, member.compress_size) * MAX_RATIO)
            # Check local metadata, including names. Dify may omit a .txt suffix.
            header = struct.unpack_from("<4s5H3I2H", blob)
            require(header[0] == b"PK\x03\x04" and header[2:4] == (member.flag_bits, member.compress_type))
            require(header[-2] == struct.unpack_from("<H", blob, offset + 28)[0])
            require(blob[30 : 30 + header[-2]] == blob[offset + 46 : offset + 46 + header[-2]])
            start = 30 + sum(header[-2:])
            end = start + member.compress_size
            require(end <= offset and start <= MAX_DIRECTORY)
            checks = (member.CRC, member.compress_size, member.file_size)
            if member.flag_bits & 8:
                # A streamed archive can carry sizes and CRC after the body.
                require(offset - end in (12, 16, 20, 24))
                desc = blob[end:offset]
                if len(desc) in (16, 24):
                    require(desc[:4] == b"PK\x07\x08")
                    desc = desc[4:]
                require(struct.unpack("<III" if len(desc) == 12 else "<IQQ", desc) == checks)
            else:
                require(end == offset and header[6:9] == checks)
            src = memoryview(blob)[start:end]
            if member.compress_type == ZIP_DEFLATED:
                inflater = zlib.decompressobj(-15)
                body = inflater.decompress(src, MAX_TEXT_BYTES + 1)
                if len(body) > MAX_TEXT_BYTES:
                    raise KnowledgeError("original_too_large")
                require(inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail)
            else:
                require(member.compress_size == member.file_size)
                body = bytes(src)
            require(len(body) == member.file_size and zlib.crc32(body) == member.CRC)
            # Dify 1.15 can describe UTF-8 text by character count.
            characters = len(body.decode("utf-8"))
            if declared_size not in (len(body), characters):
                raise KnowledgeError("original_size_mismatch")
            return body
    except UnicodeDecodeError:
        raise KnowledgeError("original_unavailable") from None
    except (BadZipFile, OSError, RuntimeError, EOFError, struct.error, ValueError, zlib.error, OverflowError):
        raise KnowledgeError("invalid_archive") from None

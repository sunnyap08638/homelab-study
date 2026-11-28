"""Validate and store attachments for editable card faces."""

import re
from collections import defaultdict
from pathlib import Path

SIDES = ("front", "back")
MAX_PER_SIDE = 3
LIMITS = {"image": 8_000_000, "video": 25_000_000}
DIGEST = r"[a-f0-9]{64}"
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class AttachmentError(ValueError):
    pass


def boxes(stream, start, end):
    """Walk one level of an ISO base media file without reading its payloads."""
    while start < end:
        stream.seek(start)
        header = stream.read(8)
        if len(header) != 8:
            raise AttachmentError("This MP4 is incomplete.")
        size = int.from_bytes(header[:4], "big")
        header_size = 8
        if size == 1:
            extended = stream.read(8)
            if len(extended) != 8:
                raise AttachmentError("This MP4 is incomplete.")
            size = int.from_bytes(extended, "big")
            header_size = 16
        elif size == 0:
            size = end - start
        if size < header_size or start + size > end:
            raise AttachmentError("This MP4 is incomplete or invalid.")
        yield header[4:], start + header_size, start + size
        start += size


def has_video_track(stream, start, end):
    for kind, first, last in boxes(stream, start, end):
        if kind != b"trak":
            continue
        for kind, first, last in boxes(stream, first, last):
            if kind != b"mdia":
                continue
            for kind, first, last in boxes(stream, first, last):
                if kind == b"hdlr" and last - first >= 12:
                    stream.seek(first + 8)
                    if stream.read(4) == b"vide":
                        return True
    return False


def mime_type(path: Path, kind, size):
    if kind == "video":
        with path.open("rb") as stream:
            top = boxes(stream, 0, size)
            first, start, end = next(top)
            if first != b"ftyp" or not 8 <= end - start <= 1024:
                raise AttachmentError("Choose an MP4 video.")
            stream.seek(start)
            brands = stream.read(end - start)
            compatible = [brands[:4], *(brands[i:i + 4] for i in range(8, len(brands), 4))]
            if not any(brand in (b"isom", b"mp41", b"mp42", b"avc1", b"dash", b"M4V ")
                       or re.fullmatch(rb"iso[2-9]", brand) for brand in compatible):
                raise AttachmentError("Choose an MP4 video.")
            video = payload = False
            for box, start, end in top:
                if box == b"moov":
                    video |= has_video_track(stream, start, end)
                elif box == b"mdat":
                    payload |= end > start
            if not video or not payload:
                raise AttachmentError("This MP4 does not contain a playable video track.")
        return "video/mp4"

    from PIL import Image

    try:
        with Image.open(path, formats=tuple(IMAGE_TYPES)) as image:
            if image.width * image.height > 25_000_000:
                raise AttachmentError("Choose an image with up to 25 megapixels.")
            mime = IMAGE_TYPES[image.format]
            image.verify()
            return mime
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as error:
        if isinstance(error, AttachmentError):
            raise
        raise AttachmentError("Choose a valid JPEG, PNG, or WebP image.") from error


def attachment_ids(raw):
    if not isinstance(raw, dict) or set(raw) - set(SIDES):
        raise AttachmentError("Choose attachments for the question or answer.")
    result = {side: raw.get(side, []) for side in SIDES}
    for ids in result.values():
        if (not isinstance(ids, list) or len(ids) > MAX_PER_SIDE
                or any(not isinstance(key, str) or not re.fullmatch(DIGEST, key) for key in ids)
                or len(set(ids)) != len(ids)):
            raise AttachmentError("Choose up to three different attachments per card side.")
    return result


def read_attachments(db, card_ids):
    result = defaultdict(lambda: {"front": [], "back": []})
    if card_ids:
        slots = ",".join("?" for _ in card_ids)
        rows = db.execute(f"""
            SELECT card, side, digest, mime FROM card_attachments JOIN attachment_files USING(digest)
            WHERE card IN ({slots}) ORDER BY card, side, position
        """, card_ids)
        for row in rows:
            result[row["card"]][row["side"]].append({"digest": row["digest"], "mime": row["mime"]})
    return result


def write_attachments(db, card_id, choices, now):
    for side in SIDES:
        for digest in choices[side]:
            if not db.execute("UPDATE attachment_files SET touched=? WHERE digest=?", (now, digest)).rowcount:
                raise AttachmentError("An attachment expired or was removed. Add the file again.")
    db.execute("DELETE FROM card_attachments WHERE card=?", (card_id,))
    db.executemany("INSERT INTO card_attachments (card, side, position, digest) VALUES (?, ?, ?, ?)",
                   ((card_id, side, index, digest) for side in SIDES
                    for index, digest in enumerate(choices[side])))

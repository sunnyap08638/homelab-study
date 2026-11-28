"""Read a bounded excerpt or render a small set of source images for flashcard chat."""

import io
import json
import logging
import posixpath
import sys
from base64 import b64encode
from contextlib import closing, contextmanager
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


def text_excerpt(pages, limit):
    excerpts = []
    remaining = limit + 1
    for page in pages:
        text = page.strip()
        if not text:
            continue
        if excerpts:
            remaining -= 2
        excerpts.append(text[:max(0, remaining)])
        remaining -= len(text)
        if remaining <= 0:
            break
    result = "\n\n".join(excerpts).strip()
    return {"text": result[:limit], "clipped": remaining <= 0 or len(result) > limit}


def pdf_text(path, selected, limit):
    from pypdf import PdfReader

    with open(path, "rb") as stream:
        reader = PdfReader(stream, root_object_recovery_limit=2000, xref_stream_maximum_entries=500_000)
        if reader.is_encrypted:
            raise SourceError("Use a PDF without password protection.")
        numbers = selected_pages(selected, len(reader.pages), "page")
        return text_excerpt((reader.pages[number - 1].extract_text() or "" for number in numbers), limit)


def encode_image(image):
    from PIL import Image

    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    image = image.convert("RGB")
    for quality in (85, 65):
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=quality, optimize=True)
        if output.tell() <= 750_000:
            return b64encode(output.getvalue()).decode("ascii")
    raise SourceError("This image is too detailed. Crop it to the section you want to study.")


def pdf_image(document, number, size):
    with closing(document[number - 1]) as page:
        scale = size / max(page.get_size())
        with closing(page.render(scale=scale, draw_annots=True)) as bitmap:
            with bitmap.to_pil() as image:
                return encode_image(image)


def pdf_images(path, selected):
    from pypdfium2 import PdfDocument

    with PdfDocument(path) as document:
        numbers = selected_pages(selected, len(document), "page")
        if len(numbers) > 2:
            raise SourceError("Choose up to two PDF pages for figures or handwriting.")
        return [pdf_image(document, number, 1600) for number in numbers]


def note_image(path):
    from PIL import Image, ImageOps

    if Path(path).stat().st_size > 25_000_000:
        raise SourceError("Choose a photo of up to 25 MB.")
    with Image.open(path, formats=("JPEG", "PNG")) as image:
        if image.width * image.height > 25_000_000:
            raise SourceError("This photo is too large. Resize or crop it and try again.")
        image.thumbnail((1600, 1600))
        return encode_image(ImageOps.exif_transpose(image))


class SourceError(ValueError):
    pass


class PresentationXML(ElementTree.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise SourceError("This presentation contains unsupported XML.")


class Presentation:
    def __init__(self, archive):
        self.archive = archive
        slide_ids = self.xml("ppt/presentation.xml").findall("./{*}sldIdLst/{*}sldId")
        targets = self.targets("ppt/_rels/presentation.xml.rels", "slide")
        self.slides = [
            self.resolve("ppt", targets[next(value for key, value in slide.attrib.items() if key.endswith("}id"))])
            for slide in slide_ids
        ]

    def xml(self, name):
        with self.archive.open(name) as part:
            body = part.read(2_000_001)
        if len(body) > 2_000_000:
            raise SourceError("This presentation contains an oversized slide or index.")
        return ElementTree.fromstring(body, parser=ElementTree.XMLParser(target=PresentationXML()))

    @staticmethod
    def resolve(folder, target):
        return posixpath.normpath(posixpath.join(folder, target)).lstrip("/")

    def targets(self, name, relation):
        return {
            entry.attrib["Id"]: entry.attrib["Target"]
            for entry in self.xml(name)
            if entry.get("Type", "").endswith("/" + relation) and entry.get("TargetMode") != "External"
        }

    def contents(self, number, image_size=0):
        name = self.slides[number - 1]
        slide = self.xml(name)
        text = "\n".join("".join(t.text or "" for t in paragraph.iterfind(".//{*}t"))
                         for paragraph in slide.iterfind(".//{*}p")).strip()
        if not image_size:
            return text, None
        folder, filename = posixpath.split(name)
        try:
            targets = self.targets(posixpath.join(folder, "_rels", filename + ".rels"), "image")
        except KeyError:
            return text, None
        return text, self.figure(slide, folder, targets, image_size)

    def figure(self, slide, folder, targets, size):
        from PIL import Image, ImageOps

        for blip in slide.iterfind(".//{*}blip"):
            relationship = next((value for key, value in blip.attrib.items() if key.endswith("}embed")), None)
            if relationship not in targets:
                continue
            name = self.resolve(folder, targets[relationship])
            if Path(name).suffix.lower() not in (".png", ".jpg", ".jpeg"):
                continue
            with self.archive.open(name) as asset:
                body = asset.read(12_000_001)
            if len(body) > 12_000_000:
                continue
            try:
                with Image.open(io.BytesIO(body), formats=("JPEG", "PNG")) as image:
                    if image.width * image.height <= 25_000_000:
                        image.thumbnail((size, size))
                        return encode_image(ImageOps.exif_transpose(image))
            except (OSError, Image.DecompressionBombError, SourceError):
                continue
        return None


@contextmanager
def presentation(path):
    from anki_import import members_are_bounded

    with open(path, "rb") as stream:
        members_are_bounded(stream)
        with ZipFile(stream) as archive:
            yield Presentation(archive)


def selected_pages(selection, count, unit):
    if not selection or selection[0] > count:
        raise SourceError(f"The starting {unit} is outside this file.")
    return [number for number in selection if number <= count]


def pptx_text(path, first, last, limit):
    return extract(path, ".pptx", list(range(first, last + 1)), limit, False)


def preview(path, suffix, start):
    if suffix == ".pdf":
        from pypdfium2 import PdfDocument

        with PdfDocument(path) as document:
            count = len(document)
            numbers = range(start, min(start + 6, count + 1))
            items = [{"number": number, "image": pdf_image(document, number, 640)} for number in numbers]
    else:
        with presentation(path) as deck:
            count = len(deck.slides)
            items = []
            for number in range(start, min(start + 6, count + 1)):
                text, image = deck.contents(number, 480)
                items.append({"number": number, "text": text[:550], "image": image})
    return {"count": count, "items": items}


def extract(path, suffix, selected, limit, visuals):
    if suffix in (".png", ".jpg", ".jpeg"):
        return {"images": [note_image(path)]}
    if suffix == ".pptx":
        with presentation(path) as deck:
            numbers = selected_pages(selected, len(deck.slides), "slide")
            entries = [deck.contents(number, 1400 if visuals else 0) for number in numbers]
        result = text_excerpt((text for text, _ in entries), limit)
        if visuals:
            result["images"] = [image for _, image in entries if image]
        if not result["text"] and not result.get("images"):
            raise SourceError("No slide text or supported figures were found. Export the slides to PDF to use their full layout.")
        return result
    if visuals:
        return {"images": pdf_images(path, selected)}
    result = pdf_text(path, selected, limit)
    if result["text"]:
        return result
    return {"images": pdf_images(path, selected)}


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 ** 2,) * 2)
    logging.disable(logging.CRITICAL)
    try:
        path, suffix, operation, arguments = sys.argv[1:]
        options = json.loads(arguments)
        outcome = preview(path, suffix, **options) if operation == "preview" else extract(path, suffix, **options)
    except ImportError:
        outcome = {"error": "Document support is unavailable on this server."}
    except SourceError as error:
        outcome = {"error": str(error)}
    except Exception:
        outcome = {"error": "Could not read the selected pages, slides, or photo."}
    print(json.dumps(outcome))

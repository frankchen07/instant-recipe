import base64
import ipaddress
import json
import logging
import socket
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urljoin, urlsplit

import httpx2 as httpx
import yt_dlp
from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from recipe.extract import RecipeError

log = logging.getLogger("recipe")
register_heif_opener()  # iPhone photos

LONGEST_SIDE = 2000
PIECE_WIDTH = 1000
PIECE_OVERLAP = 150  # so a line of text cut in two is whole in the next piece
MOST_PIECES = 12
PAGE_LIMIT = 5_000_000
BROWSER = {"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"}
RECIPE_FIELDS = ("name", "recipeYield", "totalTime", "recipeIngredient", "recipeInstructions")
VIDEO_SITES = ("instagram.com", "tiktok.com", "youtube.com", "youtu.be", "facebook.com", "fb.watch")
VIDEO_LIMIT = 15_000_000
VIDEO_MINUTES = 10
BAD_VIDEO = "Couldn't open that video. Try a screenshot of the caption."
BAD_LINK = "Couldn't open that link. Try a screenshot of the recipe."


class NotAnImage(RecipeError):
    pass


def from_text(text: str) -> dict:
    return {"type": "text", "text": text}


def from_image(data: bytes) -> list[dict]:
    try:
        image = ImageOps.exif_transpose(Image.open(BytesIO(data))).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise NotAnImage("Couldn't read that image. Try a screenshot.") from e
    if image.height <= 3 * image.width:
        image.thumbnail((LONGEST_SIDE, LONGEST_SIDE))
        return [_jpeg(image)]

    # A long scrolling screenshot: shrinking it whole would make the text too small to read.
    image.thumbnail((PIECE_WIDTH, image.height))
    tops = range(0, max(1, image.height - PIECE_OVERLAP), LONGEST_SIDE - PIECE_OVERLAP)
    if len(tops) > MOST_PIECES:
        raise RecipeError("That screenshot is too long. Try one of just the recipe.")
    return [_jpeg(image.crop((0, top, image.width, min(top + LONGEST_SIDE, image.height)))) for top in tops]


def _jpeg(image: Image.Image) -> dict:
    out = BytesIO()
    image.save(out, "JPEG", quality=85)
    url = "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": url}}


def from_pdf(data: bytes) -> dict:
    url = "data:application/pdf;base64," + base64.b64encode(data).decode()
    return {"type": "file", "file": {"filename": "recipe.pdf", "file_data": url}}


def from_video(data: bytes) -> dict:
    url = "data:video/mp4;base64," + base64.b64encode(data).decode()
    return {"type": "video_url", "video_url": {"url": url}}


def is_video_site(url: str) -> bool:
    host = urlsplit(url).hostname or ""
    return any(host == site or host.endswith("." + site) for site in VIDEO_SITES)


def from_video_link(url: str) -> list[dict]:
    """The caption and the video, or whichever of them we can get."""
    with TemporaryDirectory() as folder:
        options = {
            "format": "b[ext=mp4][height<=720]/b[ext=mp4]",  # one file with sound, so ffmpeg isn't needed
            "outtmpl": f"{folder}/%(id)s.%(ext)s",
            "max_filesize": VIDEO_LIMIT,
            "ignore_no_formats_error": True,  # photo posts still have a caption
            "noplaylist": True,
            "cachedir": False,  # Vercel's disk is read-only
            "quiet": True,
            "noprogress": True,
            "logger": log,
        }
        with yt_dlp.YoutubeDL(options) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
            except yt_dlp.utils.YoutubeDLError as e:
                raise RecipeError(BAD_VIDEO) from e
            if (info.get("duration") or 0) > VIDEO_MINUTES * 60:
                raise RecipeError(f"That video is over {VIDEO_MINUTES} minutes. Try a screenshot of the recipe.")
            if info["extractor_key"] == "Youtube":  # blocks downloads, but Gemini opens its links itself
                videos = [{"type": "video_url", "video_url": {"url": info["webpage_url"]}}]
            else:
                try:
                    ydl.process_ie_result(info, download=True)
                except yt_dlp.utils.YoutubeDLError as e:
                    log.warning("using the caption only: %s", e)
                videos = [from_video(f.read_bytes()) for f in Path(folder).glob("*.mp4")]

    caption = "\n".join(t for t in (info.get("title"), info.get("description")) if t)
    log.info("video link: %d videos, %d caption characters", len(videos), len(caption))
    if not videos and not info.get("description"):
        raise RecipeError(BAD_VIDEO)
    label = "CAPTION OF THE POST" if videos else "CAPTION OF THE POST (its video could not be opened)"
    return [from_text(f"{label}:\n{caption}"), *videos]


def from_link(url: str, client: httpx.Client | None = None) -> list[dict]:
    if is_video_site(url):
        return from_video_link(url)
    parts = from_page(_download(url, client or httpx.Client(headers=BROWSER, timeout=20)))
    if not parts:
        raise RecipeError(BAD_LINK)
    return parts


def from_page(html: str) -> list[dict]:
    """The recipe in a web page, or nothing if the page is empty."""
    page = _Page()
    page.feed(html)
    recipes = [{k: r[k] for k in RECIPE_FIELDS if k in r} for r in page.recipes()]
    complete = recipes and all(r.get("recipeIngredient") and r.get("recipeInstructions") for r in recipes)
    text = json.dumps(recipes, ensure_ascii=False) if any(recipes) else ""
    if not complete:
        text = f"{text}\n{page.text()}".strip()
    return [from_text(text)] if text else []


def _download(url: str, client: httpx.Client) -> str:
    for _ in range(5):
        _check_public(url)
        try:
            with client.stream("GET", url, follow_redirects=False) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                response.raise_for_status()
                body = b""
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > PAGE_LIMIT:
                        raise RecipeError(BAD_LINK)
                return body.decode(response.encoding or "utf-8", "replace")
        except (httpx.HTTPError, httpx.InvalidURL) as e:
            log.warning("link failed: %s", e)
            raise RecipeError(BAD_LINK) from e
    raise RecipeError(BAD_LINK)


def _check_public(url: str) -> None:
    """Refuse anything but a normal public web address, so a link can't reach our own network."""
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise RecipeError(BAD_LINK)
        found = socket.getaddrinfo(parts.hostname, parts.port or 443, type=socket.SOCK_STREAM)
    except (ValueError, OSError) as e:
        raise RecipeError(BAD_LINK) from e
    for *_, address in found:
        ip = ipaddress.ip_address(address[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global:
            raise RecipeError(BAD_LINK)


class _Page(HTMLParser):
    HIDDEN = ("script", "style", "noscript", "svg", "template")

    def __init__(self):
        super().__init__()
        self.visible: list[str] = []
        self.embedded: list[str] = []
        self.inside = ""  # the hidden tag we're in, if any
        self.is_data = False

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN and not self.inside:
            self.inside = tag
            self.is_data = dict(attrs).get("type") == "application/ld+json"
            if self.is_data:
                self.embedded.append("")

    def handle_endtag(self, tag):
        if tag == self.inside:
            self.inside, self.is_data = "", False

    def handle_data(self, data):
        if self.is_data:
            self.embedded[-1] += data
        elif not self.inside and data.strip():
            self.visible.append(" ".join(data.split()))

    def text(self) -> str:
        return "\n".join(self.visible)

    def recipes(self) -> list[dict]:
        found = []
        for block in self.embedded:
            try:
                todo = [json.loads(block, strict=False)]
            except ValueError:
                continue
            while todo:
                item = todo.pop(0)
                if isinstance(item, list):
                    todo += item
                elif isinstance(item, dict):
                    kind = item.get("@type", [])
                    if "Recipe" in (kind if isinstance(kind, list) else [kind]):
                        found.append(item)
                    todo.append(item.get("@graph"))
        return found

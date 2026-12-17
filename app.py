import hmac
import logging
import os
import re
from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, File, Form, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from vercel.blob import BlobError

from recipe import pages
from recipe.draw import draw, draw_message
from recipe.extract import RecipeError, extract
from recipe.saved import Saved, list_saved, load, save
from recipe.sources import from_image, from_link, from_page, from_text, is_video_site

logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
log = logging.getLogger("recipe")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
PRIVATE = {"cache-control": "private, no-cache"}


def _who(code: str) -> str | None:
    """The person this code belongs to. INVITE_CODES looks like "frank:plum-42,mom:fig-7"."""
    for entry in os.environ.get("INVITE_CODES", "").split(","):
        person, _, expected = entry.strip().partition(":")
        if expected and hmac.compare_digest(code.encode(), expected.encode()):
            return person
    return None


def _signed_in(code: Annotated[str, Cookie()] = "") -> str:
    person = _who(code)
    if not person:
        raise HTTPException(401)
    return person


SignedIn = Annotated[str, Depends(_signed_in)]


@app.post("/recipe")
def recipe(
    x_code: Annotated[str, Header()] = "",
    text: Annotated[str, Form()] = "",
    files: Annotated[list[UploadFile], File()] = [],
) -> Response:
    """Always answers with a picture, even for problems, so the Shortcut only has to show it."""
    try:
        person = _who(x_code)
        if not person:
            raise RecipeError("That code isn't right. Check it in the Instant Recipe shortcut.")
        log.info("request from %s: %d files, %d characters", person, len(files), len(text))
        link = _find_link(text)
        recipes = extract(_read(text, link, files))
        chart = draw(recipes)
        try:
            save(person, recipes, link)
        except Exception:  # losing the history entry beats losing the chart
            log.exception("couldn't save the recipe")
        return Response(chart, media_type="image/jpeg")
    except RecipeError as e:
        return _problem(str(e))
    except Exception:
        log.exception("unexpected problem")
        return _problem("Something went wrong. Try again in a minute.")


@app.get("/recipe")
def recipe_in_a_browser() -> Response:
    return RedirectResponse("/")


@app.get("/")
def home(person: SignedIn) -> Response:
    return _page(pages.home(list_saved(person)))


@app.post("/")
def sign_in(code: Annotated[str, Form()] = "") -> Response:
    if not _who(code):
        return _page(pages.sign_in("That code isn't right."), 401)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie("code", code, max_age=365 * 24 * 3600, httponly=True, secure=True, samesite="lax")
    return response


@app.get("/saved/{name:path}")
def saved_recipe(name: str, person: SignedIn) -> Response:
    return _page(pages.recipe(name, _load(person, name).link))


@app.get("/chart/{name:path}")
def chart(name: str, person: SignedIn) -> Response:
    return Response(draw(_load(person, name).recipes), media_type="image/jpeg", headers=PRIVATE)


@app.exception_handler(HTTPException)
def _no_page(request: Request, error: HTTPException) -> Response:
    if error.status_code == 401:
        return _page(pages.sign_in(), 401)
    return _page(pages.message(error.detail), error.status_code)


@app.exception_handler(BlobError)
def _storage_trouble(request: Request, error: BlobError) -> Response:
    log.error("storage: %s", error)
    return _page(pages.message("Couldn't open your recipes. Try again in a minute."), 503)


def _page(html: str, status: int = 200) -> Response:
    return HTMLResponse(html, status, headers=PRIVATE)


def _load(person: str, name: str) -> Saved:
    found = load(person, name)
    if not found:
        raise HTTPException(404, "Couldn't find that recipe.")
    return found


def _find_link(text: str) -> str:
    link = re.search(r"https?://[^\s<>\"]+", text)
    if not link or len(text.strip()) - len(link[0]) >= 200:  # more than a short message around it: a pasted recipe
        return ""
    return link[0].rstrip(".,;:!?')")


def _read(text: str, link: str, files: list[UploadFile]) -> list[dict]:
    text = text.strip()
    parts, sent_pages = [], []
    for data in (f.file.read() for f in files):
        if data.lstrip()[:1] == b"<":
            sent_pages.append(data.decode(errors="replace"))
            continue
        try:
            parts.append(from_image(data))
        except RecipeError:
            if not text:  # the Shortcut also sends links and text as a file
                raise

    if link:
        # Many recipe sites block servers, so the phone downloads the page and sends it along.
        from_phone = [] if is_video_site(link) else [part for page in sent_pages for part in from_page(page)]
        try:
            parts += from_phone or from_link(link)
        except RecipeError:
            if not parts:  # a screenshot sent along is enough
                raise
    elif text:
        parts.append(from_text(text))
    if not parts:
        raise RecipeError("Nothing to read. Share a link, a screenshot or some text.")
    return parts


def _problem(message: str) -> Response:
    return Response(draw_message(message), media_type="image/jpeg", headers={"x-error": message})

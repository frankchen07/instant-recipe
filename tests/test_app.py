from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as web
from recipe.extract import RecipeError
from tests.samples import BROWNIES


@pytest.fixture
def sent(monkeypatch):
    """What reached the AI. The AI itself is faked: it always answers brownies."""
    sources = []
    monkeypatch.setenv("INVITE_CODES", "frank:plum-42, mom:fig-7")
    monkeypatch.setattr(web, "extract", lambda source: sources.append(source) or [BROWNIES])
    monkeypatch.setattr(web, "from_link", lambda url: [{"type": "text", "text": f"page at {url}"}])
    return sources


def post(code="plum-42", **kwargs):
    response = TestClient(web.app).post("/recipe", headers={"x-code": code}, **kwargs)
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    Image.open(BytesIO(response.content)).verify()
    return response.headers.get("x-error")


def screenshot():
    out = BytesIO()
    Image.new("RGB", (50, 80), "white").save(out, "PNG")
    return ("files", ("a.png", out.getvalue(), "image/png"))


@pytest.mark.parametrize("code", ["", "wrong", "frank", "plum-42, mom"])
def test_wrong_code_never_reaches_the_ai(sent, code):
    assert "code" in post(code, data={"text": "2 eggs, fry"})
    assert sent == []


def test_no_codes_set_up_lets_nobody_in(sent, monkeypatch):
    monkeypatch.setenv("INVITE_CODES", "")
    assert "code" in post("", data={"text": "2 eggs, fry"})
    assert sent == []


@pytest.mark.parametrize("text, expected", [
    ("https://example.com/soup", "page at https://example.com/soup"),
    ("Look at this! https://example.com/soup yum", "page at https://example.com/soup"),
    ("2 eggs, fry", "2 eggs, fry"),
    ("Soup. " * 50 + "https://example.com", "Soup. " * 50 + "https://example.com"),
])
def test_shared_text_is_read_as_a_link_or_a_recipe(sent, text, expected):
    assert post("fig-7", data={"text": text}) is None
    assert sent == [[{"type": "text", "text": expected}]]


def test_several_screenshots_are_one_source(sent):
    assert post(files=[screenshot(), screenshot()]) is None
    assert [part["type"] for part in sent[0]] == ["image_url", "image_url"]


def test_nothing_sent(sent):
    assert "Nothing" in post(data={"text": " "})


def test_problems_come_back_as_a_picture(sent, monkeypatch):
    def fail(error):
        def extract(source):
            raise error
        monkeypatch.setattr(web, "extract", extract)

    fail(RecipeError("Couldn't find a recipe in that."))
    assert post(data={"text": "hello"}) == "Couldn't find a recipe in that."
    fail(KeyError("secret detail"))
    assert post(data={"text": "hello"}) == "Something went wrong. Try again in a minute."


PAGE = ("files", ("page.html", b"<!DOCTYPE html><html><body><p>Boil 1 leek</p></body></html>", "text/html"))


def test_page_downloaded_by_the_phone_is_used_instead_of_fetching_it(sent):
    assert post(data={"text": "https://example.com/soup"}, files=[PAGE]) is None
    assert sent == [[{"type": "text", "text": "Boil 1 leek"}]]


def test_video_links_ignore_the_downloaded_page(sent):
    assert post(data={"text": "https://www.instagram.com/reel/abc"}, files=[PAGE]) is None
    assert sent == [[{"type": "text", "text": "page at https://www.instagram.com/reel/abc"}]]


def test_empty_downloaded_page_falls_back_to_the_link(sent):
    empty = ("files", ("page.html", b"<html><script>load()</script></html>", "text/html"))
    assert post(data={"text": "https://example.com/soup"}, files=[empty]) is None
    assert sent == [[{"type": "text", "text": "page at https://example.com/soup"}]]


def test_unreadable_file_next_to_a_link_is_ignored(sent):
    odd = ("files", ("page", b"bplist00 not a page or an image", "application/octet-stream"))
    assert post(data={"text": "https://example.com/soup"}, files=[odd]) is None
    assert sent == [[{"type": "text", "text": "page at https://example.com/soup"}]]
    assert "image" in post(files=[odd])


def test_shortcut_sends_everything_as_both_text_and_file(sent):
    # The iPhone Shortcut doesn't know what was shared, so it fills in both fields every time.
    words = ("files", ("note.txt", b"2 eggs, fry", "text/plain"))
    assert post(data={"text": "2 eggs, fry"}, files=[words]) is None
    assert sent.pop() == [{"type": "text", "text": "2 eggs, fry"}]

    assert post(data={"text": "IMG_0042.PNG"}, files=[screenshot()]) is None
    assert sent.pop()[0]["type"] == "image_url"


def test_blocked_link_does_not_throw_away_a_screenshot(sent, monkeypatch):
    def blocked(url):
        raise RecipeError("Couldn't open that link.")

    monkeypatch.setattr(web, "from_link", blocked)
    assert post(data={"text": "https://example.com/soup"}, files=[screenshot()]) is None
    assert [part["type"] for part in sent[0]] == ["image_url"]
    assert post(data={"text": "https://example.com/soup"}) == "Couldn't open that link."


@pytest.mark.parametrize("text", [
    "Try https://example.com/soup.", "(https://example.com/soup)", 'see "https://example.com/soup", yum',
])
def test_punctuation_around_a_link_is_not_part_of_it(sent, text):
    assert post(data={"text": text}) is None
    assert sent == [[{"type": "text", "text": "page at https://example.com/soup"}]]

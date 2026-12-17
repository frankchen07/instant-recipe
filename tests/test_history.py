import re
from html import unescape
from io import BytesIO
from urllib.parse import unquote
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from vercel.blob import BlobNotFoundError, BlobStoreSuspendedError

import app as web
from recipe import saved
from recipe.extract import RecipeError
from tests.samples import BROWNIES


class FakeStore:
    """Vercel's storage, in memory."""

    def __init__(self):
        self.files = {}

    def put_blob(self, pathname, body, *, access, content_type):
        assert access == "private" and pathname not in self.files
        self.files[pathname] = body

    def get_blob(self, pathname, *, access):
        if pathname not in self.files:
            raise BlobNotFoundError("missing")
        return SimpleNamespace(body=self.files[pathname])

    def query_blobs(self, *, prefix):
        return [SimpleNamespace(pathname=p) for p in sorted(self.files) if p.startswith(prefix)]


@pytest.fixture
def store(monkeypatch):
    store = FakeStore()
    monkeypatch.setenv("INVITE_CODES", "frank:plum-42,mom:fig-7")
    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "test")
    monkeypatch.setattr(saved, "blob", store)
    answer_with(monkeypatch, BROWNIES)
    monkeypatch.setattr(web, "from_link", lambda url: [{"type": "text", "text": "page"}])
    return store


def answer_with(monkeypatch, *recipes):
    monkeypatch.setattr(web, "extract", lambda source: list(recipes))


def send(code="plum-42", text="https://example.com/brownies"):
    return TestClient(web.app).post("/recipe", headers={"x-code": code}, data={"text": text})


def browser(code=None):
    client = TestClient(web.app, base_url="https://testserver")
    if code:
        client.post("/", data={"code": code})
    return client


def links(page):
    return [unescape(link) for link in re.findall(r'(?:href|src)="([^"]+)"', page.text)]


def saved_links(page):
    return [link for link in links(page) if link.startswith("/saved/")]


def test_a_sent_recipe_can_be_found_and_opened_again(store):
    chart = send().content
    me = browser("plum-42")
    home = me.get("/")
    assert "Brownies" in home.text

    page = me.get(saved_links(home)[0])
    assert "https://example.com/brownies" in links(page)
    picture = me.get(next(link for link in links(page) if link.startswith("/chart/")))
    assert picture.headers["content-type"] == "image/jpeg"
    assert picture.content == chart


def test_people_only_see_their_own_recipes(store):
    send("plum-42")
    address = saved_links(browser("plum-42").get("/"))[0]
    mom = browser("fig-7")
    assert "Brownies" not in mom.get("/").text
    for path in (address, address.replace("/saved/", "/chart/"), "/saved/../frank/" + address.removeprefix("/saved/")):
        response = mom.get(path)
        assert response.status_code == 404
        assert "example.com" not in response.text


@pytest.mark.parametrize("code", [None, "", "wrong", "frank"])
def test_without_a_right_code_there_is_only_the_form(store, code):
    send()
    address = saved_links(browser("plum-42").get("/"))[0]
    stranger = browser(code)
    for path in ("/", address, address.replace("/saved/", "/chart/")):
        response = stranger.get(path)
        assert response.status_code == 401
        assert 'name="code"' in response.text and "Brownies" not in response.text


def test_wrong_code_says_so_and_is_not_remembered(store):
    stranger = browser()
    response = stranger.post("/", data={"code": "wrong"})
    assert response.status_code == 401 and "isn't right" in unescape(response.text)
    assert not stranger.cookies


def test_the_code_is_kept_where_scripts_and_other_sites_cannot_use_it(store):
    cookie = browser().post("/", data={"code": "plum-42"}, follow_redirects=False).headers["set-cookie"].lower()
    assert all(rule in cookie for rule in ("httponly", "secure", "samesite=lax", "max-age=31536000"))


def test_storage_trouble_never_costs_you_the_chart(store, monkeypatch):
    def suspended(*args, **kwargs):
        raise BlobStoreSuspendedError("over the free limit")

    monkeypatch.setattr(store, "put_blob", suspended)
    response = send()
    assert "x-error" not in response.headers
    Image.open(BytesIO(response.content)).verify()


def test_storage_trouble_on_the_page_is_explained(store, monkeypatch):
    def suspended(*args, **kwargs):
        raise BlobStoreSuspendedError("over the free limit")

    monkeypatch.setattr(store, "query_blobs", suspended)
    response = browser("plum-42").get("/")
    assert response.status_code == 503 and "Couldn't open your recipes" in unescape(response.text)


def test_failed_recipes_are_not_saved(store, monkeypatch):
    def nothing(source):
        raise RecipeError("Couldn't find a recipe in that.")

    monkeypatch.setattr(web, "extract", nothing)
    assert send().headers["x-error"]
    assert store.files == {}


def test_nothing_is_saved_without_a_store(store, monkeypatch):
    monkeypatch.delenv("BLOB_READ_WRITE_TOKEN")
    assert "x-error" not in send().headers
    assert store.files == {}


@pytest.mark.parametrize("title", [
    "<script>alert(1)</script>", "Half/half soup", "Crème brûlée", '50% "best" #1 stew?', "..", "", "a\nb", "Soup " * 100,
])
def test_any_title_can_be_listed_and_opened(store, monkeypatch, title):
    answer_with(monkeypatch, BROWNIES.model_copy(update={"title": title}))
    send()
    me = browser("plum-42")
    home = me.get("/")
    address = saved_links(home)[0]
    for page in (home, me.get(address)):
        assert page.status_code == 200 and "<script>alert" not in page.text
    assert me.get(address.replace("/saved/", "/chart/")).status_code == 200


def test_newest_is_first_and_several_dishes_share_one_entry(store, monkeypatch):
    store.files["frank/2020-01-01T00:00:00.000Z/Brownies"] = b""
    answer_with(monkeypatch, *[BROWNIES.model_copy(update={"title": t}) for t in ("Rice", "Stew")])
    send()
    names = [link.rpartition("/")[2] for link in saved_links(browser("plum-42").get("/"))]
    assert names == ["Rice%2C%20Stew", "Brownies"]


def test_pasted_recipe_has_no_original_link(store):
    send(text="2 eggs, fry")
    me = browser("plum-42")
    page = me.get(saved_links(me.get("/"))[0])
    assert "Original" not in page.text


def test_opening_the_shortcuts_address_in_a_browser_leads_to_the_page(store):
    page = browser().get("/recipe")
    assert page.url.path == "/"
    assert "<form" in page.text


def test_anyone_can_get_the_shortcut_from_the_site(store):
    for page in (browser().get("/"), browser("plum-42").get("/")):
        assert "/shortcut" in links(page)
    download = browser().get("/shortcut")
    assert download.status_code == 200
    assert download.content[:4] == b"AEA1"  # signed by Apple, or iPhones refuse it
    assert "Instant Recipe.shortcut" in unquote(download.headers["content-disposition"])

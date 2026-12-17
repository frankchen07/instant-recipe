import base64
import json
from io import BytesIO

import httpx2 as httpx
import pytest
import yt_dlp
from PIL import Image

from recipe.extract import RecipeError
from recipe.sources import from_image, from_link, from_page, from_video_link, is_video_site


def opened(part):
    header, data = part["image_url"]["url"].split(",")
    assert header == "data:image/jpeg;base64"
    return Image.open(BytesIO(base64.b64decode(data)))


def png(image):
    out = BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def test_big_screenshot_is_shrunk_to_a_jpeg():
    [part] = from_image(png(Image.new("RGBA", (1170, 2532), "white")))
    assert opened(part).size == (924, 2000)


def test_long_scrolling_screenshot_is_cut_into_readable_pieces():
    page = Image.new("RGB", (1000, 5000), "white")
    page.paste("red", (0, 1950, 1000, 2000))  # a line of text right where the first piece ends
    page.paste("blue", (0, 4950, 1000, 5000))
    pieces = [opened(part) for part in from_image(png(page))]
    assert all(piece.width == 1000 and piece.height <= 2000 for piece in pieces)
    assert len(pieces) == 3

    def colours(piece):
        return {name for name, (r, g, b) in ((n, piece.getpixel((500, y))) for y in range(piece.height) for n in ("red", "blue"))
                if g < 50 and (r if name == "red" else b) > 200}

    assert [colours(piece) for piece in pieces] == [{"red"}, {"red"}, {"blue"}]  # red is in two, so no cut loses a line


def test_tiny_sliver_of_an_image_still_counts():
    assert len(from_image(png(Image.new("RGB", (20, 100), "white")))) == 1


def test_endless_screenshot_is_refused_before_it_costs_anything():
    with pytest.raises(RecipeError, match="too long"):
        from_image(png(Image.new("L", (100, 30000), "white")))


def test_file_that_is_not_an_image():
    with pytest.raises(RecipeError, match="Couldn't read that image"):
        from_image(b"not an image")


SITE = "http://93.184.216.34"


def browser(pages):
    """A client that serves canned pages: {url: html, or a url to redirect to}."""
    def handle(request):
        page = pages.get(str(request.url))
        if page is None:
            return httpx.Response(404)
        if page.startswith("http"):
            return httpx.Response(302, headers={"location": page})
        return httpx.Response(200, html=page)
    return httpx.Client(transport=httpx.MockTransport(handle))


def test_page_with_embedded_recipe_uses_only_that():
    recipe = {"@type": ["Recipe"], "name": "Soup", "recipeIngredient": ["1 leek"], "recipeInstructions": "Boil", "review": "so good"}
    html = f"""<p>My life story</p><script type="application/ld+json">
        {json.dumps({"@graph": [{"@type": "WebSite"}, recipe]})}</script>"""
    [part] = from_link(f"{SITE}/soup", browser({f"{SITE}/soup": html}))
    assert "1 leek" in part["text"]
    assert "life story" not in part["text"] and "so good" not in part["text"]


def test_page_without_embedded_recipe_uses_visible_text():
    html = """<title>Soup</title><style>p {}</style><script>track()</script><script type="application/ld+json">{bad</script>
        <h1>Leek soup</h1><p>Boil 1 leek &amp; serve.</p>"""
    [part] = from_link(f"{SITE}/soup", browser({f"{SITE}/soup": html}))
    assert "Boil 1 leek & serve." in part["text"]
    assert "track()" not in part["text"]


def test_redirect_is_followed():
    pages = {f"{SITE}/a": f"{SITE}/b", f"{SITE}/b": "<p>Boil 1 leek</p>"}
    [part] = from_link(f"{SITE}/a", browser(pages))
    assert "Boil 1 leek" in part["text"]


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost/", "http://169.254.169.254/latest/meta-data", "http://10.0.0.1/",
    "http://[::1]/", "http://[::ffff:127.0.0.1]/", "file:///etc/passwd", "ftp://93.184.216.34/", "http://", "nonsense",
])
def test_private_or_odd_links_are_refused_even_after_a_redirect(url):
    pages = {f"{SITE}/a": url, url: "<p>secret</p>"}
    with pytest.raises(RecipeError, match="Couldn't open that link"):
        from_link(url, browser(pages))
    if url.startswith("http:"):
        with pytest.raises(RecipeError, match="Couldn't open that link"):
            from_link(f"{SITE}/a", browser(pages))


def test_missing_page():
    with pytest.raises(RecipeError, match="Couldn't open that link"):
        from_link(f"{SITE}/gone", browser({}))


@pytest.mark.parametrize("url, expected", [
    ("https://www.instagram.com/reel/abc/?igsh=x", True),
    ("https://vm.tiktok.com/abc", True),
    ("https://youtu.be/abc", True),
    ("https://notinstagram.com/reel/abc", False),
    ("https://instagram.com.evil.test/reel/abc", False),
    ("https://example.com/?u=instagram.com", False),
])
def test_video_sites_are_recognised(url, expected):
    assert is_video_site(url) is expected


def test_iphone_photo():
    heic = BytesIO()
    Image.new("RGB", (64, 64), "white").save(heic, "HEIF")
    assert from_image(heic.getvalue())[0]["image_url"]["url"].startswith("data:image/jpeg")


def test_caption_is_labelled_so_the_ai_can_tell_it_from_the_video(monkeypatch):
    class FakeSite:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *error): pass
        def extract_info(self, url, download):
            return {"extractor_key": "Youtube", "webpage_url": url, "title": "Soup", "description": "2 leeks"}

    monkeypatch.setattr(yt_dlp, "YoutubeDL", FakeSite)
    caption, video = from_video_link("https://youtu.be/abc")
    assert caption["text"] == "CAPTION OF THE POST:\nSoup\n2 leeks"
    assert video["type"] == "video_url"


@pytest.mark.parametrize("summary", [{}, {"name": "Soup"}, {"name": "Soup", "recipeIngredient": ["1 leek"]}])
def test_incomplete_recipe_summary_does_not_replace_the_page(summary):
    data = json.dumps({"@type": "Recipe", **summary})
    html = f'<script type="application/ld+json">{data}</script><p>Boil 1 leek for 20 min</p>'
    [part] = from_page(html)
    assert "Boil 1 leek for 20 min" in part["text"]
    assert all(json.dumps(value) in part["text"] for value in summary.values())


def test_the_ai_is_told_when_the_video_is_missing(monkeypatch):
    class TooBig:
        def __init__(self, options): pass
        def __enter__(self): return self
        def __exit__(self, *error): pass
        def extract_info(self, url, download):
            return {"extractor_key": "Instagram", "title": "Video by cook", "description": "My famous lasagna!"}
        def process_ie_result(self, info, download): pass  # over the size limit: nothing is written

    monkeypatch.setattr(yt_dlp, "YoutubeDL", TooBig)
    [caption] = from_video_link("https://www.instagram.com/reel/abc")
    assert caption["text"].startswith("CAPTION OF THE POST (its video could not be opened):\n")

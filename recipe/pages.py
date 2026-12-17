from html import escape
from urllib.parse import quote

PAGE = """\
<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>Instant Recipe</title>
<style>
:root {{ color-scheme: light dark }}
body {{ font: 17px/1.4 system-ui, sans-serif; max-width: 60rem; margin: 0 auto; padding: 1.5rem 1rem }}
h1 {{ font-size: 1.5rem; margin: 0 0 1rem }}
ul {{ list-style: none; margin: 0; padding: 0 }}
li a {{ display: block; padding: .8rem 0; border-top: 1px solid #8885; color: inherit; text-decoration: none }}
time {{ display: block; font-size: .85rem; opacity: .7 }}
img {{ display: block; width: 100%; margin: 1rem 0 }}
input, button {{ display: block; width: 100%; box-sizing: border-box; font: inherit; padding: .6rem .8rem; margin: .4rem 0 1rem }}
</style>
{body}
</html>
"""

GET_SHORTCUT = """\
<p><a href="/shortcut">Get the Shortcut</a> on your iPhone. Open it, paste your code and tap Add Shortcut.
If nothing happens, tap Skip: your code is kept. Then share any recipe to Instant Recipe.</p>"""


def sign_in(problem: str = "") -> str:
    return PAGE.format(body=f"""\
<h1>Instant Recipe</h1>
<p>{escape(problem)}</p>
<form method="post" action="/">
<label>Your code <input name="code" type="password" autocomplete="current-password" required></label>
<button>Open my recipes</button>
</form>
{GET_SHORTCUT}""")


def home(names: list[str]) -> str:
    rows = "\n".join(_row(name) for name in names)
    return PAGE.format(body=f"""\
<h1>My recipes</h1>
{f"<ul>{rows}</ul>" if names else "<p>Nothing here yet. Share a recipe and it will show up.</p>"}
{GET_SHORTCUT}
<script>
for (const t of document.querySelectorAll("time"))
  t.textContent = new Date(t.dateTime).toLocaleDateString([], {{dateStyle: "medium"}})
</script>""")


def recipe(name: str, link: str) -> str:
    title = escape(name.partition("/")[2])
    original = f'<p><a href="{escape(link)}" rel="noreferrer">Original recipe</a></p>' if link else ""
    return PAGE.format(body=f"""\
<p><a href="/">All recipes</a></p>
<img src="/chart/{escape(quote(name))}" alt="Chart of {title}">
{original}""")


def message(text: str) -> str:
    return PAGE.format(body=f'<p>{escape(text)}</p>\n<p><a href="/">All recipes</a></p>')


def _row(name: str) -> str:
    time, _, title = name.partition("/")
    return f'<li><a href="/saved/{escape(quote(name))}">{escape(title)}<time datetime="{time}">{time[:10]}</time></a></li>'

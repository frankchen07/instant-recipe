# Instant Recipe

Send a recipe link, screenshot or text. Get back a JPEG you can cook from at a glance.

In the chart, ingredients run down the left and time runs left to right. Each box covers the rows it
combines. `~` marks anything guessed because the source left it out.

## Run it on this computer

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env            # then fill it in
set -a; source ./.env; set +a
.venv/bin/python -m recipe chart.jpg https://example.com/some-recipe   # or screenshots, .txt, .mp4
.venv/bin/pytest
```

## The web endpoint

`POST /recipe` with header `x-code` and a form holding `text` (a link or a recipe), `files`
(screenshots or PDFs), or both. It always answers with a JPEG. If something went wrong, the picture says what
and the `x-error` header repeats it.

## My recipes

Every chart is saved. Open `https://instant-recipe-orcin.vercel.app`, type your code once, and your
recipes are there, newest first. To use it like an app, tap **Share > Add to Home Screen** in Safari.

What is kept: the recipe, the link it came from, when it was sent and whose code sent it. Shared
photos and videos are not kept. People see only their own recipes, but whoever owns the Vercel
account can see everyone's.

Recipes live in a private Vercel Blob store called `instant-recipe`. The free plan allows 2,000 saves
and list views a month. Past that, Vercel locks the store for up to 30 days: charts still work, but
aren't saved. Nothing is saved when running on a laptop, because `BLOB_READ_WRITE_TOKEN` isn't set there.

## The iPhone Shortcut

On an iPhone, open the site, tap **Get the Shortcut**, open it, paste your code and tap **Add Shortcut**.
If that button does nothing (an iOS bug), tap **Skip**: the code is kept anyway. Then
share any recipe to Instant Recipe: a reel, a web page, screenshots, photos, a PDF or text.

The Shortcut sends what was shared to `/recipe` and shows the chart. Several pictures are stacked into
one tall JPEG, 1200 wide, because a form sends one file per field and Vercel takes at most 4.5 MB.
Videos from the camera roll don't work; share the link to the post instead.

It's built by `shortcut/build.py` rather than by hand, because the Shortcuts editor's File field is
unreliable. To change it, edit that file and rebuild on a Mac signed in to iCloud (Apple signs it;
signing sometimes fails, so run it again):

```sh
.venv/bin/python shortcut/build.py "shortcut/Instant Recipe.shortcut" https://instant-recipe-orcin.vercel.app/recipe
```

Everyone then has to add it again, so keep it simple and let the app do the thinking.

## People

To add or remove someone, edit `INVITE_CODES` in Vercel's settings and redeploy. Use a long random
code each. Don't rename people later: their recipes are filed under that name.

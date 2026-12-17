"""Everyone's past recipes, in Vercel's private storage.

One file per recipe, at person/time/title, so listing them never has to open them.
"""

import os
import re
from datetime import UTC, datetime

from pydantic import BaseModel
from vercel.blob import BlobNotFoundError
from vercel.blob import sync as blob

from recipe.schema import Recipe


class Saved(BaseModel):
    link: str
    recipes: list[Recipe]


def save(person: str, recipes: list[Recipe], link: str) -> None:
    if not os.environ.get("BLOB_READ_WRITE_TOKEN"):  # running on a laptop
        return
    time = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    title = re.sub(r"[/\x00-\x1f\x7f]+", " ", ", ".join(r.title for r in recipes))[:200].strip(" .") or "Recipe"
    body = Saved(link=link, recipes=recipes).model_dump_json().encode()
    blob.put_blob(f"{person}/{time}/{title}", body, access="private", content_type="application/json")


def list_saved(person: str) -> list[str]:
    """Names like "2026-12-16T23:52:07.123Z/Brownies", newest first."""
    return sorted((b.pathname.removeprefix(f"{person}/") for b in blob.query_blobs(prefix=f"{person}/")), reverse=True)


def load(person: str, name: str) -> Saved | None:
    try:
        return Saved.model_validate_json(blob.get_blob(f"{person}/{name}", access="private").body)
    except BlobNotFoundError:
        return None

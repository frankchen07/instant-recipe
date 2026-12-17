"""Make a chart on this computer: python -m recipe OUT.jpg LINK_OR_FILE..."""

import logging
import sys
from pathlib import Path

from recipe.draw import draw
from recipe.extract import extract
from recipe.sources import from_image, from_link, from_text, from_video


def read(item: str) -> list[dict]:
    if item.startswith("http"):
        return from_link(item)
    data = Path(item).read_bytes()
    if item.endswith(".txt"):
        return [from_text(data.decode())]
    return [from_video(data)] if item.endswith(".mp4") else from_image(data)


logging.basicConfig(level=logging.INFO, format="%(name)s %(message)s")
out, *items = sys.argv[1:]
Path(out).write_bytes(draw(extract([part for item in items for part in read(item)])))

import json

import httpx2 as httpx
import openai
import pytest

from recipe.extract import RecipeError, extract
from recipe.schema import RecipeSet
from tests.samples import BROWNIES, ing, recipe, step

SOURCE = [{"type": "text", "text": "brownies"}]
BROKEN = recipe([ing("egg")], [step("fry", ["egg", "butter"])])


def fake_openrouter(*replies, finish_reason="stop", status=200):
    """A real client whose network replies are canned. Returns it with the requests it received."""
    seen = []

    def handle(request):
        seen.append(json.loads(request.content))
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "nope"}})
        content = RecipeSet(recipes=replies[len(seen) - 1]).model_dump_json()
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": finish_reason, "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2, "cost": 0.01},
        })

    client = openai.OpenAI(api_key="test", base_url="https://openrouter.test/api/v1", max_retries=0,
                           http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    return client, seen


def test_good_answer_is_returned():
    client, seen = fake_openrouter([BROWNIES])
    assert extract(SOURCE, client) == [BROWNIES]
    assert len(seen) == 1


def test_broken_answer_is_sent_back_once_with_the_reason():
    client, seen = fake_openrouter([BROKEN], [BROWNIES])
    assert extract(SOURCE, client) == [BROWNIES]
    assert "unknown id 'butter'" in seen[1]["messages"][-1]["content"]


def test_gives_up_after_a_second_broken_answer():
    client, seen = fake_openrouter([BROKEN], [BROKEN])
    with pytest.raises(RecipeError, match="Couldn't turn that into a chart"):
        extract(SOURCE, client)
    assert len(seen) == 2


def test_no_recipe_in_the_source():
    client, _ = fake_openrouter([])
    with pytest.raises(RecipeError, match="Couldn't find a recipe"):
        extract(SOURCE, client)


def test_cut_off_answer():
    client, _ = fake_openrouter([BROWNIES], finish_reason="length")
    with pytest.raises(RecipeError, match="too long"):
        extract(SOURCE, client)


@pytest.mark.parametrize("status, message", [(402, "out of credit"), (403, "out of credit"), (500, "Try again")])
def test_openrouter_errors(status, message):
    client, _ = fake_openrouter(status=status)
    with pytest.raises(RecipeError, match=message):
        extract(SOURCE, client)


def test_answer_that_ignores_the_schema():
    def handle(request):
        return httpx.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "Sure! Here it is"}}],
        })

    client = openai.OpenAI(api_key="test", base_url="https://openrouter.test/api/v1",
                           http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    with pytest.raises(RecipeError, match="Try again"):
        extract(SOURCE, client)

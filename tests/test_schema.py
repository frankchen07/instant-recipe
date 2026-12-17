import pytest

from recipe.schema import find_problems
from tests.samples import BROWNIES, ing, recipe, step


def test_good_recipe_has_no_problems():
    assert find_problems(BROWNIES) == []


@pytest.mark.parametrize("ingredients, steps, expected", [
    ([ing("egg")], [step("fry", ["egg", "butter"])], "step 'fry' uses unknown id 'butter'"),
    ([ing("egg")], [step("whisk", ["egg"]), step("fry", ["whisk", "egg"])], "'egg' is used more than once"),
    ([ing("egg"), ing("salt")], [step("fry", ["egg"])], "ingredient 'salt' is never used"),
    ([ing("egg")], [step("heat", []), step("fry", ["heat", "egg"])], "step 'heat' has no inputs"),
    ([ing("egg")], [step("a", ["b"]), step("b", ["a"]), step("fry", ["egg"])], "step 'a' is listed before 'b', which it uses"),
    ([ing("egg"), ing("egg")], [step("fry", ["egg"])], "id 'egg' is defined more than once"),
    ([], [], "recipe has no steps"),
])
def test_broken_recipe_is_reported(ingredients, steps, expected):
    assert expected in find_problems(recipe(ingredients, steps))


@pytest.mark.parametrize("written, shown", [
    ("180 C (355 F))", "180 C (355 F)"),
    ("arrowroot (or cornstarch", "arrowroot (or cornstarch)"),
    ("1 cup (200 g) sugar", "1 cup (200 g) sugar"),
])
def test_brackets_the_model_fumbles_are_tidied(written, shown):
    assert ing("x", written).text == shown

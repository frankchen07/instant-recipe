from io import BytesIO

from PIL import Image

from recipe.draw import BODY, BODY_GUESS, _styled, draw, number_label, vessel_label
from recipe.schema import Detail
from tests.samples import BROWNIES, ing, recipe, step


def size(jpeg):
    image = Image.open(BytesIO(jpeg))
    assert image.format == "JPEG"
    return image.size


def test_vessel_is_labelled_when_food_changes_pans_or_pans_merge():
    r = recipe([ing("a"), ing("b"), ing("c")], [
        step("boil", ["a"], vessel="pot"),
        step("simmer", ["boil", "b"], vessel="pot"),
        step("fry", ["c"], vessel="skillet"),
        step("combine", ["simmer", "fry"], vessel="pot"),
    ])
    assert [vessel_label(r, s) for s in r.steps] == ["pot", "", "skillet", "pot"]


def test_several_recipes_stack_in_one_picture():
    one, three = size(draw([BROWNIES])), size(draw([BROWNIES] * 3))
    assert three[0] == one[0]
    assert three[1] > 2.5 * one[1]


def test_endless_word_is_broken_instead_of_stretching_the_chart():
    r = recipe([ing("x", "https://example.com/" + "a" * 400)], [step("stir" * 50, ["x"])])
    assert size(draw([r]))[0] < 900


def test_one_guessed_line_in_a_stated_step_is_marked():
    def air_fry(temperature_guessed):
        details = [Detail(text="180°C", guessed=temperature_guessed), Detail(text="20 min", guessed=False)]
        r = recipe([ing("pork")], [step("air fry", ["pork"], details=details)])
        return size(draw([r]))[1]

    assert air_fry(True) > air_fry(False)  # the "~ = guessed" footer appears


def test_separate_recipes_are_numbered_but_a_single_one_is_not():
    assert [number_label(i, 3) for i in range(3)] == ["Recipe 1 of 3", "Recipe 2 of 3", "Recipe 3 of 3"]
    assert number_label(0, 1) == ""


def test_guess_mark_does_not_split_words_when_the_column_is_fitted_to_the_text():
    lines = _styled("wrap dumplings", True, BODY, BODY_GUESS, 180)
    fitted = int(max(font.getlength(text) for text, font, _ in lines)) + 1
    assert [t for t, *_ in _styled("wrap dumplings", True, BODY, BODY_GUESS, fitted)] == ["~ wrap", "dumplings"]

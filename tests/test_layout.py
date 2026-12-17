from recipe.layout import Cell, layout
from tests.samples import BROWNIES, ing, recipe, step


def test_brownies_match_the_example_picture():
    # Spans read off recipe-visual-example.jpeg. Blank cells have an empty ref.
    assert set(layout(BROWNIES)) == {
        Cell("butter", 0, 0, 1, 1),
        Cell("sugar", 1, 0, 1, 1),
        Cell("vanilla", 2, 0, 1, 1),
        Cell("espresso", 3, 0, 1, 1),
        Cell("eggs", 4, 0, 1, 1),
        Cell("flour", 5, 0, 1, 1),
        Cell("cocoa", 6, 0, 1, 1),
        Cell("soda", 7, 0, 1, 1),
        Cell("salt", 8, 0, 1, 1),
        Cell("melt", 0, 1, 1, 1),
        Cell("", 1, 1, 3, 1),
        Cell("mix1", 0, 2, 4, 1),
        Cell("", 4, 1, 1, 2),
        Cell("mix2", 0, 3, 5, 1),
        Cell("", 5, 1, 4, 3),
        Cell("fold", 0, 4, 9, 1),
        Cell("bake", 0, 5, 9, 1),
    }


def test_recipe_with_several_final_steps_fills_the_whole_grid():
    r = recipe([ing("rice"), ing("water"), ing("egg")], [
        step("rinse", ["rice"]),
        step("cook", ["rinse", "water"]),
        step("fry", ["egg"]),
    ])
    assert set(layout(r)) == {
        Cell("rice", 0, 0, 1, 1),
        Cell("water", 1, 0, 1, 1),
        Cell("egg", 2, 0, 1, 1),
        Cell("rinse", 0, 1, 1, 1),
        Cell("", 1, 1, 1, 1),
        Cell("cook", 0, 2, 2, 1),
        Cell("", 2, 1, 1, 1),
        Cell("fry", 2, 2, 1, 1),
    }


def test_worked_on_inputs_come_before_untouched_ones():
    # Otherwise blank cells split up and the chart gets harder to scan.
    r = recipe([ing("wrapper"), ing("shrimp"), ing("garlic"), ing("water")], [
        step("mix", ["shrimp", "garlic"]),
        step("fill", ["wrapper", "mix", "water"]),
    ])
    cells = layout(r)
    assert [c.ref for c in sorted(cells, key=lambda c: c.row) if c.col == 0] == [
        "shrimp", "garlic", "wrapper", "water",
    ]
    assert [c for c in cells if c.ref == ""] == [Cell("", 2, 1, 2, 1)]


def columns(r):
    return {c.ref: c.col for c in layout(r) if c.ref and c.col}


def test_quick_step_waits_until_just_before_it_is_needed():
    r = recipe([ing("garlic"), ing("rice")], [
        step("fry", ["garlic"]),
        step("rinse", ["rice"]),
        step("boil", ["rinse"]),
        step("toss", ["fry", "boil"]),
    ])
    assert columns(r) == {"rinse": 1, "boil": 2, "fry": 2, "toss": 3}


def test_long_wait_starts_as_early_as_it_can():
    r = recipe([ing("pork"), ing("onion"), ing("stock")], [
        step("rub", ["pork"]),
        step("marinate", ["rub"], start_early=True),
        step("chop", ["onion"]),
        step("sweat", ["chop"]),
        step("simmer", ["sweat", "stock"]),
        step("reduce", ["simmer"]),
        step("serve", ["marinate", "reduce"]),
    ])
    assert columns(r) == {"rub": 1, "marinate": 2, "chop": 1, "sweat": 2, "simmer": 3, "reduce": 4, "serve": 5}


def test_one_pan_is_never_used_for_two_things_at_once():
    # recipetineats.com/one-pot-chicken-alfredo-pasta: sear the chicken, then make the pasta in that pan.
    r = recipe([ing("chicken"), ing("milk"), ing("pasta"), ing("cream")], [
        step("sear", ["chicken"], vessel="pan"),
        step("rest", ["sear"], vessel="plate"),
        step("heat", ["milk"], vessel="pan"),
        step("simmer", ["heat", "pasta"], vessel="pan"),
        step("thicken", ["simmer", "cream"], vessel="pan"),
        step("serve", ["thicken", "rest"]),
    ])
    assert columns(r) == {"sear": 1, "heat": 2, "simmer": 3, "thicken": 4, "rest": 4, "serve": 5}
    assert next(c.row for c in layout(r) if c.ref == "sear") == 0  # what happens first is on top

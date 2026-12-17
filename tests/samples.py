from recipe.schema import Detail, Ingredient, Recipe, Step


def ing(id, text=None, guessed=False):
    return Ingredient(id=id, text=text or id, guessed=guessed)


def step(id, inputs, action=None, details=(), vessel="", guessed=False, start_early=False):
    return Step(id=id, start_early=start_early, action=action or id, details=list(details), vessel=vessel, inputs=inputs, guessed=guessed)


def recipe(ingredients, steps, title="Test", prep=()):
    return Recipe(title=title, servings="", time="", prep=list(prep), ingredients=ingredients, steps=steps)


BROWNIES = recipe(
    title="Brownies",
    prep=["Butter and flour an 8x8-in pan", "Preheat oven to 350°F (170°C)"],
    ingredients=[
        ing("butter", "4 oz (115 g) unsalted butter"),
        ing("sugar", "1 cup (200 g) sugar"),
        ing("vanilla", "1/4 tsp. (2.5 mL) vanilla extract"),
        ing("espresso", "1 shot (4 Tbs; 60 mL) fresh brewed espresso or very strong coffee"),
        ing("eggs", "2 large (100 g) eggs"),
        ing("flour", "1/2 cup (80 g) all-purpose flour"),
        ing("cocoa", "1/3 cup (80 g) Hershey's cocoa powder"),
        ing("soda", "1/4 tsp. (1.3 g) baking soda"),
        ing("salt", "1/4 tsp. (1.5 g) table salt"),
    ],
    steps=[
        step("melt", ["butter"], vessel="small pot"),
        step("mix1", ["melt", "sugar", "vanilla", "espresso"], "mix", vessel="large bowl"),
        step("mix2", ["mix1", "eggs"], "mix", vessel="large bowl"),
        step("fold", ["mix2", "flour", "cocoa", "soda", "salt"], "fold in", vessel="large bowl"),
        step("bake", ["fold"], details=[Detail(text="350°F (170°C)", guessed=False), Detail(text="30 to 40 min", guessed=False)], vessel="8x8 pan"),
    ],
)

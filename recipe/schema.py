from collections import Counter
from typing import Annotated

from pydantic import AfterValidator, BaseModel


def _close_brackets(text: str) -> str:
    """The model sometimes drops or doubles a closing bracket at the end."""
    extra = text.count(")") - text.count("(")
    if extra > 0 and text.endswith(")" * (extra + 1)):
        return text[:-extra]
    return text + ")" * -extra


Text = Annotated[str, AfterValidator(_close_brackets)]


class Ingredient(BaseModel):
    id: str
    text: Text
    guessed: bool


class Detail(BaseModel):
    text: Text
    guessed: bool


class Step(BaseModel):
    id: str
    action: str
    details: list[Detail]
    vessel: str
    inputs: list[str]
    start_early: bool
    guessed: bool


class Recipe(BaseModel):
    title: str
    servings: str
    time: str
    prep: list[str]
    ingredients: list[Ingredient]
    steps: list[Step]


class RecipeSet(BaseModel):
    recipes: list[Recipe]


def find_problems(recipe: Recipe) -> list[str]:
    """Reasons this recipe can't be drawn, worded so the model can fix them."""
    if not recipe.steps:
        return ["recipe has no steps"]

    defined = Counter(x.id for x in [*recipe.ingredients, *recipe.steps])
    used = Counter(i for s in recipe.steps for i in s.inputs)

    problems = [f"id '{i}' is defined more than once" for i, n in defined.items() if n > 1]
    problems += [f"'{i}' is used more than once" for i, n in used.items() if n > 1]
    problems += [f"ingredient '{i.id}' is never used" for i in recipe.ingredients if i.id not in used]
    for s in recipe.steps:
        if not s.inputs:
            problems.append(f"step '{s.id}' has no inputs")
        problems += [f"step '{s.id}' uses unknown id '{i}'" for i in s.inputs if i not in defined]

    position = {s.id: n for n, s in enumerate(recipe.steps)}
    problems += [
        f"step '{s.id}' is listed before '{i}', which it uses"
        for s in recipe.steps for i in s.inputs if position.get(i, -1) >= position[s.id]
    ]
    return problems

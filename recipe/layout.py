from dataclasses import dataclass

from recipe.schema import Recipe, Step


@dataclass(frozen=True)
class Cell:
    ref: str  # ingredient or step id; empty for a blank cell
    row: int
    col: int
    rowspan: int
    colspan: int


def layout(recipe: Recipe) -> list[Cell]:
    """Place a valid recipe on the grid: ingredients in column 0, time running right."""
    columns = _schedule(recipe.steps)
    steps = {s.id: s for s in recipe.steps}
    order = list(steps)
    cells: list[Cell] = []
    next_row = 0

    def place(ref: str) -> Cell:
        nonlocal next_row
        if ref not in steps:
            cell = Cell(ref, next_row, 0, 1, 1)
            next_row += 1
        else:
            earliest_step_first = sorted(steps[ref].inputs, key=lambda i: order.index(i) if i in steps else len(order))
            inputs = [place(i) for i in earliest_step_first]
            fill_gaps(inputs, columns[ref])
            cell = Cell(ref, inputs[0].row, columns[ref], sum(c.rowspan for c in inputs), 1)
        cells.append(cell)
        return cell

    def fill_gaps(inputs: list[Cell], col: int) -> None:
        gaps: list[Cell] = []
        for c in inputs:
            start = c.col + 1
            if start == col:
                continue
            last = gaps[-1] if gaps else None
            if last and last.col == start and last.row + last.rowspan == c.row:
                gaps[-1] = Cell("", last.row, start, last.rowspan + c.rowspan, col - start)
            else:
                gaps.append(Cell("", c.row, start, c.rowspan, col - start))
        cells.extend(gaps)

    used = {i for s in recipe.steps for i in s.inputs}
    for s in recipe.steps:
        if s.id not in used:
            fill_gaps([place(s.id)], max(columns.values()) + 1)
    return cells


def _schedule(steps: list[Step]) -> dict[str, int]:
    """The column for each step.

    A step sits right before the step that needs it, so nothing is cooked and left waiting, except
    long waits such as marinating, which go as far left as they can. Steps sharing a pan never
    overlap: they keep the recipe's order.
    """
    waits_for = {
        s.id: [e.id for e in steps[:n] if e.id in s.inputs or (s.vessel and e.vessel == s.vessel)]
        for n, s in enumerate(steps)
    }
    earliest: dict[str, int] = {}
    for s in steps:
        earliest[s.id] = 1 + max((earliest[e] for e in waits_for[s.id]), default=0)

    columns: dict[str, int] = {}
    for s in reversed(steps):
        latest = min((columns[later] - 1 for later in columns if s.id in waits_for[later]), default=max(earliest.values()))
        columns[s.id] = earliest[s.id] if s.start_early else latest
    return columns

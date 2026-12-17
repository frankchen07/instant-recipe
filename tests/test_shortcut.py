import plistlib

from shortcut.build import shortcut


def test_the_shared_shortcut_asks_for_a_code_instead_of_holding_one():
    flow = shortcut("https://example.com/recipe")
    [question] = flow["WFWorkflowImportQuestions"]
    asked = flow["WFWorkflowActions"][question["ActionIndex"]]["WFWorkflowActionParameters"]
    assert asked[question["ParameterKey"]] == ""
    assert b"plum-42" not in plistlib.dumps(shortcut("https://example.com/recipe"))
    assert b"plum-42" in plistlib.dumps(shortcut("http://127.0.0.1/recipe", "plum-42"))


def test_every_step_uses_steps_that_exist_before_it():
    made = set()
    for step in shortcut("https://example.com/recipe")["WFWorkflowActions"]:
        uses = set(_ids(step["WFWorkflowActionParameters"]))
        assert uses <= made, step["WFWorkflowActionIdentifier"]
        made.add(step["WFWorkflowActionParameters"].get("UUID"))


def _ids(value):
    if isinstance(value, dict):
        if "OutputUUID" in value:
            yield value["OutputUUID"]
        for item in value.values():
            yield from _ids(item)
    elif isinstance(value, list):
        for item in value:
            yield from _ids(item)

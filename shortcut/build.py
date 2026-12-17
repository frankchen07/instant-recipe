"""Build the iPhone Shortcut. Needs a Mac signed in to iCloud, because Apple signs the file.

python shortcut/build.py "shortcut/Instant Recipe.shortcut" https://your-app.vercel.app/recipe
"""

import plistlib
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

TEXT, KIND, SMALL, JPEG, CHART, IF_IMAGE, STACK = (f"1A57A27E-0000-4000-8000-00000000000{n}" for n in range(7))  # steps' ids
SHARED = {"Type": "ExtensionInput"}  # whatever was shared
ACCEPTS = ("Image", "PDF", "URL", "SafariWebPage", "Article", "String", "RichText", "GenericFile")


def action(name: str, **parameters) -> dict:
    return {"WFWorkflowActionIdentifier": f"is.workflow.actions.{name}", "WFWorkflowActionParameters": parameters}


def output(action_id: str, name: str) -> dict:
    return {"Type": "ActionOutput", "OutputUUID": action_id, "OutputName": name}


def variable(source: dict) -> dict:
    return {"Value": source, "WFSerializationType": "WFTextTokenAttachment"}


def text(words: str = "", source: dict | None = None) -> dict:
    value = {"string": "￼", "attachmentsByRange": {"{0, 1}": source}} if source else {"string": words}
    return {"Value": value, "WFSerializationType": "WFTextTokenString"}


def file(source: dict) -> dict:
    return {"Value": variable(source), "WFSerializationType": "WFTokenAttachmentParameterState"}


def fields(*items: tuple[int, str, dict]) -> dict:
    rows = [{"WFItemType": kind, "WFKey": text(key), "WFValue": value} for kind, key, value in items]
    return {"Value": {"WFDictionaryFieldValueItems": rows}, "WFSerializationType": "WFDictionaryFieldValue"}


def shortcut(url: str, code: str = "") -> dict:
    to_send = {"Type": "Variable", "VariableName": "To Send"}
    is_image = {"GroupingIdentifier": IF_IMAGE}
    actions = [
        action("gettext", UUID=TEXT, WFTextActionText=code),
        # Vercel refuses more than 4.5 MB, so pictures are shrunk. A form sends only one file per field, so
        # several screenshots become one tall picture, which the app cuts up again. Anything else goes out untouched.
        action("getitemtype", UUID=KIND, WFInput=variable(SHARED)),
        action("conditional", **is_image, WFControlFlowMode=0, WFCondition=99, WFConditionalActionString="mage",
               WFInput={"Type": "Variable", "Variable": variable(output(KIND, "Type"))}),
        action("image.combine", UUID=STACK, WFInput=variable(SHARED), WFImageCombineMode="Vertically",
               WFImageCombineSpacing="0"),
        action("image.resize", UUID=SMALL, WFImage=variable(output(STACK, "Combined Image")), WFImageResizeKey="Width",
               WFImageResizeWidth="1200"),
        action("image.convert", UUID=JPEG, WFInput=variable(output(SMALL, "Resized Image")), WFImageFormat="JPEG",
               WFImageCompressionQuality=0.7, WFImagePreserveMetadata=False),
        action("setvariable", WFVariableName="To Send", WFInput=variable(output(JPEG, "Converted Image"))),
        action("conditional", **is_image, WFControlFlowMode=1),
        action("setvariable", WFVariableName="To Send", WFInput=variable(SHARED)),
        action("conditional", **is_image, WFControlFlowMode=2),
        action("downloadurl", UUID=CHART, WFURL=url, WFHTTPMethod="POST", ShowHeaders=True, Advanced=True,
               WFHTTPHeaders=fields((0, "x-code", text(source=output(TEXT, "Text")))), WFHTTPBodyType="Form",
               WFFormValues=fields((0, "text", text(source=SHARED)), (5, "files", file(to_send)))),
        action("previewdocument", WFInput=variable(output(CHART, "Contents of URL"))),
    ]
    question = {"ActionIndex": 0, "Category": "Parameter", "ParameterKey": "WFTextActionText",
                "Text": "Paste your Instant Recipe code", "DefaultValue": ""}
    return {
        "WFWorkflowActions": actions,
        "WFWorkflowImportQuestions": [] if code else [question],
        "WFWorkflowInputContentItemClasses": [f"WF{kind}ContentItem" for kind in ACCEPTS],
        "WFWorkflowOutputContentItemClasses": [],
        "WFWorkflowHasShortcutInputVariables": True,
        "WFWorkflowNoInputBehavior": {
            "Name": "WFWorkflowNoInputBehaviorShowError",
            "Parameters": {"Error": "Open a recipe, tap Share, then pick Instant Recipe."},
        },
        "WFWorkflowTypes": ["ActionExtension"],  # show it in the share menu
        "WFWorkflowIcon": {"WFWorkflowIconGlyphNumber": 59836, "WFWorkflowIconStartColor": 4292093695},
        "WFWorkflowClientVersion": "2700.0.4",
        "WFWorkflowMinimumClientVersion": 900,
        "WFWorkflowMinimumClientVersionString": "900",
    }


def sign(workflow: dict, out: Path) -> None:
    with TemporaryDirectory() as folder:
        unsigned = Path(folder) / "unsigned.shortcut"
        unsigned.write_bytes(plistlib.dumps(workflow, fmt=plistlib.FMT_BINARY))
        subprocess.run(["shortcuts", "sign", "--mode", "anyone", "--input", unsigned, "--output", out], check=True)


if __name__ == "__main__":
    sign(shortcut(*sys.argv[2:]), Path(sys.argv[1]))

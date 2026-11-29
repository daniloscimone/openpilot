import json

from .models import ContextSnapshot, Expectation, Result


def check(expected: Expectation, before: ContextSnapshot, after: ContextSnapshot, result: Result) -> bool:
    if not result.ok:
        return False
    element = next((item for item in after.elements if item.ref == expected.element), None)
    old = next((item for item in before.elements if item.ref == expected.element), None)
    if old and element and (old.name, old.role, old.frame) != (element.name, element.role, element.frame):
        return False
    value = expected.value
    match expected.kind:
        case "ok":
            return True
        case "changed":
            return before.fingerprint != after.fingerprint or result.data.get("verified") is True
        case "unchanged":
            return before.fingerprint == after.fingerprint
        case "visible":
            return element is not None
        case "value":
            return element is not None and isinstance(value, str) and element.value == value
        case "checked":
            return element is not None and isinstance(value, bool) and element.checked is value
        case "url":
            return isinstance(value, str) and after.url == value
        case "path":
            return isinstance(value, str) and (result.data.get("path") == value and
                    result.data.get("verified") is True or value in after.files)
        case "exit_code":
            return type(value) is int and result.data.get("exit_code") == value
        case "text":
            attachments = "\n".join(item["name"] + "\n" + item.get("text", "") for item in after.attachments)
            database = json.dumps(after.database, ensure_ascii=False) if after.database else ""
            recorded = result.detail if result.data.get("read_only") else ""
            observed = "\n".join((after.text, after.title, after.workspace, attachments, database, recorded, *after.files))
            return isinstance(value, str) and bool(value.strip()) and value in observed
    return False

import decimal
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from types import MappingProxyType

from harness import check
from jsonschema import Draft202012Validator, validate, validators


def allows(instance, schema, validator=Draft202012Validator, **kwargs):
    return validator(schema, **kwargs).is_valid(instance)


@check("console")
def console():
    with tempfile.TemporaryDirectory() as tmp:
        names = {"schema": {"type": "number"}, "good": 1, "bad": "one"}
        paths = {name: Path(tmp, name + ".json") for name in names}
        for name, value in names.items():
            paths[name].write_text(json.dumps(value))
        codes = [
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "jsonschema",
                    "--instance",
                    paths[n],
                    paths["schema"],
                ],
                capture_output=True,
            ).returncode
            for n in ("good", "bad")
        ]
    return codes == [0, 1]


@check("format-off")
def format_off():
    return validate("not an address", {"format": "ipv4"}) is None


@check("format-checker")
def format_checker():
    checker = Draft202012Validator.FORMAT_CHECKER
    seen = [
        allows(text, {"format": "ipv4"}, format_checker=checker)
        for text in ("127.0.0.1", "not an address")
    ]
    return seen == [True, False]


@check("number-types")
def number_types():
    return all(allows(n, {"type": "number"}) for n in (1, 1.5, decimal.Decimal(1), 1j))


@check("object-is-dict")
def object_is_dict():
    schema = {"type": "object"}
    return allows({"a": 1}, schema) and not allows(MappingProxyType({"a": 1}), schema)


@check("extend-types")
def extend_types():
    checker = Draft202012Validator.TYPE_CHECKER.redefine(
        "object", lambda _, value: isinstance(value, (dict, MappingProxyType))
    )
    wider = validators.extend(Draft202012Validator, type_checker=checker)
    return allows(MappingProxyType({"a": 1}), {"type": "object"}, wider)


@check("lazy")
def lazy():
    found = Draft202012Validator({"items": {"type": "number"}}).iter_errors(["a", "b"])
    return len(list(found)) == 2

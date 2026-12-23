"""Prints every name that the code of an installed package uses, as a JSON list.

Runs inside a throwaway environment (see names.py), so it imports nothing from here.
Comments and docstrings do not count: a name that is only talked about is gone."""

import ast
import json
import sys
from importlib.metadata import files


def names_in(code: str) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.add(node.name)
        elif isinstance(node, (ast.arg, ast.keyword)) and node.arg:
            found.add(node.arg)
        elif isinstance(node, ast.alias):
            found.update((node.asname or node.name).split("."))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # Options and settings are often only written as text: "max_age".
            if node.value.isidentifier():
                found.add(node.value)
    return found


def main(package: str) -> None:
    found = set()
    for file in files(package) or []:
        if file.suffix in (".py", ".pyi"):
            found.update(part.removesuffix(file.suffix) for part in file.parts)
            found |= names_in(file.locate().read_text(encoding="utf-8"))
    print(json.dumps(sorted(found)))


if __name__ == "__main__":
    main(sys.argv[1])

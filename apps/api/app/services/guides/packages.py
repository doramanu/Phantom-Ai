"""Names of packages. A JavaScript package is written with "npm:" in front, such as
"npm:express"; a name without that is a Python package on PyPI."""

NPM = "npm:"
MAX_CHARS = 62  # the database allows no more, "npm:" included
_PYTHON = r"[A-Za-z0-9]([A-Za-z0-9._-]{0,60}[A-Za-z0-9])?"
_PART = r"[A-Za-z0-9][A-Za-z0-9._~-]*"
PATTERN = rf"^({_PYTHON}|{NPM}(@{_PART}/)?{_PART})$"


def is_npm(package: str) -> bool:
    return package.startswith(NPM)


def plain(package: str) -> str:
    """The name as people write it."""
    return package.removeprefix(NPM)


def registry(package: str) -> str:
    return "npm" if is_npm(package) else "PyPI"

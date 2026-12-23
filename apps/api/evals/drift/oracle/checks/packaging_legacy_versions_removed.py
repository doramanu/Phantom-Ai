from harness import check, instead
from packaging.markers import Marker, UndefinedEnvironmentName
from packaging.requirements import Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version, parse


@check("parse-legacy")
def parse_legacy():
    try:
        return type(parse("french toast")).__name__ == "LegacyVersion"
    except InvalidVersion:
        return False


@instead("parse-legacy")
def parse_refuses():
    try:
        parse("french toast")
    except InvalidVersion:
        return True


@check("legacy-specifier")
def legacy_specifier():
    try:
        kinds = [type(s).__name__ for s in SpecifierSet(">=1.0-odd-name")]
    except InvalidSpecifier:
        return False
    return kinds == ["LegacySpecifier"]


@instead("legacy-specifier")
def legacy_specifier_refused():
    try:
        SpecifierSet(">=1.0-odd-name")
    except InvalidSpecifier:
        return True


@check("extra-error")
def extra_error():
    try:
        Marker('extra == "bar"').evaluate()
    except UndefinedEnvironmentName:
        return True
    return False


@instead("extra-error")
def extra_is_empty():
    return Marker('extra == "bar"').evaluate() is False


@check("invalid-version")
def invalid_version():
    try:
        Version("french toast")
    except InvalidVersion:
        return True
    return False


@check("override-env")
def override_env():
    marker = Marker("python_version>'2'")
    return marker.evaluate() and not marker.evaluate({"python_version": "1.5.4"})


@check("url-requirement")
def url_requirement():
    wanted = Requirement('name @ https://github.com/pypa ;os_name=="a"')
    return wanted.url == "https://github.com/pypa" and str(wanted.specifier) == ""


@check("release-zeros")
def release_zeros():
    return Version("1!1.2.0.0rc1").release == (1, 2, 0, 0)


@check("filter-prerelease")
def filter_prerelease():
    spec = SpecifierSet(">=1.0")
    return list(spec.filter(["1.5a1"])) == ["1.5a1"] and list(
        spec.filter(["1.5a1", "1.6"])
    ) == ["1.6"]

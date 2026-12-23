from harness import check, instead
from packaging.specifiers import Specifier, SpecifierSet


@check("contains-default")
def contains_default():
    return not Specifier(">=1.2.3").contains("1.3.0a1")


@instead("contains-default")
def contains_accepts():
    return Specifier(">=1.2.3").contains("1.3.0a1")


@check("in-operator")
def in_operator():
    return "1.3.0a1" not in SpecifierSet(">=1.0.0,!=1.0.1")


@instead("in-operator")
def in_accepts():
    return "1.3.0a1" in SpecifierSet(">=1.0.0,!=1.0.1")


@check("set-filter-only-pre")
def set_filter_only_pre():
    return list(SpecifierSet(">=1.2.3").filter(["1.2", "1.5a1"])) == []


@instead("set-filter-only-pre")
def set_filter_returns_it():
    return list(SpecifierSet(">=1.2.3").filter(["1.2", "1.5a1"])) == ["1.5a1"]


@check("specifier-filter-only-pre")
def specifier_filter_only_pre():
    return list(Specifier(">=1.2.3").filter(["1.2", "1.5a1"])) == ["1.5a1"]


@check("filter-smarter")
def filter_smarter():
    spec = Specifier(">=1.2.3")
    return list(spec.filter(["1.5a1"])) == ["1.5a1"] and not spec.contains("1.5a1")


@instead("filter-smarter")
def both_accept():
    spec = Specifier(">=1.2.3")
    return list(spec.filter(["1.5a1"])) == ["1.5a1"] and spec.contains("1.5a1")


@check("prereleases-true")
def prereleases_true():
    spec = SpecifierSet(">=1.2.3")
    return list(spec.filter(["1.3", "1.5a1"], prereleases=True)) == ["1.3", "1.5a1"]


@check("combine")
def combine():
    joined = SpecifierSet(">=1.0.0,!=1.0.1") & "<=2.0.0,!=2.0.1"
    return joined == SpecifierSet("!=1.0.1,!=2.0.1,<=2.0.0,>=1.0.0")


@check("empty-set")
def empty_set():
    return list(SpecifierSet("").filter(["1.3", "1.5a1"])) == ["1.3"]

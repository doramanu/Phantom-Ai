import attr
from harness import check, instead


@attr.s(frozen=True)
class Child:
    x = attr.ib()
    y = attr.ib()


@attr.s(frozen=True)
class Parent:
    child = attr.ib()


def nested():
    return attr.evolve(Parent(Child(1, 2)), child={"y": 3})


@check("evolve-nested")
def evolve_nested():
    return nested() == Parent(Child(1, 3))


@instead("evolve-nested")
def replaced_by_the_dictionary():
    return nested() == Parent({"y": 3})


@check("evolve-new")
def evolve_new():
    first = Child(1, 2)
    return attr.evolve(first, y=3) == Child(1, 3) and first == Child(1, 2)


@attr.s
class Special:
    _hidden = attr.ib(default=1)
    fixed = attr.ib(init=False, default=5)
    number = attr.ib(default=0, validator=attr.validators.instance_of(int))


def refused(**changes):
    try:
        attr.evolve(Special(), **changes)
    except (TypeError, ValueError):
        return True
    return False


@check("evolve-private")
def evolve_private():
    return attr.evolve(Special(), hidden=2)._hidden == 2


@check("evolve-no-init")
def evolve_no_init():
    return refused(fixed=6)


@check("evolve-validate")
def evolve_validate():
    return refused(number="many") and not refused(number=3)


@check("asdict-nested")
def asdict_nested():
    return attr.asdict(Parent(Child(1, 2))) == {"child": {"x": 1, "y": 2}}


@check("asdict-filter")
def asdict_filter():
    return attr.asdict(Child(1, 2), filter=lambda a, v: v > 1) == {"y": 2}

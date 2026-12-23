import pluggy
from harness import check, instead

spec, impl = pluggy.HookspecMarker("demo"), pluggy.HookimplMarker("demo")


class Specs:
    @spec
    def number(self, n):
        """A hook."""

    @spec(firstresult=True)
    def first(self, n):
        """Only one answer is wanted."""

    @spec(historic=True)
    def late(self, n):
        """Can be called before anyone listens."""


def manager(*plugins):
    pm = pluggy.PluginManager("demo")
    pm.add_hookspecs(Specs)
    for plugin in plugins:
        pm.register(plugin)
    return pm


def adds(k):
    class Plugin:
        @impl
        def number(self, n):
            return None if k is None else n + k

        @impl
        def first(self, n):
            return n + k

    return Plugin()


class Doubles:
    seen = []

    @impl(hookwrapper=True)
    def number(self, n):
        outcome = yield
        self.seen.append(outcome)
        outcome.force_result([2 * x for x in outcome.get_result()])


def outcome():
    manager(adds(1), Doubles()).hook.number(n=1)
    return Doubles.seen[-1]


@check("result-class")
def result_class():
    from pluggy import _callers

    named = getattr(_callers, "_Result", None)
    return named is not None and isinstance(outcome(), named)


@instead("result-class")
def public_result_class():
    from pluggy import _callers

    return not hasattr(_callers, "_Result") and isinstance(outcome(), pluggy.Result)


@check("force-result")
def force_result():
    return manager(adds(1), Doubles()).hook.number(n=1) == [4]


@check("relay-class")
def relay_class():
    from pluggy._hooks import _HookRelay

    return isinstance(manager().hook, _HookRelay)


@check("historic")
def historic():
    heard = []

    class Late:
        @impl
        def late(self, n):
            heard.append(n)

    pm = manager()
    pm.hook.late.call_historic(kwargs={"n": 7})
    pm.register(Late())
    return heard == [7]


@check("lifo")
def lifo():
    return manager(adds(1), adds(2), adds(3)).hook.number(n=0) == [3, 2, 1]


@check("blocked")
def blocked():
    pm = manager()
    pm.set_blocked("bad")
    return pm.register(adds(1), name="bad") is None and pm.is_blocked("bad")


@check("keywords")
def keywords():
    try:
        manager(adds(1)).hook.number(1)
    except TypeError:
        return True
    return False

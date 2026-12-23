import pluggy
from harness import check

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


@check("wrapper-return")
def wrapper_return():
    class Wrapper:
        @impl(wrapper=True)
        def number(self, n):
            got = yield
            return got + ["extra"]

    return manager(adds(1), Wrapper()).hook.number(n=1) == [2, "extra"]


@check("unblock-missing")
def unblock_missing():
    pm = manager()
    pm.register(adds(1), name="bad")
    pm.set_blocked("bad")
    return not pm.has_plugin("bad") and pm.hook.number(n=1) == []


@check("old-wrapper-raise")
def old_wrapper_raise():
    finished = []

    class Outer:
        @impl(hookwrapper=True, tryfirst=True)
        def number(self, n):
            yield
            finished.append("outer")

    class Inner:
        @impl(hookwrapper=True)
        def number(self, n):
            yield
            raise RuntimeError("in teardown")

    try:
        manager(adds(1), Inner(), Outer()).hook.number(n=1)
    except RuntimeError:
        return finished == []
    return False


@check("error-stops")
def error_stops():
    called = []

    class Bad:
        @impl
        def number(self, n):
            raise RuntimeError("bad")

    class Never:
        @impl
        def number(self, n):
            called.append(n)

    try:
        manager(Never(), Bad()).hook.number(n=1)
    except RuntimeError:
        return called == []
    return False


@check("none-dropped")
def none_dropped():
    return manager(adds(1), adds(None)).hook.number(n=1) == [2]


@check("lifo")
def lifo():
    return manager(adds(1), adds(2), adds(3)).hook.number(n=0) == [3, 2, 1]


@check("register-twice")
def register_twice():
    plugin = adds(1)
    try:
        manager(plugin).register(plugin)
    except ValueError:
        return True
    return False


@check("register-name")
def register_name():
    return manager().register(adds(1), name="one") == "one"

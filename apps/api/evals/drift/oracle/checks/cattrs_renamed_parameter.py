import attr
import cattr
import cattr.gen
from cattr.gen import make_dict_unstructure_fn, override
from harness import check, instead


@attr.s
class Item:
    a = attr.ib(default=None)
    b = attr.ib(default=2)


def shown(**options):
    c = cattr.Converter()
    c.register_unstructure_hook(Item, make_dict_unstructure_fn(Item, c, **options))
    return c.unstructure(Item())


@check("omit-class")
def omit_class():
    return shown(omit_if_default=True, b=override(omit_if_default=False)) == {"b": 2}


@instead("omit-class")
def omit_class_new_name():
    keep_b = override(omit_if_default=False)
    return shown(_cattrs_omit_if_default=True, b=keep_b) == {"b": 2} and shown(
        omit_if_default=True
    ) == {"a": None, "b": 2}


@check("omit-attribute")
def omit_attribute():
    return shown(b=override(omit_if_default=True)) == {"a": None}


@check("import-name")
def import_name():
    return cattr.structure("1", int) == 1


@check("gen-module")
def gen_module():
    return callable(cattr.gen.make_dict_unstructure_fn)


@check("extra-keys")
def extra_keys():
    return cattr.structure({"a": 1, "zzz": 5}, Item).b == 2


@check("rename")
def rename():
    return shown(a=override(rename="class")) == {"class": None, "b": 2}


@check("omit")
def omit():
    return shown(a=override(omit=True)) == {"b": 2}

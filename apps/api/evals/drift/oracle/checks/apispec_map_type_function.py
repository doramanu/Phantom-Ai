import warnings

from apispec import APISpec, BasePlugin
from apispec.ext.marshmallow import MarshmallowPlugin
from harness import check, instead
from marshmallow import Schema, fields

warnings.simplefilter("ignore")


def new_spec(*plugins, version="3.0.2"):
    return APISpec(
        title="Gisty", version="1.0.0", openapi_version=version, plugins=plugins
    )


def described(plugin, spec, name, field):
    spec.components.schema(name, schema=Schema.from_dict({"field": field}, name=name))
    return spec.to_dict()["components"]["schemas"][name]["properties"]["field"]


class Special(fields.Integer):
    pass


class LikeInteger(fields.Field):
    pass


UUID, INTEGER = {"type": "string", "format": "uuid"}, {"type": "integer"}


@check("map-decorator")
def map_decorator():
    plugin = MarshmallowPlugin()
    spec = new_spec(plugin)

    @plugin.map_to_openapi_type("string", "uuid")
    class Decorated(fields.Integer):
        pass

    @plugin.map_to_openapi_type(fields.Integer)
    class DecoratedLikeInteger(fields.Field):
        pass

    return (
        described(plugin, spec, "One", Decorated()) == UUID
        and described(plugin, spec, "Two", DecoratedLikeInteger()) == INTEGER
    )


@instead("map-decorator")
def function_with_the_field_first():
    plugin = MarshmallowPlugin()
    spec = new_spec(plugin)
    try:
        plugin.map_to_openapi_type("string", "uuid")
    except TypeError:
        pass
    else:
        return False
    plugin.map_to_openapi_type(Special, "string", "uuid")
    plugin.map_to_openapi_type(LikeInteger, fields.Integer)
    return (
        described(plugin, spec, "One", Special()) == UUID
        and described(plugin, spec, "Two", LikeInteger()) == INTEGER
    )


@check("validate-spec")
def validate_spec():
    from apispec.exceptions import OpenAPIError
    from apispec.utils import validate_spec

    good, bad = new_spec(), new_spec()
    good.path(
        path="/gists",
        operations={"get": {"responses": {"200": {"description": "All gists"}}}},
    )
    bad.options["servers"] = "wrong"
    try:
        validate_spec(bad)
    except OpenAPIError:
        return validate_spec(good) is True
    return False


@instead("validate-spec")
def no_validation_in_the_package():
    import prance  # so that a missing validator is not the reason
    from apispec import utils

    try:
        from apispec.utils import validate_spec  # noqa: F401
    except ImportError as exc:
        return "validate_spec" in str(exc) and bool(prance) and bool(utils)
    return False


@check("openapi-version-class")
def openapi_version_class():
    from apispec.utils import OpenAPIVersion

    version = OpenAPIVersion("3.0.2")
    return (version.major, version.minor, version.patch) == (3, 0, 2)


@instead("openapi-version-class")
def packaging_version_is_used():
    from packaging.version import Version

    try:
        from apispec.utils import OpenAPIVersion  # noqa: F401
    except ImportError as exc:
        return (
            "OpenAPIVersion" in str(exc) and type(new_spec().openapi_version) is Version
        )
    return False


@check("version-on-spec")
def version_on_spec():
    class Asking(BasePlugin):
        def init_spec(self, spec):
            super().init_spec(spec)
            self.spec, self.major = spec, spec.openapi_version.major

    first, second, third = Asking(), Asking(), Asking()
    three, two = new_spec(first, second), new_spec(third, version="2.0")
    return (
        first.spec is second.spec is three
        and third.spec is two
        and (first.major, second.major, third.major) == (3, 3, 2)
        and str(three.openapi_version) == "3.0.2"
    )


@check("attribute-function")
def attribute_function():
    # Own class: a mapping made in another check counts for the whole process.
    class Flagged(fields.Integer):
        pass

    plugin, got = MarshmallowPlugin(), []
    spec = new_spec(plugin)

    def flag(self, field, **kwargs):
        got.append(self)
        return {"x-flag": True} if isinstance(field, Flagged) else {}

    plugin.converter.add_attribute_function(flag)
    return (
        described(plugin, spec, "One", Flagged()) == {**INTEGER, "x-flag": True}
        and described(plugin, spec, "Two", fields.Integer()) == INTEGER
        and all(converter is plugin.converter for converter in got)
    )


@check("resolved-name")
def resolved_name():
    class PetSchema(Schema):
        name = fields.Str()

    class Owner(Schema):
        name = fields.Str()

    class HouseSchema(Schema):
        pet = fields.Nested(PetSchema)
        owner = fields.Nested(Owner)

    spec = new_spec(MarshmallowPlugin())
    spec.components.schema("Home", schema=HouseSchema)
    schemas = spec.to_dict()["components"]["schemas"]
    return sorted(schemas) == ["Home", "Owner", "Pet"] and schemas["Home"][
        "properties"
    ] == {
        "pet": {"$ref": "#/components/schemas/Pet"},
        "owner": {"$ref": "#/components/schemas/Owner"},
    }


@check("metadata-properties")
def metadata_properties():
    plugin = MarshmallowPlugin()
    metadata = {"description": "Shown", "x-own": 1, "unknown": 2}
    return described(
        plugin, new_spec(plugin), "One", fields.Str(metadata=metadata)
    ) == {"type": "string", "description": "Shown", "x-own": 1}

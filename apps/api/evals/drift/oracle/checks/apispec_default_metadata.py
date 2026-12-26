import warnings

from apispec import APISpec
from apispec.ext.marshmallow import MarshmallowPlugin
from harness import check, instead
from marshmallow import Schema, fields

warnings.simplefilter("ignore")


def new_spec(**options):
    return APISpec(
        title="Gisty",
        version="1.0.0",
        openapi_version="3.0.2",
        plugins=[MarshmallowPlugin(**options)],
    )


def described(field):
    """What the spec says about one field of a schema."""
    schema = Schema.from_dict({"field": field}, name="OneSchema")
    spec = new_spec()
    spec.components.schema("One", schema=schema)
    return spec.to_dict()["components"]["schemas"]["One"]["properties"]["field"]


@check("doc-default")
def doc_default():
    return described(fields.Str(metadata={"doc_default": "shown"})) == {
        "type": "string",
        "default": "shown",
    } and described(fields.Str()) == {"type": "string"}


@instead("doc-default")
def plain_default_is_used():
    old = described(fields.Str(metadata={"doc_default": "shown"}))
    # The plain name wins over the value that marshmallow itself uses.
    new = described(fields.Str(load_default="real", metadata={"default": "shown"}))
    return "default" not in old and new["default"] == "shown"


@check("default-from-missing")
def default_from_missing():
    return (
        described(fields.Int(missing=5)).get("default") == 5
        and "default" not in described(fields.Int(missing=lambda: 5))
        and "default" not in described(fields.Int())
    )


COMPLETE = {"type": "object", "title": "Complete"}
REFERENCE = {"$ref": "#/components/schemas/Gist"}


@check("get-ref")
def get_ref():
    spec = new_spec()
    return (
        spec.get_ref("schema", COMPLETE) is COMPLETE
        and spec.get_ref("schema", "Gist") == REFERENCE
    )


@instead("get-ref")
def get_ref_moved_to_the_components():
    spec = new_spec()
    return (
        not hasattr(spec, "get_ref")
        and spec.components.get_ref("schema", COMPLETE) is COMPLETE
        and spec.components.get_ref("schema", "Gist") == REFERENCE
    )


def schemas_with(**arguments):
    spec = new_spec()
    spec.components.schema(component={"type": "object"}, **arguments)
    return spec.to_dict()["components"]["schemas"]


@check("schema-name")
def schema_name():
    return schemas_with(name="Gist") == {"Gist": {"type": "object"}}


@instead("schema-name")
def parameter_is_called_component_id():
    try:
        schemas_with(name="Gist")
    except TypeError as exc:
        return "component_id" in str(exc) and schemas_with(component_id="Gist") == {
            "Gist": {"type": "object"}
        }
    return False


class PetSchema(Schema):
    name = fields.Str()


@check("component-merged")
def component_merged():
    spec = new_spec()
    spec.components.schema(
        "Pet", component={"discriminator": "petType"}, schema=PetSchema
    )
    return spec.to_dict()["components"]["schemas"]["Pet"] == {
        "discriminator": "petType",
        "type": "object",
        "properties": {"name": {"type": "string"}},
    }


@check("resolver-inline")
def resolver_inline():
    class OwnerSchema(Schema):
        pet = fields.Nested(PetSchema)

    def schemas(**options):
        spec = new_spec(**options)
        spec.components.schema("Owner", schema=OwnerSchema)
        found = spec.to_dict()["components"]["schemas"]
        return sorted(found), found["Owner"]["properties"]["pet"]

    inline = {"type": "object", "properties": {"name": {"type": "string"}}}
    return all(
        schemas(schema_name_resolver=lambda schema, v=value: v) == (["Owner"], inline)
        for value in (None, False, "")
    ) and schemas() == (["Owner", "Pet"], {"$ref": "#/components/schemas/Pet"})


@check("custom-field-mapping")
def custom_field_mapping():
    class MyInteger(fields.Integer):
        pass

    class MyMoment(fields.DateTime):
        pass

    return described(MyInteger()) == described(fields.Integer()) == {
        "type": "integer"
    } and described(MyMoment()) == described(fields.DateTime()) == {
        "type": "string",
        "format": "date-time",
    }

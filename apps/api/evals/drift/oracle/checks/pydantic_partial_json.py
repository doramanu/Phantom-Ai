from harness import check, instead, skip
from pydantic import BaseModel, TypeAdapter
from pydantic_core import from_json


class User(BaseModel):
    name: str
    age: int = 0


HALF = '{"name": "Asha", "ag'


def reads_partial(validate, data):
    """True if it accepts cut-off JSON, with or without the new switch."""
    for options in ({}, {"experimental_allow_partial": True}):
        try:
            validate(data, **options)
            return True
        except (TypeError, ValueError):
            pass
    return False


def adapter_reads_partial():
    return reads_partial(TypeAdapter(list[int]).validate_json, "[1, 2")


@check("typeadapter")
def typeadapter_cannot():
    return not adapter_reads_partial()


@instead("typeadapter")
def typeadapter_can():
    return adapter_reads_partial()


@check("basemodel")
def basemodel_cannot():
    return not reads_partial(User.model_validate_json, HALF)


@instead("basemodel")
def basemodel_can():
    return reads_partial(User.model_validate_json, HALF)


@check("from-json")
def from_json_reads_partial():
    return from_json(HALF, allow_partial=True) == {"name": "Asha"}


@check("workaround")
def workaround():
    return User.model_validate(from_json(HALF, allow_partial=True)).name == "Asha"


skip("parser", "Which parser is used inside is not observable behaviour")

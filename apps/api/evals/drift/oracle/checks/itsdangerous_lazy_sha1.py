import hashlib
import json
import pickle

from harness import check
from itsdangerous import BadSignature, Serializer, Signer, URLSafeSerializer


def refused(serializer, token):
    try:
        serializer.loads(token)
    except BadSignature:
        return True
    return False


@check("default-digest")
def default_digest():
    def signed(**options):
        return Signer("secret-key", **options).sign("my string")

    return (
        signed() == signed(digest_method=hashlib.sha1)
        and signed() != signed(digest_method=hashlib.sha256)
        and Signer("secret-key").digest_method(b"x").digest()
        == hashlib.sha1(b"x").digest()
    )


@check("dumps-type")
def dumps_type():
    text = Serializer("secret-key").dumps([1, 2])
    data = Serializer("secret-key", serializer=pickle).dumps([1, 2])
    return (
        type(text) is str
        and type(data) is bytes
        and Serializer("secret-key", serializer=pickle).loads(data) == [1, 2]
    )


@check("other-serializer")
def other_serializer():
    class Shouting:
        @staticmethod
        def dumps(value):
            return json.dumps(value).upper()

        @staticmethod
        def loads(text):
            return json.loads(text.lower())

    default, own = Serializer("k"), Serializer("k", serializer=Shouting)
    return (
        default.dumps({"a": 1}).startswith(json.dumps({"a": 1}) + ".")
        and own.dumps({"a": 1}).startswith('{"A": 1}.')
        and own.loads(own.dumps({"a": 1})) == {"a": 1}
    )


@check("fallback-sha1")
def fallback_sha1():
    def made(method, **options):
        return Serializer("k", signer_kwargs={"digest_method": method}, **options)

    sha512, sha1 = made(hashlib.sha512), made(hashlib.sha1)
    both = made(hashlib.sha512, fallback_signers=[{"digest_method": hashlib.sha1}])
    return (
        both.dumps("x") == sha512.dumps("x") != sha1.dumps("x")
        and both.loads(sha512.dumps("x")) == both.loads(sha1.dumps("x")) == "x"
        and refused(sha512, sha1.dumps("x"))
        and refused(both, made(hashlib.md5).dumps("x"))
    )


@check("key-rotation")
def key_rotation():
    keys = ["2b9cd98e", "169d7886", "b6af09f5"]
    rotating = Serializer(keys)
    return (
        rotating.dumps(42) == Serializer(keys[-1]).dumps(42)
        and all(rotating.loads(Serializer(key).dumps(42)) == 42 for key in keys)
        and refused(rotating, Serializer("cf9b3588").dumps(42))
    )


@check("salt-contexts")
def salt_contexts():
    first = URLSafeSerializer("secret-key", salt="activate")
    second = URLSafeSerializer("secret-key", salt="upgrade")
    again = URLSafeSerializer("secret-key", salt="upgrade")
    return refused(second, first.dumps(42)) and again.loads(second.dumps(42)) == 42


@check("loads-unsafe")
def loads_unsafe():
    serializer = Serializer("secret-key")
    token = serializer.dumps([1, 2])
    return serializer.loads_unsafe(token) == (True, [1, 2]) and (
        serializer.loads_unsafe(token + "x") == (False, [1, 2])
    )

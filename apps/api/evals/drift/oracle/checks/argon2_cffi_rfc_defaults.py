import importlib.metadata
import re
import subprocess
import sys

import argon2
from argon2.low_level import Type, hash_secret
from harness import check, clean_env, instead

CHEAP = {"time_cost": 1, "memory_cost": 8, "parallelism": 1}


def cli(*args):
    """The parameters that the benchmark says it uses, for example {'time_cost': 2}."""
    done = subprocess.run(
        [sys.executable, "-m", "argon2", *args],
        env=clean_env(),
        capture_output=True,
        text=True,
        timeout=100,
        check=True,
    )
    return {k: int(v) for k, v in re.findall(r"^(\w+): (\d+) ", done.stdout, re.M)}


def default_memory():
    """In KiB, read from a hash that the default hasher made."""
    hashed = argon2.PasswordHasher().hash("secret")
    return argon2.extract_parameters(hashed).memory_cost


@check("memory-100-mb")
def memory_100_mb():
    return default_memory() == 100 * 1024


@instead("memory-100-mb")
def memory_64_mb():
    return default_memory() == 64 * 1024


@check("cli-defaults")
def cli_defaults():
    return cli("-n", "1") == {
        "hash_len": 16,
        "memory_cost": 102400,
        "parallelism": 8,
        "time_cost": 2,
    }


@instead("cli-defaults")
def cli_new_defaults():
    return cli("-n", "1") == {
        "hash_len": 32,
        "memory_cost": 65536,
        "parallelism": 4,
        "time_cost": 3,
    }


def compiled_files(package):
    files = importlib.metadata.files(package) or []
    return [f for f in files if f.suffix in (".pyd", ".so", ".dll")]


@check("c-code-included")
def c_code_included():
    return len(compiled_files("argon2-cffi")) > 0


@instead("c-code-included")
def c_code_in_other_package():
    return (
        compiled_files("argon2-cffi") == []
        and len(compiled_files("argon2-cffi-bindings")) > 0
    )


@check("argon2id-random-salt")
def argon2id_random_salt():
    hasher = argon2.PasswordHasher()
    first, second = hasher.hash("secret"), hasher.hash("secret")
    salts = {h.split("$")[4] for h in (first, second)}
    return (
        first.startswith("$argon2id$")
        and second.startswith("$argon2id$")
        and len(salts) == 2
    )


@check("verify-any-type")
def verify_any_type():
    hasher = argon2.PasswordHasher()
    for kind in (Type.D, Type.I, Type.ID):
        hashed = hash_secret(b"secret", b"somesalt", **CHEAP, hash_len=16, type=kind)
        if hasher.verify(hashed, "secret") is not True:
            return False
        try:
            hasher.verify(hashed, "wrong")
        except argon2.exceptions.VerifyMismatchError:
            continue
        return False
    return True


@check("needs-rehash")
def needs_rehash():
    one, two = (
        argon2.PasswordHasher(**CHEAP),
        argon2.PasswordHasher(**CHEAP | {"time_cost": 2}),
    )
    hashed = one.hash("secret")
    return one.check_needs_rehash(hashed) is False and (
        two.check_needs_rehash(hashed) is True
    )


@check("cli-arguments")
def cli_arguments():
    return cli("-n", "1", "-t", "1", "-m", "64", "-p", "2", "-l", "20") == {
        "time_cost": 1,
        "memory_cost": 64,
        "parallelism": 2,
        "hash_len": 20,
    }


@check("mismatch-error")
def mismatch_error():
    hasher = argon2.PasswordHasher(**CHEAP)
    hashed = hasher.hash("secret")
    if hasher.verify(hashed, "secret") is not True:
        return False
    try:
        hasher.verify(hashed, "wrong")
    except argon2.exceptions.VerifyMismatchError:
        return True
    return False

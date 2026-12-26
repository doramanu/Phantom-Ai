import re
import subprocess
import sys

import argon2
from argon2.low_level import Type, hash_secret
from harness import check, clean_env

CHEAP = {"time_cost": 1, "memory_cost": 8, "parallelism": 1}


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


@check("verify-bytes-or-str")
def verify_bytes_or_str():
    hasher = argon2.PasswordHasher(**CHEAP)
    hashed = hasher.hash("secret")
    return all(
        hasher.verify(h, p) is True
        for h in (hashed, hashed.encode())
        for p in ("secret", b"secret")
    )


@check("default-parameters")
def default_parameters():
    used = argon2.extract_parameters(argon2.PasswordHasher().hash("secret"))
    profile = argon2.profiles.RFC_9106_LOW_MEMORY
    return used == profile and (
        argon2.DEFAULT_RANDOM_SALT_LENGTH,
        argon2.DEFAULT_HASH_LENGTH,
        argon2.DEFAULT_TIME_COST,
        argon2.DEFAULT_MEMORY_COST,
        argon2.DEFAULT_PARALLELISM,
    ) == (
        profile.salt_len,
        profile.hash_len,
        profile.time_cost,
        profile.memory_cost,
        profile.parallelism,
    )


@check("encoding")
def encoding():
    hasher = argon2.PasswordHasher(**CHEAP, encoding="latin-1")
    hashed = hasher.hash("pässword")
    if hasher.verify(hashed, "pässword".encode("latin-1")) is not True:
        return False
    try:
        hasher.verify(hashed, "pässword".encode())
    except argon2.exceptions.VerifyMismatchError:
        return True
    return False


@check("random-salt")
def random_salt():
    hasher = argon2.PasswordHasher(**CHEAP)

    def salt(**options):
        return hasher.hash("secret", **options).split("$")[4]

    return (
        salt() != salt()
        and salt(salt=None) != salt(salt=None)
        and salt(salt=b"somesalt") == salt(salt=b"somesalt") == "c29tZXNhbHQ"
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


@check("cli-profile")
def cli_profile():
    def shown(*args):
        done = subprocess.run(
            [sys.executable, "-m", "argon2", "-n", "1", *args],
            env=clean_env(),
            capture_output=True,
            text=True,
            timeout=100,
            check=True,
        )
        return {k: int(v) for k, v in re.findall(r"^(\w+): (\d+) ", done.stdout, re.M)}

    cheapest = argon2.profiles.CHEAPEST
    expected = {
        "time_cost": cheapest.time_cost,
        "memory_cost": cheapest.memory_cost,
        "parallelism": cheapest.parallelism,
        "hash_len": cheapest.hash_len,
    }
    others = ("-t", "3", "-m", "64", "-p", "2", "-l", "20")
    return (
        shown("--profile", "CHEAPEST", *others) == expected
        and shown(*others)
        == {"time_cost": 3, "memory_cost": 64, "parallelism": 2, "hash_len": 20}
        != expected
    )

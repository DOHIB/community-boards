#!/usr/bin/env python3
"""Validate the trusted schema against UTF-8 submissions, without executing their contents."""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from urllib.parse import urlsplit
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import best_match

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 2 * 1024 * 1024
BOARD = re.compile(r"boards/[a-z0-9]+(?:-[a-z0-9]+)*\.json\Z")


def unique_dict(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate object field: {key}")
        out[key] = value
    return out


def finite_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"non-finite number: {value}")
    return number


def parse(raw):
    if len(raw) > LIMIT:
        raise ValueError(f"file exceeds {LIMIT} bytes")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_dict,
                      parse_float=finite_number, parse_constant=finite_number)


def path_string(parts):
    return "$" + "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in parts)


def semantic(data, filename):
    for field, value in [(f"$.sources[{i}].url", x["url"]) for i, x in enumerate(data["sources"])] + [("$.license.url", data["license"]["url"])]:
        try:
            u = urlsplit(value)
            if u.scheme != "https" or not u.hostname or u.username is not None or u.password is not None or "\\" in value:
                raise ValueError("not a valid public HTTPS URL")
            _ = u.port
        except ValueError:
            yield field, "must be a valid HTTPS link without credentials"
    if filename.startswith("boards/") and Path(filename).stem != data["id"]:
        yield "$.id", "must match the filename"
    if not 50 <= sum(not ch.isspace() for ch in data["introduction"]) <= 500:
        yield "$.introduction", "must contain 50–500 non-whitespace characters"
    chart = data["chart"]["type"]
    payload = data["data"]
    rows_key = "points" if chart in {"scatter", "pareto"} else "series" if chart == "line" else "rows"
    seen = set()
    for i, row in enumerate(payload[rows_key]):
        key = row["model"].strip().casefold()
        if key in seen:
            yield f"$.data.{rows_key}[{i}].model", "model must be unique within this board"
        seen.add(key)
    if chart == "bar":
        rows = payload["rows"]
        stacked = "segments" in rows[0]
        segment_order = []
        for i, row in enumerate(rows):
            field = f"$.data.rows[{i}]"
            if ("segments" in row) != stacked:
                yield field + ".segments", "do not mix stacked segments and simple values"
                continue
            if not stacked:
                continue
            identities = set()
            order = []
            for n, seg in enumerate(row["segments"]):
                key = seg["name"].strip().casefold()
                if key in identities:
                    yield f"{field}.segments[{n}].name", "segment name must be unique in each row"
                identities.add(key)
                order.append(key)
                if seg["unit"] != data["unit"]:
                    yield f"{field}.segments[{n}].unit", "stacked segments must use the board unit"
                if seg["direction"] != data["rankingDirection"]:
                    yield f"{field}.segments[{n}].direction", "stacked segments must use the board rankingDirection"
            if i == 0:
                segment_order = order
            elif order != segment_order:
                yield field + ".segments", "use the same segment names and order for every model"
    if chart in {"grouped-bar", "radar", "heatmap"}:
        field = "groups" if chart == "grouped-bar" else "dimensions"
        ids = set()
        for i, metric in enumerate(payload[field]):
            ID = metric["id"]
            if ID in ids:
                yield f"$.data.{field}[{i}].id", "metric id must be unique"
            ids.add(ID)
        for i, row in enumerate(payload["rows"]):
            used = set()
            for k, item in enumerate(row["values"]):
                ID = item["metric"]
                path = f"$.data.rows[{i}].values[{k}].metric"
                if ID not in ids:
                    yield path, f"undeclared metric: {ID}"
                if ID in used:
                    yield path, f"duplicate metric: {ID}"
                used.add(ID)
            if ids - used:
                yield f"$.data.rows[{i}].values", "missing metric(s): " + ", ".join(sorted(ids - used))
    if chart in {"scatter", "pareto"}:
        if payload["xAxis"]["name"].strip().casefold() == payload["yAxis"]["name"].strip().casefold():
            yield "$.data.yAxis.name", "use distinct names for the x and y metrics"
        if chart == "pareto":
            for i, point in enumerate(payload["points"]):
                if point["y"] < 0:
                    yield f"$.data.points[{i}].y", "Pareto y must be non-negative"
            if not any(point["y"] > 0 for point in payload["points"]):
                yield "$.data.points", "Pareto requires at least one positive y value"
    if chart == "line":
        for i, series in enumerate(payload["series"]):
            previous = ""
            for n, point in enumerate(series["points"]):
                if point["date"] <= previous:
                    yield f"$.data.series[{i}].points[{n}].date", "dates must be unique and increasing in each series"
                previous = point["date"]


IDENTITY_KEYS = {
    "submitter", "submittername", "submitterid", "submitterurl", "submittergithub",
    "submitterprofile", "submittedby", "submissionauthor", "author", "authorname",
    "authorurl", "username", "githubusername", "githublogin", "profileurl", "avatarurl",
    "byline",
}


def identity_fields(data, path=()):
    if isinstance(data, dict):
        for key, value in data.items():
            normalized = re.sub(r"[\s_\-]", "", key).casefold()
            if normalized in IDENTITY_KEYS:
                yield path_string(path + (key,)), "submitter identity comes from the GitHub PR author; remove this field"
            yield from identity_fields(value, path + (key,))
    elif isinstance(data, list):
        for i, value in enumerate(data):
            yield from identity_fields(value, path + (i,))


def diagnostics(validator, data):
    identity = list(identity_fields(data))
    if identity:
        return identity
    errors = []
    for err in validator.iter_errors(data):
        chosen = best_match([err]) or err
        parts = list(chosen.absolute_path)
        if chosen.validator == "required" and isinstance(chosen.instance, dict):
            missing = [name for name in chosen.validator_value if name not in chosen.instance]
            errors.extend((path_string(parts + [name]), "required field is missing") for name in missing)
        elif chosen.validator == "additionalProperties" and isinstance(chosen.instance, dict):
            expected = set(chosen.schema.get("properties", ()))
            errors.extend((path_string(parts + [name]), "field is not permitted for this chart or object") for name in chosen.instance if name not in expected)
        else:
            errors.append((path_string(parts), chosen.message))
    return list(dict.fromkeys(errors))

def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def tree(revision):
    entries = {}
    for record in git("ls-tree", "-rz", revision).split(b"\x00"):
        if record:
            details, filename = record.split(b"\t", 1)
            mode, kind, sha = details.decode("ascii").split()
            entries[filename.decode("utf-8")] = (mode, kind, sha)
    return entries


def from_git(base, head):
    common = git("merge-base", base, head).decode("ascii").strip()
    old, new = tree(common), tree(head)
    changes = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
    if not changes:
        raise ValueError("PR has no changes to validate")
    for name in changes:
        if not BOARD.fullmatch(name):
            yield name, None, "submission PR may modify only boards/<id>.json"
            continue
        if name not in new:
            yield name, None, "submission PR cannot remove a published board"
            continue
        mode, kind, sha = new[name]
        if mode != "100644" or kind != "blob":
            yield name, None, "must be a regular non-executable JSON blob"
            continue
        if int(git("cat-file", "-s", sha)) > LIMIT:
            yield name, None, f"file exceeds {LIMIT} bytes"
            continue
        yield name, git("cat-file", "blob", sha), None


def from_disk():
    for item in [ROOT / "templates" / "board.json", *sorted((ROOT / "examples").glob("*.json"))]:
        yield item.relative_to(ROOT).as_posix(), item.read_bytes(), None
    for item in sorted((ROOT / "boards").glob("**/*")):
        if item.is_dir() and not item.is_symlink():
            continue
        name = item.relative_to(ROOT).as_posix()
        if not BOARD.fullmatch(name) or item.is_symlink() or not item.is_file():
            yield name, None, "must be a regular boards/<id>.json"
        elif item.stat().st_size > LIMIT:
            yield name, None, f"file exceeds {LIMIT} bytes"
        else:
            yield name, item.read_bytes(), None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git-base")
    parser.add_argument("--git-head")
    args = parser.parse_args()
    if bool(args.git_base) != bool(args.git_head):
        parser.error("--git-base and --git-head must be paired")
    schema = parse((ROOT / "schema" / "board.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    files = from_git(args.git_base, args.git_head) if args.git_head else from_disk()
    failures = 0
    checked = 0
    for filename, blob, error in files:
        checked += 1
        if error:
            print(f"{ascii(filename)}: $: {error}", file=sys.stderr)
            failures += 1
            continue
        try:
            data = parse(blob)
        except (ValueError, RecursionError) as exc:
            print(f"{filename}: $: invalid JSON: {ascii(str(exc))}", file=sys.stderr)
            failures += 1
            continue
        problems = diagnostics(validator, data)
        if not problems:
            problems.extend(semantic(data, filename))
        if problems:
            failures += 1
            for field, reason in problems[:40]:
                print(f"{filename}: {field}: {ascii(reason[:500])}", file=sys.stderr)
        else:
            print(f"OK {filename}")
    print(f"Validated {checked} file(s); {failures} invalid.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

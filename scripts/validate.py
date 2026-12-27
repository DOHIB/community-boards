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
    dimensions = data.get("dimensions", {})
    if "score" in dimensions:
        yield "$.dimensions.score", "'score' is reserved for the overall score"
    metrics = set(dimensions) | {"score"}
    rows = data["rows"]
    if filename.startswith("boards/") and Path(filename).stem != data["id"]:
        yield "$.id", "must match the filename"
    seen = set()
    for i, row in enumerate(rows):
        key = row.get("modelId", row["model"]).casefold()
        if key in seen:
            yield f"$.rows[{i}].model", "duplicate model identity"
        seen.add(key)
        for key in row.get("dimensions", {}):
            if key not in dimensions:
                yield f"$.rows[{i}].dimensions.{key}", "not declared in dimensions"
    higher = data["rankingDirection"] == "higher-is-better"
    current_rank = 0
    previous = None
    for i, row in enumerate(rows):
        score = row["score"]
        if not isinstance(score, int) and not math.isfinite(score):
            yield f"$.rows[{i}].score", "must be finite"
        if previous is not None and (score > previous if higher else score < previous):
            yield f"$.rows[{i}].score", "rows must follow the declared rankingDirection"
        if previous is None or score != previous:
            current_rank = i + 1
        if row["rank"] != current_rank:
            yield f"$.rows[{i}].rank", f"expected rank {current_rank} (competition ranking)"
        previous = score
    for i, chart in enumerate(data["charts"]):
        ty = chart["type"]
        references = (["metric"] if ty in {"bar", "pareto"} else
                      ["x", "y"] if ty == "scatter" else [])
        for key in references:
            if chart[key] not in metrics:
                yield f"$.charts[{i}].{key}", f"unknown metric: {chart[key]}"
        if ty == "scatter" and chart["x"] == chart["y"]:
            yield f"$.charts[{i}].y", "must differ from x"
        if ty == "radar":
            for n, key in enumerate(chart["metrics"]):
                if key not in metrics:
                    yield f"$.charts[{i}].metrics[{n}]", f"unknown metric: {key}"
        if ty == "pareto":
            key = chart["metric"]
            values = ([row["score"] for row in rows] if key == "score" else
                      [row["dimensions"][key] for row in rows if key in row.get("dimensions", {})])
            if not values or min(values) < 0 or max(values) <= 0:
                yield f"$.charts[{i}].metric", "Pareto needs non-negative numbers and at least one positive value"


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
    for name in ["templates/board.json", "examples/synthetic-example.json"]:
        yield name, (ROOT / name).read_bytes(), None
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
        problems = []
        for err in validator.iter_errors(data):
            specific = best_match([err]) or err
            problems.append((path_string(specific.absolute_path), specific.message))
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

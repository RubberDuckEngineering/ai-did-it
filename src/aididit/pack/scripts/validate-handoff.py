"""Check a handoff against its versioned contract. Standard library only, any OS.

Usage:
    python validate-handoff.py --contract panel-verdict <handoff.json> [--root <dir>] [--log <file>]

The handoff is a JSON object. The contract (`contracts/<name>.json` beside the scripts folder) says which
fields it has, their types and allowed values, and where the word `unknown` is a valid answer instead of a
forced guess. A list field may carry `min_items`, `max_items` and an `items` rule for each item, an object
field a `fields` rule for each key, and a contract `rules` between fields (when one field has a value,
another list has a size): an error then names its place, as in `plays[0].guard[1]`. A contract checks shape,
not truth: the truth comes from the evidence a handoff cites, and a script, never a model, confirms it. Each
evidence entry is one of:

    {"kind": "file",  "ref": "<path under --root>"}                         the file exists
    {"kind": "test",  "ref": "<path>::<test name>" or "<path>::<Class>::<test name>"}
                                                                             the file defines that test
    {"kind": "quote", "ref": "<path under --root>", "text": "<quote>"}      the file holds the quote

A path must stay under --root (default: the current folder): an absolute path, a `..` that climbs out, or a
link that points out is refused. A test is looked up by reading the file with `ast`; it is never run, and a
`def` inside a string, a comment, a docstring or another function does not count. A quote must appear in the
file character for character once every run of space, tab, CR and LF is collapsed to one space and the ends
are trimmed: case, punctuation and typography still have to match (unlike verify-quote.py, which is looser on
purpose), and any other separator (a line or paragraph separator, NEL, a form feed, a no-break space) is a
character like any other, never a space.

Output: one error per line on stdout, `<field path>: <reason>`, in the contract's field order and then the
evidence in order. One log line on stderr (and appended to --log when given), in the lane ledger's shape:

    - <UTC time> HANDOFFCHECK contract=<name> version=<contract version> result=ok|failed errors=<count>

A handoff is a worker's text, and a caller may read these errors with a model: so a key, a value, a path or a
test name is never echoed as written. Every character that hides (control, format, unassigned, private use,
surrogate, line and paragraph separators, every space but the plain one, variation selectors and other
characters that draw nothing), that looks like an angle bracket, or is `<`, `>` or a backslash is shown as
`\\xNN`, `\\uNNNN` or `\\UNNNNNNNN`, so an error is always exactly one line of visible text. The checks
themselves are unchanged: this only keeps the validator's own output from carrying a worker's hidden or forged
text. The log line holds the contract's name and version, never anything a handoff said.

Exit codes:
    0  valid
    1  invalid: the errors are on stdout (the caller decides whether to send the handoff back)
    2  could not check: bad arguments, an unknown contract, a handoff file that cannot be read, or the
       validator itself failed (a crash is never reported as valid or as invalid)
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import re
import sys
import unicodedata
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

VALID = 0
INVALID = 1
USAGE = 2

CONTRACTS_DIR = Path(__file__).resolve().parent.parent / "contracts"
CONTRACT_NAME = re.compile(r"[a-z][a-z0-9-]*")
PARAMETER_SUFFIX = re.compile(r"\[.*\]\Z", re.DOTALL)
SHOWN_LIMIT = 60
TEXT_LIMIT = 500
CUT_MARK = "...[cut]"
# The escape below is a copy of peek-lane.py's, with U+180F added: merge the two into one shared helper.
# Escaped by Unicode category: control, format, unassigned, private use, surrogate, line and paragraph
# separator. Every space but the plain one (category Zs) is escaped too. The tables are those of the Python
# that runs this script: a character assigned in a newer Unicode than that is unassigned (Cn) here, and
# escaped, which is the safe way to be wrong.
ESCAPED_CATEGORIES = frozenset({"Cc", "Cf", "Cn", "Co", "Cs", "Zl", "Zp"})
# Escaped whatever their category: the replacement character, the angle-bracket look-alikes, and the
# characters Unicode files under letters and marks that draw nothing (variation selectors, the grapheme
# joiner, Hangul and Braille blanks, Khmer inherent vowels, Mongolian free variation selectors).
ESCAPED_CODES = frozenset(
    {
        0xFFFD,
        0x2039,
        0x203A,
        0x2329,
        0x232A,
        0x27E8,
        0x27E9,
        0x3008,
        0x3009,
        0xFE64,
        0xFE65,
        0xFF1C,
        0xFF1E,
        0x034F,
        0x115F,
        0x1160,
        0x17B4,
        0x17B5,
        0x2800,
        0x3164,
        0xFFA0,
        *range(0x180B, 0x1810),
        *range(0xFE00, 0xFE10),
        *range(0xE0100, 0xE01F0),
    }
)
TYPE_NAMES = {str: "string", bool: "boolean", int: "integer", float: "number", list: "list", dict: "object"}


def _load(name: str):
    spec = importlib.util.spec_from_file_location(
        f"aididit.pack.scripts.{name.replace('-', '_')}", Path(__file__).with_name(f"{name}.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


safe_field = _load("push-branch").safe_field  # one function for every script that writes a ledger line


class UsageError(Exception):
    """The command line cannot be acted on: the exit code is 2."""


def load_contract(name: str) -> dict:
    """The contract called `name`; raises UsageError when there is none or it cannot be read."""
    if not CONTRACT_NAME.fullmatch(name):
        raise UsageError(f"no such contract: {name}")
    try:
        contract = json.loads((CONTRACTS_DIR / f"{name}.json").read_text(encoding="utf-8"))
    except OSError as error:
        raise UsageError(f"no such contract: {name}") from error
    except ValueError as error:
        raise UsageError(f"contract {name} is not valid JSON: {error}") from error
    return contract


def type_name(value: object) -> str:
    return TYPE_NAMES.get(type(value), "null" if value is None else type(value).__name__)


def _escaped(character: str) -> bool:
    """Whether the character is shown as an escape: not a tab, not the plain space, and not visible text."""
    if character in "\t ":
        return False
    category = unicodedata.category(character)
    return (
        character in "<>"
        or ord(character) in ESCAPED_CODES
        or category in ESCAPED_CATEGORIES
        or category == "Zs"
    )


def _escape(character: str) -> str:
    code = ord(character)
    if character == "\\":
        return "\\\\"
    if character == "\r":
        return "\\r"
    if not _escaped(character):
        return character
    if code < 0x100:
        return f"\\x{code:02x}"
    return f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"


def neutralise(text: str) -> str:
    """The text made safe to show: cut, then every character that could form a tag or hide text escaped."""
    escaped = "".join(_escape(character) for character in text[:TEXT_LIMIT])
    return escaped + CUT_MARK if len(text) > TEXT_LIMIT else escaped


def _show(value: object) -> str:
    """A value as the error line shows it: JSON-like, escaped, and cut at SHOWN_LIMIT characters."""
    if isinstance(value, str):
        text = '"' + neutralise(value).replace('"', '\\"') + '"'
    else:
        text = neutralise(json.dumps(value, ensure_ascii=False))
    return text if len(text) <= SHOWN_LIMIT else text[: SHOWN_LIMIT - 3] + "..."


def _is_type(value: object, wanted: str) -> bool:
    return type_name(value) == wanted


def validate(handoff: object, contract: dict, root: Path) -> list[str]:
    """Every error in `handoff`, one line each, in a fixed order."""
    if not isinstance(handoff, dict):
        return [f"$: expected object, got {type_name(handoff)}"]
    errors: list[str] = []
    for name, rule in contract["fields"].items():
        if name == "evidence":
            errors += _evidence_errors(handoff, contract, root)
        else:
            errors += _field_errors(name, handoff, rule, contract)
    errors += _rule_errors(handoff, contract)
    errors += [
        f"{neutralise(name)}: unexpected field" for name in sorted(set(handoff) - set(contract["fields"]))
    ]
    return errors


def _field_errors(name: str, handoff: dict, rule: dict, contract: dict) -> list[str]:
    if name not in handoff:
        return [f"{name}: required field is missing"] if rule.get("required") else []
    return _value_errors(name, handoff[name], rule, contract)


def _value_errors(path: str, value: object, rule: dict, contract: dict) -> list[str]:
    """The errors in one value against its rule: its type and allowed values, then the items of a list and
    the fields of an object, each named by its path (`plays[0].guard[1]`)."""
    if not _is_type(value, rule["type"]):
        return [f"{path}: expected {rule['type']}, got {type_name(value)}"]
    unknown = contract["unknown"] if rule.get("unknown") else None
    if value == unknown:
        return []
    if "const" in rule:
        wanted = {"@name": contract["name"], "@version": contract["version"]}.get(
            rule["const"], rule["const"]
        )
        if value != wanted:
            return [f"{path}: expected {json.dumps(wanted)}, got {_show(value)}"]
    if rule.get("nonempty") and not value.strip():
        return [f"{path}: must not be empty"]
    if "enum" in rule and value not in rule["enum"]:
        options = [*rule["enum"], *([unknown] if unknown else [])]
        return [f"{path}: {_show(value)} is not one of: {', '.join(options)}"]
    if "pattern" in rule and not re.fullmatch(rule["pattern"], value):
        also = f" ({unknown} is also accepted)" if unknown else ""
        return [f"{path}: {_show(value)} does not match {rule['pattern']}{also}"]
    if rule["type"] == "list":
        return _list_errors(path, value, rule, contract)
    if rule["type"] == "object":
        return _object_errors(path, value, rule.get("fields"), contract)
    return []


def _list_errors(path: str, items: list, rule: dict, contract: dict) -> list[str]:
    """The size of a list (`min_items`, `max_items`) and each item against the rule in `items`."""
    errors: list[str] = []
    if "min_items" in rule and len(items) < rule["min_items"]:
        errors.append(f"{path}: too few items: {len(items)} (at least {rule['min_items']})")
    if "max_items" in rule and len(items) > rule["max_items"]:
        errors.append(f"{path}: too many items: {len(items)} (at most {rule['max_items']})")
    if "items" in rule:
        for index, item in enumerate(items):
            errors += _value_errors(f"{path}[{index}]", item, rule["items"], contract)
    return errors


def _object_errors(path: str, value: dict, fields: dict | None, contract: dict) -> list[str]:
    """The fields of a nested object against its `fields`; an object with no `fields` rule takes any keys."""
    if fields is None:
        return []
    errors: list[str] = []
    for name, rule in fields.items():
        if name in value:
            errors += _value_errors(f"{path}.{name}", value[name], rule, contract)
        elif rule.get("required"):
            errors.append(f"{path}.{name}: required field is missing")
    errors += [f"{path}.{neutralise(key)}: unexpected field" for key in sorted(set(value) - set(fields))]
    return errors


def _rule_errors(handoff: dict, contract: dict) -> list[str]:
    """The contract's `rules`: when a field has a given value, another list must have a size the rule names.
    A rule waits (says nothing) while its field is missing, of another type or another value, or its list is
    not a list: those are reported by the field checks."""
    errors: list[str] = []
    for rule in contract.get("rules", []):
        flag, wanted = handoff.get(rule["when"]["field"]), rule["when"]["equals"]
        target = handoff.get(rule["then"]["field"])
        if type(flag) is not type(wanted) or flag != wanted or not isinstance(target, list):
            continue
        low, high = rule["then"].get("min_items", len(target)), rule["then"].get("max_items", len(target))
        if not low <= len(target) <= high:
            errors.append(f"{rule['then']['field']}: {rule['error']}")
    return errors


def _evidence_errors(handoff: dict, contract: dict, root: Path) -> list[str]:
    spec = contract["evidence"]
    entries = handoff.get("evidence")
    if entries is None or entries == []:
        trigger = handoff.get(spec["needed_when"]["field"])
        field = spec["needed_when"]["field"]
        if isinstance(trigger, str) and re.fullmatch(spec["needed_when"]["pattern"], trigger):
            return [f"evidence: a {field} of {_show(trigger)} needs at least one piece of evidence"]
        return []
    if not isinstance(entries, list):
        return [f"evidence: expected list, got {type_name(entries)}"]
    errors: list[str] = []
    for index, entry in enumerate(entries):
        errors += _entry_errors(f"evidence[{index}]", entry, spec["kinds"], root)
    return errors


def _entry_errors(where: str, entry: object, kinds: dict, root: Path) -> list[str]:
    if not isinstance(entry, dict):
        return [f"{where}: expected object, got {type_name(entry)}"]
    kind = entry.get("kind")
    if "kind" not in entry:
        return [f"{where}.kind: required field is missing"]
    if not isinstance(kind, str) or kind not in kinds:
        return [f"{where}.kind: {_show(kind)} is not one of: {', '.join(kinds)}"]
    errors: list[str] = []
    for field in kinds[kind]:
        if field not in entry:
            errors.append(f"{where}.{field}: required field is missing")
        elif not isinstance(entry[field], str):
            errors.append(f"{where}.{field}: expected string, got {type_name(entry[field])}")
    for field in sorted(set(entry) - {"kind", *kinds[kind]}):
        errors.append(f"{where}.{neutralise(field)}: unexpected field")
    if errors:
        return errors
    check = {"file": _file_errors, "test": _test_errors, "quote": _quote_errors}[kind]
    return check(where, entry, root)


def _locate(root: Path, ref: str) -> tuple[Path | None, str]:
    """The file `ref` names under `root`, or None and why not. Links are followed before the check."""
    shown = neutralise(ref)
    if PurePosixPath(ref).is_absolute() or PureWindowsPath(ref).anchor:
        return None, f"path is outside the root: {shown}"
    if "\x00" in ref:
        return None, f"no such file: {shown}"
    base = root.resolve()
    full = (base / ref).resolve()
    if full != base and base not in full.parents:
        return None, f"path is outside the root: {shown}"
    if not full.exists():
        return None, f"no such file: {shown}"
    if not full.is_file():
        return None, f"not a file: {shown}"
    return full, ""


def _file_errors(where: str, entry: dict, root: Path) -> list[str]:
    _, why = _locate(root, entry["ref"])
    return [f"{where}.ref: {why}"] if why else []


def _test_errors(where: str, entry: dict, root: Path) -> list[str]:
    ref = entry["ref"]
    file_part, separator, name_part = ref.partition("::")
    names = [PARAMETER_SUFFIX.sub("", name) for name in name_part.split("::")]
    if not separator or len(names) > 2 or not all(names):
        return [f"{where}.ref: expected <file>::<test name>"]
    path, why = _locate(root, file_part)
    if path is None:
        return [f"{where}.ref: {why}"]
    shown = neutralise(file_part)
    try:
        tree = ast.parse(path.read_bytes())
    except (SyntaxError, ValueError) as error:
        return [f"{where}.ref: {shown} is not valid Python (line {getattr(error, 'lineno', None) or 1})"]
    *classes, test = names
    scope = tree.body
    for class_name in classes:
        found = [node for node in scope if isinstance(node, ast.ClassDef) and node.name == class_name]
        if not found:
            return [
                f"{where}.ref: no test named {neutralise(test)} in class {neutralise(class_name)} of {shown}"
            ]
        scope = found[0].body
    defined = {node.name for node in scope if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)}
    if test in defined:
        return []
    owner = f"class {neutralise(classes[0])} of {shown}" if classes else shown
    return [f"{where}.ref: no test named {neutralise(test)} in {owner}"]


BLANKS = re.compile(r"[ \t\r\n]+")


def collapse(text: str) -> str:
    """Runs of space, tab, CR and LF become one space and the ends are trimmed; nothing else changes.

    Splitting on any Unicode whitespace would also treat a line or paragraph separator, NEL, a vertical tab, a
    form feed, the information separators and a no-break space as blanks, so a character a reader may not see
    would stand for a space. Here it stays the character it is, and a quote that has it matches only a file
    that has it."""
    return BLANKS.sub(" ", text).strip(" ")


def _quote_errors(where: str, entry: dict, root: Path) -> list[str]:
    quote = collapse(entry["text"])
    if not quote:
        return [f"{where}.text: must not be empty"]
    path, why = _locate(root, entry["ref"])
    if path is None:
        return [f"{where}.ref: {why}"]
    try:
        source = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return [f"{where}.ref: {neutralise(entry['ref'])} is not UTF-8 text"]
    if quote not in collapse(source):
        return [f"{where}.text: not found in {neutralise(entry['ref'])}"]
    return []


def log_line(contract: dict, errors: Sequence[str], now: datetime) -> str:
    """One ledger-style line for a check: the contract's name and version, and how it went."""
    result = "failed" if errors else "ok"
    name, version = safe_field(str(contract["name"])), safe_field(str(contract["version"]))
    return (
        f"- {now.strftime('%Y-%m-%dT%H:%MZ')} HANDOFFCHECK contract={name} "
        f"version={version} result={result} errors={len(errors)}"
    )


def _parse(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="validate-handoff.py", description="Check a handoff against its contract."
    )
    parser.add_argument("--contract", required=True, help="the contract's name, e.g. panel-verdict")
    parser.add_argument("handoff", type=Path, help="the handoff, a JSON file")
    parser.add_argument(
        "--root", type=Path, help="the folder cited paths must stay under (default: this folder)"
    )
    parser.add_argument("--log", type=Path, help="append the log line to this file")
    return parser.parse_args(argv)


def _read(handoff: Path) -> str | None:
    """The handoff's text, None when it is not UTF-8; raises UsageError when the file cannot be read."""
    try:
        return handoff.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None
    except OSError as error:
        raise UsageError(f"cannot read {handoff}: {error.strerror or error}") from error


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse(argv)
    try:
        return _check(args)
    except UsageError as error:  # echoes the caller's own arguments and the system's words, not a handoff
        print(f"validate-handoff: {error}", file=sys.stderr)
    except Exception as error:  # a validator that crashed has checked nothing: not valid, not invalid
        print(f"validate-handoff: crashed: {type(error).__name__}: {neutralise(str(error))}", file=sys.stderr)
    return USAGE


def _check(args: argparse.Namespace) -> int:
    contract = load_contract(args.contract)
    text = _read(args.handoff)
    if text is None:
        errors = ["$: not UTF-8 text"]
    else:
        try:
            errors = validate(json.loads(text), contract, args.root or Path.cwd())
        except json.JSONDecodeError as error:
            errors = [f"$: not valid JSON (line {error.lineno}, column {error.colno})"]
    for line in errors:
        print(line)
    entry = log_line(contract, errors, datetime.now(UTC))
    print(entry, file=sys.stderr)
    if args.log:
        args.log.parent.mkdir(parents=True, exist_ok=True)
        with args.log.open("a", encoding="utf-8") as handle:
            handle.write(entry + "\n")
    return INVALID if errors else VALID


if __name__ == "__main__":
    sys.exit(main())

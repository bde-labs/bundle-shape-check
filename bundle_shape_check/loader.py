import json
from typing import Any, Dict, List, Set

from . import rules
from .model import Account, InputError, Instruction, Tx


def base_name(path: str) -> str:
    return path.replace(chr(92), "/").split("/")[-1]


def read_text(path: str) -> str:
    name = base_name(path)
    try:
        with open(path, "rb") as fh:
            blob = fh.read(rules.MAX_BYTES + 1)
    except OSError:
        raise InputError("%s: cannot read the file" % name)
    if len(blob) > rules.MAX_BYTES:
        raise InputError("%s: the file is too large (limit is %d bytes)" % (name, rules.MAX_BYTES))
    try:
        return blob.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("%s: the file is not UTF-8 text" % name)


def _check_json_depth(text: str, name: str) -> None:
    depth = 0
    in_string = False
    escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "{[":
            depth += 1
            if depth > rules.MAX_JSON_DEPTH:
                raise InputError("%s: the file is nested too deeply" % name)
        elif ch in "}]" and depth > 0:
            depth -= 1


def parse_json(text: str, name: str) -> Any:
    _check_json_depth(text, name)
    try:
        return json.loads(text)
    except RecursionError:
        raise InputError("%s: the file is nested too deeply" % name)
    except ValueError:
        raise InputError("%s: the file is not valid JSON" % name)


def bad(name: str, where: str, want: str) -> InputError:
    return InputError("%s: %s must be %s" % (name, where, want))


def text_field(obj: Dict[str, Any], key: str, name: str, where: str, required: bool) -> str:
    value = obj.get(key, "" if not required else None)
    if not isinstance(value, str) or (required and value == ""):
        raise bad(name, "%s.%s" % (where, key), "non-empty text" if required else "text")
    return value


def flag_field(obj: Dict[str, Any], key: str, name: str, where: str) -> bool:
    value = obj.get(key, False)
    if not isinstance(value, bool):
        raise bad(name, "%s.%s" % (where, key), "true or false")
    return value


def list_field(obj: Dict[str, Any], key: str, name: str, where: str) -> List[Any]:
    value = obj.get(key, [])
    if not isinstance(value, list) or len(value) > rules.MAX_LIST:
        raise bad(name, "%s.%s" % (where, key), "a list of at most %d items" % rules.MAX_LIST)
    return value


def object_at(value: Any, name: str, where: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise bad(name, where, "an object")
    return value


def load_account(raw: Any, name: str, where: str) -> Account:
    obj = object_at(raw, name, where)
    return Account(text_field(obj, "key", name, where, True), flag_field(obj, "writable", name, where),
                   flag_field(obj, "via_lookup_table", name, where))


def load_instruction(raw: Any, name: str, where: str) -> Instruction:
    obj = object_at(raw, name, where)
    kind = obj.get("kind")
    if kind not in rules.KINDS:
        raise bad(name, where + ".kind", "one of " + ", ".join(rules.KINDS))
    lamports = obj.get("lamports", 0)
    if isinstance(lamports, bool) or not isinstance(lamports, int) or lamports < 0:
        raise bad(name, where + ".lamports", "a whole number of at least 0")
    return Instruction(text_field(obj, "program", name, where, False), kind, lamports,
                       text_field(obj, "destination", name, where, False))


def load_tx(raw: Any, name: str, where: str) -> Tx:
    obj = object_at(raw, name, where)
    signers = list_field(obj, "signers", name, where)
    if any(not isinstance(s, str) or s == "" for s in signers):
        raise bad(name, where + ".signers", "a list of non-empty text")
    accounts = [load_account(a, name, "%s.accounts[%d]" % (where, i)) for i, a in enumerate(list_field(obj, "accounts", name, where))]
    instructions = [load_instruction(a, name, "%s.instructions[%d]" % (where, i)) for i, a in enumerate(list_field(obj, "instructions", name, where))]
    return Tx(text_field(obj, "message_hash", name, where, True), list(signers), accounts, instructions,
              flag_field(obj, "has_post_checks", name, where))


def load_bundle(text: str, name: str) -> List[Tx]:
    data = parse_json(text, name)
    if not isinstance(data, dict) or not isinstance(data.get("txs"), list) or len(data["txs"]) > rules.MAX_INPUT_TXS:
        raise InputError("%s: expected an object with txs, a list of at most %d transactions" % (name, rules.MAX_INPUT_TXS))
    return [load_tx(t, name, "txs[%d]" % i) for i, t in enumerate(data["txs"])]


def load_tips(text: str, name: str) -> Set[str]:
    data = parse_json(text, name)
    if not isinstance(data, list) or len(data) > rules.MAX_LIST or any(not isinstance(k, str) or k == "" for k in data):
        raise InputError("%s: expected a list of at most %d non-empty text values" % (name, rules.MAX_LIST))
    return set(data)

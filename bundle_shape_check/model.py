import json
from typing import Any, Dict, List, NamedTuple

from . import rules


class InputError(Exception):
    pass


class Account(NamedTuple):
    key: str
    writable: bool
    via_lookup_table: bool


class Instruction(NamedTuple):
    program: str
    kind: str
    lamports: int
    destination: str


class Tx(NamedTuple):
    message_hash: str
    signers: List[str]
    accounts: List[Account]
    instructions: List[Instruction]
    has_post_checks: bool


class Finding(NamedTuple):
    path: str
    rule: str
    severity: str
    message: str


def tx_path(index: int) -> str:
    return "txs[%d]" % index


def path_rank(path: str) -> int:
    return -1 if path == rules.BUNDLE_PATH else int(path[4:-1])


def sort_findings(found: List[Finding]) -> List[Finding]:
    return sorted(found, key=lambda f: (path_rank(f.path), rules.RULE_ORDER.index(f.rule)))


def counts(found: List[Finding]) -> Dict[str, int]:
    return {s: sum(1 for f in found if f.severity == s) for s in rules.SEVERITIES}


def render_text(found: List[Finding], transactions: int) -> str:
    lines = ["%s %s %s: %s" % (f.path, f.rule, f.severity, f.message) for f in found]
    n = counts(found)
    lines.append("transactions: %d, findings: %d errors, %d warnings, %d infos" % (transactions, n["error"], n["warning"], n["info"]))
    return chr(10).join(lines) + chr(10)


def render_json(found: List[Finding], transactions: int) -> str:
    n = counts(found)
    doc: Dict[str, Any] = {
        "findings": [dict(f._asdict()) for f in found],
        "summary": {"errors": n["error"], "infos": n["info"], "transactions": transactions, "warnings": n["warning"]},
    }
    return json.dumps(doc, indent=2, sort_keys=True) + chr(10)

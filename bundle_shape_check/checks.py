from typing import Dict, List, Set

from . import rules
from .model import Finding, Instruction, Tx, sort_findings, tx_path


def is_tip(ins: Instruction, tips: Set[str]) -> bool:
    return ins.kind == "sol_transfer" and ins.destination in tips


def shape_findings(txs: List[Tx]) -> List[Finding]:
    found: List[Finding] = []
    if not txs:
        found.append(Finding(rules.BUNDLE_PATH, "shape", "error", "the bundle has no transactions (%s)" % rules.SRC_EMPTY))
    if len(txs) > rules.MAX_TXS:
        found.append(Finding(rules.BUNDLE_PATH, "shape", "error", "the bundle has %d transactions, more than %d (%s)" % (len(txs), rules.MAX_TXS, rules.SRC_TOO_LARGE)))
    first_seen: Dict[str, int] = {}
    for index, tx in enumerate(txs):
        if tx.message_hash in first_seen:
            found.append(Finding(tx_path(index), "shape", "error", "same message hash as %s (%s)" % (tx_path(first_seen[tx.message_hash]), rules.SRC_DUPLICATE)))
        else:
            first_seen[tx.message_hash] = index
    return found


def tip_findings(txs: List[Tx], tips: Set[str]) -> List[Finding]:
    found: List[Finding] = []
    total = 0
    count = 0
    for index, tx in enumerate(txs):
        for ins in tx.instructions:
            if not is_tip(ins, tips):
                continue
            total += ins.lamports
            count += 1
            if any(a.key == ins.destination and a.via_lookup_table for a in tx.accounts):
                found.append(Finding(tx_path(index), "tip", "error", "a tip account is reached through an address lookup table (%s)" % rules.SRC_LOOKUP))
    if count == 0:
        found.append(Finding(rules.BUNDLE_PATH, "tip", "error", "no instruction is a SOL transfer to a tip account (%s)" % rules.SRC_NO_TIP))
    elif total < rules.MIN_TIP_LAMPORTS:
        found.append(Finding(rules.BUNDLE_PATH, "tip", "error", "the total tip is %d lamports, below %d (%s)" % (total, rules.MIN_TIP_LAMPORTS, rules.SRC_MIN_TIP)))
    return found


def uncle_findings(txs: List[Tx], tips: Set[str]) -> List[Finding]:
    tip_txs = [i for i, tx in enumerate(txs) if any(is_tip(ins, tips) for ins in tx.instructions)]
    standalone = [i for i in tip_txs if all(is_tip(ins, tips) for ins in txs[i].instructions)]
    shared = [i for i in tip_txs if i not in standalone]
    if shared:
        return [Finding(tx_path(shared[0]), "uncle-exposure", "info", "the tip shares a transaction with other logic (%s)" % rules.SRC_UNCLE)]
    return [Finding(tx_path(i), "uncle-exposure", "warning", "the tip is alone in its own transaction with no post checks (%s)" % rules.SRC_UNCLE)
            for i in standalone if not txs[i].has_post_checks]


def front_accounts(tx: Tx) -> List[bool]:
    return [a.writable for a in tx.accounts if a.key.startswith(rules.FRONT_PREFIX)]


def front_findings(txs: List[Tx]) -> List[Finding]:
    fronts = [i for i, tx in enumerate(txs) if front_accounts(tx)]
    if not fronts:
        return []
    found: List[Finding] = []
    run = 0
    while run < len(txs) and run in fronts:
        run += 1
    for index in fronts:
        if index >= run:
            where = "is not at index 0" if run == 0 else "is not in the run of front transactions that starts at index 0"
            found.append(Finding(tx_path(index), "dontfront", "error", "uses jitodontfront but %s (%s)" % (where, rules.SRC_FRONT)))
        elif index > 0 and not set(txs[index].signers) & set(txs[0].signers):
            found.append(Finding(tx_path(index), "dontfront", "error", "uses jitodontfront but shares no signer with txs[0] (%s)" % rules.SRC_FRONT))
        for writable in front_accounts(txs[index]):
            if writable:
                found.append(Finding(tx_path(index), "dontfront", "warning", "the jitodontfront account is writable; read-only is the documented form (%s)" % rules.SRC_FRONT))
    found.append(Finding(rules.BUNDLE_PATH, "dontfront", "info", "jitodontfront is enforced by the block engine only; it is not a guarantee and the open-source validator does not check it (%s)" % rules.SRC_FRONT))
    return found


def check_bundle(txs: List[Tx], tips: Set[str]) -> List[Finding]:
    found = shape_findings(txs)
    if txs:
        found += tip_findings(txs, tips) + uncle_findings(txs, tips) + front_findings(txs)
    return sort_findings(found)

import contextlib
import io
import json
import os
import unittest
from typing import Any, Dict, List, Optional, Tuple

from bundle_shape_check import cli, rules
from bundle_shape_check.checks import check_bundle
from bundle_shape_check.loader import load_bundle, load_tips
from bundle_shape_check.model import InputError

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIPS = ["tip-account-1", "tip-account-2"]
FRONT = "jitodontfrontTEST"


def acct(key: str, writable: bool = False, lookup: bool = False) -> Dict[str, Any]:
    return {"key": key, "writable": writable, "via_lookup_table": lookup}


def tx(name: str, signer: str = "s1", accounts: Optional[List[Dict[str, Any]]] = None,
       tip: int = 0, post: bool = False, alone: bool = True) -> Dict[str, Any]:
    instructions: List[Dict[str, Any]] = [] if alone and tip else [{"program": "p", "kind": "other"}]
    if tip:
        instructions.append({"program": "system", "kind": "sol_transfer", "lamports": tip, "destination": "tip-account-1"})
    return {"message_hash": "h-" + name, "signers": [signer], "accounts": accounts or [], "instructions": instructions, "has_post_checks": post}


def front(name: str = "front", signer: str = "s1", writable: bool = False) -> Dict[str, Any]:
    return tx(name, signer, [acct(FRONT, writable)])


def tip_tx(amount: int = 5000, post: bool = False, lookup: bool = False) -> Dict[str, Any]:
    return tx("tip", "s1", [acct("tip-account-1", True, lookup)], tip=amount, post=post)


def found(txs: List[Dict[str, Any]]) -> List[Tuple[str, str, str]]:
    bundle = load_bundle(json.dumps({"txs": txs}), "b.json")
    return [(f.path, f.rule, f.severity) for f in check_bundle(bundle, set(TIPS))]


def run(argv: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(argv)
    return code, out.getvalue(), err.getvalue()


def sample(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def cmd(bundle: str, *extra: str) -> List[str]:
    return [sample(bundle), "--tip-accounts", sample("tips.json")] + list(extra)


class ShapeTests(unittest.TestCase):
    def test_empty_bundle_is_an_error(self) -> None:
        self.assertEqual(found([]), [("bundle", "shape", "error")])

    def test_five_transactions_pass_shape(self) -> None:
        txs = [tx("a%d" % i) for i in range(4)] + [tip_tx()]
        self.assertEqual([f for f in found(txs) if f[1] == "shape"], [])

    def test_six_transactions_are_too_many(self) -> None:
        txs = [tx("a%d" % i) for i in range(5)] + [tip_tx()]
        self.assertIn(("bundle", "shape", "error"), found(txs))

    def test_duplicate_message_hash(self) -> None:
        self.assertIn(("txs[1]", "shape", "error"), found([tx("a"), tx("a"), tip_tx()]))

    def test_empty_bundle_skips_other_rules(self) -> None:
        self.assertEqual([f[1] for f in found([])], ["shape"])


class TipTests(unittest.TestCase):
    def test_tip_below_minimum(self) -> None:
        self.assertIn(("bundle", "tip", "error"), found([tx("a"), tip_tx(999)]))

    def test_tip_at_minimum_passes(self) -> None:
        self.assertNotIn(("bundle", "tip", "error"), found([tx("a"), tip_tx(1000)]))

    def test_no_tip(self) -> None:
        self.assertEqual(found([tx("a"), tx("b")]), [("bundle", "tip", "error")])

    def test_transfer_to_other_account_is_not_a_tip(self) -> None:
        other = tx("t", accounts=[acct("somewhere")], tip=5000)
        other["instructions"][0]["destination"] = "somewhere"
        self.assertIn(("bundle", "tip", "error"), found([tx("a"), other]))

    def test_tip_via_lookup_table(self) -> None:
        self.assertIn(("txs[1]", "tip", "error"), found([tx("a"), tip_tx(5000, lookup=True)]))

    def test_tips_add_up_across_instructions(self) -> None:
        first = tx("a", accounts=[acct("tip-account-1")], tip=600, alone=False)
        second = tx("b", accounts=[acct("tip-account-1")], tip=600, alone=False)
        self.assertNotIn(("bundle", "tip", "error"), found([first, second]))


class UncleTests(unittest.TestCase):
    def test_standalone_tip_without_post_checks_warns(self) -> None:
        self.assertEqual(found([tx("a"), tip_tx()]), [("txs[1]", "uncle-exposure", "warning")])

    def test_standalone_tip_with_post_checks_is_quiet(self) -> None:
        self.assertEqual(found([tx("a"), tip_tx(post=True)]), [])

    def test_tip_inside_strategy_transaction_is_info(self) -> None:
        shared = tx("a", accounts=[acct("tip-account-1")], tip=5000, alone=False)
        self.assertEqual(found([shared]), [("txs[0]", "uncle-exposure", "info")])

    def test_shared_tip_beats_standalone_tip(self) -> None:
        shared = tx("a", accounts=[acct("tip-account-1")], tip=5000, alone=False)
        self.assertEqual([f[2] for f in found([shared, tip_tx()]) if f[1] == "uncle-exposure"], ["info"])


class FrontTests(unittest.TestCase):
    def test_clean_front_arbitrage_tip(self) -> None:
        self.assertEqual(found([front(), tx("arb"), tip_tx()]), [("bundle", "dontfront", "info"), ("txs[2]", "uncle-exposure", "warning")])

    def test_no_front_account_no_front_findings(self) -> None:
        self.assertEqual([f for f in found([tx("a"), tip_tx()]) if f[1] == "dontfront"], [])

    def test_tip_then_front_is_rejected(self) -> None:
        self.assertIn(("txs[1]", "dontfront", "error"), found([tip_tx(), front()]))

    def test_trade_front_arbitrage_tip_is_rejected(self) -> None:
        self.assertIn(("txs[1]", "dontfront", "error"), found([tx("trade"), front(), tx("arb"), tip_tx()]))

    def test_two_front_transactions_with_different_signers(self) -> None:
        self.assertIn(("txs[1]", "dontfront", "error"), found([front("f1", "s1"), front("f2", "s2"), tip_tx()]))

    def test_two_front_transactions_sharing_a_signer(self) -> None:
        self.assertNotIn(("txs[1]", "dontfront", "error"), found([front("f1", "s1"), front("f2", "s1"), tip_tx()]))

    def test_front_after_a_gap_is_rejected(self) -> None:
        self.assertIn(("txs[2]", "dontfront", "error"), found([front("f1"), tx("a"), front("f2"), tip_tx()]))

    def test_writable_front_account_warns(self) -> None:
        self.assertIn(("txs[0]", "dontfront", "warning"), found([front(writable=True), tip_tx()]))

    def test_front_account_through_lookup_table_is_allowed(self) -> None:
        looked_up = tx("front", accounts=[acct(FRONT, False, True)])
        self.assertEqual([f for f in found([looked_up, tip_tx()]) if f[2] == "error"], [])

    def test_front_info_is_once_per_bundle(self) -> None:
        self.assertEqual(sum(1 for f in found([front("f1"), front("f2"), tip_tx()]) if f[1:] == ("dontfront", "info")), 1)


class LoaderTests(unittest.TestCase):
    def test_wrong_types_name_the_field_not_the_value(self) -> None:
        bad = {"txs": [{"message_hash": "h", "accounts": [{"key": "SECRETWORD", "writable": "yes"}]}]}
        with self.assertRaises(InputError) as ctx:
            load_bundle(json.dumps(bad), "b.json")
        self.assertEqual(str(ctx.exception), "b.json: txs[0].accounts[0].writable must be true or false")

    def test_bad_kind_lamports_and_shape(self) -> None:
        for txs in ([{"message_hash": "h", "instructions": [{"kind": "burn"}]}],
                    [{"message_hash": "h", "instructions": [{"kind": "other", "lamports": -1}]}],
                    [{"message_hash": ""}], ["x"]):
            with self.assertRaises(InputError):
                load_bundle(json.dumps({"txs": txs}), "b.json")
        with self.assertRaises(InputError):
            load_bundle(json.dumps([]), "b.json")

    def test_tip_list_must_be_text(self) -> None:
        self.assertEqual(load_tips(json.dumps(["a", "b", "a"]), "t.json"), {"a", "b"})
        for data in ({"a": 1}, [1], [""]):
            with self.assertRaises(InputError):
                load_tips(json.dumps(data), "t.json")

    def test_findings_never_repeat_input_values(self) -> None:
        txs = [tx("SECRETHASH"), tx("SECRETHASH"), tip_tx()]
        bundle = load_bundle(json.dumps({"txs": txs}), "b.json")
        self.assertNotIn("SECRETHASH", json.dumps([f._asdict() for f in check_bundle(bundle, set(TIPS))]))


class CliTests(unittest.TestCase):
    def test_clean_sample_exits_0(self) -> None:
        code, out, _ = run(cmd("bundle-clean.json"))
        self.assertEqual(code, 0)
        self.assertTrue(out.endswith("transactions: 3, findings: 0 errors, 1 warnings, 1 infos" + chr(10)))

    def test_bad_sample_exits_1(self) -> None:
        code, out, _ = run(cmd("bundle-bad.json"))
        self.assertEqual(code, 1)
        self.assertIn("txs[1] dontfront error: uses jitodontfront but is not at index 0", out)
        self.assertTrue(out.endswith("transactions: 3, findings: 4 errors, 2 warnings, 1 infos" + chr(10)))

    def test_empty_sample_exits_1(self) -> None:
        code, out, _ = run(cmd("bundle-empty.json"))
        self.assertEqual(code, 1)
        self.assertIn("bundle shape error: the bundle has no transactions", out)

    def test_json_output(self) -> None:
        code, out, _ = run(cmd("bundle-bad.json", "--json"))
        doc = json.loads(out)
        self.assertEqual((code, doc["summary"]), (1, {"errors": 4, "infos": 1, "transactions": 3, "warnings": 2}))
        self.assertEqual(sorted(doc["findings"][0]), ["message", "path", "rule", "severity"])

    def test_usage_errors(self) -> None:
        tips = sample("tips.json")
        for argv in ([], ["--bogus"], [sample("bundle-clean.json")], ["--tip-accounts", tips], [sample("bundle-clean.json"), "--tip-accounts"],
                     cmd("bundle-clean.json", "--json", "--json"), cmd("bundle-clean.json", "extra.json"), ["", "--tip-accounts", tips]):
            code, out, err = run(argv)
            self.assertEqual((code, out, err), (2, "", "error: expected BUNDLE.json --tip-accounts TIPS.json [--json]" + chr(10)))

    def test_unreadable_and_broken_inputs_exit_2(self) -> None:
        code, out, err = run(cmd("missing.json"))
        self.assertEqual((code, out, err), (2, "", "error: missing.json: cannot read the file" + chr(10)))
        code, out, err = run(cmd("bundle-broken.json"))
        self.assertEqual((code, out, err), (2, "", "error: bundle-broken.json: the file is not valid JSON" + chr(10)))
        code, out, err = run([sample("bundle-clean.json"), "--tip-accounts", sample("bundle-clean.json")])
        self.assertEqual((code, out), (2, ""))

    def test_deeply_nested_json_rejected_as_input_error(self) -> None:
        deep_bundle = '{"txs":' + ("[" * 100000) + ("]" * 100000) + "}"
        with self.assertRaises(InputError):
            load_bundle(deep_bundle, "deep.json")
        deep_tips = ("[" * (rules.MAX_JSON_DEPTH + 1)) + ("]" * (rules.MAX_JSON_DEPTH + 1))
        with self.assertRaises(InputError):
            load_tips(deep_tips, "tips.json")
        # Brackets inside quoted strings do not count toward nesting depth.
        quoted = json.dumps({"txs": [tx("[" * (rules.MAX_JSON_DEPTH + 50))]})
        self.assertEqual(len(load_bundle(quoted, "quoted.json")), 1)
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "deep.json")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(deep_bundle)
            code, out, err = run([path, "--tip-accounts", sample("tips.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "error: deep.json: the file is nested too deeply" + chr(10))


if __name__ == "__main__":
    unittest.main()

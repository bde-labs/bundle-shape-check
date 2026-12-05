# bundle-shape-check

Offline lint of a synthetic Solana bundle's size, duplicates, tip, and ordering.

[![Checks](https://github.com/bde-labs/bundle-shape-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/bundle-shape-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing on your own file
uvx --from git+https://github.com/bde-labs/bundle-shape-check bundle-shape-check path/to/bundle.json --tip-accounts path/to/tips.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/bundle-shape-check
bundle-shape-check path/to/bundle.json --tip-accounts path/to/tips.json

# Or clone the repository and run on a bundled sample
git clone https://github.com/bde-labs/bundle-shape-check.git && cd bundle-shape-check
python3 -B -m bundle_shape_check samples/bundle-clean.json --tip-accounts samples/tips.json
```

The bundled sample exits 0:

```
bundle dontfront info: jitodontfront is enforced by the block engine only; it is not a guarantee and the open-source validator does not check it (source: Jito docs, jitodontfront)
txs[2] uncle-exposure warning: the tip is alone in its own transaction with no post checks (source: Jito docs, uncle bandit section; advice, not enforced by the validator)
transactions: 3, findings: 0 errors, 1 warnings, 1 infos
```

An offline lint of a made-up description of a Solana bundle (a group of up to five transactions sent through the Jito block engine). It lists shape mistakes before anything is sent: size, duplicates, the tip, whether the tip account is reached through an address lookup table, whether a tip rides alone in its own transaction, and the `jitodontfront` ordering rule. It reads two JSON files, signs nothing, decodes no transaction and never connects to a network. Python 3.9 or later, standard library only.

A clean result does not make a bundle land, does not protect it and says nothing about whether a tip is enough to win. This tool gives no tip amounts and no strategy advice. All sample data is invented.

## Use

Run from this folder:

    python3 -B -m bundle_shape_check samples/bundle-bad.json --tip-accounts samples/tips.json
    python3 -B -m bundle_shape_check samples/bundle-bad.json --tip-accounts samples/tips.json --json
    bash check

Exit codes: 0 when there is no `error` (warnings and infos alone exit 0), 1 when there is an error, 2 for bad usage or an unreadable, too large (over 1,000,000 bytes), non-UTF-8 or invalid file, or a field of the wrong type. Errors on input name the file and the field, never a value. Findings print paths, counts and lamport totals, never a hash, key or address from the input.

## Input

`BUNDLE.json`: `{"txs": [TX, ...]}` where TX is `{"message_hash", "signers": [...], "accounts": [{"key", "writable", "via_lookup_table"}], "instructions": [{"program", "kind", "lamports", "destination"}], "has_post_checks"}`. `kind` is `sol_transfer` or `other`; `lamports` defaults to 0.

`TIPS.json`: the saved result array of a `getTipAccounts` call, supplied by you. The tool never fetches it and never contains tip addresses. The samples use invented names.

Output: one line per finding, `PATH RULE SEVERITY: message (source: ...)`, where PATH is `bundle` or `txs[N]`, then `transactions: N, findings: E errors, W warnings, I infos`. With `--json` one document with `findings` and `summary`, keys sorted.

## Rules

A tip is any instruction of kind `sol_transfer` whose `destination` is in `TIPS.json`.

- `shape` (error): no transaction (validator `EmptyBatch`); more than 5 (`BundleTooLarge`); two transactions with the same `message_hash` (`DuplicateTransaction`). An empty bundle gets no other checks.
- `tip` (error): no tip; total tip lamports below 1,000 (the documented minimum); a tip account whose entry in that transaction has `via_lookup_table` true.
- `uncle-exposure`: `info` when a tip shares a transaction with other instructions; otherwise `warning` for each tip transaction that holds only tips and has `has_post_checks` false. The docs call this advice about uncle bandit exposure after a skipped slot; the validator does not enforce it.
- `dontfront`, only when an account key starts with `jitodontfront`: `error` for a transaction that uses it but is not at index 0 or not in the unbroken run of such transactions that starts at index 0; `error` for a later transaction in that run that shares no signer with `txs[0]`; `warning` for a writable `jitodontfront` account (read-only is the documented form); and one `info` per bundle saying the protection is enforced by the block engine only and is not a guarantee. Reaching the account through a lookup table is allowed.

## Limits and facts not checked

- The rule list is a dated snapshot of the Jito low-latency transaction send page (its footer said last updated Nov 06, 2026; re-read Dec 1, 2026) and of the validator file `core/src/bundle_stage/bundle_storage.rs` at jito-solana commit 7a60412b, compared with master on Dec 1, 2026. Nothing was re-fetched when this tool was written. Quotes are brief, with attribution; the docs and the validator are vendor documentation and Apache-2.0 source.
- The tip, lookup-table and `jitodontfront` rules are enforced by the closed block engine, not by open source, so this tool cannot confirm them. What the block engine does with a tip below 1,000 lamports was not checked.
- Not covered: decoding or signing transactions, size and compute limits by transaction version, lookup table layout, simulating bundles, bundle status, tip amounts, and any live call.

## Contributing

Bug reports and sanitized fixtures are welcome. Open an [issue](https://github.com/bde-labs/bundle-shape-check/issues) or start a [discussion](https://github.com/bde-labs/bundle-shape-check/discussions). Run `bash check` from the repository root to verify all tests offline.

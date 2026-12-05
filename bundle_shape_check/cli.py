import sys
from typing import List, Optional, Tuple

from . import rules
from .checks import check_bundle
from .loader import base_name, load_bundle, load_tips, read_text
from .model import InputError, counts, render_json, render_text


def parse_args(argv: List[str]) -> Optional[Tuple[str, str, bool]]:
    bundle = ""
    tips = ""
    as_json = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--tip-accounts" and tips == "" and i + 1 < len(argv) and argv[i + 1] != "" and not argv[i + 1].startswith("-"):
            tips = argv[i + 1]
            i += 1
        elif arg == "--json" and not as_json:
            as_json = True
        elif arg == "" or arg.startswith("-") or bundle != "":
            return None
        else:
            bundle = arg
        i += 1
    return (bundle, tips, as_json) if bundle and tips else None


def main(argv: List[str]) -> int:
    parsed = parse_args(argv)
    if parsed is None:
        sys.stderr.write(rules.USAGE + chr(10))
        return 2
    bundle_path, tips_path, as_json = parsed
    try:
        txs = load_bundle(read_text(bundle_path), base_name(bundle_path))
        tips = load_tips(read_text(tips_path), base_name(tips_path))
    except InputError as exc:
        sys.stderr.write("error: %s%s" % (exc, chr(10)))
        return 2
    found = check_bundle(txs, tips)
    sys.stdout.write(render_json(found, len(txs)) if as_json else render_text(found, len(txs)))
    return 1 if counts(found)["error"] else 0


def main_cli() -> int:
    return main(sys.argv[1:])

"""Command line entry point: python -m deposit_monitor verify"""

import argparse
import sys
from datetime import date

from deposit_monitor.config import Settings
from deposit_monitor.evds import EvdsClient, EvdsError
from deposit_monitor.series import CATALOGUE
from deposit_monitor.verify import check_series


def verify() -> int:
    failed = 0
    with EvdsClient(Settings().evds_api_key.get_secret_value()) as client:
        for series in CATALOGUE:
            check = check_series(client, series, date.today())
            latest = f"{check.latest.day}  {check.latest.value:>8.2f}" if check.latest else "-"
            print(f"{'OK  ' if check.ok else 'FAIL'}  {series.code:<22} {latest:<22}", end="")
            print(check.info.name if check.info else "")
            for problem in check.problems:
                print(f"      -> {problem}")
            failed += not check.ok
    print(f"\n{len(CATALOGUE) - failed} of {len(CATALOGUE)} series verified.")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="deposit_monitor")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify", help="check every series code against the EVDS catalogue")
    parser.parse_args()
    try:
        return verify()
    except EvdsError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

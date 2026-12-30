"""Command line entry point.

python -m deposit_monitor verify    check every series code against EVDS
python -m deposit_monitor update    download new data and rebuild the clean tables
python -m deposit_monitor report    print the current situation (no key or internet needed)
python -m deposit_monitor serve     open the dashboard on http://127.0.0.1:8000
"""

import argparse
import sys
from collections import Counter
from contextlib import closing
from datetime import date

import uvicorn

from deposit_monitor import store
from deposit_monitor.analytics import naive_sign_errors, snapshot
from deposit_monitor.config import Settings
from deposit_monitor.evds import EvdsClient, EvdsError
from deposit_monitor.pipeline import update
from deposit_monitor.series import CATALOGUE
from deposit_monitor.signals import current_signals, tr
from deposit_monitor.verify import check_series


def run_verify(client: EvdsClient) -> int:
    failed = 0
    for series in CATALOGUE:
        check = check_series(client, series, date.today())
        latest = f"{check.latest.day}  {check.latest.value:>8.2f}" if check.latest else "-"
        name = check.info.name if check.info else ""
        print(f"{'OK  ' if check.ok else 'FAIL'}  {series.code:<22} {latest:<22}{name}")
        for problem in check.problems:
            print(f"      -> {problem}")
        failed += not check.ok
    print(f"\n{len(CATALOGUE) - failed} of {len(CATALOGUE)} series verified.")
    return 1 if failed else 0


def run_update(client: EvdsClient, full: bool) -> int:
    with closing(store.connect()) as db:
        report = update(db, client, date.today(), full)
        print(f"{'series':<20}{'new':>6}{'revised':>9}{'stored':>8}  period")
        for series in CATALOGUE:
            if series.id in report.failed:
                print(f"{series.id:<20}  FAILED: {report.failed[series.id]}")
                continue
            count, first, last = db.execute(
                "SELECT COUNT(*), MIN(day), MAX(day) FROM observations WHERE series_id = ?",
                (series.id,),
            ).fetchone()
            new, revised = report.new[series.id], report.revised[series.id]
            print(f"{series.id:<20}{new:>6}{revised:>9}{count:>8}  {first} .. {last}")

    totals = Counter((i.severity, i.rule) for i in report.issues)
    print("\nQuality issues:" if totals else "\nNo quality issues.")
    for (severity, rule), count in sorted(totals.items()):
        print(f"  {severity:<8} {rule:<16} {count}")
    errors = [i for i in report.issues if i.severity == "error"]
    for issue in errors[:10]:
        print(f"  -> {issue.series_id} {issue.day}: {issue.detail}")
    return 1 if report.failed or errors else 0


def run_report() -> int:
    with closing(store.connect()) as db:
        now, signals = snapshot(db), current_signals(db)
        wrong, total = naive_sign_errors(db)
    week = now["week"]
    print(f"{week['day']} haftası")
    print(
        f"Politika faizi %{tr(week['policy_rate'])}   AOFM %{tr(week['funding_cost'])}   "
        f"TLREF %{tr(week['tlref'])}   Yıllık TÜFE %{tr(week['inflation'])}\n"
    )
    print(
        f"{'Vade':<13}{'TCMB (bileşik)':>15}{'Basit':>9}"
        f"{'ZK sonrası':>12}{'Fonlama':>10}{'Fark':>8}"
    )
    for b in now["buckets"]:
        cost = b["simple"] if b["usable_cost"] is None else b["usable_cost"]
        print(
            f"{b['label']:<13}{tr(b['published']):>15}{tr(b['simple']):>9}{tr(cost):>12}"
            f"{tr(b['funding']):>10}{tr(cost - b['funding']):>8}"
        )
    print("\nFark eksi ise mevduat, TCMB fonlamasından ucuz.")
    print(f"Ticari kredi - 3 aya kadar mevduat: {tr(now['loan_margin'])} puan (ikisi de bileşik)")
    print("\nSinyaller:")
    for signal in signals:
        print(f"  - {signal.text}")
    print(
        f"\nDönüştürmeden hesaplanan fark, {total} haftanın {wrong} tanesinde ters yönü gösteriyor."
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="deposit_monitor")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify", help="check every series code against the EVDS catalogue")
    updater = commands.add_parser("update", help="download new data and rebuild clean tables")
    updater.add_argument("--full", action="store_true", help="download the whole history again")
    commands.add_parser("report", help="print the current situation")
    server = commands.add_parser("serve", help="run the API and the dashboard")
    server.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    try:
        if args.command == "report":
            return run_report()
        if args.command == "serve":
            # 127.0.0.1 means: reachable from this computer only.
            uvicorn.run("deposit_monitor.api:app", host="127.0.0.1", port=args.port)
            return 0
        with EvdsClient(Settings().evds_api_key.get_secret_value()) as client:
            return run_verify(client) if args.command == "verify" else run_update(client, args.full)
    except (EvdsError, LookupError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

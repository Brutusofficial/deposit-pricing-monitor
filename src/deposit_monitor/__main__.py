"""Command line entry point.

python -m deposit_monitor verify    check every series code against EVDS
python -m deposit_monitor update    download new data and rebuild the clean tables
python -m deposit_monitor report    print the current situation (no key or internet needed)
python -m deposit_monitor serve     open the dashboard on http://127.0.0.1:8000
python -m deposit_monitor note      let the language model write the weekly note, then verify it
python -m deposit_monitor export    build the static demo for GitHub Pages in docs/
python -m deposit_monitor evaluate  measure the verifier; add --model to measure the model too
"""

import argparse
import json
import sys
from collections import Counter
from contextlib import closing
from datetime import date
from pathlib import Path

import uvicorn

from deposit_monitor import evaluation, store
from deposit_monitor.analytics import naive_sign_errors, snapshot, weeks
from deposit_monitor.config import Settings
from deposit_monitor.evds import EvdsClient, EvdsError
from deposit_monitor.export import export
from deposit_monitor.llm import ModelError, from_settings
from deposit_monitor.note import write_note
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


def run_note() -> int:
    model = from_settings(Settings())
    print(f"{model.name} yazıyor, bu birkaç dakika sürebilir...\n")
    with closing(store.connect()) as db:
        made = write_note(db, model)
    for attempt in made:
        print(f"Deneme {attempt.number}: {'YAYIMLANDI' if attempt.ok else 'REDDEDİLDİ'}")
        for line in attempt.note.lines() if attempt.note else [attempt.raw_answer[:500]]:
            print(f"  {line}")
        for problem in attempt.problems:
            print(f"  -> [{problem.rule}] {problem.text}: {problem.detail}")
        print()
    if not made[-1].ok:
        print("Hiçbir deneme doğrulamadan geçmedi, not yayımlanmadı.")
        return 1
    print(f"Nottaki {len(made[-1].matches)} sayının tamamı veriyle eşleşti.")
    return 0


def run_evaluate(with_model: bool, last_weeks: int) -> int:
    with closing(store.connect()) as db:
        history = weeks(db)
    if not history:
        raise LookupError("The database is empty. Run: python -m deposit_monitor update")
    result = {"date": date.today().isoformat(), "verifier": evaluation.test_verifier(history)}
    v = result["verifier"]
    print(f"Doğru not: {v['correct_notes']}, yanlışlıkla reddedilen: {v['refused_by_mistake']}\n")
    print(f"{'Bilerek bozulan not':<28}{'Üretilen':>9}{'Yakalanan':>11}")
    for name, count in v["broken_notes"].items():
        print(f"{name:<28}{count['made']:>9}{count['caught']:>11}")
    path = Path("data/evaluation.json")

    def save() -> None:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    save()
    if with_model:
        model = from_settings(Settings())
        print(f"\n{model.name} son {last_weeks} hafta için not yazıyor:")
        results: list[dict] = []
        for r in evaluation.test_model(model, history, last_weeks):
            results.append(r)
            result["model"] = evaluation.summary(model.name, results)
            save()  # after every week, so an interruption loses nothing
            outcome = "yayımlandı" if r["published"] else "reddedildi"
            tries = len(r["attempts"])
            print(f"  {r['week']}  {outcome}, {tries} deneme, {r['seconds']} sn", flush=True)
        m = result["model"]
        print(f"\nİlk denemede geçen: {m['passed_first_time']} / {m['weeks']}")
        print(f"En fazla üç denemede yayımlanan: {m['published']} / {m['weeks']}")
        problems = Counter(
            p.split(":")[0] for r in results for a in r["attempts"] for p in a["problems"]
        )
        for rule, count in problems.most_common():
            print(f"  {rule}: {count}")
    print(f"\nAyrıntılar: {path}")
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
    commands.add_parser("export", help="build the static demo in docs/")
    commands.add_parser("note", help="write and verify the weekly note")
    evaluate = commands.add_parser("evaluate", help="measure the verifier and the model")
    evaluate.add_argument("--model", action="store_true", help="also run the language model")
    evaluate.add_argument("--weeks", type=int, default=10, help="weeks for the model (default 10)")
    args = parser.parse_args()
    try:
        if args.command == "report":
            return run_report()
        if args.command == "export":
            with closing(store.connect()) as db:
                week = export(db, Path("docs"))
            print(f"docs/ klasörü hazır, veri haftası {week}.")
            return 0
        if args.command == "note":
            return run_note()
        if args.command == "evaluate":
            return run_evaluate(args.model, args.weeks)
        if args.command == "serve":
            # 127.0.0.1 means: reachable from this computer only.
            uvicorn.run("deposit_monitor.api:app", host="127.0.0.1", port=args.port)
            return 0
        with EvdsClient(Settings().evds_api_key.get_secret_value()) as client:
            return run_verify(client) if args.command == "verify" else run_update(client, args.full)
    except (EvdsError, LookupError, ModelError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

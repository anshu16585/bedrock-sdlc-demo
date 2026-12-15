"""Measure the reviewer on labelled diffs: does it catch planted bugs, and does it leave good code alone?"""
import json
import pathlib
import sys

from sdlc import ReviewError, make_client, review

ROOT = pathlib.Path(__file__).parents[1]


def main():
    client, caught, bad, false_blocks, good, errors = make_client(), 0, 0, 0, 0, 0
    for case in json.loads((ROOT / "evals" / "cases.json").read_text()):
        diff = (ROOT / case["diff"]).read_text()
        bad, good = bad + bool(case["expect"]), good + (not case["expect"])
        try:
            verdict, findings = review(client, diff)
        except ReviewError as err:
            errors += 1
            print(f"ERROR {case['diff']}: {err}")
            continue
        blocking = {f["rule"] for f in findings if f["blocks"]}
        ok = case["expect"] in blocking if case["expect"] else verdict == "PASS"
        caught += bool(case["expect"]) and ok
        false_blocks += not case["expect"] and not ok
        print(f"{'ok   ' if ok else 'WRONG'} {case['diff']}: expected {case['expect'] or 'PASS'}, got {sorted(blocking) or 'PASS'}")
    print(f"\nCaught {caught}/{bad} planted problems. Wrongly blocked {false_blocks}/{good} good changes. Errors: {errors}.")
    return int(caught < bad or false_blocks > 0 or errors > 0)


if __name__ == "__main__":
    sys.exit(main())

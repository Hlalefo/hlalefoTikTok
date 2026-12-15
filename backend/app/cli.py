"""CLI:   python -m app.cli doctor | run | import-studio <file> | tiktok-exchange <code> <redirect_uri>"""
import sys

from .db import SessionLocal, init_db


def main(argv: list[str]) -> int:
    init_db()
    cmd = argv[0] if argv else "run"
    if cmd == "doctor":
        from .doctor import run_checks, summary
        with SessionLocal() as db:
            res = run_checks(db)
        icon = {"pass": "PASS", "warn": "WARN", "fail": "FAIL", "skip": "skip"}
        for r in res:
            print(f"[{icon[r['level']]}] {r['label']}" + (f": {r['detail']}" if r["detail"] else ""))
            if r["fix"] and r["level"] in ("warn", "fail"):
                print(f"        fix: {r['fix']}")
        print("\n" + ("Everything configured works." if summary(res)["ok"] else "Fix the FAIL items above, then run again."))
        return 0 if summary(res)["ok"] else 2
    if cmd == "run":
        from .pipeline import run_pipeline
        rid = run_pipeline("cli")
        print("another run is already in progress" if rid is None else f"run {rid} finished")
        return 0
    if cmd == "import-studio" and len(argv) > 1:
        from .sources.studio_csv import import_studio_file
        with SessionLocal() as db, open(argv[1], "rb") as fh:
            print(import_studio_file(db, fh.read(), argv[1].split("/")[-1]))
        return 0
    if cmd == "tiktok-exchange" and len(argv) > 2:
        from .sources.tiktok_official import exchange_code
        with SessionLocal() as db:
            print(exchange_code(db, argv[1], argv[2]))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""INDIQ command-line interface.

  python -m app.cli ingest geoboundaries
  python -m app.cli bootstrap            # all public sources, in dependency order
  python -m app.cli insights             # regenerate rule-based insights
  python -m app.cli create-api-key NAME  # prints a new admin key once
  python -m app.cli sources              # list adapters and availability
  python -m app.cli import-articles      # import JSON articles from app/content/articles into the database
"""

import argparse
import json
import sys

from app.core.config import get_settings
from app.core.logging import configure_logging


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="indiq")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_ing = sub.add_parser("ingest", help="run one adapter now")
    p_ing.add_argument("adapter")
    p_ing.add_argument("--param", action="append", default=[], help="key=value adapter parameter")
    p_ing.add_argument("--force", action="store_true", help="write a new version even if the source is unchanged")
    sub.add_parser("bootstrap", help="ingest every public source in order")
    sub.add_parser("insights", help="regenerate insights")
    sub.add_parser("sources", help="list adapters")
    p_cat = sub.add_parser("sync-catalogue", help="write adapters' source, dataset and indicator metadata (e.g. licences) without ingesting")
    p_cat.add_argument("adapter", nargs="+", help="adapter ids, as listed by `sources`")
    p_key = sub.add_parser("create-api-key", help="create an admin API key")
    p_key.add_argument("name")
    p_imp = sub.add_parser("import-articles", help="import JSON article files into the database")
    p_imp.add_argument("--dir", default=None)
    args = parser.parse_args(argv)

    configure_logging(get_settings().log_level, json=False)
    from ingestion.jobs.runner import create_job, run_job
    from ingestion.registry import BOOTSTRAP_ORDER, all_adapters

    if args.cmd == "ingest":
        params = dict(p.split("=", 1) for p in args.param)
        if args.force:
            params["force"] = True
        job_id = create_job(args.adapter, "cli", params)
        status = run_job(job_id)
        print(json.dumps({"job_id": job_id, "status": status}))
        return 0 if status in {"succeeded", "skipped"} else 1
    if args.cmd == "bootstrap":
        failed = 0
        for adapter in BOOTSTRAP_ORDER:
            status = run_job(create_job(adapter, "cli"))
            print(f"{adapter:24s} {status}")
            failed += status == "failed"
        return 1 if failed else 0
    if args.cmd == "insights":
        from app.core.db import session_scope
        from app.services.insights import regenerate_insights

        with session_scope() as db:
            print(f"{regenerate_insights(db)} insights generated")
        return 0
    if args.cmd == "sync-catalogue":
        from app.core.cache import get_cache
        from app.core.db import session_scope
        from ingestion.registry import get_adapter

        adapters = [get_adapter(a) for a in args.adapter]
        with session_scope() as db:
            for adapter in adapters:
                adapter.ensure_catalogue(db)
                print(f"synced   {adapter.id}")
        get_cache().invalidate_prefix("cp:")  # dataset pages, JSON-LD and API responses show the new metadata at once
        return 0
    if args.cmd == "import-articles":
        from pathlib import Path

        from app.core.db import session_scope
        from app.services.articles import import_files

        with session_scope() as db:
            for slug, what in import_files(db, Path(args.dir) if args.dir else None):
                print(f"{what:8s} {slug}")
        return 0
    if args.cmd == "sources":
        settings = get_settings()
        for a in all_adapters():
            status, detail = a.availability(settings)
            print(f"{a.id:24s} {status:18s} {detail or ''}")
        return 0
    if args.cmd == "create-api-key":
        from app.core.db import session_scope
        from app.core.security import generate_key
        from app.models import ApiKey

        raw, prefix, digest = generate_key()
        with session_scope() as db:
            db.add(ApiKey(name=args.name, prefix=prefix, key_hash=digest, scopes=["admin"]))
        print(f"Created admin key '{args.name}'. Store it now; it is not shown again:\n{raw}")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())

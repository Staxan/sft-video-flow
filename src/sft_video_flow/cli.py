from __future__ import annotations

import argparse
import sys

import uvicorn

from . import __version__
from .config import AppConfig
from .db import Database, seed_demo
from .repository import Repository


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sft-video-flow")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")

    serve = sub.add_parser("serve", help="Запустить локальный веб-интерфейс.")
    serve.add_argument("--host", default=None)
    serve.add_argument("--port", type=int, default=None)
    serve.add_argument("--demo", action="store_true")

    sub.add_parser("doctor", help="Проверить каталоги и базу.")
    sub.add_parser("seed-demo", help="Добавить демонстрационные ссылки.")

    imp = sub.add_parser("import", help="Добавить ссылку в очередь.")
    imp.add_argument("url")
    imp.add_argument("--title")
    imp.add_argument("--category", default="Без категории")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = AppConfig.load()
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.initialize()
    repo = Repository(db)

    if args.command == "serve":
        if args.demo:
            seed_demo(db)
        host = args.host or cfg.host
        port = args.port or cfg.port
        uvicorn.run("sft_video_flow.app:app", host=host, port=port, reload=False)
        return 0

    if args.command == "doctor":
        print(f"version: {__version__}")
        print(f"data: {cfg.data_dir}")
        print(f"database: {cfg.db_path}")
        print(f"candidates: {db.count_candidates()}")
        print("status: ok")
        return 0

    if args.command == "seed-demo":
        count = seed_demo(db)
        print(f"seeded: {count}")
        return 0

    if args.command == "import":
        item = repo.create_candidate(args.url, title=args.title, category=args.category)
        print(item["canonical_url"])
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
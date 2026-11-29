from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from aiohttp import web

from .server import create_app, lan_addresses


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="deskdash", description="Desk dashboard agent")
    parser.add_argument("-c", "--config", default=str(Path.home() / ".config" / "deskdash" / "config.yaml"),
                        help="path to config.yaml (default: %(default)s)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)

    if not Path(args.config).expanduser().exists():
        sys.exit(f"config not found: {args.config}\n"
                 f"copy agent/config.example.yaml there or pass --config")

    app, dashboard = create_app(args.config)
    cfg = dashboard.config
    for ip in lan_addresses():
        print(f"\n  Enter this in the phone app:  {ip}:{cfg.port}\n")
    web.run_app(app, host=cfg.host, port=cfg.port, print=None)


if __name__ == "__main__":
    main()

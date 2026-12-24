#!/usr/bin/env python3
"""Create a consistent SQLite backup using the online backup API."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="备份 ReimburseGuard SQLite 数据库")
    parser.add_argument("--db", default="data/app.db", help="源数据库路径")
    parser.add_argument("--out-dir", default="data/backups", help="备份目录")
    args = parser.parse_args()
    source = Path(args.db)
    if not source.exists():
        raise SystemExit(f"数据库不存在：{source}")
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = out_dir / f"{source.stem}-{stamp}.db"
    with sqlite3.connect(source) as src, sqlite3.connect(target) as dst:
        src.backup(dst)
    print(f"backup written: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Load a wikilink parquet file into the Page model.

Expects columns: page_id_from, page_title_from, page_id_to, page_title_to
(the schema produced by scripts/to_parquet.py from data/wikilink.csv).

Writes into the same db.sqlite3 that Django serves reads from (whatever
settings.DATABASES['default'] points at) via bulk_create + ignore_conflicts,
so it appends on top of whatever's already there and is safe to re-run.

This is a one-time bulk load for a read-only dataset, so it:
  - enables WAL mode for better read/write coexistence,
  - streams the parquet file in a single pass, batch by batch, instead of
    loading it whole or reading it twice,
  - per batch, writes that batch's pages first (deduplicated within the
    batch, bulk_create + ignore_conflicts) then that batch's link edges
    directly into the M2M through table (bypassing the M2M manager, which
    would be far too slow row-by-row at this scale) - pages-before-links
    ordering is required because Django enables SQLite's foreign_keys
    enforcement by default,
  - runs ANALYZE at the end so the query planner has fresh statistics.
"""

import time
from pathlib import Path

import pyarrow.parquet as pq
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from finder.models import Page

DEFAULT_PATH = settings.BASE_DIR / "data" / "wikilink.parquet"
DEFAULT_BATCH_SIZE = 50_000


class Command(BaseCommand):
    help = "Load a wikilink parquet file into the Page model."

    def add_arguments(self, parser):
        parser.add_argument(
            "--path",
            default=str(DEFAULT_PATH),
            help="Path to the wikilink parquet file.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=DEFAULT_BATCH_SIZE,
            help="Number of parquet rows to read and insert per batch.",
        )

    def handle(self, *args, **options):
        path = Path(options["path"])
        if not path.exists():
            raise CommandError(f"Parquet file not found: {path}")
        batch_size = options["batch_size"]

        with connection.cursor() as cursor:
            cursor.execute("PRAGMA journal_mode=WAL;")

        self._load(path, batch_size)

        self.stdout.write("Running ANALYZE...")
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE;")

        self.stdout.write(self.style.SUCCESS("Done."))

    def _load(self, path, batch_size):
        self.stdout.write("Loading pages and links...")
        t0 = time.monotonic()
        Through = Page.links.through
        pf = pq.ParquetFile(path)
        rows = 0
        with transaction.atomic():
            for batch in pf.iter_batches(
                batch_size=batch_size,
                columns=["page_id_from", "page_title_from", "page_id_to", "page_title_to"],
            ):
                d = batch.to_pydict()
                from_ids, from_titles = d["page_id_from"], d["page_title_from"]
                to_ids, to_titles = d["page_id_to"], d["page_title_to"]

                # Dedup within this batch only - cross-batch dupes are cheap
                # to let SQLite's ignore_conflicts handle instead of holding
                # a global id->title map in memory for the whole file.
                page_map = {}  # page_id -> page_title, first title seen wins
                for pid, title in zip(from_ids, from_titles):
                    page_map.setdefault(pid, title)
                for pid, title in zip(to_ids, to_titles):
                    page_map.setdefault(pid, title)

                Page.objects.bulk_create(
                    [Page(page_id=pid, page_title=title) for pid, title in page_map.items()],
                    ignore_conflicts=True,
                )
                Through.objects.bulk_create(
                    [Through(from_page_id=f, to_page_id=t) for f, t in zip(from_ids, to_ids)],
                    ignore_conflicts=True,
                )

                rows += len(from_ids)
                self.stdout.write(f"  {rows:,} rows processed", ending="\r")

        self.stdout.write(f"\n  loaded {rows:,} rows in {time.monotonic() - t0:.1f}s")

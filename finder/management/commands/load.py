"""Load a wikilink parquet file into the Page model.

Expects columns: page_id_from, page_title_from, page_id_to, page_title_to
(the schema produced by scripts/to_parquet.py from data/wikilink.csv).

This is a one-time bulk load for a read-only dataset, so it:
  - enables WAL mode for better read/write coexistence,
  - streams the parquet file in batches instead of loading it whole,
  - loads pages first (deduplicated, bulk_create + ignore_conflicts),
    then loads link edges directly into the M2M through table
    (bypassing the M2M manager, which would be far too slow row-by-row
    at this scale),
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
            # Memory-map the db file so hot pages are served at RAM speed.
            # Unlike an explicit :memory: copy, mmap'd pages are reclaimable
            # by the OS under memory pressure instead of risking OOM/swap
            # thrashing, so this is safe to set generously.
            cursor.execute("PRAGMA mmap_size = 17179869184;")  # 16GiB

        pages = self._load_pages(path, batch_size)
        self._load_links(path, batch_size)
        del pages

        self.stdout.write("Running ANALYZE...")
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE;")

        self.stdout.write(self.style.SUCCESS("Done."))

    def _load_pages(self, path, batch_size):
        self.stdout.write("Pass 1/2: collecting unique pages...")
        t0 = time.monotonic()
        pages = {}  # page_id -> page_title, first title seen wins
        pf = pq.ParquetFile(path)
        for batch in pf.iter_batches(
            batch_size=batch_size,
            columns=["page_id_from", "page_title_from", "page_id_to", "page_title_to"],
        ):
            d = batch.to_pydict()
            for pid, title in zip(d["page_id_from"], d["page_title_from"]):
                if pid not in pages:
                    pages[pid] = title
            for pid, title in zip(d["page_id_to"], d["page_title_to"]):
                if pid not in pages:
                    pages[pid] = title
        self.stdout.write(
            f"  found {len(pages):,} unique pages in {time.monotonic() - t0:.1f}s"
        )

        self.stdout.write("  writing pages to db...")
        t0 = time.monotonic()
        items = list(pages.items())
        with transaction.atomic():
            for i in range(0, len(items), batch_size):
                chunk = items[i : i + batch_size]
                Page.objects.bulk_create(
                    [Page(page_id=pid, page_title=title) for pid, title in chunk],
                    ignore_conflicts=True,
                )
        self.stdout.write(f"  wrote pages in {time.monotonic() - t0:.1f}s")
        return pages

    def _load_links(self, path, batch_size):
        self.stdout.write("Pass 2/2: loading links...")
        t0 = time.monotonic()
        Through = Page.links.through
        pf = pq.ParquetFile(path)
        with transaction.atomic():
            for batch in pf.iter_batches(
                batch_size=batch_size,
                columns=["page_id_from", "page_id_to"],
            ):
                d = batch.to_pydict()
                links = [
                    Through(from_page_id=f, to_page_id=t)
                    for f, t in zip(d["page_id_from"], d["page_id_to"])
                ]
                Through.objects.bulk_create(links, ignore_conflicts=True)
        self.stdout.write(f"  loaded links in {time.monotonic() - t0:.1f}s")

from pathlib import Path
import subprocess
import sys
from contextlib import closing
from zipfile import BadZipFile

import psycopg
import yaml

from catalog.refresh import refresh_catalog
from indexing.bailian import BailianConfig, BailianEmbedding, smoke_test
from indexing.publication import build_indexes, verify_published_indexes
from ingestion.database import bootstrap, prepare_local_credentials, start_postgres, verify
from ingestion.olist import load
from ingestion.reference import verify_reference_results
from settings import OfflineSettings


# Edit these defaults before running this project.
PROJECT_DIR = Path(__file__).resolve().parent
CATALOG_DIR = PROJECT_DIR.parent / "data" / "catalog"
PRIVATE_CATALOG_DIR = PROJECT_DIR / "data" / "catalog"
CATALOG_POLICY_PATH = PROJECT_DIR / "config" / "catalog-policy.yaml"
BUSINESS_METADATA_PATH = PROJECT_DIR / "config" / "business.yaml"
ARCHIVE_PATH = PROJECT_DIR / "data" / "raw" / "olist-v2.zip"
REPORT_PATH = PROJECT_DIR / "data" / "reports" / "olist-ingestion.json"
REFERENCE_REPORT_PATH = PROJECT_DIR / "data" / "reports" / "olist-reference-results.json"
POSTGRES_PORT = 15432
PREPARE_DATA = False
START_POSTGRES = True
REFRESH_CATALOG = True
BUILD_INDEXES = True
VERIFY_RETRIEVAL = True
RETRIEVAL_CHECKS = {
    "sales": ("Monthly delivered item sales in BRL excluding freight", "analytics.sales_items"),
    "delivery": ("Seller late delivery rate by seller and eligible orders", "analytics.seller_delivery_orders"),
}


ERROR_TYPES = (
    ValueError, OSError, ImportError, RuntimeError, BadZipFile,
    subprocess.CalledProcessError, KeyError, TypeError, yaml.YAMLError,
)


def prepare_ingestion() -> None:
    if not PREPARE_DATA:
        return
    if not ARCHIVE_PATH.is_file():
        raise FileNotFoundError(f"Download the Olist version 2 archive to {ARCHIVE_PATH}")

    database = prepare_local_credentials(PROJECT_DIR, PROJECT_DIR.parent / "online", POSTGRES_PORT)
    if START_POSTGRES:
        start_postgres(database, PROJECT_DIR)
    bootstrap(database, PROJECT_DIR / "migrations" / "001_olist.sql")
    load(ARCHIVE_PATH, database.dsns["olist_loader"], REPORT_PATH)
    verify(database)
    verify_reference_results(database, REFERENCE_REPORT_PATH)


def refresh_catalog_stage(settings: OfflineSettings) -> None:
    if not REFRESH_CATALOG:
        return

    summary = refresh_catalog(
        settings.catalog_dsn,
        CATALOG_POLICY_PATH,
        BUSINESS_METADATA_PATH,
        PRIVATE_CATALOG_DIR,
        CATALOG_DIR,
    )
    print(f"Prepared catalog version: {summary['catalog_version']}")
    print(f"Inspected {summary['objects']} objects and {summary['relationships']} relationships.")
    for profile, objects in summary["eligible_objects"].items():
        print(f"{profile}: {', '.join(objects) or 'no eligible objects'}")
    print(f"Catalog diagnostics: {len(summary['diagnostics'])}")
    print(f"Prepared catalog pointer: {CATALOG_DIR / 'prepared.json'}")


def build_indexes_stage(settings: OfflineSettings) -> None:
    if not BUILD_INDEXES:
        return

    config = BailianConfig.from_settings(settings)
    with closing(BailianEmbedding(config)) as embedding:
        smoke_test(embedding)
        print(f"Bailian smoke test passed: {config.model}, {config.dimensions} dimensions.")
        published = build_indexes(settings.catalog_dsn, CATALOG_DIR, config, embedding)
        print(f"{'Reused' if published['reused'] else 'Published'} indexed catalog: {published['catalog_version']}")
        for profile, details in published["profiles"].items():
            print(f"{profile}: {details['object_count']} objects, {details['document_count']} documents.")

        checks = verify_published_indexes(
            CATALOG_DIR,
            config,
            embedding,
            queries=RETRIEVAL_CHECKS if VERIFY_RETRIEVAL else None,
        )
        for profile, result in checks["profiles"].items():
            if "retrieved_objects" in result:
                print(f"{profile} retrieval check: {', '.join(result['retrieved_objects'])}")
        print(f"Reported Bailian tokens for this run: {embedding.token_usage}")
        print(f"Active catalog pointer: {CATALOG_DIR / 'active.json'}")


def print_status(settings: OfflineSettings) -> None:
    print("Offline project - settings")
    print(f"Catalog directory: {CATALOG_DIR}")
    print(f"Refresh catalog: {REFRESH_CATALOG}")
    print(f"Build indexes: {BUILD_INDEXES}")
    print(f"Ingestion credentials: {'configured' if settings.ingestion_dsn else 'pending'}")
    print(f"Catalog credentials: {'configured' if settings.catalog_dsn else 'pending'}")
    print(f"Bailian API key: {'configured' if settings.bailian_api_key else 'pending'}")
    print(f"Embedding endpoint: {'configured' if settings.bailian_base_url else 'pending'}")
    print(f"Embedding model: {settings.embedding_model} ({settings.embedding_dimensions} dimensions)")
    if BUILD_INDEXES:
        print("The offline indexed catalog is ready for online grounding.")


def main() -> int:
    """Prepare local data and build the offline catalog and retrieval index."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")

    try:
        prepare_ingestion()
        settings = OfflineSettings.from_environment()
        refresh_catalog_stage(settings)
        build_indexes_stage(settings)
    except ERROR_TYPES as exc:
        print(f"Offline preparation error: {exc}")
        return 1
    except psycopg.Error as exc:
        print(f"PostgreSQL preparation failed ({type(exc).__name__}): {exc.diag.message_primary or 'check the local database connection'}")
        return 1

    print_status(settings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

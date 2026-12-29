"""
Batman Student — Central Filesystem Path Configuration.

Governed by ADR-001 Desktop First and ADR-004 Data Governance.
"""

import os
from pathlib import Path


# Project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]


# Environment selection
APP_ENV = os.getenv("APP_ENV", "PRODUCTION").strip().upper()

if APP_ENV not in {"DEV", "PRODUCTION"}:
    raise ValueError(
        f"Invalid APP_ENV '{APP_ENV}'. Expected DEV or PRODUCTION."
    )


# Environment root
ENV_ROOT = (
    PROJECT_ROOT / "dev"
    if APP_ENV == "DEV"
    else PROJECT_ROOT
)


# Environment-specific roots
DATA_DIR = ENV_ROOT / "data"
VECTOR_DB_DIR = ENV_ROOT / "vector_db"

SECRETS_DIR = ENV_ROOT / "secrets"
SUPABASE_CONFIG_FILE = SECRETS_DIR / "supabase.json"

CONFIG_DIR = (
    ENV_ROOT / "config"
    if APP_ENV == "DEV"
    else PROJECT_ROOT / "config"
)
TAXONOMY_FILE = CONFIG_DIR / "taxonomy.json"

# Storage configuration: preserve the legacy Production location.
# Dev and future Test environments use their environment-level config folder.
STORAGE_CONFIG_FILE = (
    ENV_ROOT / "config" / "storage.json"
    if APP_ENV == "DEV"
    else PROJECT_ROOT / "src" / "config" / "storage.json"
)

# Shared project documentation
DOCS_DIR = PROJECT_ROOT / "docs"


# Existing Production-compatible textbook paths.
# Education Type taxonomy paths will be introduced separately.
TEXTBOOK_DIR = (
    DATA_DIR / "Board" / "icse" / "class10" / "physics" / "textbook"
)
SOURCE_DIR = TEXTBOOK_DIR / "source"
STAGING_DIR = TEXTBOOK_DIR / "staging"
GENERATED_DIR = TEXTBOOK_DIR / "generated"
ARCHIVE_DIR = TEXTBOOK_DIR / "archive"


# Student data
STUDENTS_DIR = DATA_DIR / "students"


# Governance
GOVERNANCE_DIR = (
    DATA_DIR / "governance" / "ICSE" / "class10" / "physics"
)


# Reports
REPORTS_DIR = (
    DATA_DIR / "Board" / "icse" / "class10" / "physics" / "reports"
)


# Learning resources
NOTES_DIR = (
    DATA_DIR / "Board" / "icse" / "class10" / "physics" / "notes"
)

# Backward-compatible learning resource paths
PYQ_DIR = DATA_DIR / "Board" / "icse" / "class10" / "physics" / "pyq"
QUESTION_BANK_DIR = DATA_DIR / "Board" / "icse" / "class10" / "physics" / "question_bank"
REFERENCES_DIR = DATA_DIR / "Board" / "icse" / "class10" / "physics" / "references"

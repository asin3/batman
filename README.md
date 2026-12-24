# Batman Student

Educational intelligence platform built by Selten Technologies.

## Overview

Batman Student is an AI-powered learning platform for ICSE Class 10 students. It provides tutoring, quizzes, progress tracking, and intelligent conversation across Physics, Chemistry, Biology, and Maths.

## Quick Start

```bash
# Activate virtual environment
source .venv/bin/activate

# Launch the application
streamlit run src/ui/app.py
```

## Architecture

Batman Student follows a **Desktop-First**, **Local-First** architecture (see [ADR-001](docs/architecture/ADR-001-Desktop-First.md)).

| Layer | Technology |
|-------|-----------|
| UI | Streamlit (branded as DRONA) |
| Auth | Google OAuth (streamlit-oauth) |
| LLM | OpenAI, Claude, Gemini, DeepSeek, Local (via provider router) |
| Vector DB | ChromaDB |
| Embeddings | sentence-transformers |
| Storage | Supabase (configurable to local JSON) |
| OCR | pdf2image + pytesseract, Docling |

## Key Modules

| Module | Path | Purpose |
|--------|------|---------|
| DRONA UI | `src/ui/app.py` | Main application entry point |
| Core Engine | `src/batman_engine.py` | Intent routing, skill dispatch, conversation |
| Understanding | `src/understanding/` | Intent detection, entity extraction, confidence |
| Retrieval | `src/retrieval/` | Semantic search, vector retrieval |
| Quiz | `src/quiz/` | MCQ generation, quiz management |
| Governance | `src/governance/` | Progress tracking, topic detection, analytics |
| Platform | `src/platform/` | Auth, storage, services, DOX documents |
| Ingestion | `src/ingestion/` | OCR pipeline, chunking, vector build |
| Batman DD | `src/batman_dd/` | Progress, scheduling, notes (integrated into DRONA) |

## Engineering Standards

Engineering governance, standards, and methodology are owned by the **HULK Engineering Platform** repository:

- Repository: `github.com:asin3/hulk.git`
- Standards: HCA Playbook, CPS lifecycle, ADR framework
- Templates: CPS, UAT, implementation reports

Batman Student follows the HCA engineering lifecycle for all changes.

## Documentation

- [Architecture Decisions](docs/architecture/)
- [Roadmap](docs/roadmap/ROADMAP.md)
- [Backlog](docs/roadmap/BACKLOG.md)
- [MVP Scope](docs/roadmap/MVP.md)
- [Known Limitations](docs/roadmap/KNOWN_LIMITATIONS.md)
- [Constitution](docs/governance/BATMAN-CONSTITUTION.md)

## Principles

- Python decides first. LLMs assist.
- Knowledge is local. Student data is local.
- Simple before complex.
- Architecture before implementation.
- One source of truth.

# Batman — Project Context & Source of Truth

> **What this file is:** the first document any Batman human or agent should read.
> It is the master **orientation layer** for the project — what Batman is, where it
> stands today, and where to find deeper authority. It is built from the **live
> repository** (constitution, ADRs, roadmap, backlog, documentation, and actual
> source code). **Actual repository state wins over historical handoffs or assumptions.**

> **What this file is not:** it does **not** replace the Constitution, ADRs, CPS,
> Backlog, Roadmap, or detailed technical specifications. Those remain authoritative
> for their subjects. This file points at them.

---

## 1. What is Batman?

**Batman (Batman Student)** is an **educational intelligence platform** built by
**Selten Technologies**. It is an AI-powered learning system for **ICSE Class 10**
students that provides tutoring, quizzes, progress tracking, and intelligent
conversation.

Batman is **not** a generic chatbot and **not** a simple RAG tutor. It is an
educational operating system.

**Long-term vision** — Batman acts as **Tutor + Coach + Mentor + Learning Companion**:

```text
UNDERSTAND THE STUDENT
        ↓
UNDERSTAND WHAT THE STUDENT KNOWS
        ↓
UNDERSTAND WHAT THE STUDENT NEEDS
        ↓
DECIDE THE NEXT BEST LEARNING ACTION
        ↓
LEARN FROM THE RESULT
```

The long-term Selten moat is **Decision Intelligence** ("what is the next best
learning action for this student?"), not commodity infrastructure.

---

## 2. Current Product 1.0 scope

- **Board / Class:** ICSE Class 10.
- **Subjects:** Physics is the primary working subject (MVP). Biology, Chemistry,
  and Maths subject folders are scaffolded in the repository.
- **Modes:** Learn Mode, Super Chat, and Quiz.
- **Knowledge sources:** Textbook, Notes, PYQs (Previous Year Questions), and
  Question Bank.
- **UI:** Streamlit, branded **DRONA**.
- **Auth:** Google OAuth (single local user; admin approval via `profile.json`).
- **Deployment:** Desktop-first, local-first, single-user.

**Explicitly out of scope for Product 1.0** (deferred, not removed): multiple
boards (CBSE/State), cloud synchronization, web/mobile clients, teacher dashboard,
and parent dashboard.

---

## 3. Current architecture

Batman follows a **Desktop-First, Local-First** architecture (ADR-001), refined into
a **Hybrid Educational Intelligence Architecture** (ADR-012) with three layers:

```text
FREE / OPEN-SOURCE FOUNDATION
        ↓
BATMAN INTELLIGENCE
        ↓
SELTEN PRODUCT IP
```

Current technology stack (from the live repository):

| Layer | Technology |
|-------|-----------|
| UI | Streamlit 1.58.0, branded DRONA (`src/ui/app.py`) |
| Auth | Google OAuth (`streamlit-oauth`, `src/platform/auth/`) |
| LLM | Provider router → OpenAI, Gemini, DeepSeek (Claude/Local files exist but are empty) |
| Vector DB | ChromaDB |
| Embeddings | sentence-transformers, `all-MiniLM-L6-v2` |
| Document parsing | Docling (also pdf2image + pytesseract for OCR history) |
| Storage | Supabase (configurable to local JSON) |
| Runtime | Python 3.12, local/desktop |

Execution flow (actual): `src/ui/app.py` (DRONA) → `src.batman_engine.ask_batman()`
→ intent classification / behavior skill selection → retrieval → provider router →
response. The older `src/student_tutor.py` remains the legacy CLI entry point.

---

## 4. Major engines / components and responsibilities

All paths are relative to the repository root (`/media/amit/Phoebus/batman_student`).

| Engine / Component | Path | Responsibility |
|--------------------|------|----------------|
| DRONA UI | `src/ui/app.py`, `src/ui/components.py` | Streamlit application entry point, chat + page rendering |
| Core Engine | `src/batman_engine.py` (`ask_batman`) | Main request pipeline: intent → skill → retrieval → LLM → response |
| Legacy CLI | `src/student_tutor.py` | Older console entry point (still coordinates a lot of traffic logic) |
| Understanding | `src/understanding/` | Intent detection, entity extraction, confidence, clarification, conversation state, learning, topic-context resolution |
| Retrieval | `src/retrieval/` | Validated `retrieve()` API, validation, vector retrieval, Chroma search, routing |
| Behavior | `src/behavior/` | Skill selection and teaching behavior (concept teacher, homework guide, study coach, solved example) |
| Quiz | `src/quiz/` | MCQ generation, quiz lifecycle, quiz request parsing |
| Knowledge / Ingestion | `src/ingestion/`, `src/knowledge/`, `src/embedding/` | Docling extraction, chunk building, pipeline runner, knowledge assets, embedding/vector build |
| Governance | `src/governance/` | Topic normalization, topic maps, progress tracking, learning state, adaptive revision, strong/weak topic detection |
| Conversation | `src/conversation/` | Conversation history, pending-action management |
| Orchestration | `src/orchestration/` | Intended future homes for tutor/quiz routing (not yet fully wired) |
| Platform | `src/platform/` | Auth, storage, services/repositories, DOX documents, users, providers |
| Batman DD | `src/batman_dd/` | Progress, scheduling, debrief, and notes pages |
| LLM providers | `src/llm/` | Provider router + OpenAI / Gemini / DeepSeek providers |

---

## 5. Frozen / important architectural decisions

Accepted ADRs live in `docs/architecture/`.

| Decision | Status |
|----------|--------|
| ADR-001 — Desktop First | **Accepted, frozen for Product 1.0** |
| ADR-004 — Data Governance & Folder Ownership | **Accepted, frozen for Product 1.0** |
| ADR-005 / ADR-006 — Batman Understanding Engine | **Accepted, frozen for Product 1.0** |
| ADR-007 — Knowledge Ingestion Lifecycle | **Accepted, frozen for Product 1.0** |
| ADR-008 — Knowledge Artifact Structure | Knowledge artifact layout (v2) |
| ADR-009 — Semantic Chunking Strategy | Accepted (principle) |
| ADR-010 — Embedding Strategy | **Proposed (NOT frozen)** — `bge-m3` is the stated front-runner |
| ADR-011 — Knowledge Asset Contract v1.0 | **FROZEN** |
| ADR-012 — Hybrid Educational Intelligence Architecture | **Accepted, frozen for Product 1.0** |
| BCP-005 — Extraction Contract (in Constitution) | **Frozen** |

The **Batman Constitution** (`docs/governance/BATMAN-CONSTITUTION.md`) is the
highest authority for principles. All accepted/frozen ADRs must be followed.

---

## 6. Current implementation status

Approximate capability status (from the project context handoff, cross-checked
against the actual repository):

| Capability | Approx. status |
|------------|----------------|
| Document Intelligence | ~80% |
| Knowledge Engine | ~75% |
| Understanding Intelligence | ~55% |
| Workflow / Conversation Intelligence | ~20% |
| Student Intelligence | ~30% |
| Assessment Intelligence | ~10% |
| Adaptive Teaching Intelligence | ~10% |
| Batman Decision Intelligence | ~5% |

Verified repository facts:

- `retrieve(question, top_k)` API exists in `src/retrieval/retrieval_engine.py`.
- Understanding modules exist in `src/understanding/` but are not yet cleanly
  orchestrated end-to-end.
- DRONA UI workspace was unified (CPS-002) and Google auth was unified (CPS-001).
- Platform `student_repository.py` and `user_repository.py` are implemented;
  `progress_repository.py`, `history_repository.py`, `schedule_repository.py`,
  and `learning_state_repository.py` are **empty stubs (not yet implemented)**.
- Provider router wires **OpenAI, Gemini, DeepSeek**; `claude_provider.py` and
  `local_provider.py` exist but are **empty (not yet implemented)**.


### 6.1 M1–M6 ingestion and retrieval validation

The M1–M6 validation report is recorded in `docs/validations/M1-M6-Ingestion-Retrieval-Validation-Report.md`. Overall outcome: **PARTIAL PASS**.

- M1–M4: ingestion stages implemented.
- M5: targeted DOC000098 RapidOCR ingestion pilot **PASS** (19 pages; 57 chunks generated and indexed; 0 failures/skips). Existing ChromaDB records were preserved.
- M6: retrieval verification **PARTIAL PASS**. Runtime/database alignment, retrieval execution, and source attribution were verified; semantic relevance, ranking, mathematical content integrity, and irrelevant-result rejection remain unresolved.
- Full UI-to-intent-classifier-to-LLM answer flow was not tested.

Open M6 findings: M6-01 weak semantic relevance; M6-02 weak ranking; M6-03 OCR damage in mathematical content; M6-04 weak worked-example retrieval; M6-05 weak application-question retrieval; M6-06 no demonstrated irrelevant-result rejection; M6-07 top-K coverage unassessed; M6-08 weak DOC000097 cross-document test; M6-09 full UI-to-LLM runtime not tested. See `docs/roadmap/KNOWN_LIMITATIONS.md` for the tracked limitation register.

This validation does not establish completion of BKL-004 / CPS-006.3 Knowledge Linking, which remains separately tracked in the engineering backlog.
---

## 7. Known architectural gaps / problems

1. **Workflow orchestration hole** — `student_tutor.py` / the core engine still
   coordinates too much traffic; multi-turn state transitions are fragile.
2. **Topic-context resolution bug** — e.g. after "What is neuron?", a follow-up
   "quick quiz 2 easy" parsed the quiz topic as "Quick" and retrieved wrong content.
3. **Understanding assets may be disconnected** — understanding modules exist but
   may be bypassed or partially integrated in the live request path.
4. **Legacy retrieval path** — `vector_retriever.retrieve_context()` historically
   coexisted with the validated `retrieval_engine.retrieve()` API; a parallel path
   should not survive, but it must be dependency-checked before retirement.
5. **`src/platform` namespace collision** — shadows Python's stdlib `platform`
   module; run with `python -m src...` rather than `python src/...`. Do not rename
   without an import/dependency analysis.
6. **Incomplete platform repository layer** — several repository files are empty
   stubs (see §6).
7. **Intermittent Gemini provider errors** — provider failure must not destroy
   deterministic workflow state.
8. **Incomplete behavior/orchestration stubs** — e.g. `behavior/quiz_master.py` is
   empty; `src/orchestration/` routers are "future homes", not yet integrated.
9. **Local LLM provider not wired** — the Local Qwen assistant is an engineering
   tool, not yet a product provider (see §Agent ecosystem).

---

## 8. Important repository areas / files

- `src/` — all application code (see §4 for the module map).
- `docs/governance/BATMAN-CONSTITUTION.md` — highest authority (principles).
- `docs/architecture/` — accepted ADRs (frozen decisions).
- `docs/roadmap/ROADMAP.md`, `BACKLOG.md`, `MVP.md`, `KNOWN_LIMITATIONS.md` — plan.
- `docs/standards/` — coding guidelines, prompt guidelines, student tutor rules.
- `data/class10/` — academic content per subject (textbook, notes, PYQ, question bank).
- `data/governance/` — curriculum metadata (`ICSE/class10/physics/*.json` maps).
- `data/students/`, `data/users/` — student history / learning state / progress and user profiles.
- `data/document_registry.json` — document registry.
- `vector_db/` — ChromaDB collections / embeddings.

Deeper handoff context (including a current-vs-target walkthrough) is in
`docs/decisions/PROJECT_CONTEXT-15Jul26.md`.

---

## 9. Current vs target architecture

The following ADR-012 target capabilities are **not yet implemented**. Target is
stated as intent; Current is the actual repository state.

| Capability | Target (ADR-012 / roadmap) | Current (actual repo) |
|------------|----------------------------|------------------------|
| Workflow / conversation state | Microsoft Agent Framework manages state transitions, pause/resume, checkpointing | **Not yet implemented** — home-grown logic in `student_tutor.py` / core engine |
| Student mastery | Bayesian Knowledge Tracing (pyBKT) for mastery estimation | **Not yet implemented** — `learning_state.py` exists, but no formal mastery model |
| Assessment | Assessment Intelligence (MCQ, T/F, match, fill-blank, short/long answer, numerical, derivation, proof, diagram, graph, working steps) | **Current: MCQ quiz only** (`src/quiz/`) |
| Adaptive learning | Batman Decision Engine (next best learning action) | **Not yet implemented** — immature |
| Permanent learning | Batman Learned Knowledge (structured, versionable, local) | Partial — `learning_engine.py` and topic maps exist; not a mature engine |
| Mathematical assessment | STACK or equivalent symbolic assessment | **Not yet adopted** |
| Platform repository layer | Frozen repository layer (CPS-035 … CPS-042) | Partial — student/user repos done; progress/history/schedule/learning-state repos are empty stubs |
| Embeddings | ADR-010 `bge-m3` (front-runner) | **Current: `all-MiniLM-L6-v2`** |
| AI providers | Replaceable providers (OpenAI / Gemini / Local / others) | OpenAI, Gemini, DeepSeek wired; Claude/Local providers are empty stubs |

**Rule:** do not silently present the target architecture as current. When in
doubt, inspect the live code.

---

## 10. Rules every agent must follow before modifying Batman

These are enforced principles (from the Constitution and project standards):

1. **Python decides first.**
2. **LLMs assist; they do not control Batman.**
3. **Batman never guesses.** Low confidence → ask.
4. **Validate before execution.** Every response is validated.
5. **One source of truth.** Every piece of knowledge has exactly one owner.
6. **Buy Before Build.** Adopt → Extend → Build, in that order.
7. **KISS / simple before complex.** Smallest correct implementation.
8. **Architecture before implementation.** If unclear, coding stops.
9. **Inspect Before Modify.** Never modify an existing implementation from memory.

Additional binding protocol:

- Follow the **Batman Constitution** and all **frozen ADRs** (BCP = Batman
  Engineering Protocol).
- **CPS discussion-first** (Constitution Principle 22): discuss before implementing;
  do not write code unless the instruction is to implement an approved CPS.
- Every CPS must state **Business Flow / Advantage / Disadvantage-Risk**
  (Principle 21).
- **Backlog governance** (Principle 19): no new CPS while previous CPS items are
  unresolved, unless formally moved to `BACKLOG.md`.
- Every knowledge artifact required during tutoring must be produced during
  ingestion (Principle 20).

---

## 11. Current development / agent workflow

Batman development follows the **HCA (Hulk Control Architecture) engineering
lifecycle**: CPS lifecycle, ADR framework, backlog governance, implementation
reports, and UAT evidence.

```text
Batman HQ
    ↓
Codex / Aider / HCA / Hulk / Local Qwen
    ↓
Repository
    ↓
Validation
    ↓
Batman HQ review
```

**Agents are development tools, not Batman product architecture.** They inspect
the repository, implement approved CPS work, run tests, and show diffs — but
architecture and product decisions stay with Batman HQ and the frozen ADRs.

### Local LLM

- **Assistant:** Qwen Local — `Qwen2.5-Coder-14B-Instruct-Q4_K_M`
- **Runtime:** `llama.cpp + Vulkan`
- **Role:** bounded repository analysis / engineering assistance. It is **not** a
  replacement for Batman's architectural decision-making.

---

## 12. Explicitly out of scope / deferred

- Multiple boards (CBSE / State) — deferred.
- Cloud synchronization, web/mobile clients — deferred.
- Teacher dashboard and parent dashboard — deferred.
- Multiple subjects beyond the current scaffolded set — later phases.
- Full Assessment Intelligence, Decision Intelligence, and adaptive teaching —
  target architecture, not yet implemented.
- Deferred engineering improvements are tracked in `docs/roadmap/BACKLOG.md`
  (BKL-xxx items), including bootstrap standardization, stable chunk IDs, chunk
  quality metrics, retrieval diagnostics, knowledge graph, and others.

---

## Where to look for deeper authority

- **Principles:** `docs/governance/BATMAN-CONSTITUTION.md`
- **Frozen decisions:** `docs/architecture/` (ADR-001 … ADR-012)
- **Plan:** `docs/roadmap/ROADMAP.md`, `docs/roadmap/MVP.md`
- **Deferred work:** `docs/roadmap/BACKLOG.md`, `docs/roadmap/KNOWN_LIMITATIONS.md`
- **Standards:** `docs/standards/`
- **Live implementation status:** the actual source code in `src/` (always inspect).

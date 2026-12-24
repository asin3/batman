## WP-BATMAN-MAIN-001 — Create Batman `main.md`

**Objective:**
Create the authoritative project-context file:

`/media/amit/Phoebus/batman_student/Phoebus/docs/main.md`

### Purpose

`main.md` must be the **first document any Batman human or agent reads** to understand the project.

It is both:

* **Project Context**
* **Authoritative Source of Truth for high-level project understanding**

It should answer, concisely:

1. **What is Batman?** — product purpose and long-term vision.
2. **What is the current Product 1.0 scope?**
3. **What is the current architecture?**
4. **What are the major Batman engines/components and their responsibilities?**
5. **What architectural decisions are frozen/important?**
6. **What is the current implementation status?**
7. **What are the known architectural gaps/problems?**
8. **What are the important repository areas/files?**
9. **What is current vs target architecture?**
10. **What rules must every agent follow before modifying Batman?**
11. **What is the current development/agent workflow?**
12. **What is explicitly out of scope/deferred?**

### Source hierarchy

Build `main.md` from the **actual live repository**, using:

1. `BATMAN-CONSTITUTION.md`
2. Accepted ADRs
3. Current `ROADMAP.md`
4. Current `BACKLOG.md`
5. Current project documentation
6. **Actual source code and repository structure**

**Actual repository state wins over historical handoffs or assumptions.**

If an ADR says something *should* exist but the code does not implement it, `main.md` must clearly say:

> **Target:** X
> **Current:** Not yet implemented.

Do not silently present target architecture as current architecture.

### Important distinction

`main.md` is **not a replacement** for:

* Constitution
* ADRs
* CPS
* Backlog
* Roadmap
* detailed technical specifications

Those remain authoritative for their respective subjects.

`main.md` is the **master orientation/source-of-truth layer** that tells an agent **what Batman is, where Batman currently stands, and where to look for deeper authority**.

### Agent rules to include

The file must explicitly enforce Batman's existing principles:

* Python decides first.
* LLMs assist; they do not control Batman.
* Batman never guesses.
* Validate before execution.
* One source of truth.
* Buy Before Build.
* KISS / simple before complex.
* Architecture before implementation.
* Inspect Before Modify.    

### Agent ecosystem

Briefly identify that Batman development may use:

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

But **agents are development tools, not Batman product architecture**.

### Local LLM

Record the current local engineering assistant as:

**Qwen Local — Qwen2.5-Coder-14B-Instruct-Q4_K_M**

Runtime:

`llama.cpp + Vulkan`

Role:

**bounded repository analysis / engineering assistance**, not a replacement for Batman's architectural decision-making.

### Validation

Before declaring the WP complete:

* Read the created `main.md`.
* Verify it against the live repository.
* Verify important paths and module names.
* Verify current-vs-target distinctions.
* Remove stale/unsupported claims.
* Confirm that a new agent could read `main.md` and understand Batman without requiring this ChatGPT conversation.

### Deliverable

Create/update exactly:

`/media/amit/Phoebus/batman_student/Phoebus/data/main.md`

**Do not modify application code.**

**Do not create new architecture.**

**Do not invent missing capabilities.**

**This WP is documentation/context creation only.**


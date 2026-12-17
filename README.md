<div align="center">

<img src="apps/web/public/assets/imgs/primary-logo-white.png" alt="Kureator Logo" width="250" />

# Kureator

**Agentic AI-Powered Creator Automation and Livestream Intelligence SaaS**

![Status](https://img.shields.io/badge/Status-M0--01%20Foundation-blue)
![Scope](https://img.shields.io/badge/Scope-7--Day%20Academic%20MVP-informational)
![Architecture](https://img.shields.io/badge/Architecture-Modular%20Monorepo-slate)

</div>

---

## Introduction & Problem Statement

Creators and livestreamers spend hours scrubbing through long-form recordings to identify standout moments, transcribe dialogue, format vertical clips, and prepare metadata for publishing. Existing tools often split these steps across disconnected editors, captioners, and analytics dashboards.

**Kureator** unifies this lifecycle into a single workspace powered by **Kuro**—a centralized agentic AI assistant—and two custom machine learning models (**HighlightRanker v1** and **Kureator Vision v1**) designed to turn raw streams and recordings into ranked, publish-ready short-form clips.

---

## Creator Workflow

Kureator structures the end-to-end creator lifecycle into seven connected stages:

```text
research → create → upload → transcribe → analyze → clip → publish
```

1. **Research** — Identify topic angles, audience signals, and stream hooks.
2. **Create** — Draft outlines, talking points, and stream production plans.
3. **Upload** — Ingest recorded videos or livestream VODs into a creator workspace.
4. **Transcribe** — Generate timestamped speech-to-text transcripts via worker pipelines.
5. **Analyze** — Score multimodal segments using Kureator Vision v1 and HighlightRanker v1.
6. **Clip** — Cut, reframe, and review high-scoring highlight candidates.
7. **Publish** — Export clips and push metadata to connected creator platforms.

---

## Key Product Modules

Both `apps/web` and `services/api` share aligned domain boundaries:

| Module | Purpose |
| --- | --- |
| **Auth** | User authentication, session management, and access control |
| **Workspaces** | Multi-tenant creator workspaces and team boundaries |
| **Media** | Video/VOD upload, storage tracking, and transcript management |
| **Highlights** | Multimodal highlight candidate detection and ranking review |
| **Clips** | Clip trimming, rendering queue, and export management |
| **Kuro** | Centralized AI assistant interface and agentic task orchestration |
| **Analytics** | Creator performance metrics and clip engagement insights |
| **Integrations** | External platform connections and publishing workflows |

---

## Kuro: Centralized AI Assistant & LangGraph Roles

**Kuro** acts as the single conversational and orchestration layer across the workspace. Instead of exposing isolated AI buttons per page, Kuro routes user intent through a **LangGraph** state graph composed of **six logical agent roles**:

| Agent Role | Responsibility |
| --- | --- |
| **1. Research & Trend Agent** | Gathers topic context, audience angles, and content briefs |
| **2. Script & Creation Agent** | Drafts stream outlines, hooks, and creator scripts |
| **3. Ingestion & Transcription Agent** | Coordinates media intake and timestamped transcription jobs |
| **4. Highlight & Vision Analysis Agent** | Combines visual detections and transcript/audio cues to score segments |
| **5. Clipping & Packaging Agent** | Proposes clip boundaries, titles, captions, and export presets |
| **6. Publishing & Analytics Agent** | Prepares platform metadata and summarizes post-publish performance |

---

## Custom Machine Learning Models

Kureator pairs LLM-based agent orchestration with two dedicated ML models under `ml/`:

1. **XGBoost HighlightRanker v1** (`ml/highlight_ranker/`)
   - Tabular ranking model that scores candidate stream segments using multimodal features (audio energy, transcript cues, and visual event signals).
2. **Fine-Tuned Specialist Kureator Vision v1** (`ml/kureator_vision/`)
   - Specialist visual detector fine-tuned to recognize high-signal visual events in creator videos and livestreams.

Dataset provenance and train/validation/test splits are tracked in `ml/datasets/manifests/`.

---

## Technology Stack

| Layer | Planned Stack |
| --- | --- |
| **Frontend** | Next.js, TypeScript |
| **Backend API** | Python, FastAPI |
| **Async Workers** | Celery, FFmpeg media pipelines |
| **Agent Orchestration** | LangGraph (Kuro) |
| **Custom ML** | XGBoost (`HighlightRanker v1`), Vision fine-tuning (`Kureator Vision v1`) |
| **Contracts & Infra** | OpenAPI (`packages/contracts`), Docker (`infra/docker`) |

---

## High-Level Architecture

```mermaid
flowchart LR
    User["Creator / Team"] --> Web["Next.js Frontend (apps/web)"]
    Web --> API["FastAPI Control Plane (services/api)"]
    API --> Kuro["Kuro LangGraph Orchestrator"]
    API --> Worker["Celery Workers (services/worker)"]
    Worker --> Pipelines["FFmpeg & Media Pipelines"]
    Worker --> Vision["Kureator Vision v1"]
    Worker --> Ranker["XGBoost HighlightRanker v1"]
    Kuro --> API
```

---

## Repository Structure

```text
Kureator/
├── .github/workflows/       # Future CI/CD workflows
├── apps/
│   └── web/                 # Next.js / TypeScript frontend
│       ├── public/assets/   # Official Kureator brand assets
│       └── src/
│           ├── app/         # Next.js App Router
│           └── modules/     # Feature modules (auth, workspaces, media, highlights, clips, kuro, analytics, integrations)
├── docs/                    # Architecture, API, and ML documentation
├── infra/
│   └── docker/              # Local development infrastructure
├── ml/
│   ├── datasets/manifests/  # Dataset provenance and split manifests
│   ├── highlight_ranker/    # XGBoost HighlightRanker v1 (features, training, eval)
│   └── kureator_vision/     # Kureator Vision v1 (training, eval)
├── packages/
│   └── contracts/           # Shared OpenAPI / API contracts
├── services/
│   ├── api/                 # FastAPI backend (app/core, app/modules/*)
│   └── worker/              # Celery tasks and media pipelines
├── tests/                   # Shared test fixtures and integration scaffolding
├── context.md               # Concise project context for AI-assisted development
└── README.md                # Project overview and architecture guide
```

---

## Seven-Day Academic MVP vs. Future SaaS Scope

| Dimension | 7-Day Academic MVP Focus | Future SaaS Roadmap |
| --- | --- | --- |
| **Core Flow** | End-to-end upload → transcribe → analyze → clip demo | Full 7-stage automation with live stream ingestion |
| **Kuro** | Core LangGraph routing across the 6 logical roles | Persistent multi-session memory and autonomous scheduling |
| **ML Models** | Baseline `HighlightRanker v1` & `Kureator Vision v1` evaluation | Continuous active learning and per-creator personalization |
| **Platform** | Single-node Docker dev setup & core workspace auth | Multi-region scaling, billing, and full OAuth publishing |

---

## Development Status & Roadmap

> **Current Phase:** `M0-01` — Modular Repository Architecture, README & Brand Foundation.
> No application code, database migrations, model weights, or runtime services are implemented yet.

- **M0-01 (Current):** Monorepo structure, documentation, `context.md`, and module boundaries.
- **M1:** Core infrastructure (`infra/docker`), OpenAPI contracts, FastAPI skeleton, and Next.js shell.
- **M2:** Media upload, Celery transcription/media pipelines, and dataset manifests.
- **M3:** `Kureator Vision v1` and `HighlightRanker v1` training & offline evaluation.
- **M4:** Kuro LangGraph orchestration, clip generation, and end-to-end MVP evaluation.

---

## Team Collaboration Guidance

To support parallel development across team members without merge conflicts:

- **Frontend** work belongs in `apps/web/`.
- **API** modules belong in `services/api/`.
- **Worker / media** pipelines belong in `services/worker/`.
- **ML** training and evaluation belong in their respective `ml/` directories.
- **API contracts** in `packages/contracts/` must be coordinated before cross-module integration.
- **Avoid modifying** another team's module without explicit coordination.

---

## Setup

> **Status: Pending** — Dependency manifests, Docker Compose configurations, and startup scripts have not been added yet.

Planned local setup steps (to be populated in upcoming milestones):

- `infra/docker/` — Start local backing services *(pending)*
- `services/api/` — Install Python dependencies and run FastAPI *(pending)*
- `services/worker/` — Start Celery worker process *(pending)*
- `apps/web/` — Install Node dependencies and run Next.js dev server *(pending)*

---

## Academic Project Disclaimer

Kureator is developed as an academic semester project for an Artificial Intelligence course. All architecture, agent workflows, and machine learning pipelines in this repository are built for educational evaluation and prototype demonstration within a 7-day MVP timeline.

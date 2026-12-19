<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="apps/web/public/assets/imgs/primary-logo-white.png" />
  <source media="(prefers-color-scheme: light)" srcset="apps/web/public/assets/imgs/primary-logo-black.png" />
  <img src="apps/web/public/assets/imgs/primary-logo-black.png" alt="Kureator Logo" width="220" />
</picture>

# Kureator

**Agentic AI-Powered Creator Automation and Livestream Intelligence SaaS**

![Status](https://img.shields.io/badge/Status-M0--02B%20App%20Foundation-blue)
![Scope](https://img.shields.io/badge/Scope-7--Day%20Academic%20MVP-informational)
![Dev](https://img.shields.io/badge/Dev-Native%20Local%20Stack-slate)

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
4. **Transcribe** — Generate timestamped speech-to-text transcripts via background worker pipelines.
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
| **Media** | Video/VOD upload, local storage tracking, and transcript management |
| **Highlights** | Multimodal highlight candidate detection and ranking review |
| **Clips** | Clip trimming, rendering queue, and export management |
| **Kuro** | Centralized AI assistant interface and agentic task orchestration |
| **Analytics** | Creator performance metrics and clip engagement insights |
| **Integrations** | External platform connections and publishing workflows |

---

## Kuro: Centralized AI Assistant & LangGraph Roles

**Kuro** acts as the single conversational and orchestration layer across the workspace. Instead of exposing isolated AI buttons per page, Kuro routes user intent through a **LangGraph** state graph composed of **six logical agent roles** (one supervisor and five specialists):

| Agent Role | Responsibility |
| --- | --- |
| **1. Supervisor / Orchestrator** | Intent parsing, task planning, delegation, permission and budget checks |
| **2. Content Planner** | Trend research, creator-fit, keyword clusters, briefs, and production plans |
| **3. Clip Analyst** | Transcript interpretation, candidate features, HighlightRanker & Vision scoring |
| **4. Publishing Assistant** | Platform metadata, captions, packaging, and publishing workflow preparation |
| **5. Livestream Assistant** | Live stream cues, session intelligence, and real-time creator support |
| **6. Analytics Assistant** | Creator performance summaries and post-publish engagement insights |

---

## Custom Machine Learning Models

Kureator pairs LLM-based agent orchestration with two dedicated ML models under `ml/`:

1. **XGBoost HighlightRanker v1** (`ml/highlight_ranker/`)
   - Tabular ranking model trained locally to score candidate stream segments using multimodal features (audio energy, transcript cues, and visual event signals).
2. **Fine-Tuned Specialist Kureator Vision v1** (`ml/kureator_vision/`)
   - Specialist visual detector fine-tuned locally or on Google Colab to recognize high-signal visual events in creator videos and livestreams.

Dataset provenance and train/validation/test splits are tracked in `ml/datasets/manifests/`.

---

## Technology Stack (Native Local Development)

Kureator runs **natively without Docker** for rapid 7-day academic MVP iteration, while keeping clean interfaces so local storage and background workers can be swapped for cloud object storage and Redis/Celery later.

| Layer | Planned Stack |
| --- | --- |
| **Frontend** | Next.js + TypeScript via Node.js |
| **Backend API** | Python FastAPI via virtual environment (`venv`) and Uvicorn |
| **Database** | PostgreSQL (local installation or hosted) |
| **Media & Storage** | Host FFmpeg + local filesystem storage (behind a storage interface) |
| **Background Worker** | Python background worker initially (Redis/Celery deferred behind a queue interface) |
| **Agent Orchestration** | LangGraph (Kuro) |
| **Custom ML** | XGBoost locally (`HighlightRanker v1`), Vision fine-tuning locally or on Google Colab (`Kureator Vision v1`) |
| **Contracts** | OpenAPI (`packages/contracts`) |

---

## High-Level Architecture

```mermaid
flowchart LR
    User["Creator / Team"] --> Web["Next.js Frontend (apps/web)"]
    Web --> API["FastAPI Control Plane (services/api)"]
    API --> Kuro["Kuro LangGraph Orchestrator"]
    API --> DB["PostgreSQL (Local or Hosted)"]
    API --> Storage["Local Filesystem Storage (Swappable Interface)"]
    API --> Worker["Python Background Worker (services/worker)"]
    Worker --> FFmpeg["Host FFmpeg & Media Pipelines"]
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
│       ├── public/assets/   # Official Kureator brand assets (imgs/)
│       └── src/
│           ├── app/         # Next.js App Router
│           └── modules/     # Feature modules (auth, workspaces, media, highlights, clips, kuro, analytics, integrations)
├── docs/                    # PRD, work plan, architecture, API, and ML documentation
├── ml/
│   ├── datasets/manifests/  # Dataset provenance and split manifests
│   ├── highlight_ranker/    # XGBoost HighlightRanker v1 (features, training, eval)
│   └── kureator_vision/     # Kureator Vision v1 (training, eval)
├── packages/
│   └── contracts/           # Shared OpenAPI / API contracts
├── services/
│   ├── api/                 # FastAPI backend (app/core, app/modules/*)
│   └── worker/              # Python background worker and FFmpeg media pipelines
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
| **Platform** | Native local dev (Node.js, Python venv, local/hosted PostgreSQL, local storage, Python worker) | S3-compatible object storage, Redis/Celery, multi-region scaling, and OAuth publishing |

---

## Development Status & Roadmap

> **Current Phase:** `M0-02B` — Application Foundation & API Contracts.
> `GET /api/v1/health`, the OpenAPI 3.1 contract (`packages/contracts/openapi/kureator-api-v1.yaml`), and the FastAPI / Next.js application shells are scaffolded. Auth, database migrations, uploads, transcription, and ML pipelines remain unimplemented.

- **M0-01 / M0-02A:** Monorepo structure, native Docker-free architecture, official logo assets, `docs/`, and `context.md`.
- **M0-02B (Current):** OpenAPI 3.1 contracts (`packages/contracts`), FastAPI + Uvicorn skeleton (`GET /api/v1/health`), and Next.js branded shell.
- **M1:** Database schema & migrations, workspace/auth foundation, and media upload endpoints.
- **M2:** Media upload to local storage, host FFmpeg + Python background worker transcription pipelines, and dataset manifests.
- **M3:** `Kureator Vision v1` (local/Colab) and `HighlightRanker v1` (local XGBoost) training & offline evaluation.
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

## Setup (Native Local Development)

> **Status:** Foundation manifests (`requirements.txt`, `package.json`, `.env.example`) are in place. Run the commands below manually to install dependencies and start local dev servers.

**Prerequisites:** Node.js (20+), Python (3.11+ with `venv`), PostgreSQL (local or hosted), and FFmpeg installed on the host `PATH`.

### 1. FastAPI Backend (`services/api`)

**Windows PowerShell:**
```powershell
cd services/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Git Bash:**
```bash
cd services/api
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### 2. Next.js Frontend (`apps/web`)

**Windows PowerShell / Git Bash:**
```bash
cd apps/web
npm install
cp .env.example .env.local
npm run dev
```

### 3. Background Worker (`services/worker`)

- Native Python background worker pipelines *(pending M2 implementation)*.

---

## Academic Project Disclaimer

Kureator is developed as an academic semester project for an Artificial Intelligence course. All architecture, agent workflows, and machine learning pipelines in this repository are built for educational evaluation and prototype demonstration within a 7-day MVP timeline.

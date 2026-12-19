# Kureator — Modular Development Work Plan — AI Only

**Source:** `Kureator_Modular_Development_Work_Plan_AI_Only(2).pdf`  
**Original pages:** 3  
**Format:** AI-readable Markdown conversion, page-preserving.

> **AI development context — updated 18 December 2026.** This Markdown is a faithful text-oriented conversion of the attached source PDF, with a current-execution note added for coding assistants. The source PDF remains the authoritative product specification for its original scope.
>
> **Current AI semester-project override:** Seven-day delivery window; implement the **web/Next.js + FastAPI** project only. Android/Java belongs to a separate SCD course and is **not** part of this repository's deliverables. Kuro Voice hardware, live platform integrations, production publishing and advanced SaaS billing are deferred and must not block the academic MVP.
>
> **First working demonstration:** authorized video upload → FFprobe → Faster-Whisper transcription → sliding-window highlights and explainable weighted baseline → FFmpeg 9:16 captioned clip → preview, approval and download. In parallel, produce reproducible XGBoost HighlightRanker training/evaluation and specialist facecam detector fine-tuning/evaluation. Do not claim unperformed experiments or implemented features.
>
> **Repository:** https://github.com/Nathan-Asif/Kureator — modular monorepo with `apps/web`, `services/api`, `services/worker`, `ml/highlight_ranker`, `ml/kureator_vision`, `packages/contracts`, `infra/docker`, and `docs`. M0-01 structure/README/context.md was reported created by Antigravity, but has not been independently verified. The official Kureator logo was reported missing, and `.gitignore` reportedly excludes `docs/`; check and correct these before progressing.
>
> **Collaboration:** team members develop independent modules behind agreed API contracts. Antigravity must first read/create and update concise `context.md`; do not start/stop servers, open browsers, perform live runtime tests, or run `git add`, `git commit`, or `git push` unless explicitly authorized.
>
> **Status:** requirements are planned unless the codebase and tests demonstrate implementation. The original PRD remains **version 1.0**.


---

## Source document — complete page-by-page transcription


<a id="source-page-1"></a>
### Source page 1

KUREATOR | Modular Development Work Plan
Agentic AI-Powered Creator Automation and Livestream Intelligence SaaS • AI semester project scope only • PRD v1.0

#### 01 | Web frontend and backend delivery modules

Module / priority                   Frontend — Next.js + TypeScript                                        Backend / AI services and deliverables

M01 Foundation · P0                     Authentication, workspace switcher, role-based dashboard, responsive navigation.         FastAPI, PostgreSQL/pgvector, tenant isolation, RBAC, migrations, Redis/Celery, CI and audit logs.

M02 Media ingest · P0                  Upload/progress, media library, asset detail, job status, retries.                          S3-compatible storage, presigned uploads, FFprobe validation, queued processing, secure URLs.

M03 Transcript & highlights · P0        Timecoded transcript, ranked highlight cards, score rationale, selection.                   Faster-Whisper, sliding windows, audio/visual features, weighted baseline, XGBoost inference.

M04 Clip studio · P0                    9:16 preview, captions, crop adjustments, approval, download.                     FFmpeg rendering, captions, facecam-aware crop, artifact storage, job retries/cancellation.

M05 Kuro & planning · P1              Kuro chat and history, ideas, scripts, SEO suggestions, content calendar.                  Unified /assistant gateway, SSE, LangGraph, Gemini, embeddings, persistent conversations.

M06 Publishing & analytics · P1         Connected accounts, draft/approval queue, schedules, metrics dashboard.             OAuth and token encryption, authorized APIs, publishing gates, scheduling, analytics, retries.

M07 Livestream & optional Kuro          Live events, alerts, OBS controls, optional device-pairing dashboard.                    YouTube/Twitch events, OBS local bridge; optional ESP32 voice client using server STT/Kuro/TTS.
Voice · P2

#### 02 | Shared engineering contracts
Entities: users, workspaces, memberships, assets, jobs, transcripts, highlights, clip exports, approvals, connections, workflow runs, audit logs; Kuro conversations/messages/turns/device sessions. Requirements:
tenant-scoped REST APIs, stable job IDs, streaming/reconnect, idempotency, signed URLs, quotas, consent, retention, approval gates and observability.
Scope boundary: Android/Java implementation belongs to the separate SCD project and is excluded from this AI semester project plan. Kuro is developed and demonstrated through the web interface; shared API
contracts may support other clients later.

KUREATOR  / AI SEMESTER PROJECT WORK PLAN  / PRD v1.0                                                                                                                                                                         1/3


<a id="source-page-2"></a>
### Source page 2

AI Agents, Custom Models & Training
Six LangGraph roles • Five model families • Two custom ML development tracks

#### 03 | LangGraph agents and Kuro orchestration

Agent                                        Responsibilities

Supervisor / Kuro                                Single web-facing assistant, intent routing, workspace context, permitted tools, persisted history, streaming, approvals and cost limits.

Content Planner                                  Public trend and competitor research, ideas, scripts, hooks, SEO metadata, content calendar; cite dated evidence.

Clip Analyst                                        Transcription, candidate windows, multimodal features, ranking, explainability, clip/export jobs.

Publishing Assistant                               Draft preparation, platform eligibility, human approval, scheduling, publishing/retry logs.

Livestream Assistant                            Authorized stream/chat signals, clip triggers, alerts and allowlisted OBS commands via local bridge.

Analytics Assistant                              Authorized creator metrics, reporting, performance insights and explicit missing-data handling.

#### 04 | Custom Model A — HighlightRanker v1 (XGBoost training)
Data: 20–30 consented videos; 500–1,000 candidate segments labeled 0–3 for highlight quality; group splits by creator/video to prevent leakage. Features: transcript/speech cues, audio energy and peaks, scene
changes, optional authorized chat signals. Training: weighted scoring baseline → XGBoost ranking/regression → hyperparameter tuning → diverse Top-K selection. Evaluation: Precision@5, NDCG@5, creator
acceptance, ablations, baseline comparison. Artifacts: annotation rubric, data manifest, feature pipeline, reproducible notebook/script, trained model, evaluation report.

#### 05 | Custom Model B — Kureator Vision v1 (specialist detector fine-tuning)
Checkpoint gate: inspect highheat4/webcam-detect and Stream2Short for usable pretrained weights, license, classes and bounding-box semantics; specialist-first, not generic YOLO11n by default. Data: verify
Roboflow facecamdetection provenance; collect/annotate ~500–1,000 creator frames, split by video/creator. Fine-tuning: augment and train specialist checkpoint; compare pretrained vs tuned; integrate facecam
detection with safe 9:16 reframing. Evaluation: mAP@50, IoU, crop usability, failure cases, inference latency. Artifacts: labeled dataset, configs, checkpoints, crop examples and comparison report.

#### 06 | Supporting models and academic algorithms
Pretrained: Gemini Flash (agent reasoning/generation), Faster-Whisper (STT), MiniLM/Sentence Transformers (embeddings/retrieval), optional Piper (server TTS). Eight algorithms: DFS cycle detection,
topological sort, sliding windows, weighted multimodal scoring, XGBoost gradient boosting, cosine similarity, peak detection and Top-K ranking. Document the implementation, unit test and use case for each.

KUREATOR  / AI SEMESTER PROJECT WORK PLAN  / PRD v1.0                                                                                                                                                                         2/3


<a id="source-page-3"></a>
### Source page 3

Roadmap, Testing & Delivery Gates
Dependency-ordered plan; dates and owners assigned after team and GPU availability are confirmed

#### 07 | Execution phases

Phase                         Build and handoff                                                                                                         Exit gate / evidence

M0 Spec & setup                    Architecture, schemas, API contracts, security, dataset consent/rubric, checkpoint and license review.                          Docker development stack, CI, architecture and dataset plan.

M1 Platform & ingest          Web auth/workspaces, media library, uploads, storage, FFprobe, queue workers.                                                    Isolated users upload and monitor jobs; cross-tenant access denied.

M2 Transcript & baseline           Faster-Whisper, candidate segmentation, feature extraction, weighted baseline, start annotation.                             Timecoded transcript and explainable ranked highlights.

M3 Clip & custom ML             Captioned vertical clip rendering; train/evaluate XGBoost; fine-tune/evaluate specialist detector.                               Upload → ranked highlights → crop/caption → review/download; two
model comparisons.

M4 Academic MVP validation      Complete web-only demo, eight algorithm examples, benchmark notebooks, evaluation and documentation.                     Repeatable semester demonstration without social APIs, live access or
hardware.

M5 Creator V1 & Kuro           LangGraph six-agent system, web Kuro chat, content planning/SEO, workflow DAGs, conversation persistence.                  End-to-end approved Kuro tool actions and persisted web conversation.

M6 Publishing & analytics         OAuth, drafts, approvals, schedules, authorized metrics, notifications, retries.                                              Approved publishing on eligible platform; mock paths clearly labeled.

M7–M8 Live & hardening         Stream events, local OBS bridge, optional Kuro Voice hardware, performance/security/deployment.                            Safe live controls, regression tests, deployment and optional device
demo.

#### 08 | QA, deliverables and scope controls
Frontend: responsive web usability, upload/review flow, permissions and error states. Backend: API/schema tests, tenant isolation, idempotent retries, signed URL expiry, OAuth revocation, audit trails. AI: tool
allowlists, approval gates, prompt-injection tests, traceable runs and deterministic DAG tests. Academic outputs: P0 working web demo, source repository, architecture/ERD/API docs, eight algorithm
demonstrations, consented dataset manifests, two model-training/evaluation reports, baseline comparisons, demo video and deployment guide.
Priorities: P0 = M01–M04 + both custom ML evaluations; P1 = Kuro/planning/publishing/analytics; P2 = livestream integration and optional Kuro Voice. Start data collection and pretrained checkpoint/license
verification early. Android/Java is intentionally outside this AI project.

KUREATOR  / AI SEMESTER PROJECT WORK PLAN  / PRD v1.0                                                                                                                                                                         3/3

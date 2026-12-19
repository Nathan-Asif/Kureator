# Kureator — Complete Product Requirements Document

**Source:** `Kureator_Complete_PRD_v1_0(3).pdf`  
**Original pages:** 35  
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

## Quick navigation for AI assistants

- [Product overview, scope and priorities](#source-page-4) — pages 4–8.
- [Functional requirements FR-001–FR-067](#source-page-9) — pages 9–14.
- [Six agents and orchestration](#source-page-14) — page 14.
- [Model families, custom training and eight algorithms](#source-page-15) — pages 15–16.
- [Architecture, data model and APIs](#source-page-17) — pages 17–20.
- [Media pipeline, publishing and security](#source-page-21) — pages 21–23.
- [Optional Kuro Voice hardware](#source-page-24) — page 24.
- [Testing, roadmap, engineering backlog and risks](#source-page-26) — pages 26–31.
- [Unified Kuro architecture](#source-page-33) — page 33.
- [Kuro FR-068–FR-080](#source-page-34) — page 34.
- [Kuro conversation and API contracts](#source-page-35) — page 35.
- [Approved brand theme and logo system](#appendix-e-brand-theme) — Appendix E.

**Priority resolution:** The original PDF describes broader product scope, including Android and optional hardware. For the current AI semester sprint, use the explicit AI-only work plan and the execution override above. Do not delete broader requirements; treat them as future scope.

## Source document — complete page-by-page transcription


<a id="source-page-1"></a>
### Source page 1

THE CREATOR OPERATING SYSTEM

KUREATOR

Complete Product
Requirements Document

An agentic AI SaaS for content research, video intelligence, SEO, workflow orchestration, approved publishing and

livestream operations - with Kuro Voice, an optional physical AI companion.

STATUS Approved concept / development specification

RELEASE Academic MVP → Creator V1 → Live + Kuro

OWNER Project team (names to be assigned)

PRODUCT REQUIREMENTS DOCUMENT / VERSION 1.0                                               13 DEC 2026


<a id="source-page-2"></a>
### Source page 2

Document control & reading guide

Field                         Value

Product                       Kureator (SaaS); Kuro (shared AI assistant); Kuro Voice (optional robot).

Version / date                  1.0 / 13 December 2026

Document type                  Build-oriented Product Requirements Document (PRD).

Project status                Concept pitched and accepted for development; requirements are planned, not implemented.

Primary platform                 Next.js web dashboard; Python/FastAPI backend; native Android (Java).

Academic anchor               AI semester project with measurable model experimentation and explainable algorithms.

Source baseline                   Prior Kureator proposal/specification and Kuro Voice hardware working guide (Nov 2026).

Decision authority               Project team; product owner and technical lead to be named.

Reading key
P0 = required for academic MVP; P1 = Creator V1 after core; P2 = optional/advanced. Proposed means a design choice, not an
implemented feature. Gate means a dependency that must be verified before production.

Non-negotiable product decisions

• Full creator lifecycle: Kureator serves pre-production, post-production and livestream use cases; it is not a livestream-only

tool.

• Human control: AI may draft and recommend; public publishing and destructive actions require explicit authorized approval.

• Two academic ML tracks: a custom XGBoost highlight ranker and further fine-tuning of an existing specialist

webcam/facecam-region detector.

• Six logical AI agents: one supervisor and five specialists orchestrated with LangGraph.

• Kuro Voice: an optional server-connected ESP32 desk companion, not an on-device LLM.

• Scope discipline: first ship upload → transcript → highlights → captioned vertical clip → review/download, plus useful

Android interaction.

LOCKED: KURO IS ONE CENTRALIZED AI ASSISTANT

The same Kuro assistant powers Kureator Web, native Android and the optional Kuro Voice robot. All three use the same
FastAPI conversation service, LangGraph Supervisor, five specialist agents, workspace permissions and server‐side state. Kuro
Voice is a client, not a separate AI or a seventh agent. See Appendices C‐D.


<a id="source-page-3"></a>
### Source page 3

Contents

Document control & reading guide .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 2

Contents .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 3

01 Executive summary .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 4

02 Problem, opportunity & product principles    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 4

03 Users, personas & jobs to be done   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 5

04 Goals, KPIs & success criteria  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 6

05 Release scope & prioritization .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 6

06 User journeys & product workflows   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 7

07 Information architecture & UX requirements   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 8

08 Functional requirements catalog   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 8

09 Agentic AI design   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 14

10 AI/ML models, algorithms & evaluation    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 15

11 System architecture & deployment topology    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 17

12 Data model & entity relationships .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 18

13 API design & event contracts   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 19

14 Media processing pipeline & failure recovery   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 21

15 Publishing, OAuth & external platform policy   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 22

16 Security, privacy & responsible AI .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 22

17 Kuro Voice - physical companion specification   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 24

18 Non-functional requirements & operational targets    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 25

19 Quality assurance & acceptance test plan   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 26

20 Delivery plan, milestones & dependencies  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 26

21 Initial engineering backlog - first development cycle   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 28

22 Risks, dependencies & mitigation register   .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 29

23 Open decisions & decision log  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 30

24 Demo narrative & final acceptance checklist    .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 31

#### Appendix A - Terminology  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 31

#### Appendix B - Reference baseline & validation links  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  .  . 32

#### Appendix C ‐ Kuro unified assistant architecture                                                           33

#### Appendix D ‐ Kuro functional requirements & API contracts                                                   34


<a id="source-page-4"></a>
### Source page 4

#### 01 Executive summary

Product vision. Kureator is a multi-tenant AI creator workspace that helps individuals and small teams move from an idea

to a publish-ready asset without switching between disconnected research, editing, scheduling, analytics and livestream

tools. Its agentic layer coordinates specialist tasks, while creators retain control of accounts, media and external actions.

Core value proposition. Research better topics; understand existing footage; surface usable highlights; generate vertical

clips with accurate captions; create reviewable SEO/publishing drafts; monitor workflows and livestreams from web,

Android and optionally Kuro Voice.

The three creator entry points

Entry                     User intent                               System outcome

Before recording           “What should I make next?”                    Evidence-linked topic ideas, competitor context, keyword clusters,
script/outline, calendar draft.

After recording                     “I made a video; prepare clips and SEO.”         Transcript, chapters, ranked moments, 9:16 captioned clips,
metadata drafts, approval queue.

During livestream              “Clip that moment and keep me informed.”      Authorized OBS replay trigger, live signals, alerts and a queued
repurposing job; optional Kuro voice control.

Core delivery rule
The semester MVP must succeed independently of live APIs, social app-review approvals, subscriptions and Kuro hardware.
These integrations are planned as later gated releases.

#### 02 Problem, opportunity & product principles

Problem statement

• Creators manually research trends, write scripts, optimize metadata, edit recordings and manage posting across unrelated

tools.

• Long-form recordings contain valuable moments that are expensive to locate, caption, reframe and package for short-form

platforms.

• AI suggestions often stop at text generation rather than creating traceable, permissioned workflows with outputs and review

states.

• Livestream creators cannot safely trigger complicated post-production operations while actively broadcasting.

• Teams lack one place to inspect progress, approvals, job errors and performance feedback.

ONE ASSISTANT, THREE INTERFACES

Kuro is Kureator's unified AI assistant: web chat, Android chat and the optional Kuro Voice robot share the same backend
intelligence, conversations and authorized creator actions. Web and Android chat are Creator V1 features; the robot remains a
later gated release.


<a id="source-page-5"></a>
### Source page 5

Design principles

Principle                            Product implication

Creator-first                       Always expose the suggested output, reason, source and an edit/approve action.

Evidence before hype                Trend and SEO opportunities use dated sources and clearly labeled estimates, not fabricated search
volume.

Permission by default               Never bypass OAuth, platform eligibility, content ownership, workspace role or explicit approval.

Asynchronous media                 Uploads and renders run as observable jobs with retries, progress, cancel and failure recovery.

Explainable ML                  Show candidate timestamps, score components and limitations; measure ranking quality.

Useful without hardware              Every essential workflow must function without Kuro, OBS or a livestream connection.

Tenant isolation                No cross-workspace data, credentials, media, vector search results or job visibility.

#### 03 Users, personas & jobs to be done

Persona                         Needs                                  Most important workflows

Solo YouTuber / educator            Topic research, SEO metadata, chapters and      Plan → upload → clip → review → export.
repurposing without a team.

Streamer / gaming creator            Find energetic moments; react to live events;     Stream signals → clip request → highlight → Short.
use OBS replay without breaking the stream.

Podcaster / interviewer                 Identify coherent exchanges and quotable        Transcript → semantic highlights → clips.
moments; generate subtitles.

Small creator team                   Share assets, hand off reviews, coordinate       Workspace → approval queue → publishing.
schedules and channel access.

Creator on mobile                 Check render status, preview and approve       Android notifications → preview → approve/reject.
work away from desk.

Kuro owner (optional)                 Hands-free, low-friction workflow status and     Push-to-talk → action/status → spoken response.
preauthorized commands.

Top jobs to be done

• When I finish recording, help me find the strongest moments and produce shareable captioned vertical clips.

• When I am planning a video, show me relevant public evidence and convert it into an actionable outline.

• When a job is running, show me progress and recoverable errors instead of leaving me guessing.

• When content is ready, let me edit, approve and schedule it without AI posting unexpectedly.

• When I am live, let me trigger safe, authorized actions without leaving OBS.


<a id="source-page-6"></a>
### Source page 6

#### 04 Goals, KPIs & success criteria

Goal / KPI                           Definition                            MVP target or measurement

End-to-end demo completion       Share of test uploads reaching a reviewed           100% of agreed acceptance fixtures; report
downloadable 9:16 clip.                                  production-like failure rate separately.

Creator acceptance              Approved clips / presented top-k candidates.           Measure in pilot; baseline to be established.

Ranking quality                    Precision@5 and NDCG@5 vs labeled segments.         Report both weighted baseline and trained model;
no preclaimed improvement.

Caption quality             WER or human correction rate; alignment inspection.     Evaluate on consented English samples; disclose
model/language limits.

Time to first usable clip            Upload completion → first reviewed export.             Instrument and report p50/p95 by video length
and hardware.

Workflow reliability                  Successful, failed, retried and cancelled jobs.                All transitions persisted; retries do not duplicate
outputs.

Security                           Cross-tenant access and unauthorized publish           Zero allowed in acceptance/security tests.
attempts.

Android usefulness               At least one real authenticated review or job action.      Pass an end-to-end mobile acceptance scenario.

Product north-star metric (post-MVP): approved usable creator outputs per weekly active workspace. Supporting metrics:

retention, median minutes saved, review turnaround, cost per processed minute, workflow success, publish success by

platform, and user-reported clip usefulness.

#### 05 Release scope & prioritization

Release                          Included                                                      Excluded / gated

R0: Foundation                  Repo, auth, workspace isolation, data/storage, queue, CI, design      AI integrations and platform posting.
system, fixtures.

R1: Academic MVP (P0)           Upload, FFprobe, Faster-Whisper transcript, baseline highlights,       Live OBS, Kuro, Meta approval, billing.
top-k review, 9:16 captioned render, download, logs; Java
Android job/review.

R2: Creator V1 (P1)              Research/SEO, six-agent orchestration, workflow                  Unsupported platform actions or private
definitions/approvals, content calendar, account connection,         data access.
authorized publishing where eligible, analytics.

R3: Live + Kuro (P2)          OBS bridge, supported YouTube/Twitch signals, stream event        Unverified wake-word and rechargeable
rules, paired Kuro voice/status.                                      features are gated.

R4: Advanced intelligence         Trained XGBoost ranker, specialist detector fine-tune, better       No guarantee of virality or universal
(P1/P2)                           auto-reframing, personalization, quotas/subscription hardening.       platform support.

Explicit out of scope for initial MVP

• Automated publishing without review; unsupported scraping or access to private competitor metrics.

• A full professional non-linear video editor, advanced multi-track timeline or guaranteed perfect automatic framing.


<a id="source-page-7"></a>
### Source page 7

• A general-purpose visual website builder, arbitrary user-written code execution, or unrestricted agent tools.

• Unverified on-device “Hey Kuro” custom wake word, continuous cloud listening or battery power-path claims.

• Guaranteed social reach, exact search-volume/difficulty figures or model accuracy before experiments.

#### 06 User journeys & product workflows

Journey A - Research and pre-production (R2)

• Creator selects workspace, niche, audience, language and platform; asks for topic ideas.

• Content Planner gathers permitted public evidence and timestamps each observation.

• System groups related queries, compares creator-fit, and separates observed engagement from estimated opportunity.

• Creator receives three ranked topic cards with rationale, sources, hooks, outlines and script draft.

• Creator edits and saves a brief or calendar item; no automatic public posting.

Journey B - Recording to approved vertical clip (R1)

Upload owned video                 Probe / validate media                Queue processing

Transcribe + segment                Score candidate moments               Present top-k + reasons

Select + crop + captions                  Render + preview                  Approve + download

• Creator uploads a supported file and confirms ownership/permission.

• API stores a tenant-scoped asset; worker validates metadata and creates transcription and candidate jobs.

• Transcript segments and multimodal features produce ranked, timestamped highlight candidates.

• Creator inspects, adjusts start/end, chooses crop layout and captions, then requests a 9:16 render.

• Creator previews, approves or rejects, downloads the export, and optionally prepares a later publishing draft.

Journey C - Livestream and Kuro (R3)

• Creator pairs an OBS local connector and/or eligible live platform account.

• A live event or Kuro push-to-talk command requests a safe preauthorized action (e.g., save replay buffer).

• Server checks workspace, connector health, action allowlist and rate limit; records action and response.

• The saved clip is ingested into the same asynchronous media pipeline and returns to creator review.

• Public publishing remains behind an explicit approval gate.


<a id="source-page-8"></a>
### Source page 8

#### 07 Information architecture & UX requirements

Web navigation

Area                        Core screens / components                                                                  Release

Home                      Workspace overview, recent jobs, actions needing review, usage, system status.               R1

Library                        Asset upload, video list, transcript viewer, asset detail, file permissions.                      R1

Clips Studio                   Candidate list, timeline, score reasons, crop presets, caption editor, preview/export.            R1

AI Studio                      Prompt/chat, agent task plans, saved briefs, SEO suggestions, evidence panel.                 R2

Workflows                     Templates, DAG editor, run history, retries, approval gates, audit log.                       R2

Calendar / Publishing             Drafts, platform-specific previews, schedule, approval queue, results.                       R2

Analytics                     Channel/account overview, asset outcomes, usage and model feedback.                     R2

Live Center                   Stream session, event feed, OBS connector health, rules, Kuro devices.                      R3

Settings                    Workspace members, roles, OAuth, retention, quota, billing later, device pairing.               R1+

Interaction & accessibility rules

• Every long-running job has status, progress, started-at, current stage, retry and actionable error detail.

• Every AI-generated item is visibly labeled “AI suggestion” and remains editable; show evidence links for research.

• Approval surfaces identify the account, destination, asset, text, scheduled time and permissions before confirmation.

• Use accessible contrast, keyboard navigation, visible focus, captions, responsive layouts and explicit empty/error states.

• For clips, expose transcript text, playback controls, editable timestamps, caption safe-area preview and downloadable

subtitles.

• Use a consistent design system with reusable status badges, timeline markers, toast messages and confirmation dialogs.

Native Android / Java

Minimum useful app: secure login, workspace switch, jobs list/detail, notification deep link, clip preview, approve/reject,

and action history. Use platform-native background networking and token storage; do not attempt full media rendering

on-device.

#### 08 Functional requirements catalog

Requirement IDs are stable implementation references. “Done when” is a testable acceptance criterion, not a claim of

current implementation. R1 = academic MVP; R2/R3 = subsequent milestones.

KURO UX CONTRACT

Use one assistant identity and consistent conversations on web and Android. Device‐specific presentation may differ; tools,
workspace permissions, job references and approvals must not. See FR‐068 to FR‐080.


<a id="source-page-9"></a>
### Source page 9

A. Identity, workspaces and governance

ID / priority            Requirement                                  Done when (acceptance)

FR-001 / P0           Account sign-up/sign-in and secure session               Authenticated users can log in, refresh, log out and recover
management.                                              access; unauthorized calls return 401.

FR-002 / P0            Create and select tenant-scoped creator workspaces.      Each asset/job/query is scoped by workspace;
cross-workspace access returns 403/404.

FR-003 / P0            Role-based access: owner, admin, editor, viewer           Server enforces read/edit/approve/admin permissions
(proposed).                                          independent of UI.

FR-004 / P1            Invite/remove members and revoke sessions.               Invitations expire; revoked members lose workspace access
immediately.

FR-005 / P0            Audit sensitive actions and agent tool calls.                 Actor, workspace, action, target, timestamp and result are
queryable.

FR-006 / P1            Workspace-level quotas and retention preferences.       Upload/compute limits enforced server-side; deletion policy
observable.

B. Asset ingest and media library

ID / priority            Requirement                                  Done when (acceptance)

FR-007 / P0           Upload owned/authorized MP4/MOV video via          Upload validates type, length, size and authorization;
resumable or presigned transfer.                           interrupted transfer can recover or fail cleanly.

FR-008 / P0              Persist file metadata via FFprobe.                         Duration, codec, fps, dimensions, audio streams and
checksum are stored.

FR-009 / P0           Asynchronous processing with per-stage job status.        Queue/processing/succeeded/failed/cancelled visible; user
can retry eligible failures.

FR-010 / P0              Library listing and secure asset detail.                  Workspace user can filter and open own assets;
unauthorized signed URLs are denied.

FR-011 / P0            Ownership/permission confirmation and basic policy      User attests rights; uploads with invalid type/limits are
checks.                                                   rejected with reason.

FR-012 / P1            Asset deletion and derivative cleanup.                    Deletion removes/revokes source and derived media under
defined retention policy.


<a id="source-page-10"></a>
### Source page 10

C. Transcription and video understanding

ID / priority            Requirement                                  Done when (acceptance)

FR-013 / P0          Run Faster-Whisper with timestamped segments.          Transcript persists text, start/end, language, model version
and confidence where available.

FR-014 / P0           View searchable transcript synchronized to playback.       Clicking transcript segment seeks video to correct
timestamp.

FR-015 / P0             Extract basic audio, motion and scene features.          Per-window feature vectors are stored with provenance and
extraction version.

FR-016 / P1            Generate chapter suggestions and semantic topic          Suggestions have timestamp boundaries and can be edited or
summaries.                                               dismissed.

FR-017 / P1            Provide transcript corrections and caption text edits.       Edited text is versioned; future renders use approved text.

D. Highlight discovery and ranking

ID / priority            Requirement                                  Done when (acceptance)

FR-018 / P0            Create overlapping sliding-window candidate             Candidates obey duration bounds, source timestamps and no
segments.                                              negative/overflow ranges.

FR-019 / P0          Compute transparent weighted baseline scores.           Feature contributions and rank order can be reproduced
from stored inputs.

FR-020 / P0            Return top-k highlight candidates with evidence.         Each candidate includes start/end, preview, score, rationale
and model/baseline label.

FR-021 / P0              Collect approve/reject and 0–3 quality feedback.          Labels are stored per candidate, user, source and version for
later evaluation.

FR-022 / P1            Serve trained XGBoost HighlightRanker after offline      Model loads by version and can roll back to weighted
validation.                                                   baseline.

FR-023 / P1            Apply overlap suppression / diversity constraints.         Top-k avoids near-identical adjacent candidates without
deleting original evidence.


<a id="source-page-11"></a>
### Source page 11

E. Clip creation and review

ID / priority            Requirement                                  Done when (acceptance)

FR-024 / P0            Allow creator to edit clip in/out timestamps.               Server validates range; preview and export use edited
timestamps.

FR-025 / P0            Support 9:16 output and at least one reliable          A source fixture produces a playable vertical H.264/AAC
crop/layout preset.                              MP4.

FR-026 / P0            Generate and burn synchronized captions.                Caption text/timing visible; output passes basic
readability/safe-area inspection.

FR-027 / P0           Expose render progress and downloadable result.          Creator can view, download and retry failed exports without
duplicate jobs.

FR-028 / P0            Approve/reject clip and preserve feedback.                State transition requires authorized actor and is recorded in
audit trail.

FR-029 / P1            Export SRT/VTT and caption style options.               Separate subtitle file matches approved timeline and media
duration.

FR-030 / P1            Automatic facecam/speaker-aware reframing.               Specialist detector suggests layouts; user can override;
evaluation is recorded.

F. Research, SEO and content planning

ID / priority            Requirement                                  Done when (acceptance)

FR-031 / P1           Save creator niche, audience, languages and channel       Planner uses workspace context only; profile is editable.
goals.

FR-032 / P1            Research public topics and competitor metadata from      Result displays source URL, observed timestamp and limits of
permitted sources.                                     the data.

FR-033 / P1            Generate ranked ideas, hooks, outlines and script          Creator can edit/save each output; source-backed claims
drafts.                                               remain traceable.

FR-034 / P1            Suggest titles, descriptions, tags, hashtags and             Draft is platform-specific and does not invent exact keyword
chapters.                                               search volumes.

FR-035 / P1            Create calendar entries from approved ideas/drafts.       Scheduled content remains draft until explicit publish
approval.

FR-036 / P1            Track suggestion quality and creator selections.          Feedback can be queried by workspace and suggestion type.


<a id="source-page-12"></a>
### Source page 12

G. Agent orchestration and workflow studio

ID / priority            Requirement                                  Done when (acceptance)

FR-037 / P1             Supervisor decomposes requests and routes to           Every run has state, selected agent, tool history and bounded
allowed specialist agents.                                budgets.

FR-038 / P1             Store reusable workflow DAGs with typed nodes.         Save rejects cycles via DFS and records a valid topological
order.

FR-039 / P1            Execute dependencies, conditionals, waits and retries.     Run history shows each node state and failure reason; no
orphaned run.

FR-040 / P1           Pause on approval gates before external actions.          Tool execution cannot continue until authorized approval is
recorded.

FR-041 / P1           Use scoped tool registry and per-workspace             Agent cannot invoke undeclared tools or exceed account
permissions.                                             scopes.

FR-042 / P1          Bound tokens, cost, retries and concurrency per            Limit breach yields recoverable/visible status rather than
workflow.                                        runaway execution.

H. Publishing, integrations and analytics

ID / priority            Requirement                                  Done when (acceptance)

FR-043 / P1           Connect eligible YouTube / Meta accounts using         Tokens are encrypted; refresh/revoke supported; scope and
OAuth.                                                                 eligibility shown.

FR-044 / P1            Create platform-specific publishing drafts and             Creator sees destination, media, metadata and required
previews.                                                    validation before approval.

FR-045 / P1            Schedule approved content with timezone-aware         Only approved, eligible jobs execute; retries are idempotent.
timestamps.

FR-046 / P1           Record platform response, post URL and failure detail.      Publishing history distinguishes queued, published, blocked
and failed states.

FR-047 / P1           Read authorized analytics with source and timestamp.      Metrics are scoped to connected account and not fabricated
when unavailable.

FR-048 / P1            Support mock adapters when platform review is        Demo makes mock vs real execution unmistakably visible.
pending.


<a id="source-page-13"></a>
### Source page 13

I. Livestream and OBS operations

ID / priority            Requirement                                  Done when (acceptance)

FR-049 / P2              Pair a local OBS WebSocket bridge to a workspace.        Bridge requires authenticated pairing and displays
connected/disconnected state.

FR-050 / P2             Trigger replay-buffer save for preauthorized sessions.      Action checks session/allowlist; result and OBS error logged.

FR-051 / P2          Consume permitted Twitch/YouTube live signals.       Webhook signatures/subscriptions validated; duplicate
events ignored.

FR-052 / P2            Create event rules for milestone notifications or clip       Rules have rate limits, test mode and pause controls.
suggestions.

FR-053 / P2             Ingest saved live clips into normal media pipeline.           Live-triggered clip reaches review queue with source/session
provenance.

J. Native Android app and notifications

ID / priority            Requirement                                  Done when (acceptance)

FR-054 / P0            Native Java login, workspace context and job list.         Android uses real API and displays states/errors for
authenticated workspace.

FR-055 / P0          Open clip preview and approve/reject a candidate.        Mobile action updates backend and appears on web/audit
history.

FR-056 / P1           Push notifications for completed jobs and pending       Deep links open correct workspace/item; user can opt out.
approvals.

FR-057 / P1             Display selected briefs/calendar and creator alerts.        Mobile data matches server permissions and status.

K. Kuro Voice companion

ID / priority            Requirement                                  Done when (acceptance)

FR-058 / P2            Secure device pairing to one workspace.                    Pairing requires user confirmation, device ID and revocable
credential.

FR-059 / P2             Push-to-talk audio capture and authenticated upload.     Audio is sent in bounded chunks; timeouts and offline states
are handled.

FR-060 / P2             Server-side STT → agent/tool → TTS round trip.         Spoken status/action response plays on device; server
retains control of permissions.

FR-061 / P2             Expressive eyes and visible recording state.                 Idle/listening/processing/speaking/notification/offline states
distinguishable.

FR-062 / P2             Optional local “Hey Kuro” wake word after feasibility      Only enabled after measured false triggers, CPU/RAM and
gate.                                                     privacy testing.

FR-063 / P2            Voice command restrictions and confirmation policy.       Publishing/destructive requests cannot bypass approval;
device loss revokes access.


<a id="source-page-14"></a>
### Source page 14

L. Platform operations and SaaS readiness

ID / priority            Requirement                                  Done when (acceptance)

FR-064 / P0             Structured logging, metrics and correlation IDs.        A failing render can be traced across API, worker, asset and
workflow.

FR-065 / P1           Usage metering, plan quotas and admin cost controls.      Storage, processing minutes, AI tokens and render counts
attributed by workspace.

FR-066 / P1              Billing/subscription integration only after usage           Plan enforcement is tested; payment provider selection
metering is stable.                                     remains open.

FR-067 / P0             Health, readiness and safe configuration management.     Missing secrets cause fail-fast startup; health endpoint
exposes no sensitive data.

#### 09 Agentic AI design

LangGraph is the orchestration framework, not an independent machine-learning algorithm. The six agents are logical,

stateful responsibilities that may share the same Gemini Flash model and controlled tool adapters.

Agent                              Responsibilities                                          Permitted tools / outputs

01 Supervisor                      Intent parsing, plan, route, permission and budget checks,    Run state, task plan, approvals, tool registry.
state/checkpoint, synthesis.

02 Content Planner             Trend research, creator-fit, keyword clusters, briefs,           Public research adapter, workspace profile,
hooks, scripts and SEO.                                  embeddings, drafts.

03 Clip Analyst                    Transcript interpretation, candidate features, ranker,         Whisper, feature extraction, XGBoost, render
clip/chapter jobs.                                        queue.

04 Publishing Assistant            Destination validation, metadata drafts, approvals,          OAuth-scoped adapters, approval queue,
scheduling and idempotent posting.                           publish jobs.

05 Livestream Assistant          Event handling, live rules, authorized OBS requests and       EventSub/live adapters, OBS bridge,
Kuro status.                                                       notifications.

06 Analytics Assistant            Authorized metrics, comparisons, recommendations,          Platform analytics adapters, usage data, reports.
creator feedback.

Agent execution contract

• Input envelope: workspace_id, actor_id, request_id, intent, input_asset_ids, allowed_tools, cost_budget and deadline.

• Supervisor validates scope, builds typed task plan, checkpoints and delegates; tool calls use server-side policy checks.

• Outputs are structured, versioned artifacts with provenance, confidence/limitations and next required action.

• High-impact actions create approval requests; a background worker resumes only after approval token and current

permissions are rechecked.

• Each tool call records status, latency, cost, sanitized inputs/outputs, retry count and correlation ID.

• LLM prompts and retrieved external text are untrusted; no prompt can override server authorization or invoke arbitrary code.


<a id="source-page-15"></a>
### Source page 15

#### 10 AI/ML models, algorithms & evaluation

Five planned model families

Model family                   Proposed implementation                         Role / training

Generative language model       Gemini Flash (model/version configurable).          Agent planning, summaries, scripts, metadata; not
trained by this project.

Speech recognition                Faster-Whisper.                               Timestamped video transcription and server-side Kuro
STT; pretrained.

Semantic embeddings            Sentence Transformers / all-MiniLM-L6-v2.            Similarity, deduplication, retrieval and topic matching;
pretrained.

Custom highlight ranker         XGBoost HighlightRanker v1.                         Train on consented creator-labeled segments; compare
to weighted baseline.

Specialist vision detector          Further fine-tune an existing                         Creator-layout region detection for framing; not generic
facecam/webcam-region specialist checkpoint.     YOLO11n as the initial checkpoint.

Eight explicit algorithms in the academic scope

#     Algorithm                                   Concrete application

1      Depth-first search (DFS) cycle detection          Reject cyclic creator-defined workflow dependencies.

2      Topological sorting                          Order valid DAG tasks by dependency.

3     Sliding-window segmentation                  Generate timestamped highlight candidates from long videos.

4     Weighted multimodal scoring                    Explainable baseline using speech, audio, visual and optional chat features.

5     Gradient-boosted ranking / XGBoost            Learn highlight quality from labeled feature vectors.

6     Cosine similarity                          Compare transcript windows, prompts, creator topics and retrieved context.

7     Peak detection                               Detect audio energy/activity spikes as candidate signals.

8     Top-K selection / ranking                       Present the best diverse candidate moments for human review.

Academic distinction
The list above names eight algorithms. The five model families and six LangGraph agent roles are separate categories. CNN,
KNN and Naive Bayes are not part of the currently agreed baseline.

HighlightRanker v1 - reproducible experiment

• Dataset: target 20-30 consented recordings and 500-1,000 candidate segments with ordinal 0-3 quality labels; store rights,

labeler, source and annotation version.

• Features: speech continuity, semantic relevance, audio energy/peaks, silence fraction, scene changes, visual motion, optional

chat intensity and segment duration.

• Baseline: normalized weighted score with documented weights and deterministic top-k selection.


<a id="source-page-16"></a>
### Source page 16

• Model: XGBoost ranker or regression objective selected after label review; training artifacts, seeds and hyperparameters

versioned.

• Split: by recording/creator (illustrative 70/15/15), never random adjacent segments across train/test.

• Metrics: Precision@5, NDCG@5, false-positive rate, creator acceptance, inference time and comparison against baseline.

• Release gate: trained model used only if it performs acceptably on held-out creators and preserves fallback.

Kureator Vision v1 - specialist fine-tuning

• Checkpoint selection: evaluate an existing webcam/facecam-region specialist such as highheat4/webcam-detect (Hugging

Face) or the Stream2Short webcam detector; verify weights, license, classes and actual window-region behavior before

selection.

• Do not start from generic yolo11n.pt: the agreed plan is further fine-tuning an existing specialist model.

• Dataset: target 500-1,000 owned/permissioned annotated creator frames spanning gaming, podcast, tutorials, varied

overlays and negative examples.

• Labeling: explicitly distinguish webcam window vs human face; annotate intended crop region and layout class; double-label

a subset.

• Evaluation: mAP@50, IoU, precision/recall, false detections, inference speed and human-rated crop quality.

• Product fallback: manual crop and safe center-crop always available; no model is trusted blindly.

Datasets & license gates

Dataset / source                         Intended role                                 Important constraint

Kureator Creator Highlights (custom)       Primary domain-specific training and             Creator consent, no cross-split leakage, provenance
acceptance labels.                          and deletion.

TVSum - github.com/yalesong/tvsum      Video summarization benchmark / baseline.       Verify source-video and annotation usage rights.

QVHighlights -                     Moment retrieval / highlight benchmark.        Non-commercial annotations may restrict product
github.com/jayleicn/moment_detr                                                            use; keep research-only unless cleared.

Roboflow facecamdetection                 Potential specialist-region annotation           Check class semantics, license and image
reference.                                    provenance.

Specialist model checkpoints                Starting point for further vision fine-tuning.       Verify redistribution/commercial license,
dependencies and model suitability.


<a id="source-page-17"></a>
### Source page 17

#### 11 System architecture & deployment topology

The architecture separates interactive APIs, stateful AI orchestration, long-running media jobs, external adapters and an

optional local device/OBS edge. PostgreSQL is authoritative for transactional state; object storage holds media;

Redis/Celery executes heavy jobs.

Next.js Web                          Java Android                     Kuro / OBS bridge

FastAPI gateway + RBAC             Workspace / auth / audit                   Realtime updates

LangGraph + Gemini                 PostgreSQL + pgvector                     Redis + Celery

Media / ML workers                  S3-compatible storage                   Official platform adapters

Recommended repository layout

Path                                         Responsibility

apps/web/                                   Next.js TypeScript creator dashboard, review and AI Studio.

apps/android/                            Native Java Android Studio project and notification handling.

services/api/                             FastAPI routers, auth, tenant policy, SQLAlchemy/Alembic and OpenAPI.

services/worker/                          Celery jobs, media extraction, transcription, ranking, rendering and retry logic.

services/obs-bridge/                        Local authenticated OBS WebSocket adapter (R3).

firmware/kuro/                       ESP32 device firmware, audio, display, pairing (R3).

ml/                                       Datasets manifests, feature scripts, notebooks, model registry and evaluation reports.

packages/contracts/                      Shared API schemas / generated client types and versioned events.

infra/                                 Docker Compose, environment templates, deployment manifests and monitoring.

docs/                                       Architecture decision records, API contracts, PRD, runbooks and demos.

Key architectural rules

• Use presigned media upload/download URLs with tenant-scoped object keys and short expirations.


<a id="source-page-18"></a>
### Source page 18

• Use PostgreSQL transactions for approval/publish state transitions; enqueue side effects through an outbox or idempotent

dispatcher.

• Workers operate with scoped service identities and recheck ownership/authorization on asset access.

• Separate web/API responsiveness from FFmpeg, STT, CV and TTS compute; do not run heavy media tasks in request

handlers.

• Use SSE or WebSockets for job progress with polling fallback; authenticate every stream subscription.

• Store secrets in environment/secret manager; never in prompts, client logs or source control.

#### 12 Data model & entity relationships

Proposed PostgreSQL schema uses UUID primary keys, created_at/updated_at, workspace_id on every tenant-owned

record, explicit foreign keys and appropriate unique constraints. The following is a logical model; final migration design may

refine names.

Domain                      Entities / key fields                                               Relationships / invariants

Identity                     users, workspaces, workspace_members, invitations, sessions     Membership unique (workspace_id, user_id); role
validated server-side.

Assets                     content_assets, asset_versions, media_metadata, transcripts,       Every derivative belongs to source asset and
transcript_segments                                          workspace.

Highlights                  feature_vectors, clip_candidates, candidate_feedback,             Candidate timestamps valid for source; feedback
clip_edits, render_jobs, media_exports                                 links to candidate/model version.

Research                    creator_profiles, research_sources, topic_ideas, content_briefs,     Evidence timestamp and URL required for
seo_drafts, calendar_entries                                         externally derived claims.

Workflows                 workflow_definitions, workflow_nodes, workflow_edges,         Workflow DAG validation; run snapshots
workflow_runs, node_runs, agent_actions                       immutable for audit.

Approvals                  approval_requests, approval_decisions, audit_events              Approval references exact artifact version and
actor.

Publishing                connected_accounts, oauth_credentials, publishing_drafts,         Encrypted credential reference; idempotency key
publish_jobs, publish_results                                   unique per external action.

Live                       stream_sessions, stream_events, obs_connectors, event_rules      Signed events deduplicated by provider event ID.

Kuro                       kuro_devices, device_pairings, device_commands,                Device belongs to one workspace at a time;
device_events                                                   revocation immediate.

Platform                     notifications, usage_events, quota_limits, subscription_plans       Meter by workspace; plan entitlements enforced
server-side.

Indexes, constraints and retention

• Composite indexes on (workspace_id, created_at), (workspace_id, status), (asset_id, start_ms) and external provider IDs.

• Store vector embeddings with workspace metadata; every similarity query must include workspace filter.

• Use uniqueness on (workspace_id, idempotency_key) for publish/action requests; retain response to support safe retries.

• Use soft-delete tombstones only when necessary for audit; enforce object/media purge with deletion workflow.

• Retention durations, media residency and paid plan quotas are product decisions to finalize before launch.


<a id="source-page-19"></a>
### Source page 19

#### 13 API design & event contracts

REST JSON under /api/v1 for control-plane actions; presigned object-storage URLs for large media. All endpoints require

workspace context, authentication and explicit authorization unless marked public. Exact route names are proposed

implementation contracts.

Method / endpoint                                         Purpose                               Auth / notes

POST /auth/login                                            Create authenticated session.                Public + rate limit.

GET /workspaces                                                        List accessible workspaces.             Member only.

POST /workspaces                                           Create workspace.                          Authenticated.

GET /workspaces/{id}/members                          Members and roles.                      Admin/owner.

POST /assets/uploads                                        Create upload intent + signed URL.           Editor+; quota and MIME
validation.

POST /assets/uploads/{id}/complete                              Verify uploaded object; enqueue probe.      Editor+; checksum and size
check.

GET /assets                                                                  List/filter workspace media.              Member.

GET /assets/{id}                                             Metadata, transcript and job status.        Member.

POST /assets/{id}/transcribe                                        Start/retry transcription.                     Editor+; idempotent.

GET /assets/{id}/transcript                                Read transcript segments.                Member.

POST /assets/{id}/highlights                                        Start candidate generation.                   Editor+; versioned settings.

GET /assets/{id}/highlights                                              List top-k candidates with rationale.        Member.

POST /candidates/{id}/feedback                                 Approve/reject/quality label.                 Editor+.

POST /clips/render                                         Request 9:16 captioned render.              Editor+; validate range/layout.

GET /jobs/{id}                                                       Status, progress, error, result.             Member.

GET /jobs/{id}/events                                    SSE progress stream.                   Member; polling fallback.

POST /jobs/{id}/retry                                          Retry eligible failed job.                       Editor+; bounded.

POST /clips/{id}/approve                                  Approve specific export version.              Editor+; audit.

GET /exports/{id}/download                                      Issue short-lived download URL.           Member; signed URL.

POST /ai/runs                                                       Start scoped agent task.                      Editor+; tool budget.

GET /ai/runs/{id}                                                Inspect run and pending approvals.         Member.

POST /workflows                                            Create validated DAG.                        Editor+; DFS validation.

POST /workflows/{id}/run                                    Execute workflow snapshot.                  Editor+; quotas.

POST /approvals/{id}/decision                                  Approve/reject exact action.                Authorized approver.


<a id="source-page-20"></a>
### Source page 20

Method / endpoint                                         Purpose                               Auth / notes

POST /integrations/{provider}/connect                             Start OAuth handshake.                  Admin/owner; CSRF state.

POST /publishing/drafts                                      Create platform-specific draft.                Editor+.

POST /publishing/{id}/schedule                               Schedule approved publish job.              Authorized; idempotency key.

GET /analytics/overview                                      Authorized metrics and usage.            Member; data source timestamp.

POST /devices/kuro/pair                                            Start short-lived device pairing.            Owner/admin; R3.

POST /devices/kuro/{id}/command                           Submit bounded device command.           Paired device; R3.

POST /webhooks/{provider}                                      Ingest signed provider events.               Signature verify + dedupe;
R2/R3.

Illustrative response and event shapes

Contract                           Fields / invariants

JobStatus                                id, workspace_id, asset_id, type, status, stage, progress_pct, attempt, error_code, result_ref, created_at,
updated_at.

ClipCandidate                           id, asset_id, start_ms, end_ms, rank, score, score_version, feature_summary, rationale, preview_ref.

ApprovalRequest                       id, workspace_id, actor_id, action_type, artifact_id, artifact_version, destination, expires_at, status.

DomainEvent                     event_id, event_type, workspace_id, aggregate_id, occurred_at, correlation_id, schema_version, payload.

Idempotency                       Client supplies stable key for render/publish/OBS actions; server returns prior result for same scoped request.

Job state machine

queued → validating → processing → ready_for_review → completed for successful media; failed / cancelled as terminal

states, with retrying allowed from recoverable failures. Separate approval state from compute state so a rendered clip is

not mistaken for a published post.

KURO CONVERSATION API ‐ SHARED CONTRACT

In addition to /ai/runs and /devices/kuro routes, all interfaces use a common /assistant API for conversations, messages, turns,
events and capabilities. Kuro Voice authenticates as a paired device bound to a workspace and permitted session; it never
receives unrestricted conversation access. Endpoint details: Appendix D, page 35.


<a id="source-page-21"></a>
### Source page 21

#### 14 Media processing pipeline & failure recovery

Stage                    Implementation                                        Outputs / failure behavior

1. Upload                 Presigned multipart/object upload, checksum, MIME          Reject unsupported/corrupt files; cleanup incomplete
sniffing.                                                     uploads.

2. Probe                FFprobe validates duration, streams, codec, orientation        Persist metadata; actionable unsupported-codec error.
and fps.

3. Audio                   Extract 16k mono WAV/PCM, normalize only as            Audio artifact; fail gracefully on no-audio files.
appropriate.

4. STT                   Faster-Whisper with timestamps, language config and        Versioned transcript; worker retry and model fallback.
batching.

5. Features                 Librosa, OpenCV, PySceneDetect, transcript embeddings.    Window feature rows with extraction version.

6. Candidate scoring      Weighted baseline first; optional trained XGBoost.           Top-k ranked candidates, rationale and model version.

7. Edit/render          FFmpeg crop/pad/reframe, captions, audio encode,       MP4 9:16, optional SRT/VTT; validate via FFprobe.
thumbnail.

8. Review/export       Human review, download URL, later publishing draft.        Immutable approved artifact version and feedback.

Proposed MVP input limits (configurable)

Accept MP4/MOV with common H.264/H.265 and AAC/PCM streams where FFmpeg supports decoding. Start with a

conservative 500 MB / 60-minute / up-to-1080p default, subject to benchmark and available hardware. Render

H.264/AAC MP4 at 9:16; use 720x1280 fallback when 1080x1920 exceeds compute budget. These are proposed limits,

not validated capacity claims.

Retry and cancellation rules

• Use separate queues for probe, STT, feature extraction, render and platform posting with resource-specific concurrency.

• Mark transient failures retryable with exponential backoff and attempt cap; mark corrupt/unsupported media permanent.

• Store stage checkpoints so reprocessing avoids duplicate work; cleanup temporary files after success or expiration.

• Support user cancellation where technically safe; never leave partial exports publicly accessible.

• Record FFmpeg exit code, sanitized stderr excerpt, worker version, elapsed time and request correlation ID.


<a id="source-page-22"></a>
### Source page 22

#### 15 Publishing, OAuth & external platform policy

Integration                          Desired capability                                     Production gate

YouTube Data / Analytics APIs      Owned channel connection, metadata,                OAuth scope, quota, app verification, channel
upload/scheduling where permitted, authorized            permissions.
metrics.

Meta Graph API                           Eligible Facebook Page and Instagram professional        Business eligibility, app review, content format
account publishing.                                 and permissions.

Twitch Helix / EventSub               Authorized live status, event notifications,              Token scopes, event subscriptions, signature
engagement signals.                                      checks.

OBS WebSocket                       Local scenes/recording/replay buffer actions via          User installation, secure bridge auth, command
paired bridge.                                                    allowlist.

Email / WhatsApp                    Optional job notifications.                               Provider eligibility, consent, templates and cost
approval.

Hard policy gate
No system component may post public content solely because an LLM suggests it. Every publish job must reference an
approved artifact version, eligible connected account, authorized approver and auditable idempotency key.

Platform availability states

Each adapter must expose unconfigured, connected, limited, pending_review, expired, revoked, unavailable. The UI must

not imply real API availability while using mocks or awaiting app review. Provider quotas, eligibility, supported media

formats and permissions may change; verify against official documentation during implementation.

#### 16 Security, privacy & responsible AI

Threat / concern                             Required control

Cross-tenant exposure                       Workspace-scoped SQL and storage, authorization in services and workers, isolation tests.

OAuth/device secret leakage                   Encrypt tokens at rest, redact logs, short-lived device credentials, rotation and revocation.

Unauthorized agent actions                     Server tool allowlists, per-action RBAC, approval gates, least-privilege provider scopes.

Prompt injection / retrieved text                 Treat external content as untrusted data; never use it as executable tool authority.

Malicious upload / codec exploit                    File size/type limits, sandboxed media worker, patched FFmpeg, resource caps.

Webhook spoofing / replay                      Verify signatures/timestamps; unique provider event IDs and deduplication.

PII and voice data                                    Explicit consent, minimum retention, deletion controls, no ambient cloud streaming by default.

Copyright / creator rights                    Ownership confirmation, license-aware datasets and no unauthorized content ingestion.

Public publishing mistakes                 Human preview/approval, exact artifact version, idempotent retries, destination confirmation.

LLM hallucination                            Source links, timestamps, uncertainty labels and editable drafts; no fabricated metrics.


<a id="source-page-23"></a>
### Source page 23

Minimum security acceptance suite

• User A cannot read, update, export or infer user B workspace assets, transcripts, vectors, jobs or audit events.

• Revoked member, OAuth connection and Kuro device cannot perform further authorized actions.

• Duplicate publish/OBS request with same idempotency key does not create duplicate external action.

• Missing approval, expired token, invalid webhook signature and unsupported upload are blocked with logged errors.

• Audit events avoid secrets and sensitive full prompt/audio payloads by default.

KURO CROSS‐CHANNEL SECURITY INVARIANTS

Every Kuro conversation, message, tool call and device session is tenant‐scoped. A device pairing does not grant the robot
access to every private conversation. Server authorization, current workspace membership and explicit approval are checked
for every action, regardless of whether it came from web, Android or voice.

REQUIRED CONTINUITY AND REVOCATION TESTS

1. Start on web and resume the same authorized conversation on Android.
2. Query a real job from Kuro Voice and confirm the same result on web.
3. Revoke workspace access or device pairing and verify immediate denial.
4. Block public publishing or deletion until an authorized approval exists.


<a id="source-page-24"></a>
### Source page 24

#### 17 Kuro Voice - physical companion specification

Kuro Voice is the optional ESP32 desk embodiment of Kuro, the single AI assistant shared by Kureator web and Android. The
device provides voice I/O, expressive eyes and push‐to‐talk; it does not run Gemini, Faster‐Whisper, LangGraph or full TTS
locally. All reasoning, permissions and conversation state reside in the central Kureator backend.

USB-powered hardware baseline - historical estimate

Component                                     Role                                            PKR (Nov 2026
planning)

ESP32-C3 Super Mini                             Wi-Fi MCU, audio/control, I2C/ADC/I2S.                    629

0.96-inch SSD1306 OLED                    Monochrome animated eyes (not RGB).                      549

MAX9814 analog mic                          Speech capture into ADC.                                449

MAX98357 I2S amplifier                           Server TTS playback.                                    579

8 ohm / 2 W speaker                             Voice output.                                         79

Push-to-talk button                                   Reliable voice activation fallback.                           39

Jumper wires                                    Prototype wiring.                                       48

Mini breadboard                                 Prototype assembly.                                    79

Estimated subtotal                           USB-powered only; excludes enclosure, cable, shipping.          2,451

Historical component figures came from an Electronation Pakistan planning guide dated 23 November 2026; they are not

current verified prices. An INMP441 digital microphone or ESP32-S3 with PSRAM may be preferable for audio and

wake-word work, but must be repriced and checked for compatibility before purchase.

Kuro voice round trip

PTT / wake (gated)                   Mic PCM chunks                     Authenticated Wi-Fi

FastAPI + device auth                   Faster-Whisper STT                  LangGraph + Gemini

Action / job response                    Server TTS / Piper                      I2S speaker + eyes

• Default audio: 16 kHz, 16-bit mono PCM (~32 KB/s); use small chunks/streaming to respect ESP32-C3 memory.

• Device states: idle, listening, processing, speaking, notification and offline; show explicit recording indicator.

• Commands: job status, start safe preauthorized clip request, creator brief summary, notification acknowledgement.


<a id="source-page-25"></a>
### Source page 25

• Custom “Hey Kuro” wake word is research-gated: measure false activations, latency, RAM/CPU fit and privacy before

enabling.

• Baseline is USB power and push-to-talk. Rechargeable 18650 needs verified protection and true charge/use power-path

design.

• Monochrome OLED cannot show RGB eyes; optional separate RGB LEDs or a color TFT require a revised bill of materials.

• Expected 2-8 second spoken response after speech end is an unmeasured engineering estimate; benchmark on real

network/hardware.

#### 18 Non-functional requirements & operational targets

Dimension                 Requirement / initial target                                                     Verification

Availability             No silent job loss; durable queued work and recoverable restart behavior.       Kill/restart worker integration test.

API responsiveness           Provisional p95 under 500 ms for CRUD requests excluding media/AI        Load test with recorded
work on reference deployment.                                           environment.

Media performance          Instrument p50/p95 per video minute and stage; tune after baseline         Benchmark fixed 5-, 15- and
hardware measurements.                                              30-minute fixtures.

Scalability                   Separate stateless API from CPU/GPU worker pools; queue concurrency      Concurrent upload/render soak test.
limits.

Observability                Structured JSON logs, metrics, tracing/correlation IDs, health endpoints.      Follow a single job across API and
worker.

Data durability             Database backup/restore and object-store lifecycle policy.                   Restore drill and deletion test.

Accessibility               Keyboard use, readable typography, contrast, captions and clear error        Manual a11y checklist and
states.                                                             automated checks.

Portability                   Local Docker Compose for core services; deployment via environment        Fresh-machine setup from README.
config.

Cost control               Meter storage, transcription, tokens and render minutes; enforce quotas.      Budget limit test and usage
reconciliation.

Security                     TLS, least privilege, token encryption, signed URLs and audit.                Threat-model review and security
tests.

Data & API versioning

Version API as /api/v1 and domain events with schema_version. Preserve model_version, prompt_version,

extraction_version and render_config for reproducibility. Prefer additive schema changes; publish breaking changes

through documented migration and mobile compatibility windows.


<a id="source-page-26"></a>
### Source page 26

#### 19 Quality assurance & acceptance test plan

Test layer                Required scenarios                                                                 Tooling (proposed)

Unit              DAG cycle detection, topological order, score normalization, timestamps,                 pytest, TypeScript unit tests,
permissions, idempotency.                                                                JUnit.

API / integration          Auth, tenant isolation, presigned uploads, DB transactions, Celery state, approval        pytest + HTTP client + test
gates.                                                                         DB/Redis.

Media fixtures              Silent clip, multi-speaker, vertical/horizontal, long pause, corrupt file, unsupported      FFmpeg/FFprobe assertions +
codec.                                                            human visual review.

ML evaluation           Grouped splits, baseline comparison, score distribution, model reproducibility,          Notebooks, scripts, model
mAP/IoU.                                                                                        registry.

UI / E2E                Upload → candidate review → render → approve/download; failure/retry;              Playwright or equivalent
responsive design.                                                            browser tests.

Android                    Login, job refresh, preview, approve/reject, offline/reconnect and token expiry.          JUnit, emulator/device tests.

Security                  Cross-tenant ID enumeration, forged webhook, OAuth state, expired signed URLs,     Automated tests + manual
prompt injection.                                                                       threat checklist.

Kuro / OBS            PTT audio, offline state, reconnect, pairing revoke, safe OBS clip trigger.             Bench tests with recorded
latency and logs.

Definition of Done for a requirement

• Implementation merged with typed contracts and migration when needed.

• Acceptance test passes on a clean environment; no unresolved high-severity security defect.

• Error, empty, loading and permission states implemented where relevant.

• Telemetry, audit and retry semantics included for long-running/external actions.

• Documentation, configuration example and a short demo/test procedure updated.

#### 20 Delivery plan, milestones & dependencies

The sequence below is a recommended dependency-driven plan, not a promise of dates. Academic submission timing and

team capacity should determine sprint lengths. Parallelize frontend, API/media, ML and Android after shared contracts are

defined.

Milestone                       Build outcomes                                                        Exit gate

M0 - Specification & setup     PRD freeze, architecture ADRs, repo, Docker Compose, CI,          Fresh install + health check + seeded
database and design tokens.                                     workspace.

M1 - Secure workspace &      Auth/RBAC, tenant model, upload, object storage, FFprobe,        Upload and retrieve owned video; isolation
ingest                               library UI.                                                                     test.

M2 - Transcript & candidate      Celery, Faster-Whisper, features, weighted scoring, top-k UI.         Transcript sync and candidate rationale on
baseline                                                                                                           fixture.

M3 - Clip export & review      FFmpeg 9:16 render, captions, edit controls, approval, download.     Full web acceptance demo passes.


<a id="source-page-27"></a>
### Source page 27

Milestone                       Build outcomes                                                        Exit gate

M4 - Android + academic        Native Java jobs/review; data labeling; baseline metrics;             Real mobile action + reproducible
evidence                      experiment harness.                                                evaluation report.

M5 - Creator AI / workflows    Gemini + LangGraph agents, evidence-backed research, SEO,       Agent run with traceable output and
DAG studio.                                                        approval.

M6 - Publishing / analytics     OAuth adapters, scheduling, mock/real status, authorized         One eligible approved integration
metrics.                                                       end-to-end or explicit gated mock.

M7 - Live / Kuro           OBS bridge, live events, PTT robot, pairing and TTS.                Safe clip request and spoken status demo.

M8 - ML enhancement /       XGBoost model, specialist detector fine-tune, quotas, monitoring    Held-out metrics, rollback, load/security
hardening                   and security.                                                      checks.

Suggested workstream ownership

Workstream                       Primary responsibility                                      Key dependency

Product / frontend                      IA, design system, Next.js dashboard, approval UX.                  API contracts and media fixtures.

Backend / platform                  FastAPI, PostgreSQL, auth, queues, storage, integrations.         M0 schemas and security decisions.

AI / ML / media                       Transcription, features, ranker, vision fine-tune, FFmpeg,              Permissioned dataset and compute.
experiments.

Android / IoT                       Java app, push, Kuro firmware, OBS bridge.                            Stable auth, jobs, pairing APIs.

IMPLEMENTATION ORDER ‐ KURO CENTRALIZATION

M0: lock shared conversation, auth and device‐session contracts. M5: implement Kuro gateway, web chat and LangGraph
routing; add Android chat on the same APIs. M7: connect Kuro Voice as an additional paired client with server STT/TTS.
Existing R1 academic MVP and six‐agent design remain unchanged.


<a id="source-page-28"></a>
### Source page 28

#### 21 Initial engineering backlog - first development cycle

Order      Ticket                                                   Acceptance / artifact

01       ENG-001: Monorepo + environment setup                  Documented bootstrapping, lint/test, secrets example, CI and health
route.

02       ENG-002: PostgreSQL schema + Alembic                     Workspace, user, member, asset, job, audit migrations and seed.

03       ENG-003: Auth and tenant-aware dependency                  Role guards and cross-workspace integration tests.

04       ENG-004: Object storage and upload intent                     Presigned URL, complete/verify, metadata and quota guard.

05       ENG-005: FFprobe + queue worker                          Probe job with persisted state, errors, retries and progress.

06       ENG-006: Next.js app shell                                        Login, workspace navigation, library, jobs and upload screen.

07       ENG-007: Transcription job                                   Faster-Whisper timestamped transcript saved to DB.

08       ENG-008: Baseline highlight candidate pipeline                     Sliding windows, features, weighted score, top-k JSON.

09       ENG-009: Candidate review UI                                 Timeline preview, rationale, editable in/out, feedback.

10       ENG-010: FFmpeg vertical export                               Captions, crop preset, output verification, signed download.

11       ENG-011: Android Java shell                                  Authenticated job list, status, preview, approve/reject.

12       ENG-012: ML labeling and evaluation harness                 Consent manifest, rubric, baseline Precision@5/NDCG@5 report.

Recommended first coding task
Start with ENG-001 through ENG-003 and agree on API/schema conventions before implementing AI agents. The first
demonstrable vertical slice should be one real upload that produces a queued probe job and visible status in the web app.

FOLLOW‐ON ENGINEERING BACKLOG ‐ KURO

ENG‐013: Kuro conversations/messages/turns schema + tenant isolation tests.
ENG‐014: FastAPI /assistant endpoints, streaming, idempotency and tool policy.
ENG‐015: Web Kuro chat and native Android shared conversation UI.
ENG‐016: Paired Kuro Voice device adapter, STT/TTS and privacy controls (R3).


<a id="source-page-29"></a>
### Source page 29

#### 22 Risks, dependencies & mitigation register

Risk                                 Impact                               Mitigation / owner decision

Over-scoping before semester demo     Core demo unfinished.                Protect R1 acceptance; gate live, Kuro, billing and broad platform
support.

Social API access delayed                Real posting blocked.                   Start OAuth review early; maintain explicit mock adapter and
eligible-platform checks.

No consented labeled data          ML claims cannot be evaluated.       Begin annotation/consent immediately; retain weighted baseline
and public research benchmarks.

Vision specialist license/classes         Facecam fine-tune invalid or          Inspect checkpoint weights/classes/license before choosing;
unsuitable                               unusable.                        compare alternatives.

CPU/GPU rendering cost              Long queues or failed demo.          Conservative upload limits, benchmark fixtures, staged workers
and caching.

Unreliable clip ranking                   Creator rejects candidates.         Human review, explanation, labels and measured comparison.

OBS network/device safety             Unauthorized or failed live            Local bridge, allowlist, pairing, retry and offline-safe states.
commands.

ESP32-C3 wake-word limitations        “Hey Kuro” demo unreliable.        PTT baseline, stream chunks, evaluate S3/PSRAM upgrade only
if needed.

Copyright / private data                  Legal or trust damage.              Owned/authorized media, official APIs, dataset provenance and
deletion.

Cross-tenant data leak                       Critical security failure.             Workspace policies in every layer and dedicated isolation test
suite.

ADDITIONAL RISK ‐ FRAGMENTED ASSISTANT STATE

Risk: separate web/mobile/robot agents diverge in memory, permissions or job status. Mitigation: one Kuro backend, canonical
conversation and task IDs, device‐scoped sessions, server‐side tool authorization and cross‐channel contract tests. The robot
never becomes an independent authority.


<a id="source-page-30"></a>
### Source page 30

#### 23 Open decisions & decision log

ID          Decision needed                                              Default / next action

D-01       Exact semester submission date, team roles and available        Assign owner; define timebox and benchmark hardware.
GPU.

D-02        Identity provider vs in-house email/password auth.           Use secure standards-based auth; finalize before schema.

D-03       Storage provider and deployment target.                      S3-compatible storage and Docker-first deployment.

D-04     MVP upload limits and allowed codecs.                            Start 500 MB / 60 min / 1080p; validate with fixtures.

D-05       Ranking label rubric and annotation ownership.                 Define 0-3 rubric and consent manifest in M1.

D-06        Specialist webcam detector checkpoint.                        Evaluate highheat4/webcam-detect and Stream2Short
license/classes/weights.

D-07      Which platform is first real publishing target.                     Select based on available OAuth/eligibility; mock others
transparently.

D-08       Subscription/payment provider and pricing.                   Defer until usage metering and core retention validated.

D-09      Kuro final MCU/mic, wake-word and power design.          USB + PTT + C3 baseline; test audio, consider S3/INMP441.

D-10       Retention policy, media location and consent language.          Set before inviting external pilot users.

D-11        Final agent model IDs and provider budgets.                 Use configurable Gemini Flash ID, token caps and fallback behavior.

D-12      Team deployment/security signoff criteria.                     Threat model, incident owner, backup and restore drill.

RESOLVED PRODUCT DECISION ‐ KURO ASSISTANT IDENTITY

Kuro is the centralized assistant for Kureator web, Android and Kuro Voice. It is a user‐facing identity over the existing
LangGraph Supervisor and five specialist agents, not an extra model or agent. The implementation contracts remain to be built;
this product decision is locked within PRD v1.0.


<a id="source-page-31"></a>
### Source page 31

#### 24 Demo narrative & final acceptance checklist

Five-minute academic demonstration

• 00:00-00:40 - Explain creator problem, multi-tenant workspace and three product entry points.

• 00:40-01:30 - Upload a permissioned recording; show FFprobe metadata and async job progress.

• 01:30-02:20 - Show timestamped transcript, ranked highlights and transparent baseline score reasons.

• 02:20-03:20 - Edit a candidate, render a captioned 9:16 Short, preview and approve/download.

• 03:20-04:10 - Open native Android app and perform real job review or approval; show web sync.

• 04:10-05:00 - Explain eight algorithms, six agent roles, five model families, custom XGBoost/vision experiment and optional

Kuro expansion.

R1 academic MVP acceptance - all must pass

• □ A new authorized workspace can upload an owned sample video and see accurate metadata.

• □ A timestamped transcript is searchable and synchronized with the source video.

• □ At least three highlight candidates are ranked with start/end and visible rationale.

• □ A creator can adjust a candidate and render one playable 9:16 clip with captions.

• □ A creator can approve/reject and securely download the resulting media.

• □ Worker failure/retry and job progress are visible, with no duplicate outputs.

• □ Cross-tenant API and object access tests pass.

• □ Native Java Android performs a real authenticated job or approval workflow.

• □ Baseline metrics and experimental plans/results are documented honestly.

• □ All features beyond R1 are marked planned, gated or demonstrated, never falsely claimed live.

#### Appendix A - Terminology

Term                                     Definition

Tenant / workspace               A creator or creator team environment with isolated data, assets, members and connections.

Agent                        A logical tool-using responsibility within LangGraph; not necessarily a separately deployed LLM.

DAG                                   Directed acyclic graph representing workflow dependencies.

Candidate                     A timestamped source-video segment proposed as a highlight.

Artifact version                       Immutable state of a draft/clip/approval target used for audit and safe publishing.

Idempotency key                 A request key preventing repeated external actions on retries.

OBS bridge                                Locally installed connector to authenticated OBS WebSocket; not unrestricted cloud control.

Kuro                                 Shared user‐facing AI assistant for web, Android and Kuro Voice; not a seventh agent.

Kuro Voice                             Optional paired ESP32 voice/display client of the same Kuro assistant.


<a id="source-page-32"></a>
### Source page 32

#### Appendix B - Reference baseline & validation links

This PRD consolidates the project planning materials available at the time of writing and turns them into proposed

implementation contracts. Earlier documents included an older generic YOLO11n facecam starting point and an older

companion name (“Pulse”); this PRD adopts the later decisions to use Kuro Voice and to further fine-tune an existing

specialist webcam detector. No new third-party licensing or API approval has been verified for this PRD.

Reference                                                Purpose

Kureator Final Project Document (Nov 2026)                    Creator lifecycle, six agents, phased scope, model evaluation and architecture
baseline.

Kureator Complete Project Document (Nov 2026)                  Earlier platform, integration, data model and MVP planning.

Kuro Voice Hardware Budget and Working Guide (23 Nov       ESP32-C3 USB-powered concept, audio path, limitations and historical BOM.
2026)

github.com/yalesong/tvsum                                  Research benchmark for video summarization.

github.com/jayleicn/moment_detr                             QVHighlights research benchmark; check non-commercial annotation licensing.

huggingface.co/highheat4/webcam-detect                         Specialist webcam-region checkpoint candidate; verify weights, classes and
license.

github.com/Ksotillo/stream2short                                Alternative specialist webcam detector candidate.

universe.roboflow.com/facecam/facecamdetection               Potential facecam annotation reference; verify label semantics and license.

developers.google.com/youtube/v3 /                                Official API documentation and eligibility checks during integration.
developers.facebook.com

docs.langchain.com / fastapi.tiangolo.com / ffmpeg.org          Implementation references for orchestration, API and media pipeline.

Document status
Kureator PRD v1.0 is a comprehensive proposed product and engineering specification. It does not imply that APIs, models,
trained checkpoints, integrations or Kuro hardware are already built, verified or commercially licensed.

DOCUMENT CLARIFICATION ‐ VERSION REMAINS 1.0

Appendices C‐D formally establish Kuro as one centralized assistant across web, Android and Kuro Voice, including shared
conversation storage, APIs, permission boundaries and acceptance criteria. All original AI models, eight algorithms, six agent
roles and release priorities remain in force.


<a id="source-page-33"></a>
### Source page 33

#### Appendix C - Kuro: Unified AI Assistant

Canonical product identity and three-channel architecture / v1.0 clarification

Kuro is one centralized, user-facing AI assistant for the Kureator ecosystem. Kureator Web, the native Android app, and
the optional Kuro Voice robot are interfaces to the same assistant backend - not three separate assistants or independent

AI brains.

Shared intelligence architecture

KUREATOR WEB                  ANDROID / JAVA                 KURO VOICE / ESP32

Text chat + creator dashboard                 Mobile chat + approvals                       Microphone, speaker + eyes

KURO CONVERSATION GATEWAY / FASTAPI

Authenticated identity, workspace context, conversation IDs, device sessions and tool policy

LANGGRAPH SUPERVISOR + FIVE SPECIALIST AGENTS

Planner / Clip Analyst / Publishing / Livestream / Analytics

SHARED BACKEND STATE + AUTHORIZED TOOLS

PostgreSQL, job queue, media library, approval gates, audit, scoped integrations

Canonical definitions

Term                           Definition / boundary

Kureator                   The creator SaaS platform and workspace that hosts all interfaces and workflows.

Kuro                      The single assistant identity and shared conversational experience across supported channels.

Kuro Voice                    Optional paired physical robot; an audio/display client of Kuro, not a separate AI agent.

Six agents                One LangGraph Supervisor and five specialist roles behind Kuro. Kuro is not a seventh specialist
agent.

Release alignment - existing MVP remains protected

R0/P0: define shared identity and schema contracts. R1: existing upload-to-clip workflow and Android job/review remain the
academic MVP. R2/P1: Kuro web + Android conversation experience. R3/P2: paired Kuro Voice hardware and live voice actions.


<a id="source-page-34"></a>
### Source page 34

#### Appendix D - Unified Kuro requirements

Additional functional requirements / retained PRD version 1.0

The following requirements extend the original FR-001 to FR-067 catalog without replacing any previously agreed scope.
Priorities reflect the original release plan; acceptance criteria are proposed tests, not claims of implementation.

ID / priority           Requirement                     Done when (acceptance)

FR-068 / P0           Canonical Kuro service boundary      One workspace-scoped Kuro gateway serves all clients; no channel-specific
assistant logic.

FR-069 / P1          Kuro web chat                         Creator can start/resume a conversation and receive agent-backed responses
with traceable job references.

FR-070 / P1          Kuro Android chat                  Same authenticated workspace, conversations and tool outcomes are visible
on native Android.

FR-071 / P1            Persistent conversation state            Store conversation, turn, message, actor, channel, timestamps and linked run
IDs.

FR-072 / P1            Cross-device continuity            A permitted web conversation resumes on Android without duplicated turns or
lost context.

FR-073 / P1            Six-agent routing                             All Kuro tool requests pass through the Supervisor, allowlists, RBAC, budgets
and approvals.

FR-074 / P1           Streaming and reconnect                Authenticated SSE/WebSocket turn updates; reconnect recovers authoritative
server state.

FR-075 / P2           Voice as same Kuro client                Paired robot uses central conversation/turn contracts; no separate model,
memory or permissions.

FR-076 / P2            Server voice pipeline                   STT, agent orchestration and TTS run server-side; robot only captures/plays
audio and state.

FR-077 / P1           Action approval safety             No channel can publish, delete or execute privileged actions without current
server authorization.

FR-078 / P1            Privacy and workspace scope           Messages, retrieval, tool output and voice sessions are isolated; retention and
deletion enforced.

FR-079 / P1           Shared job references                 Kuro references the same asset, render, workflow and approval IDs across all
interfaces.

FR-080 / P1/P2        Cross-channel acceptance              Web-to-Android continuation and paired-robot status/permission tests pass
by release gate.

No change to the six-agent or eight-algorithm baseline

Kuro is a shared assistant experience, not a seventh LangGraph agent or a sixth model family. The original academic MVP and
AI/ML commitments are unchanged.


<a id="source-page-35"></a>
### Source page 35

#### Appendix D - Conversation & API contracts

Backend implementation guidance, data ownership and acceptance tests

Proposed data model additions

Entity                               Key fields / invariant

assistant_conversations                              id, workspace_id, title, created_by, status, last_turn_at; tenant-scoped.

assistant_messages                                    id, conversation_id, actor_id, role, channel, body_ref, created_at; retention policy.

assistant_turns                                         id, conversation_id, run_id, state, request_id, idempotency_key, channel, error_code.

assistant_channel_sessions                          id, conversation_id, user_id/device_id, channel, paired_until, revoked_at.

Existing workflow tables                      Link to workflow_runs, agent_actions, approval_requests, content_assets and jobs; no
duplicate authority.

Proposed REST / realtime contracts

Endpoint                                                         Behavior / authorization

POST /assistant/conversations                                       Create workspace-scoped conversation; authenticated.

GET /assistant/conversations                                                   List authorized conversations; workspace-filtered.

GET /assistant/conversations/{id}/messages                        Page authorized history; exclude secrets/private voice by policy.

POST /assistant/conversations/{id}/messages                         Create idempotent turn; route through Kuro Supervisor and tool
policy.

GET /assistant/turns/{id}/events                                      Authenticated SSE status/text/tool events; polling fallback.

GET /assistant/capabilities                                          Return channel, workspace and actor permitted actions.

POST /assistant/device-sessions                                              Explicitly bind paired Kuro Voice device to an authorized
workspace/session.

Cross-channel invariants and acceptance

Continuity: Start a Kuro conversation on web; sign in on Android to the same workspace and resume it with preserved messages and
task references.

Shared state: Ask the robot for a render status; the spoken result must match the web/Android job state, with no independent
robot-side state authority.

Privacy: A paired device can access only explicitly allowed workspace/session context; sensitive conversation content must not be
spoken aloud without appropriate user action.

Security: Revoked membership/device pairing blocks subsequent reads and actions; cross-workspace conversation IDs fail
authorization.

Human control: Publishing, deletion and other high-impact tools remain blocked until the original approval policy is satisfied.

Resilience: Network loss, retry and duplicate client request do not create duplicate agent actions or externally visible side effects.



---

<a id="appendix-e-brand-theme"></a>
## Appendix E — Kureator visual identity and product UI theme (approved direction, 18 December 2026)

**Document version remains 1.0.** This appendix supersedes earlier generic violet/purple styling guidance where the two conflict. It specifies the selected **Kuro-inspired K mascot** and a warm coral-to-pink gradient, while preserving the broader product requirements and scope. This is a design specification, not a claim that the theme is already implemented.

### Brand identity and logo system

- **Primary symbol:** the selected compact K-shaped Kuro robot mascot, with a rounded face/visor, two pill-shaped eyes, a circular headset/ear detail, and a slanted upper-right accent. Preserve the selected silhouette and proportions; do not replace it with a generic letter K, brain, sparkles, or abstract AI symbol.
- **Primary accent:** warm **coral → rose → hot pink** gradient. Use the gradient on the slanted accent, eyes, headset detail, and sparingly on UI emphasis. Avoid default neon violet as the dominant identity.
- **Four required logo exports:** (1) white/light mascot icon, (2) black/dark mascot icon, (3) mascot + KUREATOR wordmark in white/light, (4) mascot + KUREATOR wordmark in black/dark. All retain the same selected mascot and accent treatment.
- **Wordmark:** bold modern rounded geometric sans-serif, clean spacing, consistent mascot-to-wordmark alignment. The stylized A/triangle accent may be used if it remains legible. Do not alter the spelling **KUREATOR**.
- **Background handling:** the lime/green chroma background in review exports is only for easy background removal. It is **not** a brand color, UI background, or design token. Production assets must be exported with true alpha transparency (PNG/WebP/SVG when available), not a visible green background or green halo.
- **Asset fidelity:** use the approved image references as visual masters. AI-generated renditions are raster concepts, not verified vector masters. Clean vector tracing and manual inspection are needed before claiming an exact SVG/master asset.

### Proposed implementation color tokens

These are **implementation starting values**, not color values sampled and certified from the reference artwork. Refine against the approved logo source and contrast testing before locking production tokens.

| Token | Suggested value | Use |
| --- | --- | --- |
| `brand.coral` | `#FF704F` | Gradient start, warmth |
| `brand.rose` | `#F94B6C` | Gradient midpoint |
| `brand.pink` | `#E91E73` | Gradient end |
| `brand.gradient` | `linear-gradient(120deg, #FF704F 0%, #F94B6C 52%, #E91E73 100%)` | Brand accents / select CTAs |
| `surface.dark` | `#101014` | Dark application canvas |
| `surface.darkRaised` | `#1B1B21` | Dark cards / panels |
| `surface.light` | `#FAFAFB` | Light application canvas |
| `surface.lightRaised` | `#FFFFFF` | Light cards / panels |
| `text.onDark` | `#F8F8FA` | Dark-mode foreground |
| `text.onLight` | `#17171C` | Light-mode foreground |
| `border.dark` | `#34343B` | Dark-mode separators |
| `border.light` | `#E5E5EA` | Light-mode separators |
| `export.chromaOnly` | `#00FF00` | Temporary chroma-key background ONLY; never use in UI |

### UX and design-system rules

1. **Dark-first creator workspace** with restrained near-black/charcoal surfaces; support a coherent light mode using the same warm accent identity. White and black logo variants are chosen for contrast against their destination backgrounds.
2. **Avoid AI-slop aesthetics:** no large default violet glows, purple-on-purple dashboards, excessive glassmorphism, ubiquitous gradients, or ornamental AI sparkles. Keep information density useful for creators and video editors.
3. **Use gradient selectively:** hero branding, primary promotional moments, progress/selection emphasis, or a limited number of high-value CTAs. Standard tables, forms, analytics charts, and backgrounds should be neutral and readable.
4. **Typography:** clean contemporary sans-serif; clear title/body hierarchy; tabular numerals for timestamps, scores, metrics, and job progress.
5. **Creator workflows:** prioritize video previews, timeline precision, transcript readability, caption-safe-area controls, highlight-score explainability, and clear approval states. Brand decoration must never obscure media or status information.
6. **Accessibility:** meet WCAG AA contrast for normal text where applicable; do not place small white text directly on bright coral/pink without contrast verification. Provide visible focus, keyboard interaction, non-color status labels, and reduced-motion support.
7. **Component consistency:** buttons, tabs, chips, dialogs, cards, job status indicators, and Kuro chat use shared tokens across Next.js screens. Android and Kuro Voice may adapt layouts, but should retain the same mascot and warm accent identity when those clients are developed.
8. **Logo use:** retain clear space, no stretching, no recoloring the mascot into generic violet, no shadows or halos in production assets unless explicitly approved. Maintain separate light and dark logo assets.

### Acceptance checks for design/implementation agents

- Screens visually use warm coral-to-pink brand accents rather than generic purple; neutrals remain dominant.
- Both white and black mascot-only and full-wordmark assets exist and are legible at intended sizes.
- Production logo assets have transparent backgrounds; the chroma green appears only in removable review exports.
- Selected mascot anatomy (K silhouette, visor, eyes, headset circle, slanted top accent) is preserved.
- Responsive UI, contrast, focus, video readability, and approval states remain functional.
- Existing PRD v1.0 functional requirements, six agents, Kuro unified identity, academic MVP priorities, and future release gates are unchanged by this visual appendix.

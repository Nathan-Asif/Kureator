BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 0001_initial_media_and_jobs

CREATE TABLE media (
    id UUID NOT NULL, 
    workspace_id UUID NOT NULL, 
    owner_user_id UUID NOT NULL, 
    title VARCHAR(200) NOT NULL, 
    source_type VARCHAR(32) NOT NULL, 
    original_filename VARCHAR(255) NOT NULL, 
    storage_key VARCHAR(512) NOT NULL, 
    mime_type VARCHAR(128) NOT NULL, 
    file_size_bytes BIGINT NOT NULL, 
    duration_seconds FLOAT, 
    width INTEGER, 
    height INTEGER, 
    fps FLOAT, 
    video_codec VARCHAR(64), 
    audio_codec VARCHAR(64), 
    status VARCHAR(32) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_media_file_size_non_negative CHECK (file_size_bytes >= 0), 
    CONSTRAINT ck_media_status_valid CHECK (status IN ('pending', 'processing', 'ready', 'failed')), 
    UNIQUE (storage_key)
);

CREATE INDEX ix_media_owner_user_id ON media (owner_user_id);

CREATE INDEX ix_media_workspace_created ON media (workspace_id, created_at);

CREATE TABLE processing_jobs (
    id UUID NOT NULL, 
    media_id UUID NOT NULL, 
    workspace_id UUID NOT NULL, 
    job_type VARCHAR(64) NOT NULL, 
    state VARCHAR(32) NOT NULL, 
    progress INTEGER NOT NULL, 
    error_message TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE, 
    completed_at TIMESTAMP WITH TIME ZONE, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_processing_jobs_progress_range CHECK (progress >= 0 AND progress <= 100), 
    CONSTRAINT ck_processing_jobs_state_valid CHECK (state IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')), 
    FOREIGN KEY(media_id) REFERENCES media (id) ON DELETE CASCADE
);

CREATE INDEX ix_processing_jobs_media_id ON processing_jobs (media_id);

CREATE INDEX ix_processing_jobs_state ON processing_jobs (state);

CREATE INDEX ix_processing_jobs_workspace_id ON processing_jobs (workspace_id);

INSERT INTO alembic_version (version_num) VALUES ('0001_initial_media_and_jobs') RETURNING alembic_version.version_num;

-- Running upgrade 0001_initial_media_and_jobs -> 0002_transcripts_and_highlights

CREATE TABLE transcripts (
    id UUID NOT NULL, 
    media_id UUID NOT NULL, 
    workspace_id UUID NOT NULL, 
    language VARCHAR(32), 
    full_text TEXT NOT NULL, 
    model_size VARCHAR(32), 
    status VARCHAR(32) NOT NULL, 
    error_message TEXT, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_transcripts_status_valid CHECK (status IN ('pending', 'processing', 'ready', 'failed')), 
    FOREIGN KEY(media_id) REFERENCES media (id) ON DELETE CASCADE, 
    CONSTRAINT uq_transcripts_media_id UNIQUE (media_id)
);

CREATE INDEX ix_transcripts_status ON transcripts (status);

CREATE INDEX ix_transcripts_workspace_id ON transcripts (workspace_id);

CREATE TABLE transcript_segments (
    id UUID NOT NULL, 
    transcript_id UUID NOT NULL, 
    start_seconds FLOAT NOT NULL, 
    end_seconds FLOAT NOT NULL, 
    text TEXT NOT NULL, 
    sequence_number INTEGER NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_transcript_segments_start_non_negative CHECK (start_seconds >= 0), 
    CONSTRAINT ck_transcript_segments_end_gte_start CHECK (end_seconds >= start_seconds), 
    CONSTRAINT ck_transcript_segments_seq_non_negative CHECK (sequence_number >= 0), 
    FOREIGN KEY(transcript_id) REFERENCES transcripts (id) ON DELETE CASCADE, 
    CONSTRAINT uq_transcript_segments_transcript_seq UNIQUE (transcript_id, sequence_number)
);

CREATE INDEX ix_transcript_segments_transcript_seq ON transcript_segments (transcript_id, sequence_number);

CREATE TABLE highlight_candidates (
    id UUID NOT NULL, 
    media_id UUID NOT NULL, 
    workspace_id UUID NOT NULL, 
    start_seconds FLOAT NOT NULL, 
    end_seconds FLOAT NOT NULL, 
    score FLOAT NOT NULL, 
    rank INTEGER NOT NULL, 
    explanation TEXT NOT NULL, 
    scoring_method VARCHAR(64) NOT NULL, 
    features_json JSONB NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    PRIMARY KEY (id), 
    CONSTRAINT ck_highlight_candidates_start_non_negative CHECK (start_seconds >= 0), 
    CONSTRAINT ck_highlight_candidates_end_gt_start CHECK (end_seconds > start_seconds), 
    CONSTRAINT ck_highlight_candidates_score_range CHECK (score >= 0.0 AND score <= 1.0), 
    CONSTRAINT ck_highlight_candidates_rank_positive CHECK (rank >= 1), 
    FOREIGN KEY(media_id) REFERENCES media (id) ON DELETE CASCADE, 
    CONSTRAINT uq_highlight_candidates_media_method_rank UNIQUE (media_id, scoring_method, rank)
);

CREATE INDEX ix_highlight_candidates_media_rank ON highlight_candidates (media_id, rank);

CREATE INDEX ix_highlight_candidates_workspace_media ON highlight_candidates (workspace_id, media_id);

CREATE UNIQUE INDEX ix_processing_jobs_active_media_type ON processing_jobs (media_id, job_type) WHERE state IN ('queued', 'running');

UPDATE alembic_version SET version_num='0002_transcripts_and_highlights' WHERE alembic_version.version_num = '0001_initial_media_and_jobs';

COMMIT;


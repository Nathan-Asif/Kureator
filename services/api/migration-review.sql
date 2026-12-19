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

COMMIT;


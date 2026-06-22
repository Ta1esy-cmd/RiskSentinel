-- 风险检测任务表
CREATE TABLE IF NOT EXISTS risk_detection_tasks (
    task_id         VARCHAR(16) PRIMARY KEY,
    topic           TEXT NOT NULL,
    status          VARCHAR(20) DEFAULT 'pending',
    total_items     INTEGER DEFAULT 0,
    processed_items INTEGER DEFAULT 0,
    high_risk_count INTEGER DEFAULT 0,
    medium_risk_count INTEGER DEFAULT 0,
    low_risk_count INTEGER DEFAULT 0,
    risk_level      VARCHAR(10),
    risk_color      VARCHAR(10),
    rule_matched    TEXT,
    report_triggered BOOLEAN DEFAULT FALSE,
    report_task_id  VARCHAR(64),
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at    TIMESTAMP
);

-- 单条内容检测结果表
CREATE TABLE IF NOT EXISTS risk_detection_results (
    id              SERIAL PRIMARY KEY,
    task_id         VARCHAR(16) NOT NULL REFERENCES risk_detection_tasks(task_id),
    source_table    VARCHAR(100),
    source_id       VARCHAR(128),
    content_text    TEXT,
    platform        VARCHAR(50),
    rumor_confidence        FLOAT DEFAULT 0.0,
    cyberbullying_confidence FLOAT DEFAULT 0.0,
    improper_confidence     FLOAT DEFAULT 0.0,
    privacy_leak_confidence FLOAT DEFAULT 0.0,
    risk_tags           JSONB DEFAULT '[]',
    risk_tags_en        JSONB DEFAULT '[]',
    dominant_tag        VARCHAR(20),
    overall_harmfulness FLOAT DEFAULT 0.0,
    violation_segments  JSONB DEFAULT '[]',
    judgment_basis      TEXT,
    verdict             VARCHAR(20),
    multi_label         BOOLEAN DEFAULT FALSE,
    fusion_detail       JSONB,
    workflow_trace      JSONB DEFAULT '[]',
    rumor_detail        JSONB,
    cyberbullying_detail JSONB,
    improper_detail     JSONB,
    privacy_leak_detail JSONB,
    created_at          TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

ALTER TABLE risk_detection_results
    ADD COLUMN IF NOT EXISTS privacy_leak_confidence FLOAT DEFAULT 0.0,
    ADD COLUMN IF NOT EXISTS risk_tags_en JSONB DEFAULT '[]',
    ADD COLUMN IF NOT EXISTS fusion_detail JSONB,
    ADD COLUMN IF NOT EXISTS workflow_trace JSONB DEFAULT '[]',
    ADD COLUMN IF NOT EXISTS privacy_leak_detail JSONB;

CREATE INDEX IF NOT EXISTS idx_risk_results_task ON risk_detection_results(task_id);
CREATE INDEX IF NOT EXISTS idx_risk_results_harm ON risk_detection_results(overall_harmfulness);

-- 风险决策结果表
CREATE TABLE IF NOT EXISTS risk_decisions (
    id              SERIAL PRIMARY KEY,
    task_id         VARCHAR(16) NOT NULL REFERENCES risk_detection_tasks(task_id),
    risk_level      VARCHAR(10) NOT NULL,
    risk_level_cn   VARCHAR(20),
    risk_color      VARCHAR(10),
    trigger_report  BOOLEAN DEFAULT FALSE,
    report_type     VARCHAR(20),
    rule_matched    TEXT,
    high_risk_ratio FLOAT,
    category_summary JSONB,
    top_platforms   JSONB,
    suggestions     JSONB,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

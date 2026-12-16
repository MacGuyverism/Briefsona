-- Briefsona source catalog schema v3. Run on a new SQLite 3 database.
-- SQLite foreign-key enforcement is per connection: every client must turn it on.
-- IDs are application-supplied, canonical lowercase UUIDs (except category slugs).
-- UTC timestamps use ISO 8601 with a trailing Z. Unknown timestamps are NULL.
-- A completed source review and production eligibility are separate concepts.
PRAGMA foreign_keys = ON;
PRAGMA encoding = 'UTF-8';
BEGIN IMMEDIATE;
PRAGMA user_version = 3;

CREATE TABLE sources (
    source_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(source_id) = 36 AND source_id = lower(source_id)
        AND substr(source_id,9,1) = '-' AND substr(source_id,14,1) = '-'
        AND substr(source_id,19,1) = '-' AND substr(source_id,24,1) = '-'
        AND length(replace(source_id,'-','')) = 32
        AND replace(source_id,'-','') NOT GLOB '*[^0-9a-f]*'
    ),
    name TEXT NOT NULL CHECK (length(trim(name))>0),
    slug TEXT NOT NULL UNIQUE CHECK (length(slug)>0 AND slug NOT GLOB '*[^a-z0-9-]*' AND substr(slug,1,1)<>'-' AND substr(slug,-1,1)<>'-'),
    publisher TEXT NOT NULL CHECK (length(trim(publisher))>0),
    parent_organization TEXT,
    description TEXT NOT NULL,
    homepage_url TEXT NOT NULL CHECK (homepage_url LIKE 'https://_%' OR homepage_url LIKE 'http://_%'),
    canonical_domain TEXT NOT NULL CHECK (length(canonical_domain)>0 AND canonical_domain=lower(canonical_domain) AND canonical_domain NOT GLOB '*[/: @]*'),
    source_class TEXT NOT NULL CHECK (source_class IN ('GOVERNMENT', 'NEWS', 'UNIVERSITY', 'RESEARCH', 'NONPROFIT', 'COMMERCIAL', 'COMMUNITY', 'OTHER')),
    country_code TEXT NOT NULL CHECK (country_code GLOB '[A-Z][A-Z]'),
    language_code TEXT NOT NULL CHECK (length(language_code) BETWEEN 2 AND 255 AND language_code NOT GLOB '*[^A-Za-z0-9-]*' AND substr(language_code,1,1)<>'-' AND substr(language_code,-1,1)<>'-' AND instr(language_code,'--')=0),
    coverage_level TEXT NOT NULL CHECK (coverage_level IN ('LOCAL', 'REGIONAL', 'NATIONAL', 'INTERNATIONAL', 'GLOBAL')),
    licensing_status TEXT NOT NULL DEFAULT 'REVIEW_REQUIRED' CHECK (licensing_status IN ('APPROVED', 'APPROVED_WITH_CONDITIONS', 'REVIEW_REQUIRED', 'PROHIBITED', 'PAID_ONLY', 'UNAVAILABLE')),
    verification_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (verification_status IN ('PENDING', 'VERIFIED', 'FAILED', 'DISCONTINUED')),
    production_eligible INTEGER NOT NULL DEFAULT 0 CHECK (production_eligible IN (0,1)),
    created_at TEXT NOT NULL CHECK (
        typeof(created_at) = 'text' AND datetime(created_at) IS NOT NULL
        AND created_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(created_at) = 20 OR (
                length(created_at) BETWEEN 22 AND 29 AND substr(created_at,20,1)='.'
                AND substr(created_at,21,length(created_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    ),
    updated_at TEXT NOT NULL CHECK (
        typeof(updated_at) = 'text' AND datetime(updated_at) IS NOT NULL
        AND updated_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(updated_at) = 20 OR (
                length(updated_at) BETWEEN 22 AND 29 AND substr(updated_at,20,1)='.'
                AND substr(updated_at,21,length(updated_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    ),
    last_verified_at TEXT CHECK (last_verified_at IS NULL OR (
        typeof(last_verified_at) = 'text' AND datetime(last_verified_at) IS NOT NULL
        AND last_verified_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(last_verified_at) = 20 OR (
                length(last_verified_at) BETWEEN 22 AND 29 AND substr(last_verified_at,20,1)='.'
                AND substr(last_verified_at,21,length(last_verified_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    )),
    next_review_at TEXT CHECK (next_review_at IS NULL OR (
        typeof(next_review_at) = 'text' AND datetime(next_review_at) IS NOT NULL
        AND next_review_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(next_review_at) = 20 OR (
                length(next_review_at) BETWEEN 22 AND 29 AND substr(next_review_at,20,1)='.'
                AND substr(next_review_at,21,length(next_review_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    )),
    notes TEXT,
    compliance_requirements_implemented INTEGER NOT NULL DEFAULT 0 CHECK (compliance_requirements_implemented IN (0,1)),
    CHECK (julianday(updated_at) >= julianday(created_at)),
    CHECK (next_review_at IS NULL OR last_verified_at IS NULL OR julianday(next_review_at) >= julianday(last_verified_at)),
    CHECK (verification_status <> 'VERIFIED' OR last_verified_at IS NOT NULL),
    CHECK (production_eligible = 0 OR (
        verification_status = 'VERIFIED' AND licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS')
        AND (licensing_status <> 'APPROVED_WITH_CONDITIONS' OR compliance_requirements_implemented = 1)
    ))
);

CREATE TABLE source_endpoints (
    endpoint_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(endpoint_id) = 36 AND endpoint_id = lower(endpoint_id)
        AND substr(endpoint_id,9,1) = '-' AND substr(endpoint_id,14,1) = '-'
        AND substr(endpoint_id,19,1) = '-' AND substr(endpoint_id,24,1) = '-'
        AND length(replace(endpoint_id,'-','')) = 32
        AND replace(endpoint_id,'-','') NOT GLOB '*[^0-9a-f]*'
    ),
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE RESTRICT,
    endpoint_url TEXT NOT NULL CHECK (endpoint_url LIKE 'https://_%' OR endpoint_url LIKE 'http://_%'),
    endpoint_type TEXT NOT NULL CHECK (endpoint_type IN ('RSS', 'ATOM', 'REST_API', 'JSON', 'XML', 'HTML', 'DATASET')),
    endpoint_name TEXT NOT NULL CHECK (length(trim(endpoint_name))>0),
    authentication_required INTEGER NOT NULL DEFAULT 0 CHECK (authentication_required IN (0,1)),
    authentication_type TEXT NOT NULL DEFAULT 'NONE' CHECK (authentication_type IN ('NONE', 'FREE_API_KEY', 'OTHER')),
    registration_url TEXT CHECK (registration_url LIKE 'https://_%' OR registration_url LIKE 'http://_%'),
    documentation_url TEXT CHECK (documentation_url LIKE 'https://_%' OR documentation_url LIKE 'http://_%'),
    rate_limit_count INTEGER CHECK (rate_limit_count IS NULL OR (typeof(rate_limit_count)='integer' AND rate_limit_count>=1)),
    rate_limit_period_seconds INTEGER CHECK (rate_limit_period_seconds IS NULL OR (typeof(rate_limit_period_seconds)='integer' AND rate_limit_period_seconds>=1)),
    monthly_free_quota INTEGER CHECK (monthly_free_quota IS NULL OR (typeof(monthly_free_quota)='integer' AND monthly_free_quota>=1)),
    refresh_interval_seconds INTEGER CHECK (refresh_interval_seconds IS NULL OR (typeof(refresh_interval_seconds)='integer' AND refresh_interval_seconds>=1)),
    retention_period_seconds INTEGER CHECK (retention_period_seconds IS NULL OR (typeof(retention_period_seconds)='integer' AND retention_period_seconds>=0)),
    publication_frequency TEXT CHECK (publication_frequency IN ('CONTINUOUS', 'HOURLY', 'DAILY', 'WEEKLY', 'MONTHLY', 'IRREGULAR', 'OTHER')),
    publication_schedule TEXT CHECK (publication_schedule IS NULL OR json_valid(publication_schedule)),
    publication_timezone TEXT CHECK (publication_timezone IS NULL OR publication_timezone IN ('UTC','GMT') OR instr(publication_timezone,'/') > 0),
    supports_etag INTEGER CHECK (supports_etag IN (0,1)),
    supports_last_modified INTEGER CHECK (supports_last_modified IN (0,1)),
    last_success_at TEXT CHECK (last_success_at IS NULL OR (
        typeof(last_success_at) = 'text' AND datetime(last_success_at) IS NOT NULL
        AND last_success_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(last_success_at) = 20 OR (
                length(last_success_at) BETWEEN 22 AND 29 AND substr(last_success_at,20,1)='.'
                AND substr(last_success_at,21,length(last_success_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    )),
    last_checked_at TEXT CHECK (last_checked_at IS NULL OR (
        typeof(last_checked_at) = 'text' AND datetime(last_checked_at) IS NOT NULL
        AND last_checked_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(last_checked_at) = 20 OR (
                length(last_checked_at) BETWEEN 22 AND 29 AND substr(last_checked_at,20,1)='.'
                AND substr(last_checked_at,21,length(last_checked_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    )),
    last_http_status INTEGER CHECK (typeof(last_http_status)='integer' AND last_http_status BETWEEN 100 AND 599 OR last_http_status IS NULL),
    full_content_available INTEGER CHECK (full_content_available IN (0,1)),
    extraction_notes TEXT,
    verification_status TEXT NOT NULL DEFAULT 'PENDING' CHECK (verification_status IN ('PENDING', 'VERIFIED', 'FAILED', 'DISCONTINUED')),
    UNIQUE (source_id, endpoint_url),
    UNIQUE (source_id, endpoint_id),
    CHECK (authentication_required = (authentication_type <> 'NONE')),
    CHECK ((rate_limit_count IS NULL) = (rate_limit_period_seconds IS NULL)),
    CHECK (last_success_at IS NULL OR (last_checked_at IS NOT NULL AND julianday(last_success_at) <= julianday(last_checked_at))),
    CHECK (verification_status <> 'VERIFIED' OR last_success_at IS NOT NULL)
);

CREATE TABLE categories (
    category_id TEXT PRIMARY KEY NOT NULL CHECK (length(category_id)>0 AND category_id NOT GLOB '*[^a-z0-9-]*'),
    category_name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL
);

CREATE TABLE source_categories (
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE RESTRICT,
    category_id TEXT NOT NULL REFERENCES categories(category_id) ON DELETE RESTRICT,
    relevance_score INTEGER NOT NULL CHECK (typeof(relevance_score)='integer' AND relevance_score BETWEEN 0 AND 100),
    is_primary_category INTEGER NOT NULL DEFAULT 0 CHECK (is_primary_category IN (0,1)),
    notes TEXT,
    PRIMARY KEY (source_id, category_id)
);

CREATE TABLE geographic_coverage (
    coverage_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(coverage_id) = 36 AND coverage_id = lower(coverage_id)
        AND substr(coverage_id,9,1) = '-' AND substr(coverage_id,14,1) = '-'
        AND substr(coverage_id,19,1) = '-' AND substr(coverage_id,24,1) = '-'
        AND length(replace(coverage_id,'-','')) = 32
        AND replace(coverage_id,'-','') NOT GLOB '*[^0-9a-f]*'
    ),
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE RESTRICT,
    country_code TEXT NOT NULL CHECK (country_code GLOB '[A-Z][A-Z]'),
    region_code TEXT,
    region_name TEXT,
    county_name TEXT,
    municipality_name TEXT,
    center_postal_code TEXT,
    center_latitude REAL CHECK (center_latitude BETWEEN -90 AND 90),
    center_longitude REAL CHECK (center_longitude BETWEEN -180 AND 180),
    coverage_radius_km REAL CHECK (typeof(coverage_radius_km) IN ('real','integer') AND coverage_radius_km > 0 OR coverage_radius_km IS NULL),
    coverage_type TEXT NOT NULL CHECK (coverage_type IN ('RADIUS', 'MUNICIPALITY', 'COUNTY', 'REGION', 'COUNTRY', 'GLOBAL')),
    geographic_evidence_url TEXT NOT NULL CHECK (geographic_evidence_url LIKE 'https://_%' OR geographic_evidence_url LIKE 'http://_%'),
    confidence_level TEXT NOT NULL CHECK (confidence_level IN ('HIGH', 'MEDIUM', 'LOW')),
    notes TEXT,
    CHECK ((center_latitude IS NULL) = (center_longitude IS NULL)),
    CHECK (center_postal_code IS NULL OR length(trim(center_postal_code)) > 0),
    CHECK (coverage_type <> 'RADIUS' OR (center_latitude IS NOT NULL AND coverage_radius_km IS NOT NULL)),
    CHECK (coverage_type <> 'MUNICIPALITY' OR length(trim(coalesce(municipality_name,''))) > 0),
    CHECK (coverage_type <> 'COUNTY' OR length(trim(coalesce(county_name,''))) > 0),
    CHECK (coverage_type <> 'REGION' OR length(trim(coalesce(region_code,''))) > 0)
);

CREATE TABLE licensing_evidence (
    evidence_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(evidence_id) = 36 AND evidence_id = lower(evidence_id)
        AND substr(evidence_id,9,1) = '-' AND substr(evidence_id,14,1) = '-'
        AND substr(evidence_id,19,1) = '-' AND substr(evidence_id,24,1) = '-'
        AND length(replace(evidence_id,'-','')) = 32
        AND replace(evidence_id,'-','') NOT GLOB '*[^0-9a-f]*'
    ),
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE RESTRICT,
    endpoint_id TEXT,
    evidence_url TEXT NOT NULL CHECK (evidence_url LIKE 'https://_%' OR evidence_url LIKE 'http://_%'),
    document_title TEXT NOT NULL,
    license_name TEXT,
    commercial_use_allowed TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (commercial_use_allowed IN ('YES', 'NO', 'CONDITIONAL', 'UNKNOWN')),
    automated_access_allowed TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (automated_access_allowed IN ('YES', 'NO', 'CONDITIONAL', 'UNKNOWN')),
    caching_allowed TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (caching_allowed IN ('YES', 'NO', 'CONDITIONAL', 'UNKNOWN')),
    ai_processing_allowed TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (ai_processing_allowed IN ('YES', 'NO', 'CONDITIONAL', 'UNKNOWN')),
    summary_distribution_allowed TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (summary_distribution_allowed IN ('YES', 'NO', 'CONDITIONAL', 'UNKNOWN')),
    attribution_required TEXT NOT NULL DEFAULT 'UNKNOWN' CHECK (attribution_required IN ('YES', 'NO', 'UNKNOWN')),
    attribution_text TEXT,
    maximum_retention_seconds INTEGER CHECK (maximum_retention_seconds IS NULL OR (typeof(maximum_retention_seconds)='integer' AND maximum_retention_seconds>=0)),
    restrictions TEXT,
    evidence_excerpt TEXT CHECK (length(evidence_excerpt) <= 500),
    reviewed_at TEXT NOT NULL CHECK (
        typeof(reviewed_at) = 'text' AND datetime(reviewed_at) IS NOT NULL
        AND reviewed_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(reviewed_at) = 20 OR (
                length(reviewed_at) BETWEEN 22 AND 29 AND substr(reviewed_at,20,1)='.'
                AND substr(reviewed_at,21,length(reviewed_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    ),
    review_conclusion TEXT NOT NULL DEFAULT 'REVIEW_REQUIRED' CHECK (review_conclusion IN ('APPROVED', 'APPROVED_WITH_CONDITIONS', 'REVIEW_REQUIRED', 'PROHIBITED', 'PAID_ONLY', 'UNAVAILABLE')),
    review_notes TEXT,
    FOREIGN KEY (source_id, endpoint_id) REFERENCES source_endpoints(source_id, endpoint_id) ON DELETE RESTRICT
);

CREATE TABLE verification_history (
    verification_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(verification_id) = 36 AND verification_id = lower(verification_id)
        AND substr(verification_id,9,1) = '-' AND substr(verification_id,14,1) = '-'
        AND substr(verification_id,19,1) = '-' AND substr(verification_id,24,1) = '-'
        AND length(replace(verification_id,'-','')) = 32
        AND replace(verification_id,'-','') NOT GLOB '*[^0-9a-f]*'
    ),
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE RESTRICT,
    endpoint_id TEXT,
    checked_at TEXT NOT NULL CHECK (
        typeof(checked_at) = 'text' AND datetime(checked_at) IS NOT NULL
        AND checked_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(checked_at) = 20 OR (
                length(checked_at) BETWEEN 22 AND 29 AND substr(checked_at,20,1)='.'
                AND substr(checked_at,21,length(checked_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    ),
    check_type TEXT NOT NULL CHECK (check_type IN ('ACCESSIBILITY', 'PARSING', 'LICENSING', 'FRESHNESS', 'GEOGRAPHIC_COVERAGE')),
    result TEXT NOT NULL CHECK (result IN ('PASSED', 'FAILED', 'CONDITIONAL', 'INCONCLUSIVE')),
    http_status INTEGER CHECK (typeof(http_status)='integer' AND http_status BETWEEN 100 AND 599 OR http_status IS NULL),
    sample_item_count INTEGER CHECK (sample_item_count IS NULL OR (typeof(sample_item_count)='integer' AND sample_item_count>=0)),
    newest_item_date TEXT CHECK (newest_item_date IS NULL OR (newest_item_date GLOB '????-??-??' AND date(newest_item_date) IS NOT NULL AND date(newest_item_date)=newest_item_date) OR (newest_item_date GLOB '????-??-??T??:??:??*Z' AND datetime(newest_item_date) IS NOT NULL)),
    error_description TEXT,
    evidence_url TEXT CHECK (evidence_url LIKE 'https://_%' OR evidence_url LIKE 'http://_%'),
    notes TEXT,
    FOREIGN KEY (source_id, endpoint_id) REFERENCES source_endpoints(source_id, endpoint_id) ON DELETE RESTRICT
);

CREATE TABLE source_topics (
    source_id TEXT NOT NULL REFERENCES sources(source_id) ON DELETE RESTRICT,
    topic TEXT NOT NULL CHECK (length(topic)>0 AND topic=lower(trim(topic))),
    relevance_score INTEGER NOT NULL CHECK (typeof(relevance_score)='integer' AND relevance_score BETWEEN 0 AND 100),
    PRIMARY KEY (source_id, topic)
);

CREATE TABLE research_progress (
    task_id TEXT PRIMARY KEY NOT NULL CHECK (
        length(task_id) = 36 AND task_id = lower(task_id)
        AND substr(task_id,9,1) = '-' AND substr(task_id,14,1) = '-'
        AND substr(task_id,19,1) = '-' AND substr(task_id,24,1) = '-'
        AND length(replace(task_id,'-','')) = 32
        AND replace(task_id,'-','') NOT GLOB '*[^0-9a-f]*'
    ),
    research_area TEXT NOT NULL UNIQUE,
    priority INTEGER NOT NULL CHECK (typeof(priority)='integer' AND priority BETWEEN 1 AND 4),
    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'IN_PROGRESS', 'COMPLETED', 'BLOCKED')),
    sources_discovered INTEGER NOT NULL DEFAULT 0 CHECK (sources_discovered IS NULL OR (typeof(sources_discovered)='integer' AND sources_discovered>=0)),
    sources_verified INTEGER NOT NULL DEFAULT 0 CHECK (sources_verified IS NULL OR (typeof(sources_verified)='integer' AND sources_verified>=0)),
    sources_approved INTEGER NOT NULL DEFAULT 0 CHECK (sources_approved IS NULL OR (typeof(sources_approved)='integer' AND sources_approved>=0)),
    sources_requiring_review INTEGER NOT NULL DEFAULT 0 CHECK (sources_requiring_review IS NULL OR (typeof(sources_requiring_review)='integer' AND sources_requiring_review>=0)),
    last_updated_at TEXT NOT NULL CHECK (
        typeof(last_updated_at) = 'text' AND datetime(last_updated_at) IS NOT NULL
        AND last_updated_at GLOB '????-??-??T??:??:??*Z'
        AND (
            length(last_updated_at) = 20 OR (
                length(last_updated_at) BETWEEN 22 AND 29 AND substr(last_updated_at,20,1)='.'
                AND substr(last_updated_at,21,length(last_updated_at)-21) NOT GLOB '*[^0-9]*'
            )
        )
    ),
    next_action TEXT NOT NULL,
    blocker TEXT,
    CHECK (sources_verified <= sources_discovered AND sources_approved <= sources_discovered AND sources_requiring_review <= sources_discovered)
);

-- Local eligibility and coverage lookup, regional routing, topic filtering, and recheck queues.
CREATE INDEX sources_domain_idx ON sources(canonical_domain);
CREATE INDEX sources_route_idx ON sources(production_eligible, verification_status, country_code, coverage_level, language_code);
CREATE INDEX sources_review_idx ON sources(next_review_at, licensing_status);
CREATE INDEX endpoint_url_idx ON source_endpoints(endpoint_url);
CREATE INDEX endpoint_recheck_idx ON source_endpoints(verification_status, last_checked_at);
CREATE INDEX category_source_idx ON source_categories(category_id, relevance_score DESC, source_id);
CREATE INDEX coverage_route_idx ON geographic_coverage(country_code, region_code, coverage_type, center_postal_code, source_id);
CREATE INDEX coverage_area_idx ON geographic_coverage(country_code, region_code, municipality_name, county_name);
CREATE INDEX coverage_source_idx ON geographic_coverage(source_id);
CREATE INDEX evidence_source_idx ON licensing_evidence(source_id, endpoint_id, review_conclusion, reviewed_at DESC);
CREATE INDEX verification_source_idx ON verification_history(source_id, endpoint_id, checked_at DESC);
CREATE INDEX topic_route_idx ON source_topics(topic, relevance_score DESC, source_id);
CREATE INDEX research_queue_idx ON research_progress(status, priority, last_updated_at);

-- Matching positive review evidence must cover the verified endpoint, explicitly or at provider level.
-- For conditionally licensed material, cached/AI/audio workflow controls must separately be
-- implemented and attested on the source record. The catalog cannot implement controls itself.
-- Evidence review_conclusion is the reviewer's composite determination, not a URL trust signal.
CREATE VIEW covered_approved_endpoints AS
SELECT e.source_id, e.endpoint_id, l.review_conclusion
FROM source_endpoints AS e
JOIN licensing_evidence AS l ON l.source_id = e.source_id
    AND (l.endpoint_id IS NULL OR l.endpoint_id = e.endpoint_id)
WHERE e.verification_status = 'VERIFIED'
  AND e.authentication_type IN ('NONE','FREE_API_KEY')
  AND l.review_conclusion IN ('APPROVED','APPROVED_WITH_CONDITIONS')
  AND l.commercial_use_allowed IN ('YES','CONDITIONAL')
  AND l.automated_access_allowed IN ('YES','CONDITIONAL')
  AND l.ai_processing_allowed IN ('YES','CONDITIONAL')
  AND l.summary_distribution_allowed IN ('YES','CONDITIONAL')
  AND (l.caching_allowed IN ('YES','CONDITIONAL') OR (l.caching_allowed='NO' AND e.retention_period_seconds=0))
  AND (l.maximum_retention_seconds IS NULL OR e.retention_period_seconds <= l.maximum_retention_seconds)
  AND (l.attribution_required='NO' OR (l.attribution_required='YES' AND length(trim(coalesce(l.attribution_text,'')))>0));

CREATE VIEW production_eligible_endpoints AS
SELECT DISTINCT a.source_id, a.endpoint_id
FROM covered_approved_endpoints AS a
JOIN sources AS s ON s.source_id = a.source_id AND s.licensing_status = a.review_conclusion
WHERE s.production_eligible = 1;

CREATE TRIGGER verification_history_append_only_insert
BEFORE INSERT ON verification_history
WHEN EXISTS (SELECT 1 FROM verification_history WHERE verification_id=NEW.verification_id)
BEGIN
    -- SQLite REPLACE need not fire delete triggers when recursive triggers are disabled.
    SELECT RAISE(ABORT,'verification_history identifiers cannot be replaced');
END;

CREATE TRIGGER verification_history_append_only_update
BEFORE UPDATE ON verification_history BEGIN
    SELECT RAISE(ABORT,'verification_history is append-only');
END;

CREATE TRIGGER verification_history_append_only_delete
BEFORE DELETE ON verification_history BEGIN
    SELECT RAISE(ABORT,'verification_history is append-only');
END;

CREATE TRIGGER source_eligible_insert
AFTER INSERT ON sources
WHEN NEW.production_eligible=1 AND NOT EXISTS (
    SELECT 1 FROM production_eligible_endpoints AS e WHERE e.source_id=NEW.source_id
)
BEGIN
    SELECT RAISE(ABORT,'production eligibility requires a verified endpoint and matching approval evidence');
END;

CREATE TRIGGER source_eligible_update
AFTER UPDATE ON sources
WHEN NEW.production_eligible=1 AND NOT EXISTS (
    SELECT 1 FROM production_eligible_endpoints AS e WHERE e.source_id=NEW.source_id
)
BEGIN
    SELECT RAISE(ABORT,'production eligibility requires a verified endpoint and matching approval evidence');
END;

CREATE TRIGGER licensing_evidence_preserve_eligibility_update
AFTER UPDATE ON licensing_evidence
WHEN EXISTS (
   SELECT 1 FROM sources AS s WHERE s.source_id=OLD.source_id AND s.production_eligible=1
   AND NOT EXISTS (SELECT 1 FROM production_eligible_endpoints AS e WHERE e.source_id=s.source_id)
)
BEGIN
   SELECT RAISE(ABORT,'disable source production eligibility before invalidating its final approved endpoint');
END;

CREATE TRIGGER licensing_evidence_preserve_eligibility_delete
AFTER DELETE ON licensing_evidence
WHEN EXISTS (
   SELECT 1 FROM sources AS s WHERE s.source_id=OLD.source_id AND s.production_eligible=1
   AND NOT EXISTS (SELECT 1 FROM production_eligible_endpoints AS e WHERE e.source_id=s.source_id)
)
BEGIN
   SELECT RAISE(ABORT,'disable source production eligibility before invalidating its final approved endpoint');
END;

CREATE TRIGGER source_endpoints_preserve_eligibility_update
AFTER UPDATE ON source_endpoints
WHEN EXISTS (
   SELECT 1 FROM sources AS s WHERE s.source_id=OLD.source_id AND s.production_eligible=1
   AND NOT EXISTS (SELECT 1 FROM production_eligible_endpoints AS e WHERE e.source_id=s.source_id)
)
BEGIN
   SELECT RAISE(ABORT,'disable source production eligibility before invalidating its final approved endpoint');
END;

CREATE TRIGGER source_endpoints_preserve_eligibility_delete
AFTER DELETE ON source_endpoints
WHEN EXISTS (
   SELECT 1 FROM sources AS s WHERE s.source_id=OLD.source_id AND s.production_eligible=1
   AND NOT EXISTS (SELECT 1 FROM production_eligible_endpoints AS e WHERE e.source_id=s.source_id)
)
BEGIN
   SELECT RAISE(ABORT,'disable source production eligibility before invalidating its final approved endpoint');
END;

-- Research availability is not permission to republish source material or a production flag.
-- A narrower positive review must document the exact endpoint, fields and acquisition limits.
CREATE TABLE fact_gathering_reviews (
    review_id TEXT PRIMARY KEY NOT NULL,
    source_id TEXT NOT NULL,
    endpoint_id TEXT NOT NULL,
    reviewed_at TEXT NOT NULL CHECK (datetime(reviewed_at) IS NOT NULL AND reviewed_at GLOB '????-??-??T??:??:??Z'),
    status TEXT NOT NULL CHECK (status IN ('AVAILABLE','EDITORIAL_ONLY','REFERENCE_CORPUS_ONLY','REVIEW_REQUIRED')),
    policy_url TEXT NOT NULL CHECK (policy_url LIKE 'https://_%'),
    supporting_urls TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(supporting_urls) AND json_type(supporting_urls)='array'),
    scope TEXT NOT NULL CHECK (length(trim(scope))>0),
    minimum_refresh_seconds INTEGER CHECK (minimum_refresh_seconds>0),
    raw_content_retention_limit_seconds INTEGER CHECK (raw_content_retention_limit_seconds>=0),
    attribution_text TEXT,
    UNIQUE (endpoint_id,reviewed_at),
    FOREIGN KEY (source_id,endpoint_id) REFERENCES source_endpoints(source_id,endpoint_id) ON DELETE RESTRICT
);

CREATE VIEW fact_gathering_endpoints AS
WITH latest_review AS (
    SELECT *, ROW_NUMBER() OVER (PARTITION BY endpoint_id ORDER BY reviewed_at DESC) AS rn
    FROM fact_gathering_reviews
), rights_rows AS (
    SELECT l.*, ROW_NUMBER() OVER (
        PARTITION BY endpoint_id
        ORDER BY reviewed_at DESC, evidence_id
    ) AS rn
    FROM licensing_evidence l
    WHERE endpoint_id IS NOT NULL AND review_conclusion IN ('APPROVED','APPROVED_WITH_CONDITIONS')
      AND commercial_use_allowed IN ('YES','CONDITIONAL')
      AND automated_access_allowed IN ('YES','CONDITIONAL')
      AND caching_allowed IN ('YES','CONDITIONAL')
      AND ai_processing_allowed IN ('YES','CONDITIONAL')
      AND summary_distribution_allowed IN ('YES','CONDITIONAL')
      AND length(trim(COALESCE(review_notes,restrictions,'')))>0
      AND NOT EXISTS (
        SELECT 1 FROM licensing_evidence newer
        WHERE newer.endpoint_id=l.endpoint_id AND newer.reviewed_at>l.reviewed_at
      )
), joined AS (
    SELECT s.slug,s.name,s.source_id,e.endpoint_id,e.endpoint_url,e.endpoint_type,
        s.licensing_status AS full_workflow_status,e.verification_status,e.authentication_required,
        CASE
          WHEN s.licensing_status IN ('PAID_ONLY','UNAVAILABLE') THEN s.licensing_status
          WHEN r.status IN ('EDITORIAL_ONLY','REFERENCE_CORPUS_ONLY','REVIEW_REQUIRED') THEN r.status
          WHEN EXISTS (
              SELECT 1 FROM licensing_evidence x
              WHERE x.source_id=s.source_id AND (x.endpoint_id IS NULL OR x.endpoint_id=e.endpoint_id)
                AND x.reviewed_at >= COALESCE(r.reviewed_at,l.reviewed_at,'')
                AND (x.automated_access_allowed='NO' OR x.ai_processing_allowed='NO')
          ) THEN 'EDITORIAL_ONLY'
          WHEN e.verification_status <> 'VERIFIED' OR s.verification_status <> 'VERIFIED' THEN 'NEEDS_VERIFICATION'
          WHEN r.status='AVAILABLE' THEN 'AVAILABLE'
          WHEN s.licensing_status IN ('APPROVED','APPROVED_WITH_CONDITIONS')
               AND l.review_conclusion=s.licensing_status THEN 'AVAILABLE'
          WHEN s.licensing_status='PROHIBITED' THEN 'EDITORIAL_ONLY'
          ELSE 'REVIEW_REQUIRED'
        END AS fact_gathering_status,
        CASE WHEN r.review_id IS NOT NULL THEN 'FACT_WORKFLOW_REVIEW'
             WHEN l.evidence_id IS NOT NULL THEN 'SCOPED_COMMERCIAL_EVIDENCE'
             ELSE 'NOT_CLEARED' END AS review_basis,
        COALESCE(r.policy_url,l.evidence_url) policy_url,
        COALESCE(r.supporting_urls,'[]') supporting_policy_urls,
        COALESCE(r.reviewed_at,l.reviewed_at) reviewed_at,
        COALESCE(r.scope,l.review_notes,l.restrictions,
            'No clearance for automated factual research. Check endpoint terms before use.') fact_scope_and_conditions,
        CASE WHEN r.minimum_refresh_seconds IS NOT NULL THEN
            max(r.minimum_refresh_seconds,COALESCE(e.refresh_interval_seconds,0))
            ELSE e.refresh_interval_seconds END AS minimum_refresh_seconds,
        COALESCE(r.raw_content_retention_limit_seconds,l.maximum_retention_seconds) AS raw_content_retention_limit_seconds,
        COALESCE(r.attribution_text,l.attribution_text) attribution_text,
        s.production_eligible
    FROM source_endpoints e JOIN sources s USING(source_id)
    LEFT JOIN latest_review r ON r.endpoint_id=e.endpoint_id AND r.rn=1
    LEFT JOIN rights_rows l ON l.endpoint_id=e.endpoint_id AND l.rn=1
)
SELECT * FROM joined;

-- Exact-endpoint original-report scopes. Absence of a scope cannot authorize collection.
CREATE TABLE endpoint_reporting_scopes (
    endpoint_id TEXT PRIMARY KEY NOT NULL REFERENCES source_endpoints(endpoint_id) ON DELETE RESTRICT,
    reviewed_at TEXT NOT NULL CHECK (datetime(reviewed_at) IS NOT NULL),
    lane TEXT NOT NULL CHECK (lane IN ('FACTS','ORIGINAL_WORDING')),
    decision TEXT NOT NULL DEFAULT 'REVIEW_AUTOMATION' CHECK (decision IN ('ALLOW_SCOPED','REVIEW_AUTOMATION')),
    site_policy_url TEXT CHECK (site_policy_url LIKE 'https://_%'),
    route_evidence_url TEXT CHECK (route_evidence_url LIKE 'https://_%'),
    additional_policy_urls TEXT NOT NULL DEFAULT '[]' CHECK (json_valid(additional_policy_urls) AND json_type(additional_policy_urls)='array'),
    permitted_facts TEXT,
    corroboration_code TEXT CHECK (corroboration_code IN ('RECORD','CLAIM','INDEPENDENT','LIVE')),
    ai_conditions TEXT,
    credit_text TEXT,
    explanation TEXT,
    CHECK (decision!='ALLOW_SCOPED' OR (lane='FACTS' AND site_policy_url IS NOT NULL
        AND route_evidence_url IS NOT NULL AND length(trim(coalesce(permitted_facts,'')))>0
        AND corroboration_code IS NOT NULL AND length(trim(coalesce(ai_conditions,'')))>0))
);

CREATE VIEW endpoint_reporting_decisions AS
WITH bases AS (
    SELECT f.*, e.documentation_url, e.authentication_type, e.last_checked_at,
           e.rate_limit_count,e.rate_limit_period_seconds,e.monthly_free_quota,
           p.lane,p.site_policy_url,p.route_evidence_url,p.additional_policy_urls,p.reviewed_at scope_reviewed_at,
           p.permitted_facts,p.corroboration_code,p.ai_conditions,p.credit_text,p.explanation,p.decision scope_decision,
           (SELECT max(l.reviewed_at) FROM licensing_evidence l
                WHERE l.source_id=f.source_id AND (l.endpoint_id=f.endpoint_id OR l.endpoint_id IS NULL)) latest_policy_review,
           (SELECT l.review_notes FROM licensing_evidence l
                WHERE l.source_id=f.source_id AND (l.endpoint_id=f.endpoint_id OR l.endpoint_id IS NULL)
                  AND length(trim(coalesce(l.review_notes,'')))>0
                ORDER BY l.reviewed_at DESC, l.endpoint_id IS NULL, l.evidence_id LIMIT 1) latest_policy_reason,
           (SELECT json_group_array(url) FROM (SELECT DISTINCT l.evidence_url AS url FROM licensing_evidence l
                WHERE l.source_id=f.source_id AND (l.endpoint_id=f.endpoint_id OR l.endpoint_id IS NULL)
                ORDER BY url)) catalog_policy_urls,
           (SELECT json_group_array(url) FROM (SELECT DISTINCT l.evidence_url AS url FROM licensing_evidence l
                WHERE l.endpoint_id=f.endpoint_id ORDER BY url)) exact_endpoint_policy_urls,
           (SELECT json_group_array(url) FROM (SELECT DISTINCT l.evidence_url AS url FROM licensing_evidence l
                WHERE l.source_id=f.source_id AND l.endpoint_id IS NULL ORDER BY url)) publisher_policy_record_urls,
           (SELECT l.attribution_required FROM licensing_evidence l WHERE l.endpoint_id=f.endpoint_id
                AND l.review_conclusion IN ('APPROVED','APPROVED_WITH_CONDITIONS')
                AND l.attribution_required<>'UNKNOWN' ORDER BY l.reviewed_at DESC,l.evidence_id LIMIT 1) known_attribution_requirement,
           EXISTS (SELECT 1 FROM licensing_evidence l WHERE l.source_id=f.source_id
                AND (l.endpoint_id=f.endpoint_id OR l.endpoint_id IS NULL)
                AND l.reviewed_at>=coalesce(f.reviewed_at,'') AND l.automated_access_allowed='NO') automation_denied,
           EXISTS (SELECT 1 FROM licensing_evidence l WHERE l.source_id=f.source_id
                AND (l.endpoint_id=f.endpoint_id OR l.endpoint_id IS NULL)
                AND l.reviewed_at>=coalesce(f.reviewed_at,'') AND l.ai_processing_allowed='NO') ai_denied
    FROM fact_gathering_endpoints f JOIN source_endpoints e USING(endpoint_id)
    LEFT JOIN endpoint_reporting_scopes p USING(endpoint_id)
), statuses AS (
    SELECT *, CASE
        WHEN lane='ORIGINAL_WORDING' OR fact_gathering_status='REFERENCE_CORPUS_ONLY' THEN 'SEPARATE_CONTENT_REVIEW'
        WHEN automation_denied OR ai_denied OR
             (fact_gathering_status='EDITORIAL_ONLY' AND review_basis='FACT_WORKFLOW_REVIEW')
            THEN 'NOT_AVAILABLE'
        WHEN fact_gathering_status IN ('PAID_ONLY','UNAVAILABLE') THEN 'NOT_AVAILABLE'
        WHEN fact_gathering_status='AVAILABLE' AND scope_decision='ALLOW_SCOPED'
            AND NOT automation_denied AND NOT ai_denied
            AND coalesce(latest_policy_review,'')<=scope_reviewed_at
            AND coalesce(reviewed_at,'')<=scope_reviewed_at THEN 'AVAILABLE'
        ELSE 'REVIEW_REQUIRED' END AS reporting_status
    FROM bases
)
SELECT slug,name,source_id,endpoint_id,endpoint_url,endpoint_type,reporting_status,
    CASE reporting_status WHEN 'AVAILABLE' THEN 'YES_WITH_CONDITIONS'
         WHEN 'NOT_AVAILABLE' THEN 'NO_FOR_THIS_WORKFLOW'
         WHEN 'SEPARATE_CONTENT_REVIEW' THEN 'NO_FOR_FACT_WORKFLOW_SEPARATE_CONTENT_REVIEW'
         ELSE 'UNRESOLVED_DO_NOT_AUTOMATE' END AS may_gather_facts_for_original_attributed_report,
    full_workflow_status,verification_status,
    max(coalesce(scope_reviewed_at,''),coalesce(reviewed_at,''),coalesce(latest_policy_review,''),coalesce(last_checked_at,'')) AS review_date,
    latest_policy_review,scope_reviewed_at,last_checked_at,
    CASE WHEN site_policy_url IS NOT NULL THEN 'APPLICABLE_POLICY_IDENTIFIED'
         WHEN publisher_policy_record_urls<>'[]' THEN 'PUBLISHER_EVIDENCE_RECORDED_SCOPE_NOT_CLEARED'
         ELSE 'SITE_WIDE_SCOPE_NOT_CONFIRMED' END site_wide_check,
    site_policy_url,publisher_policy_record_urls,
    coalesce(route_evidence_url,documentation_url,policy_url) route_evidence_url,
    exact_endpoint_policy_urls,catalog_policy_urls,
    coalesce(additional_policy_urls,'[]') additional_policy_urls,
    supporting_policy_urls,
    CASE WHEN reporting_status='AVAILABLE' THEN permitted_facts ELSE NULL END AS permitted_facts,
    endpoint_type AS catalog_access_method,authentication_type,
    CASE WHEN reporting_status='AVAILABLE' THEN 'HTTP_GET_EXACT_ROUTE'
         WHEN automation_denied THEN 'PROHIBITED' ELSE 'NOT_AUTHORIZED_BY_CATALOG' END AS automated_access_check,
    CASE WHEN reporting_status='AVAILABLE' THEN minimum_refresh_seconds ELSE NULL END minimum_refresh_seconds,
    rate_limit_count,rate_limit_period_seconds,monthly_free_quota,
    CASE WHEN reporting_status='AVAILABLE'
         THEN 'IN_MEMORY_PARSE_ONLY; no raw archive or shared raw-content cache; respect stricter origin directives'
         ELSE 'NO_AUTOMATED_RAW_COLLECTION' END AS raw_content_retention,
    CASE WHEN reporting_status='AVAILABLE' THEN 0 ELSE NULL END AS raw_persistence_seconds,
    raw_content_retention_limit_seconds AS recorded_source_retention_ceiling_seconds,
    CASE WHEN reporting_status='AVAILABLE' THEN ai_conditions
         WHEN ai_denied THEN 'PROHIBITED_BY_RECORDED_TERMS' ELSE 'NOT_AUTHORIZED_BY_CATALOG' END AS ai_processing_check,
    CASE WHEN reporting_status='AVAILABLE' THEN corroboration_code ELSE NULL END AS corroboration_code,
    CASE WHEN reporting_status!='AVAILABLE' THEN 'Do not count as automated corroboration. Human follow-up only where allowed.'
         WHEN corroboration_code='RECORD' THEN 'Check the authoritative record and scope; one record supports its own contents, not independent confirmation.'
         WHEN corroboration_code='CLAIM' THEN 'Attribute the announcement or allegation; corroborate disputed claims independently before treating them as established.'
         WHEN corroboration_code='INDEPENDENT' THEN 'Confirm material claims against an independent primary or authoritative record before reporting.'
         WHEN corroboration_code='LIVE' THEN 'Recheck latest authoritative notice and timestamp before airing; confirm against independent evidence when material claims conflict.'
    END AS corroboration_rule,
    CASE WHEN reporting_status!='AVAILABLE' THEN 'NOT_APPLICABLE_TO_FACTS_WORKFLOW'
         WHEN known_attribution_requirement='YES' THEN 'PUBLISHER_OR_CATALOG_CONDITION'
         ELSE 'BRIEFSONA_EDITORIAL_CREDIT_REQUIRED' END AS credit_rule,
    CASE WHEN reporting_status='AVAILABLE' THEN
         coalesce(nullif(credit_text,''),nullif(attribution_text,''),'Source: '||name||'. Include the official item or dataset link.') END AS credited_as,
    CASE WHEN reporting_status='AVAILABLE' THEN fact_scope_and_conditions
         WHEN explanation IS NOT NULL THEN explanation
         WHEN fact_gathering_status='REFERENCE_CORPUS_ONLY' THEN fact_scope_and_conditions
         WHEN lower(fact_scope_and_conditions) NOT LIKE 'no clearance for automated factual research%' THEN fact_scope_and_conditions
         ELSE coalesce(latest_policy_reason,'No applicable site and route permission established. Do not retrieve automatically.')
    END AS decision_reason,
    production_eligible
FROM statuses;

INSERT INTO categories(category_id,category_name,description) VALUES
    ('local-news', 'Local News', 'Municipal, county and community reporting and primary announcements.'),
    ('regional-news', 'Regional News', 'State, provincial, and cross-jurisdiction regional reporting.'),
    ('national-news', 'National News', 'News with national editorial scope.'),
    ('international-news', 'International News', 'Coverage outside the listener’s country and cross-border reporting.'),
    ('politics', 'Politics', 'Elections, legislation, public policy, and credible political reporting and analysis.'),
    ('financial-markets', 'Financial Markets', 'Market data, filings, economic indicators and market announcements.'),
    ('business-news', 'Business News', 'Companies, industries, labor organizations and business policy.'),
    ('personal-finance', 'Personal Finance', 'Consumer finance, budgeting, retirement and financial literacy.'),
    ('science', 'Science', 'Research, discoveries and scientific institutions.'),
    ('astronomy-space', 'Astronomy & Space', 'Astronomy, astrophysics, observational science and space missions.'),
    ('technology', 'Technology', 'Hardware, software and the technology industry.'),
    ('cybersecurity', 'Cybersecurity', 'Defensive research, security advisories and vulnerability information.'),
    ('health-medicine', 'Health & Medicine', 'Public health, medical research and clinical information.'),
    ('weather', 'Weather', 'Conditions, forecasts and severe-weather alerts.'),
    ('sports', 'Sports', 'Teams, leagues, scores, standings and schedules.'),
    ('entertainment', 'Entertainment', 'Film, music, television, arts and cultural news.'),
    ('history', 'History', 'Archives, museums, historical scholarship and primary material.'),
    ('interesting-facts', 'Interesting Facts', 'Well-documented facts and general reference.'),
    ('positive-news', 'Positive News', 'Constructive developments, public service and humanitarian stories.'),
    ('daily-detour', 'Daily Detour', 'Credible unusual stories and documented entertaining material.'),
    ('religion-faith', 'Religion & Faith', 'News and resources across traditions, denominations and beliefs.');

COMMIT;

-- Preview evidence is independent of production policy and publisher consent.
CREATE TABLE preview_endpoint_reviews (
    endpoint_id TEXT NOT NULL REFERENCES source_endpoints(endpoint_id),
    reviewed_at TEXT NOT NULL CHECK (datetime(reviewed_at) IS NOT NULL),
    policy_finding TEXT NOT NULL CHECK (policy_finding IN (
        'PERMITTED', 'NO_PUBLISHED_POLICY', 'NO_APPLICABLE_POLICY', 'AMBIGUOUS',
        'SILENT_ON_AUTOMATION', 'UNCLEAR_COMMERCIAL_USE', 'SILENT_ON_AI',
        'PROHIBITED', 'PAYMENT_REQUIRED', 'CREDENTIALS_UNAVAILABLE',
        'ACCESS_BLOCKED', 'TECHNICAL_FAILURE')),
    evidence_url TEXT NOT NULL CHECK (evidence_url LIKE 'https://_%'),
    notes TEXT NOT NULL CHECK (length(trim(notes)) > 0),
    fact_evidence_url TEXT CHECK (fact_evidence_url LIKE 'https://_%'),
    scope TEXT CHECK (json_valid(scope) AND json_type(scope) = 'object'),
    CHECK (policy_finding IN ('PROHIBITED', 'PAYMENT_REQUIRED', 'CREDENTIALS_UNAVAILABLE',
        'ACCESS_BLOCKED', 'TECHNICAL_FAILURE') OR (fact_evidence_url IS NOT NULL AND scope IS NOT NULL)),
    PRIMARY KEY (endpoint_id, reviewed_at)
);

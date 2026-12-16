-- Enable only in hosted preview. The production project keeps its existing rules.
create table briefsona_research.preview_source_policy (
    enabled boolean primary key check (enabled)
);
revoke all on briefsona_research.preview_source_policy from public, anon, authenticated;

create table briefsona_research.preview_endpoint_review_history (
    source_commit text not null,
    endpoint_id uuid not null,
    reviewed_at timestamptz not null,
    review jsonb not null,
    scope jsonb,
    primary key (source_commit, endpoint_id, reviewed_at),
    foreign key (source_commit, endpoint_id)
        references briefsona_research.endpoint_versions
);
revoke all on briefsona_research.preview_endpoint_review_history from public, anon, authenticated;

alter table briefsona_research.endpoint_approvals
    add column preview_policy_review jsonb;

create or replace view briefsona_research.approved_station_endpoints as
select a.approval_id, e.endpoint_id, e.policy,
       coalesce(a.manual_fact_scope, e.policy->'reporting_decision') as reporting_decision
from briefsona_research.production_catalog c
join briefsona_research.endpoint_approvals a using (source_commit)
join briefsona_research.endpoint_versions e using (source_commit, endpoint_id)
where a.revoked_at is null and (
    (e.policy#>>'{reporting_decision,reporting_status}' = 'AVAILABLE'
        and e.policy#>>'{reporting_decision,may_gather_facts_for_original_attributed_report}' = 'YES_WITH_CONDITIONS'
        and e.policy#>>'{reporting_scope,lane}' = 'FACTS'
        and e.policy#>>'{reporting_scope,decision}' = 'ALLOW_SCOPED')
    or (a.manual_fact_scope is not null
        and e.policy#>>'{reporting_decision,reporting_status}' = 'REVIEW_REQUIRED'
        and e.policy#>>'{reporting_scope,decision}' = 'REVIEW_AUTOMATION')
    or (a.preview_policy_review is not null
        and exists (select 1 from briefsona_research.preview_source_policy))
)
and (a.preview_policy_review is null
    or exists (select 1 from briefsona_research.preview_source_policy));

create function briefsona_research.apply_preview_endpoint_review(
    revision text, endpoint uuid, exact_url text, review jsonb, scope jsonb default null
) returns uuid language plpgsql security invoker set search_path = '' as $$
declare
    finding text := review->>'policy_finding';
    approval uuid;
begin
    if not exists (select 1 from briefsona_research.preview_source_policy) then
        raise exception 'Preview source policy is disabled';
    end if;
    perform 1 from briefsona_research.production_catalog c
    join briefsona_research.endpoint_versions e using (source_commit)
    where c.source_commit = revision and e.endpoint_id = endpoint
      and e.policy->>'endpoint_url' = exact_url
    for update of c;
    if not found then
        raise exception 'Review must match an exact endpoint in the active revision';
    end if;
    if coalesce(review->>'evidence_url', '') !~ '^https://[^[:space:]]+$'
       or nullif(btrim(review->>'notes'), '') is null
       or (review->>'reviewed_at')::timestamptz is null then
        raise exception 'Review date and evidence are required';
    end if;
    if exists (select 1 from briefsona_research.preview_endpoint_review_history h
        where h.source_commit = revision and h.endpoint_id = endpoint
          and h.reviewed_at > (apply_preview_endpoint_review.review->>'reviewed_at')::timestamptz) then
        raise exception 'A newer review is already recorded';
    end if;
    insert into briefsona_research.preview_endpoint_review_history
        values (revision, endpoint, (review->>'reviewed_at')::timestamptz, review, scope)
    on conflict do nothing;
    if exists (select 1 from briefsona_research.preview_endpoint_review_history h
        where h.source_commit = revision and h.endpoint_id = endpoint
          and h.reviewed_at = (apply_preview_endpoint_review.review->>'reviewed_at')::timestamptz
          and (h.review is distinct from apply_preview_endpoint_review.review
               or h.scope is distinct from apply_preview_endpoint_review.scope)) then
        raise exception 'Review timestamp already used for different evidence';
    end if;
    if finding in ('PROHIBITED', 'PAYMENT_REQUIRED', 'CREDENTIALS_UNAVAILABLE',
                   'ACCESS_BLOCKED', 'TECHNICAL_FAILURE') then
        update briefsona_research.endpoint_approvals
        set revoked_at = clock_timestamp()
        where source_commit = revision and endpoint_id = endpoint and revoked_at is null;
    elsif finding in ('PERMITTED', 'NO_PUBLISHED_POLICY', 'NO_APPLICABLE_POLICY',
                      'AMBIGUOUS', 'SILENT_ON_AUTOMATION', 'UNCLEAR_COMMERCIAL_USE', 'SILENT_ON_AI') then
        if coalesce(review->>'fact_evidence_url', '') !~ '^https://[^[:space:]]+$'
           or scope is null then
            raise exception 'Technical fact evidence and attribution scope are required';
        end if;
        insert into briefsona_research.endpoint_approvals
            (source_commit, endpoint_id, control_evidence, manual_fact_scope, preview_policy_review)
        values (revision, endpoint, review->>'notes', scope, review)
        on conflict (source_commit, endpoint_id) where revoked_at is null do nothing
        returning approval_id into approval;
        if approval is null then
            select approval_id into approval from briefsona_research.endpoint_approvals
            where source_commit = revision and endpoint_id = endpoint and revoked_at is null;
        end if;
    else
        raise exception 'Unknown preview policy finding';
    end if;
    return approval;
end;
$$;
revoke all on function briefsona_research.apply_preview_endpoint_review(text,uuid,text,jsonb,jsonb)
    from public, anon, authenticated;

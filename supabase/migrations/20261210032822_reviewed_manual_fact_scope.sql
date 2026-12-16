alter table briefsona_research.endpoint_approvals
    add column manual_fact_scope jsonb,
    add constraint manual_fact_scope_requires_review check (
        manual_fact_scope is null or (
            not allow_live_record and jsonb_typeof(manual_fact_scope) = 'object'
            and coalesce(length(trim(manual_fact_scope->>'permitted_facts')), 0) > 0
            and coalesce(length(trim(manual_fact_scope->>'credited_as')), 0) > 0
            and coalesce(length(trim(manual_fact_scope->>'corroboration_rule')), 0) > 0
            and coalesce(length(trim(manual_fact_scope->>'ai_processing_check')), 0) > 0
        )
    );

create view briefsona_research.approved_station_endpoints as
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
);

create or replace view briefsona_research.usable_station_facts as
select f.*, e.reporting_decision
from public.briefsona_reviewed_facts f
join briefsona_research.approved_station_endpoints e
    on e.approval_id = f.approval_id and e.endpoint_id::text = f.endpoint_id
where f.approved_for_production and f.expires_at > now();

create or replace function public.available_station_source_details() returns jsonb
language sql stable security definer set search_path = '' as $$
    select coalesce(jsonb_agg(jsonb_build_object(
        'id', e.endpoint_id,
        'publisher', coalesce(nullif(e.policy->>'name', ''), 'Approved source'),
        'type', e.policy->>'endpoint_type',
        'has_current_facts', exists (
            select 1 from briefsona_research.usable_station_facts f
            where f.endpoint_id = e.endpoint_id::text
                and (f.owner_id is null or f.owner_id = auth.uid())
        )
    ) order by e.policy->>'name', e.endpoint_id), '[]'::jsonb)
    from briefsona_research.approved_station_endpoints e
    where auth.uid() is not null;
$$;

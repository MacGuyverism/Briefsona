-- Run against a preview database with an active catalog revision.
begin;
insert into briefsona_research.preview_source_policy values (true) on conflict do nothing;
do $test$
declare
    candidate record;
    approval uuid;
    test_owner uuid := gen_random_uuid();
    picker jsonb;
begin
    select e.source_commit, e.endpoint_id, e.policy->>'endpoint_url' as url
      into strict candidate
    from briefsona_research.endpoint_versions e
    join briefsona_research.production_catalog c using (source_commit)
    where e.policy->>'endpoint_url' like 'https://%' and not exists (
        select 1 from briefsona_research.endpoint_approvals a
        where a.source_commit=e.source_commit and a.endpoint_id=e.endpoint_id
    ) limit 1;

    approval := briefsona_research.apply_preview_endpoint_review(
        candidate.source_commit, candidate.endpoint_id, candidate.url,
        '{"policy_finding":"NO_PUBLISHED_POLICY","evidence_url":"https://example.org","fact_evidence_url":"https://example.org/record","notes":"Rollback-only fixture","reviewed_at":"2026-12-17T00:00:00Z"}',
        '{"permitted_facts":"Fixture fields","credited_as":"Fixture credit","corroboration_rule":"Fixture","ai_processing_check":"Fixture"}'
    );
    perform set_config('request.jwt.claim.sub', test_owner::text, true);
    set local role authenticated;
    picker := public.available_station_source_details();
    reset role;
    if not picker @> jsonb_build_array(jsonb_build_object(
        'id', candidate.endpoint_id, 'has_current_facts', false)) then
        raise exception 'Preview approval without facts should be selectable and waiting';
    end if;

    insert into public.briefsona_reviewed_facts
        (endpoint_id, title, category, url, fact_note, expires_at, approved_for_production, approval_id)
    values (candidate.endpoint_id::text, 'Fixture fact', 'Science', 'https://example.org/record',
        'Fixture fact description', now() + interval '1 hour', true, approval);
    set local role authenticated;
    picker := public.available_station_source_details();
    reset role;
    if not picker @> jsonb_build_array(jsonb_build_object(
        'id', candidate.endpoint_id, 'has_current_facts', true)) then
        raise exception 'Current fact should be ready in authenticated picker';
    end if;
    set local role service_role;
    if not exists (select 1 from public.read_station_facts(test_owner, candidate.endpoint_id::text)
        where credit = 'Fixture credit' and url = 'https://example.org/record') then
        raise exception 'Worker should receive a credited fact with its canonical link';
    end if;
    reset role;

    perform briefsona_research.apply_preview_endpoint_review(
        candidate.source_commit, candidate.endpoint_id, candidate.url,
        '{"policy_finding":"PROHIBITED","evidence_url":"https://example.org","notes":"Rollback-only restriction","reviewed_at":"2026-12-17T00:01:00Z"}'
    );
    if exists (select 1 from briefsona_research.approved_station_endpoints where approval_id=approval)
       or exists (select 1 from public.read_station_facts(test_owner, candidate.endpoint_id::text)) then
        raise exception 'Revoked endpoint must leave picker and worker eligibility';
    end if;
end $test$;
rollback;

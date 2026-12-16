create table public.briefsona_custom_source_requests (
    id uuid primary key default gen_random_uuid(),
    owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
    name text not null check (char_length(btrim(name)) between 1 and 120),
    source_url text not null check (char_length(source_url) <= 2048 and source_url ~ '^https://[^[:space:]@?#]+$'),
    unique (owner_id, source_url)
);
alter table public.briefsona_custom_source_requests enable row level security;
revoke all on public.briefsona_custom_source_requests from public, anon, authenticated;
grant select, insert, delete on public.briefsona_custom_source_requests to authenticated;
create policy "Owners manage submitted sources" on public.briefsona_custom_source_requests
    to authenticated using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));

-- Submissions are review requests. Their URLs never reach a network client.
create function public.submit_briefsona_source(source_name text, url text)
returns void language sql security invoker set search_path = '' as $$
    insert into public.briefsona_custom_source_requests(name, source_url)
    values(btrim(source_name), btrim(url)) on conflict (owner_id, source_url) do nothing;
$$;
revoke all on function public.submit_briefsona_source(text,text) from public, anon;
grant execute on function public.submit_briefsona_source(text,text) to authenticated;

create function public.recommend_briefsona_sources(topic text, country text, region text, postal text)
returns jsonb language sql stable security definer set search_path = '' as $$
    with eligible as (
        select distinct f.endpoint_id
        from briefsona_research.usable_station_facts f
        where auth.uid() is not null and (f.owner_id is null or f.owner_id = auth.uid())
          and lower(f.category) = lower(topic)
    ), ranked as (
        select e.endpoint_id, coalesce(e.policy->>'name', 'Approved source') as publisher,
               e.policy->>'endpoint_type' as type, max(case
                   when nullif(postal, '') is not null and upper(c.coverage->>'center_postal_code') = upper(postal)
                        and upper(c.coverage->>'region_code') = upper(region) then 3
                   when lower(topic) <> 'local news' and nullif(region, '') is not null
                        and upper(c.coverage->>'region_code') = upper(region) then 2
                   when lower(topic) not in ('local news','regional news') and c.coverage->>'coverage_type' = 'COUNTRY' then 1
                   else 0 end) as score
        from eligible f
        join briefsona_research.production_catalog p on p.singleton
        join briefsona_research.endpoint_versions e
            on e.source_commit = p.source_commit and e.endpoint_id::text = f.endpoint_id
        join briefsona_research.coverage_versions c
            on c.source_commit = e.source_commit and c.source_id = e.source_id
            and upper(c.coverage->>'country_code') = upper(country)
        group by e.endpoint_id, publisher, type
    )
    select coalesce(jsonb_agg(jsonb_build_object('id', endpoint_id, 'publisher', publisher, 'type', type)
        order by score desc, publisher, endpoint_id), '[]'::jsonb)
    from (select * from ranked where score > 0 order by score desc, publisher, endpoint_id limit 5) recommendations;
$$;
revoke all on function public.recommend_briefsona_sources(text,text,text,text) from public, anon;
grant execute on function public.recommend_briefsona_sources(text,text,text,text) to authenticated;

-- Automated collection requires separate affirmative review for the exact adapter.
alter table briefsona_research.endpoint_approvals add column allow_live_record boolean not null default false;
create table briefsona_research.live_record_refresh (
    approval_id uuid primary key references briefsona_research.endpoint_approvals on delete cascade,
    reserved_at timestamptz not null
);
revoke all on briefsona_research.live_record_refresh from public, anon, authenticated;

create function public.reserve_station_record_refresh(endpoint uuid, exact_url text)
returns uuid language sql security definer set search_path = '' as $$
    insert into briefsona_research.live_record_refresh as reservation(approval_id, reserved_at)
    select a.approval_id, clock_timestamp()
    from briefsona_research.endpoint_approvals a
    join briefsona_research.production_catalog p using(source_commit)
    join briefsona_research.endpoint_versions e using(source_commit, endpoint_id)
    where a.endpoint_id = endpoint and a.revoked_at is null and a.allow_live_record
        and e.policy->>'endpoint_url' = exact_url
        and e.policy#>>'{reporting_decision,reporting_status}' = 'AVAILABLE'
        and e.policy#>>'{reporting_decision,may_gather_facts_for_original_attributed_report}' = 'YES_WITH_CONDITIONS'
        and e.policy#>>'{reporting_scope,lane}' = 'FACTS'
        and e.policy#>>'{reporting_scope,decision}' = 'ALLOW_SCOPED'
        and e.policy#>>'{reporting_decision,corroboration_code}' = 'RECORD'
        and e.policy#>>'{reporting_decision,raw_persistence_seconds}' = '0'
        and e.policy#>>'{reporting_decision,authentication_type}' = 'NONE'
        and e.policy#>>'{reporting_decision,automated_access_check}' = 'HTTP_GET_EXACT_ROUTE'
        and e.policy#>>'{reporting_decision,minimum_refresh_seconds}' = '2592000'
        and nullif(e.policy#>>'{reporting_decision,rate_limit_count}', '') is null
        and nullif(e.policy#>>'{reporting_decision,monthly_free_quota}', '') is null
    on conflict (approval_id) do update set reserved_at = excluded.reserved_at
        where reservation.reserved_at <= excluded.reserved_at - interval '30 days'
    returning approval_id;
$$;

create function public.cache_station_collection_fact(approval uuid, fact_title text, fact_note text)
returns void language plpgsql security definer set search_path = '' as $$
declare
    selected_endpoint uuid;
    source_url text;
begin
    select a.endpoint_id, e.policy->>'endpoint_url' into selected_endpoint, source_url
    from briefsona_research.endpoint_approvals a
    join briefsona_research.production_catalog p using(source_commit)
    join briefsona_research.endpoint_versions e using(source_commit, endpoint_id)
    join briefsona_research.live_record_refresh r using(approval_id)
    where a.approval_id = approval and a.revoked_at is null and a.allow_live_record
        and r.reserved_at > clock_timestamp() - interval '5 minutes';
    if not found then return; end if;
    insert into public.briefsona_reviewed_facts
        (endpoint_id, title, category, url, fact_note, expires_at, approved_for_production, approval_id)
    values(selected_endpoint::text, left(fact_title, 200), 'History', source_url,
        left(fact_note, 1000), clock_timestamp() + interval '30 days', true, approval);
end $$;

revoke all on function public.reserve_station_record_refresh(uuid,text),
    public.cache_station_collection_fact(uuid,text,text) from public, anon, authenticated;
grant execute on function public.reserve_station_record_refresh(uuid,text),
    public.cache_station_collection_fact(uuid,text,text) to service_role;

create function public.list_briefsona_source_requests()
returns jsonb language sql stable security invoker set search_path = '' as $$
    select coalesce(jsonb_agg(jsonb_build_object('id', id, 'name', name, 'url', source_url)
        order by name, id), '[]'::jsonb)
    from public.briefsona_custom_source_requests
    where owner_id = auth.uid();
$$;

create function public.withdraw_briefsona_source_request(request uuid)
returns void language sql security invoker set search_path = '' as $$
    delete from public.briefsona_custom_source_requests where id = request and owner_id = auth.uid();
$$;

revoke all on function public.list_briefsona_source_requests(),
    public.withdraw_briefsona_source_request(uuid) from public, anon;
grant execute on function public.list_briefsona_source_requests(),
    public.withdraw_briefsona_source_request(uuid) to authenticated;

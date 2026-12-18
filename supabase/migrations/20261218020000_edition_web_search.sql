alter table public.briefsona_production_policy
    add column preview_web_search boolean not null default false,
    add column web_search_tokens integer check (web_search_tokens >= 0);

-- Preview policy. A future production tier policy must grant search explicitly.
create function public.briefsona_web_search_options()
returns jsonb language sql stable security definer set search_path = '' as $$
    select coalesce((
        select jsonb_build_object('enabled', preview_web_search, 'token_cost', web_search_tokens)
        from public.briefsona_production_policy
        where singleton and (auth.uid() is not null or auth.role() = 'service_role')
    ), '{"enabled":false}'::jsonb)
$$;
revoke all on function public.briefsona_web_search_options() from public, anon;
grant execute on function public.briefsona_web_search_options() to authenticated, service_role;

create function public.read_briefsona_supplemental_facts(station_owner uuid, topic text)
returns table(title text, category text, url text, article text, credit text,
    corroboration text, ai_conditions text, endpoint_id text)
language sql stable security definer set search_path = '' as $$
    select f.title,f.category,f.url,f.fact_note,f.reporting_decision->>'credited_as',
        f.reporting_decision->>'corroboration_rule',f.reporting_decision->>'ai_processing_check',f.endpoint_id
    from briefsona_research.usable_station_facts f
    where (f.owner_id is null or f.owner_id = station_owner)
      and lower(topic) not in ('local news','regional news','weather','religion & faith','daily detour')
      and lower(topic) = (case lower(f.category)
          when 'national' then 'national news' when 'world' then 'international news'
          when 'markets' then 'financial markets' when 'art & history' then 'history'
          else lower(f.category) end)
    order by f.expires_at desc, f.id
    limit 20
$$;
revoke all on function public.read_briefsona_supplemental_facts(uuid,text) from public, anon, authenticated;
grant execute on function public.read_briefsona_supplemental_facts(uuid,text) to service_role;

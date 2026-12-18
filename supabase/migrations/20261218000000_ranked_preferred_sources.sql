-- Credits are collected during production and counted only on publication.
alter table public.briefsona_jobs add column credited_source_ids uuid[] not null default '{}';

create table briefsona_research.source_popularity (
    source_id uuid primary key,
    edition_count bigint not null check (edition_count > 0)
);
revoke all on briefsona_research.source_popularity from public, anon, authenticated;

create function public.record_briefsona_edition_sources(job uuid, token uuid, endpoints uuid[])
returns void language sql security definer set search_path = '' as $$
    update public.briefsona_jobs j set credited_source_ids = array(
        select distinct e.source_id
        from briefsona_research.production_catalog c
        join briefsona_research.endpoint_versions e using (source_commit)
        join briefsona_research.approved_station_endpoints a on a.endpoint_id = e.endpoint_id
        where e.endpoint_id = any(endpoints)
          and exists (
              select 1 from jsonb_array_elements(j.snapshot->'segments') as segment
              where coalesce(segment->'endpoint_ids', '[]'::jsonb) ? e.endpoint_id::text
          )
    )
    where j.id = job and j.state = 'running' and j.lease_token = token
      and j.lease_until > clock_timestamp()
$$;
revoke all on function public.record_briefsona_edition_sources(uuid,uuid,uuid[]) from public, anon, authenticated;
grant execute on function public.record_briefsona_edition_sources(uuid,uuid,uuid[]) to service_role;

create function briefsona_research.count_published_sources()
returns trigger language plpgsql security definer set search_path = '' as $$
begin
    insert into briefsona_research.source_popularity as totals (source_id, edition_count)
    select source_id, 1 from unnest(new.credited_source_ids) as used(source_id)
    on conflict (source_id) do update set edition_count = totals.edition_count + 1;
    return new;
end
$$;
revoke all on function briefsona_research.count_published_sources() from public, anon, authenticated;

create trigger count_published_briefsona_sources
    after update of state on public.briefsona_jobs for each row
    when (old.state <> 'published' and new.state = 'published')
    execute function briefsona_research.count_published_sources();

-- Attach tags to a previously staged revision without replacing its approvals.
create table briefsona_research.source_picker_category_tags (
    source_commit text not null,
    source_id uuid not null,
    tags jsonb not null check (jsonb_typeof(tags) = 'array'),
    primary key (source_commit, source_id),
    foreign key (source_commit, source_id) references briefsona_research.source_versions
);
revoke all on briefsona_research.source_picker_category_tags from public, anon, authenticated;

create function public.ranked_briefsona_sources(topic text, country text, region text, postal text)
returns jsonb language sql stable security definer set search_path = '' as $$
    with request as (
        select lower(btrim(topic)) as topic,
               upper(btrim(country)) as country,
               upper(btrim(region)) as region,
               upper(split_part(btrim(postal), '-', 1)) as postal
    ), coverage as (
        select g.source_id, g.coverage->>'coverage_type' as scope,
               upper(g.coverage->>'region_code') as region,
               upper(split_part(g.coverage->>'center_postal_code', '-', 1)) as postal,
               lower(g.coverage->>'county_name') as county,
               lower(g.coverage->>'municipality_name') as town
        from briefsona_research.production_catalog c
        join briefsona_research.coverage_versions g using (source_commit)
        cross join request r
        where upper(g.coverage->>'country_code') = r.country
          and r.topic in ('local news','regional news')
    ), home as (
        select g.county,g.town from coverage g cross join request r
        where r.postal <> '' and g.postal = r.postal and g.region = r.region
    ), geography as (
        select g.source_id, max(case
            when g.region = r.region and g.scope in ('MUNICIPALITY','COUNTY','RADIUS') and (
                (r.postal <> '' and g.postal = r.postal) or exists (
                    select 1 from home h where g.county = h.county or g.town = h.town
                )
            ) then 4
            when g.region = r.region and g.scope in ('MUNICIPALITY','COUNTY','RADIUS')
              and r.country = 'US' and length(r.postal) = 5 and length(g.postal) = 5
              and left(r.postal,3) = left(g.postal,3) then 3
            when g.region = r.region and g.scope = 'REGION' then 2
            when g.scope = 'COUNTRY' then 1
            else 0 end) as score
        from coverage g cross join request r group by g.source_id
    ), facts as (
        select f.approval_id, bool_or(f.expires_at > now()) as ready, array_agg(distinct case lower(f.category)
            when 'national' then 'national news'
            when 'world' then 'international news'
            when 'markets' then 'financial markets'
            when 'art & history' then 'history'
            else lower(f.category) end) as topics
        from public.briefsona_reviewed_facts f
        join briefsona_research.approved_station_endpoints a
          on a.approval_id=f.approval_id and a.endpoint_id::text=f.endpoint_id
        where f.approved_for_production and (f.owner_id is null or f.owner_id = auth.uid())
        group by f.approval_id
    ), ranked as (
        select e.endpoint_id as id, coalesce(nullif(e.policy->>'name',''), 'Approved source') as publisher,
               e.policy->>'endpoint_type' as type, coalesce(f.ready,false) as has_current_facts,
               coalesce(g.score, 0) as geography,
               (coalesce(t.tags,s.record->'category_tags','[]'::jsonb) ? r.topic
                   or coalesce(r.topic = any(f.topics), false)
                   or (r.topic in ('local news','regional news') and
                       (coalesce(t.tags,s.record->'category_tags','[]'::jsonb) ?| array['local news','regional news']
                        or coalesce(f.topics && array['local news','regional news'],false)))
                   or (r.topic = 'business news' and coalesce('financial markets' = any(f.topics),false))
               ) as topic_match, coalesce(p.edition_count,0) as popularity
        from briefsona_research.approved_station_endpoints e
        join briefsona_research.production_catalog c on true
        join briefsona_research.endpoint_versions v on v.source_commit=c.source_commit and v.endpoint_id=e.endpoint_id
        join briefsona_research.source_versions s on s.source_commit=v.source_commit and s.source_id=v.source_id
        left join briefsona_research.source_picker_category_tags t
          on t.source_commit=s.source_commit and t.source_id=s.source_id
        left join geography g on g.source_id=v.source_id
        left join facts f using (approval_id)
        left join briefsona_research.source_popularity p on p.source_id=v.source_id
        cross join request r
        where auth.uid() is not null
    )
    select coalesce(jsonb_agg(jsonb_build_object(
        'id',id,'publisher',publisher,'type',type,'has_current_facts',has_current_facts)
        order by topic_match desc, geography desc, popularity desc, lower(publisher), id), '[]'::jsonb)
    from ranked
$$;
revoke all on function public.ranked_briefsona_sources(text,text,text,text) from public, anon;
grant execute on function public.ranked_briefsona_sources(text,text,text,text) to authenticated;

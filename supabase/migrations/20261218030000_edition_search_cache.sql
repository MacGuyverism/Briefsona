create table briefsona_research.edition_search_cache (
    owner_id uuid not null references auth.users(id) on delete cascade,
    query_key text not null check (query_key ~ '^[0-9a-f]{64}$'),
    verified_at timestamptz not null default clock_timestamp(),
    records jsonb not null check (jsonb_typeof(records) = 'array' and jsonb_array_length(records) between 1 and 20),
    primary key (owner_id, query_key, verified_at)
);
create index edition_search_cache_expiry_idx on briefsona_research.edition_search_cache (verified_at);
alter table briefsona_research.edition_search_cache enable row level security;
revoke all on briefsona_research.edition_search_cache from public, anon, authenticated;

create function public.read_briefsona_edition_search_cache(station_owner uuid, cache_key text, requested_at timestamptz)
returns jsonb language sql stable security definer set search_path = '' as $$
    select c.records from briefsona_research.edition_search_cache c
    where c.owner_id = station_owner and c.query_key = cache_key
      and c.verified_at <= requested_at and c.verified_at > requested_at - interval '2 hours'
    order by c.verified_at desc limit 1
$$;

create function public.save_briefsona_edition_search_cache(station_owner uuid, cache_key text, stories jsonb)
returns void language sql security definer set search_path = '' as $$
    insert into briefsona_research.edition_search_cache (owner_id, query_key, records)
    values (station_owner, cache_key, stories)
$$;

-- Retain the lookup history briefly so retries can make the same cache decision.
create function public.prune_briefsona_edition_search_cache()
returns void language sql security definer set search_path = '' as $$
    delete from briefsona_research.edition_search_cache where verified_at <= now() - interval '1 day'
$$;

revoke all on function public.read_briefsona_edition_search_cache(uuid,text,timestamptz),
    public.save_briefsona_edition_search_cache(uuid,text,jsonb),
    public.prune_briefsona_edition_search_cache() from public, anon, authenticated;
grant execute on function public.read_briefsona_edition_search_cache(uuid,text,timestamptz),
    public.save_briefsona_edition_search_cache(uuid,text,jsonb),
    public.prune_briefsona_edition_search_cache() to service_role;

-- Reuse each owner's existing request IDs so saved selections remain stable.
alter table public.briefsona_custom_source_requests
    add column feed_format text check (feed_format in ('RSS', 'Atom')),
    drop constraint if exists briefsona_custom_source_requests_source_url_check,
    add constraint private_source_https check (
        char_length(source_url) <= 2048 and source_url ~ '^https://[^/?#@[:space:]]+[^#[:space:]]*$'
    ) not valid;

create function public.save_briefsona_private_feed(source_name text, url text, format text)
returns jsonb language sql security definer set search_path = '' as $$
    insert into public.briefsona_custom_source_requests (owner_id, name, source_url, feed_format)
    values (auth.uid(), btrim(source_name), btrim(url), format)
    on conflict (owner_id, source_url) do update
        set name = excluded.name, feed_format = excluded.feed_format
    returning jsonb_build_object('id',id)
$$;
revoke all on function public.save_briefsona_private_feed(text,text,text) from public, anon;
grant execute on function public.save_briefsona_private_feed(text,text,text) to authenticated;

create or replace function public.list_briefsona_source_requests()
returns jsonb language sql stable security invoker set search_path = '' as $$
    select coalesce(jsonb_agg(jsonb_build_object(
        'id', id, 'name', name, 'url', source_url, 'format', feed_format)
        order by name, id), '[]'::jsonb)
    from public.briefsona_custom_source_requests where owner_id = auth.uid()
$$;

create function public.read_briefsona_private_feed(station_owner uuid, endpoint uuid)
returns jsonb language sql stable security definer set search_path = '' as $$
    select jsonb_build_object('name',name,'url',source_url)
    from public.briefsona_custom_source_requests
    where owner_id=station_owner and id=endpoint and feed_format is not null
$$;
revoke all on function public.read_briefsona_private_feed(uuid,uuid) from public, anon, authenticated;
grant execute on function public.read_briefsona_private_feed(uuid,uuid) to service_role;

-- Lifed on Supabase: tables, row level security, and the private media bucket.
-- Run once in Supabase: SQL editor, New query, paste this file, Run. Safe to run again.
--
-- How access works:
-- * The Lifed server connects with the database password and checks every request itself
--   (see tests/test_access.py). It is the only thing that should touch this data.
-- * Row level security is the second lock. Supabase also exposes these tables through its own
--   API. With the policies below, the public (anon) key reads nothing at all, and a signed-in
--   Supabase user can read only what the owner shared with their email and write only their own
--   notes. Sign-in tokens, sessions and feeds are server-only.
-- * Media sits in a private bucket with no public access and no storage policies, so only the
--   server (service role key) can read it. Visitors get a signed link that expires in 5 minutes.

begin;

create table if not exists login_tokens (
	token_hash VARCHAR NOT NULL,
	email VARCHAR NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	used BOOLEAN NOT NULL,
	PRIMARY KEY (token_hash)
);
create index if not exists ix_login_tokens_email ON login_tokens (email);
create table if not exists sessions (
	token_hash VARCHAR NOT NULL,
	email VARCHAR NOT NULL,
	csrf VARCHAR NOT NULL,
	expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (token_hash)
);
create index if not exists ix_sessions_email ON sessions (email);
create table if not exists stories (
	id VARCHAR NOT NULL,
	owner_email VARCHAR NOT NULL,
	title VARCHAR(120) NOT NULL,
	intro TEXT NOT NULL,
	byline VARCHAR(80) NOT NULL,
	link_token VARCHAR,
	songs_inline BOOLEAN NOT NULL,
	PRIMARY KEY (id),
	UNIQUE (owner_email),
	UNIQUE (link_token)
);
create table if not exists feeds (
	id VARCHAR NOT NULL,
	story_id VARCHAR NOT NULL,
	url VARCHAR(2000) NOT NULL,
	source VARCHAR(40) NOT NULL,
	last_pulled TIMESTAMP WITHOUT TIME ZONE,
	PRIMARY KEY (id),
	FOREIGN KEY(story_id) REFERENCES stories (id)
);
create index if not exists ix_feeds_story_id ON feeds (story_id);
create table if not exists grants (
	story_id VARCHAR NOT NULL,
	email VARCHAR NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (story_id, email),
	FOREIGN KEY(story_id) REFERENCES stories (id)
);
create table if not exists imported (
	story_id VARCHAR NOT NULL,
	guid VARCHAR(500) NOT NULL,
	PRIMARY KEY (story_id, guid),
	FOREIGN KEY(story_id) REFERENCES stories (id)
);
create table if not exists moments (
	id VARCHAR NOT NULL,
	story_id VARCHAR NOT NULL,
	chapter VARCHAR(80) NOT NULL,
	caption TEXT NOT NULL,
	link_url VARCHAR(2000),
	shared BOOLEAN NOT NULL,
	source VARCHAR(40),
	song_track VARCHAR(22),
	song_title VARCHAR(200),
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(story_id) REFERENCES stories (id)
);
create index if not exists ix_moments_story_id ON moments (story_id);
create table if not exists notes (
	moment_id VARCHAR NOT NULL,
	email VARCHAR NOT NULL,
	text TEXT NOT NULL,
	created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
	PRIMARY KEY (moment_id, email),
	FOREIGN KEY(moment_id) REFERENCES moments (id)
);
create table if not exists photos (
	id VARCHAR NOT NULL,
	moment_id VARCHAR NOT NULL,
	filename VARCHAR NOT NULL,
	content_type VARCHAR NOT NULL,
	position INTEGER NOT NULL,
	role VARCHAR(10) NOT NULL,
	PRIMARY KEY (id),
	FOREIGN KEY(moment_id) REFERENCES moments (id)
);
create index if not exists ix_photos_moment_id ON photos (moment_id);

-- Who is asking, according to Supabase Auth.
create or replace function public.lifed_email() returns text
  language sql stable set search_path = '' as
$$ select lower(coalesce(auth.jwt() ->> 'email', '')) $$;

-- Helpers run as the table owner so policies can look across tables without recursion.
create or replace function public.lifed_is_owner(sid text) returns boolean
  language sql stable security definer set search_path = '' as
$$ select exists (select 1 from public.stories s where s.id = sid and s.owner_email = public.lifed_email()) $$;

create or replace function public.lifed_can_read(sid text) returns boolean
  language sql stable security definer set search_path = '' as
$$ select public.lifed_is_owner(sid)
       or exists (select 1 from public.grants g where g.story_id = sid and g.email = public.lifed_email()) $$;

create or replace function public.lifed_moment_owned(mid text) returns boolean
  language sql stable security definer set search_path = '' as
$$ select exists (select 1 from public.moments m where m.id = mid and public.lifed_is_owner(m.story_id)) $$;

create or replace function public.lifed_moment_visible(mid text) returns boolean
  language sql stable security definer set search_path = '' as
$$ select exists (select 1 from public.moments m where m.id = mid
                  and (public.lifed_is_owner(m.story_id) or (m.shared and public.lifed_can_read(m.story_id)))) $$;

revoke all on function public.lifed_is_owner(text), public.lifed_can_read(text),
  public.lifed_moment_owned(text), public.lifed_moment_visible(text) from public, anon;
grant execute on function public.lifed_email(), public.lifed_is_owner(text), public.lifed_can_read(text),
  public.lifed_moment_owned(text), public.lifed_moment_visible(text) to authenticated;

alter table public.stories enable row level security;
alter table public.moments enable row level security;
alter table public.photos enable row level security;
alter table public.grants enable row level security;
alter table public.notes enable row level security;
alter table public.feeds enable row level security;
alter table public.imported enable row level security;
alter table public.login_tokens enable row level security;
alter table public.sessions enable row level security;

-- The public key gets nothing. Server-only tables get nothing for signed-in users either.
revoke all on public.stories, public.moments, public.photos, public.grants, public.notes,
  public.feeds, public.imported, public.login_tokens, public.sessions from anon;
revoke all on public.feeds, public.imported, public.login_tokens, public.sessions from authenticated;
grant select, update on public.stories to authenticated;
grant select, insert, update, delete on public.moments, public.photos, public.grants, public.notes to authenticated;

drop policy if exists "read stories you own or were invited to" on public.stories;
create policy "read stories you own or were invited to" on public.stories
  for select to authenticated using (public.lifed_can_read(id));
drop policy if exists "owner edits the story" on public.stories;
create policy "owner edits the story" on public.stories
  for update to authenticated using (public.lifed_is_owner(id)) with check (public.lifed_is_owner(id));

drop policy if exists "owner sees all, guests see shared" on public.moments;
create policy "owner sees all, guests see shared" on public.moments
  for select to authenticated using (public.lifed_is_owner(story_id) or (shared and public.lifed_can_read(story_id)));
drop policy if exists "only the owner writes moments" on public.moments;
create policy "only the owner writes moments" on public.moments
  for all to authenticated using (public.lifed_is_owner(story_id)) with check (public.lifed_is_owner(story_id));

drop policy if exists "photos follow their moment" on public.photos;
create policy "photos follow their moment" on public.photos
  for select to authenticated using (public.lifed_moment_visible(moment_id));
drop policy if exists "only the owner writes photos" on public.photos;
create policy "only the owner writes photos" on public.photos
  for all to authenticated using (public.lifed_moment_owned(moment_id)) with check (public.lifed_moment_owned(moment_id));

drop policy if exists "owner manages invites" on public.grants;
create policy "owner manages invites" on public.grants
  for all to authenticated using (public.lifed_is_owner(story_id)) with check (public.lifed_is_owner(story_id));
drop policy if exists "guests see their own invite" on public.grants;
create policy "guests see their own invite" on public.grants
  for select to authenticated using (email = public.lifed_email());

drop policy if exists "owner reads notes, guests read their own" on public.notes;
create policy "owner reads notes, guests read their own" on public.notes
  for select to authenticated using (public.lifed_moment_owned(moment_id) or email = public.lifed_email());
drop policy if exists "guests write their own note on a shared moment" on public.notes;
create policy "guests write their own note on a shared moment" on public.notes
  for all to authenticated
  using (email = public.lifed_email())
  with check (email = public.lifed_email() and public.lifed_moment_visible(moment_id)
              and not public.lifed_moment_owned(moment_id));

-- Private media bucket: not public, no storage policies, 200 MB per file.
insert into storage.buckets (id, name, public, file_size_limit)
values ('lifed-media', 'lifed-media', false, 209715200)
on conflict (id) do update set public = false;

commit;

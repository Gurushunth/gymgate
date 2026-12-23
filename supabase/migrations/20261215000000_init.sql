-- GymGate initial schema.
-- The FastAPI backend connects as the postgres role (bypasses RLS) and owns all writes.
-- RLS lets signed-in coaches read their own gym's rows directly, which Supabase Realtime needs.
-- Tables holding biometric data or secrets have RLS enabled and NO policies: only the backend can read them.

create extension if not exists vector;

-- ---------------------------------------------------------------- core
create table public.gyms (
  id uuid primary key default gen_random_uuid(),
  name varchar(120) not null,
  address text,
  phone varchar(20),
  timezone varchar(64) not null default 'Asia/Kolkata',
  opening_time time not null default '05:30',
  closing_time time not null default '22:00',
  working_days jsonb not null default '[0,1,2,3,4,5]',
  upi_id varchar(100),
  upi_payee_name varchar(100),
  reminder_days_before integer not null default 3,
  grace_days integer not null default 0,
  match_threshold double precision not null default 0.40,
  cooldown_minutes integer not null default 10,
  max_visit_minutes integer not null default 150,
  snapshot_retention_days integer not null default 7,
  created_at timestamptz not null default now()
);

create table public.staff (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  user_id uuid not null unique,  -- auth.users.id
  email varchar(200) not null,
  name varchar(120) not null,
  role varchar(20) not null default 'owner' check (role in ('owner', 'coach')),
  created_at timestamptz not null default now()
);
create index on public.staff (gym_id);

create table public.members (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  name varchar(120) not null,
  phone varchar(20) not null,
  gender varchar(20),
  dob date,
  photo_path text,
  status varchar(20) not null default 'active' check (status in ('active', 'paused', 'archived')),
  paused_on date,
  joined_on date not null,
  notes text,
  consent_given_at timestamptz,
  consent_version varchar(20),
  created_at timestamptz not null default now()
);
create index on public.members (gym_id);

create table public.face_embeddings (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  member_id uuid not null references public.members(id) on delete cascade,
  embedding vector not null,       -- dimension depends on model_name (SFace: 128)
  model_name varchar(60) not null,
  quality_score double precision not null default 0,
  created_at timestamptz not null default now()
);
create index on public.face_embeddings (gym_id);
create index on public.face_embeddings (member_id);

create table public.embedding_tombstones (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  embedding_id uuid not null,
  deleted_at timestamptz not null default now()
);
create index on public.embedding_tombstones (gym_id);
create index on public.embedding_tombstones (deleted_at);

create table public.plans (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  name varchar(80) not null,
  duration_days integer not null check (duration_days > 0),
  price numeric(10, 2) not null,
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index on public.plans (gym_id);

create table public.memberships (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  member_id uuid not null references public.members(id) on delete cascade,
  plan_id uuid references public.plans(id) on delete set null,
  start_date date not null,
  end_date date not null,  -- inclusive
  amount numeric(10, 2) not null,
  created_at timestamptz not null default now(),
  check (end_date >= start_date)
);
create index on public.memberships (gym_id);
create index on public.memberships (member_id);

create table public.cameras (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  name varchar(80) not null,
  role varchar(10) not null default 'entry' check (role in ('entry', 'exit', 'both')),
  line jsonb,
  device_api_key_hash varchar(64) not null unique,
  key_prefix varchar(16) not null,
  last_heartbeat_at timestamptz,
  last_heartbeat jsonb,
  online boolean not null default false,
  created_at timestamptz not null default now()
);
create index on public.cameras (gym_id);

create table public.payments (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  member_id uuid not null references public.members(id) on delete cascade,
  membership_id uuid references public.memberships(id) on delete set null,
  amount numeric(10, 2) not null,
  method varchar(20) not null check (method in ('cash', 'upi', 'other')),
  reference varchar(120),
  paid_at timestamptz not null default now(),
  recorded_by uuid references public.staff(id) on delete set null,
  created_at timestamptz not null default now()
);
create index on public.payments (gym_id);
create index on public.payments (member_id);
create index on public.payments (paid_at);

-- ---------------------------------------------------------------- attendance
create table public.attendance_events (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  client_event_id varchar(64) not null,
  camera_id uuid references public.cameras(id) on delete set null,
  member_id uuid references public.members(id) on delete set null,
  event_type varchar(20) not null check (event_type in ('entry', 'exit', 'unknown_entry', 'line_in', 'line_out')),
  occurred_at timestamptz not null,
  confidence double precision,
  track_id varchar(40),
  snapshot_path text,
  source varchar(20) not null default 'edge',
  outcome varchar(30),
  created_at timestamptz not null default now(),
  unique (gym_id, client_event_id)
);
create index on public.attendance_events (gym_id);
create index on public.attendance_events (member_id);
create index on public.attendance_events (occurred_at);

create table public.visits (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  member_id uuid not null references public.members(id) on delete cascade,
  check_in_at timestamptz not null,
  check_out_at timestamptz,
  closed_by varchar(20),
  created_at timestamptz not null default now()
);
create index on public.visits (gym_id);
create index on public.visits (member_id);
create index on public.visits (check_in_at);
create index visits_open_idx on public.visits (gym_id) where check_out_at is null;

create table public.alerts (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  type varchar(20) not null check (type in ('unknown_face', 'expired_member', 'camera_offline')),
  member_id uuid references public.members(id) on delete set null,
  event_id uuid references public.attendance_events(id) on delete set null,
  camera_id uuid references public.cameras(id) on delete set null,
  snapshot_path text,
  detail jsonb,
  status varchar(20) not null default 'open' check (status in ('open', 'acknowledged', 'resolved')),
  resolution varchar(30),
  resolved_by uuid references public.staff(id) on delete set null,
  created_at timestamptz not null default now(),
  acknowledged_at timestamptz,
  resolved_at timestamptz
);
create index on public.alerts (gym_id);
create index on public.alerts (status);
create index on public.alerts (created_at);

-- ---------------------------------------------------------------- programs
create table public.workout_templates (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  name varchar(80) not null,
  split_type varchar(40) not null,
  level varchar(20),
  days jsonb not null default '[]',
  created_at timestamptz not null default now()
);
create index on public.workout_templates (gym_id);

create table public.diet_templates (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  name varchar(80) not null,
  diet_type varchar(20) not null,
  calorie_target integer,
  meals jsonb not null default '[]',
  created_at timestamptz not null default now()
);
create index on public.diet_templates (gym_id);

create table public.member_assignments (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  member_id uuid not null references public.members(id) on delete cascade,
  kind varchar(10) not null check (kind in ('workout', 'diet')),
  workout_template_id uuid references public.workout_templates(id) on delete cascade,
  diet_template_id uuid references public.diet_templates(id) on delete cascade,
  start_date date not null,
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create index on public.member_assignments (gym_id);
create index on public.member_assignments (member_id);

-- ---------------------------------------------------------------- messaging
create table public.notifications (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  member_id uuid references public.members(id) on delete cascade,
  channel varchar(20) not null default 'whatsapp',
  template_name varchar(60) not null,
  payload jsonb not null default '{}',
  to_phone varchar(20) not null,
  status varchar(20) not null default 'queued' check (status in ('queued', 'sent', 'delivered', 'read', 'failed')),
  dedupe_key varchar(120),
  scheduled_for timestamptz not null default now(),
  sent_at timestamptz,
  attempts integer not null default 0,
  provider_message_id varchar(120),
  error text,
  created_at timestamptz not null default now(),
  unique (gym_id, dedupe_key)
);
create index on public.notifications (gym_id);
create index on public.notifications (member_id);
create index on public.notifications (status);
create index on public.notifications (provider_message_id);

create table public.access_tokens (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  token varchar(64) not null unique,
  purpose varchar(10) not null check (purpose in ('pay', 'plan', 'report')),
  member_id uuid not null references public.members(id) on delete cascade,
  amount numeric(10, 2),
  data jsonb,
  expires_at timestamptz not null,
  created_at timestamptz not null default now()
);
create index on public.access_tokens (gym_id);

create table public.audit_log (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms(id) on delete cascade,
  actor varchar(80) not null,
  action varchar(60) not null,
  entity varchar(40),
  entity_id varchar(40),
  detail jsonb,
  created_at timestamptz not null default now()
);
create index on public.audit_log (gym_id);
create index on public.audit_log (created_at);

-- ---------------------------------------------------------------- row level security
create or replace function public.my_gym_ids()
returns setof uuid
language sql
stable
security definer
set search_path = public
as $$
  select gym_id from public.staff where user_id = auth.uid()
$$;

revoke all on function public.my_gym_ids() from public;
grant execute on function public.my_gym_ids() to authenticated;

do $$
declare
  t text;
begin
  -- Every table gets RLS.
  foreach t in array array[
    'gyms', 'staff', 'members', 'face_embeddings', 'embedding_tombstones', 'plans', 'memberships', 'payments',
    'cameras', 'attendance_events', 'visits', 'alerts', 'workout_templates', 'diet_templates',
    'member_assignments', 'notifications', 'access_tokens', 'audit_log'
  ] loop
    execute format('alter table public.%I enable row level security', t);
  end loop;

  -- Coaches may read their own gym's operational data. No write policies: all writes go through the API.
  -- Deliberately absent: face_embeddings, embedding_tombstones, cameras (key hashes), access_tokens, audit_log.
  foreach t in array array[
    'members', 'plans', 'memberships', 'payments', 'attendance_events', 'visits', 'alerts',
    'workout_templates', 'diet_templates', 'member_assignments', 'notifications'
  ] loop
    execute format(
      'create policy %I on public.%I for select to authenticated using (gym_id in (select public.my_gym_ids()))',
      t || '_read_own_gym', t
    );
  end loop;
end
$$;

create policy gyms_read_own on public.gyms for select to authenticated using (id in (select public.my_gym_ids()));
create policy staff_read_self on public.staff for select to authenticated using (user_id = auth.uid());

-- ---------------------------------------------------------------- realtime + storage (Supabase only)
do $$
begin
  if exists (select 1 from pg_publication where pubname = 'supabase_realtime') then
    alter publication supabase_realtime add table public.attendance_events, public.alerts, public.visits;
  end if;
end
$$;

do $$
begin
  if exists (select 1 from information_schema.tables where table_schema = 'storage' and table_name = 'buckets') then
    insert into storage.buckets (id, name, public) values ('gymgate', 'gymgate', false) on conflict (id) do nothing;
  end if;
end
$$;

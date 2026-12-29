-- ============================================================================
-- Migration 0001: Core schema, integrity constraints, triggers, outbox
-- EDXSO AI Video-Ad Generation Service (Fictional / Synthetic Data Only)
-- ============================================================================

create extension if not exists "pgcrypto";

-- Helper: updated_at timestamp
create or replace function public.set_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- User profiles (role is NEVER writable by clients)
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default 'Fictional User',
  role text not null default 'user' check (role in ('user', 'admin')),
  is_fictional boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

drop trigger if exists trg_profiles_updated_at on public.profiles;
create trigger trg_profiles_updated_at
  before update on public.profiles
  for each row execute function public.set_updated_at();

-- Credit accounts (balance and reserved_balance can NEVER be negative)
create table if not exists public.credit_accounts (
  user_id uuid primary key references public.profiles(id) on delete cascade,
  balance integer not null default 0 check (balance >= 0),
  reserved_balance integer not null default 0 check (reserved_balance >= 0),
  updated_at timestamptz not null default now()
);

drop trigger if exists trg_credit_accounts_updated_at on public.credit_accounts;
create trigger trg_credit_accounts_updated_at
  before update on public.credit_accounts
  for each row execute function public.set_updated_at();

-- Jobs with strict legal state transitions
create table if not exists public.jobs (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  idempotency_key text not null check (char_length(idempotency_key) between 8 and 128),
  request_id text not null default '',
  status text not null default 'queued'
    check (status in ('queued', 'running', 'succeeded', 'failed', 'abandoned')),
  description text not null check (char_length(description) between 1 and 500),
  input_object_key text not null,
  input_mime_type text not null,
  input_size_bytes integer not null check (input_size_bytes > 0),
  output_object_key text,
  credit_cost integer not null check (credit_cost > 0),
  attempt_count integer not null default 0 check (attempt_count >= 0),
  error_code text,
  error_message text,
  worker_id text,
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint uq_jobs_user_idempotency unique (user_id, idempotency_key)
);

create index if not exists idx_jobs_user_created on public.jobs (user_id, created_at desc);
create index if not exists idx_jobs_status_updated on public.jobs (status, updated_at asc);

create or replace function public.enforce_job_state_transition()
returns trigger
language plpgsql
as $$
begin
  if new.status = old.status then
    return new;
  end if;

  if old.status = 'queued' and new.status in ('running', 'failed', 'abandoned') then
    return new;
  end if;

  if old.status = 'running' and new.status in ('succeeded', 'failed', 'abandoned') then
    return new;
  end if;

  raise exception 'Illegal job status transition: % -> % (job_id=%)',
    old.status, new.status, old.id
    using errcode = '23514';
end;
$$;

drop trigger if exists trg_jobs_state_transition on public.jobs;
create trigger trg_jobs_state_transition
  before update of status on public.jobs
  for each row execute function public.enforce_job_state_transition();

drop trigger if exists trg_jobs_updated_at on public.jobs;
create trigger trg_jobs_updated_at
  before update on public.jobs
  for each row execute function public.set_updated_at();

-- Append-only credit ledger
create table if not exists public.credit_ledger (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  job_id uuid references public.jobs(id) on delete restrict,
  entry_type text not null check (entry_type in ('grant', 'reserve', 'capture', 'release', 'refund')),
  amount integer not null check (amount > 0),
  reason text not null default '',
  idempotency_key text,
  created_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default now(),
  constraint chk_ledger_job_required check (
    entry_type = 'grant' or job_id is not null
  )
);

-- Prevent double reserve / capture / release / refund per job at the DB layer
create unique index if not exists uq_ledger_job_entry_type
  on public.credit_ledger (job_id, entry_type)
  where job_id is not null and entry_type in ('reserve', 'capture', 'release', 'refund');

create unique index if not exists uq_ledger_idempotency_key
  on public.credit_ledger (idempotency_key)
  where idempotency_key is not null;

create index if not exists idx_ledger_user_created on public.credit_ledger (user_id, created_at desc);

create or replace function public.forbid_append_only_mutation()
returns trigger
language plpgsql
as $$
begin
  raise exception 'Table % is append-only; % is not allowed', tg_table_name, tg_op
    using errcode = '42501';
end;
$$;

drop trigger if exists trg_credit_ledger_append_only on public.credit_ledger;
create trigger trg_credit_ledger_append_only
  before update or delete on public.credit_ledger
  for each row execute function public.forbid_append_only_mutation();

-- Transactional outbox: committed jobs are never lost if Redis is down
create table if not exists public.job_outbox (
  id uuid primary key default gen_random_uuid(),
  job_id uuid not null unique references public.jobs(id) on delete cascade,
  event_type text not null default 'job.generate',
  payload jsonb not null default '{}'::jsonb,
  status text not null default 'pending' check (status in ('pending', 'published', 'failed')),
  attempts integer not null default 0 check (attempts >= 0),
  next_attempt_at timestamptz not null default now(),
  last_error text,
  published_at timestamptz,
  created_at timestamptz not null default now()
);

create index if not exists idx_outbox_pending
  on public.job_outbox (status, next_attempt_at asc)
  where status = 'pending';

-- Append-only audit events (reconciler actions, admin actions, security events)
create table if not exists public.audit_events (
  id uuid primary key default gen_random_uuid(),
  actor_id uuid,
  actor_role text not null,
  action text not null,
  target_type text not null,
  target_id text not null,
  request_id text not null default '',
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create index if not exists idx_audit_created on public.audit_events (created_at desc);
create index if not exists idx_audit_action on public.audit_events (action, created_at desc);

drop trigger if exists trg_audit_events_append_only on public.audit_events;
create trigger trg_audit_events_append_only
  before update or delete on public.audit_events
  for each row execute function public.forbid_append_only_mutation();

-- Fictional public demo catalog (target for controlled scraping test)
create table if not exists public.demo_catalog (
  id uuid primary key default gen_random_uuid(),
  slug text not null unique,
  title text not null,
  category text not null,
  summary text not null,
  is_fictional boolean not null default true check (is_fictional = true),
  created_at timestamptz not null default now()
);

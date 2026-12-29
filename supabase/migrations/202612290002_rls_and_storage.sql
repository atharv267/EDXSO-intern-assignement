-- ============================================================================
-- Migration 0002: Default-deny RLS, least-privilege grants, private Storage
-- ============================================================================

-- Enable and FORCE RLS on every exposed table
alter table public.profiles enable row level security;
alter table public.profiles force row level security;

alter table public.credit_accounts enable row level security;
alter table public.credit_accounts force row level security;

alter table public.jobs enable row level security;
alter table public.jobs force row level security;

alter table public.credit_ledger enable row level security;
alter table public.credit_ledger force row level security;

alter table public.job_outbox enable row level security;
alter table public.job_outbox force row level security;

alter table public.audit_events enable row level security;
alter table public.audit_events force row level security;

alter table public.demo_catalog enable row level security;
alter table public.demo_catalog force row level security;

-- Helper: check admin role safely (never trusts JWT user_metadata)
create or replace function public.is_admin()
returns boolean
language sql
stable
security definer
set search_path = public
as $$
  select exists (
    select 1
    from public.profiles
    where id = auth.uid()
      and role = 'admin'
  );
$$;

-- Strip all write privileges from anon & authenticated (server-side API writes only)
revoke all on public.profiles from anon, authenticated;
revoke all on public.credit_accounts from anon, authenticated;
revoke all on public.jobs from anon, authenticated;
revoke all on public.credit_ledger from anon, authenticated;
revoke all on public.job_outbox from anon, authenticated;
revoke all on public.audit_events from anon, authenticated;
revoke all on public.demo_catalog from anon, authenticated;

-- Grant read-only access only where appropriate; RLS filters rows further
grant select on public.profiles to authenticated;
grant select on public.credit_accounts to authenticated;
grant select on public.jobs to authenticated;
grant select on public.credit_ledger to authenticated;
grant select on public.audit_events to authenticated;
grant select on public.demo_catalog to anon, authenticated;

-- profiles policies: owner or admin can SELECT; NO client INSERT/UPDATE/DELETE
drop policy if exists profiles_select_own_or_admin on public.profiles;
create policy profiles_select_own_or_admin
  on public.profiles for select
  to authenticated
  using (id = auth.uid() or public.is_admin());

-- credit_accounts policies: owner or admin can SELECT; NO client writes
drop policy if exists credit_accounts_select_own_or_admin on public.credit_accounts;
create policy credit_accounts_select_own_or_admin
  on public.credit_accounts for select
  to authenticated
  using (user_id = auth.uid() or public.is_admin());

-- jobs policies: owner or admin can SELECT; NO client writes
drop policy if exists jobs_select_own_or_admin on public.jobs;
create policy jobs_select_own_or_admin
  on public.jobs for select
  to authenticated
  using (user_id = auth.uid() or public.is_admin());

-- credit_ledger policies: owner or admin can SELECT; NO client writes
drop policy if exists credit_ledger_select_own_or_admin on public.credit_ledger;
create policy credit_ledger_select_own_or_admin
  on public.credit_ledger for select
  to authenticated
  using (user_id = auth.uid() or public.is_admin());

-- job_outbox: server-side only (no anon/authenticated policies => default deny)

-- audit_events: admin SELECT only
drop policy if exists audit_events_select_admin on public.audit_events;
create policy audit_events_select_admin
  on public.audit_events for select
  to authenticated
  using (public.is_admin());

-- demo_catalog: public read-only fictional content
drop policy if exists demo_catalog_select_public on public.demo_catalog;
create policy demo_catalog_select_public
  on public.demo_catalog for select
  to anon, authenticated
  using (is_fictional = true);

-- Private Supabase Storage buckets (server uploads & short-lived signed URLs only)
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  ('job-assets', 'job-assets', false, 5242880, array['image/png', 'image/jpeg', 'image/webp']),
  ('job-outputs', 'job-outputs', false, 20971520, array['video/mp4'])
on conflict (id) do update set
  public = false,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

-- Explicitly deny direct client access to storage.objects for these buckets
-- (All access goes through FastAPI owner/admin check + short-lived signed URLs)
drop policy if exists storage_deny_job_buckets_select on storage.objects;
create policy storage_deny_job_buckets_select
  on storage.objects for select
  to anon, authenticated
  using (bucket_id not in ('job-assets', 'job-outputs'));

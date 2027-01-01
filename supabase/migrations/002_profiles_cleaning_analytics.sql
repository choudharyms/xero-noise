-- 002_profiles_cleaning_analytics.sql
-- Adds dataset_profiles, transformations, analysis_runs, and charts tables
-- with foreign key indexes and chained Row Level Security (RLS) policies.

-- 1. Dataset Profiles (computed quality summary per immutable version)
create table public.dataset_profiles (
  id uuid primary key default gen_random_uuid(),
  version_id uuid not null references public.dataset_versions(id) on delete cascade,
  profile_json jsonb not null,
  created_at timestamptz not null default now(),
  unique (version_id)
);

create index dataset_profiles_version_id_idx
  on public.dataset_profiles (version_id);

alter table public.dataset_profiles enable row level security;

create policy "Users can manage dataset profiles in own projects"
  on public.dataset_profiles
  for all
  to authenticated
  using (
    exists (
      select 1
      from public.dataset_versions dv
      join public.datasets d on d.id = dv.dataset_id
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where dv.id = version_id
        and w.owner_user_id = (select auth.uid())
    )
  )
  with check (
    exists (
      select 1
      from public.dataset_versions dv
      join public.datasets d on d.id = dv.dataset_id
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where dv.id = version_id
        and w.owner_user_id = (select auth.uid())
    )
  );


-- 2. Transformations (cleaning / transformation log per version)
create table public.transformations (
  id uuid primary key default gen_random_uuid(),
  version_id uuid not null references public.dataset_versions(id) on delete cascade,
  operation text not null,
  parameters_json jsonb not null default '{}'::jsonb,
  status text not null default 'applied',
  created_at timestamptz not null default now()
);

create index transformations_version_id_idx
  on public.transformations (version_id);

alter table public.transformations enable row level security;

create policy "Users can manage transformations in own projects"
  on public.transformations
  for all
  to authenticated
  using (
    exists (
      select 1
      from public.dataset_versions dv
      join public.datasets d on d.id = dv.dataset_id
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where dv.id = version_id
        and w.owner_user_id = (select auth.uid())
    )
  )
  with check (
    exists (
      select 1
      from public.dataset_versions dv
      join public.datasets d on d.id = dv.dataset_id
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where dv.id = version_id
        and w.owner_user_id = (select auth.uid())
    )
  );


-- 3. Analysis Runs (EDA, statistical tests, and insight runs)
create table public.analysis_runs (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  version_id uuid not null references public.dataset_versions(id) on delete cascade,
  kind text not null,
  config_json jsonb not null default '{}'::jsonb,
  result_json jsonb,
  status text not null default 'completed',
  started_at timestamptz not null default now(),
  finished_at timestamptz
);

create index analysis_runs_project_id_idx
  on public.analysis_runs (project_id);

create index analysis_runs_version_id_idx
  on public.analysis_runs (version_id);

alter table public.analysis_runs enable row level security;

create policy "Users can manage analysis runs in own projects"
  on public.analysis_runs
  for all
  to authenticated
  using (
    exists (
      select 1
      from public.projects p
      join public.workspaces w on w.id = p.workspace_id
      where p.id = project_id
        and w.owner_user_id = (select auth.uid())
    )
  )
  with check (
    exists (
      select 1
      from public.dataset_versions dv
      join public.datasets d on d.id = dv.dataset_id
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where dv.id = version_id
        and p.id = project_id
        and w.owner_user_id = (select auth.uid())
    )
  );


-- 4. Charts (saved declarative Plotly specifications)
create table public.charts (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  version_id uuid not null references public.dataset_versions(id) on delete cascade,
  title text not null,
  chart_spec_json jsonb not null,
  created_at timestamptz not null default now()
);

create index charts_project_id_idx
  on public.charts (project_id);

create index charts_version_id_idx
  on public.charts (version_id);

alter table public.charts enable row level security;

create policy "Users can manage charts in own projects"
  on public.charts
  for all
  to authenticated
  using (
    exists (
      select 1
      from public.projects p
      join public.workspaces w on w.id = p.workspace_id
      where p.id = project_id
        and w.owner_user_id = (select auth.uid())
    )
  )
  with check (
    exists (
      select 1
      from public.dataset_versions dv
      join public.datasets d on d.id = dv.dataset_id
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where dv.id = version_id
        and p.id = project_id
        and w.owner_user_id = (select auth.uid())
    )
  );

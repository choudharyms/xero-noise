-- 001_initial_schema.sql
-- Core XeroNoise tables: workspaces, projects, datasets, dataset_versions
-- Includes foreign key indexes and Row Level Security (RLS) policies.

-- 1. Workspaces
create table public.workspaces (
  id uuid primary key default gen_random_uuid(),
  owner_user_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  plan text not null default 'free',
  created_at timestamptz not null default now()
);

create index workspaces_owner_user_id_idx
  on public.workspaces (owner_user_id);

alter table public.workspaces enable row level security;

create policy "Users can manage own workspaces"
  on public.workspaces
  for all
  to authenticated
  using (owner_user_id = (select auth.uid()))
  with check (owner_user_id = (select auth.uid()));


-- 2. Projects
create table public.projects (
  id uuid primary key default gen_random_uuid(),
  workspace_id uuid not null references public.workspaces(id) on delete cascade,
  name text not null,
  description text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index projects_workspace_id_idx
  on public.projects (workspace_id);

alter table public.projects enable row level security;

create policy "Users can manage projects in own workspaces"
  on public.projects
  for all
  to authenticated
  using (
    exists (
      select 1
      from public.workspaces w
      where w.id = workspace_id
        and w.owner_user_id = (select auth.uid())
    )
  )
  with check (
    exists (
      select 1
      from public.workspaces w
      where w.id = workspace_id
        and w.owner_user_id = (select auth.uid())
    )
  );


-- 3. Datasets
create table public.datasets (
  id uuid primary key default gen_random_uuid(),
  project_id uuid not null references public.projects(id) on delete cascade,
  name text not null,
  storage_key text not null,
  file_type text not null,
  size_bytes bigint not null check (size_bytes >= 0),
  status text not null default 'uploaded',
  created_at timestamptz not null default now()
);

create index datasets_project_id_idx
  on public.datasets (project_id);

alter table public.datasets enable row level security;

create policy "Users can manage datasets in own projects"
  on public.datasets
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
      from public.projects p
      join public.workspaces w on w.id = p.workspace_id
      where p.id = project_id
        and w.owner_user_id = (select auth.uid())
    )
  );


-- 4. Dataset Versions (immutable snapshots and lineage)
create table public.dataset_versions (
  id uuid primary key default gen_random_uuid(),
  dataset_id uuid not null references public.datasets(id) on delete cascade,
  version_no integer not null check (version_no > 0),
  parent_version_id uuid references public.dataset_versions(id) on delete set null,
  storage_key text not null,
  schema_json jsonb,
  created_at timestamptz not null default now(),
  unique (dataset_id, version_no)
);

create index dataset_versions_dataset_id_idx
  on public.dataset_versions (dataset_id);

create index dataset_versions_parent_version_id_idx
  on public.dataset_versions (parent_version_id);

alter table public.dataset_versions enable row level security;

create policy "Users can manage dataset versions in own projects"
  on public.dataset_versions
  for all
  to authenticated
  using (
    exists (
      select 1
      from public.datasets d
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where d.id = dataset_id
        and w.owner_user_id = (select auth.uid())
    )
  )
  with check (
    exists (
      select 1
      from public.datasets d
      join public.projects p on p.id = d.project_id
      join public.workspaces w on w.id = p.workspace_id
      where d.id = dataset_id
        and w.owner_user_id = (select auth.uid())
    )
  );

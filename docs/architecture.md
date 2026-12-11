# XeroNoise Architecture

## 1. Dataset upload and processing flow

FastAPI is the coordinator for the dataset workflow. Supabase Storage and PostgreSQL are passive services: FastAPI explicitly sends files and database operations to them, and it also invokes the Pandas engine when processing is needed. Storage does not write to PostgreSQL directly, and PostgreSQL does not start the analysis engine.

```mermaid
flowchart TD
    U[User / React Client] -->|1. Send dataset| API[FastAPI]
    API -->|2a. Upload file with generated storage key| S[(Supabase Storage)]
    API -->|2b. Save dataset metadata and storage key| DB[(PostgreSQL)]
    API -->|3. Retrieve file from Storage using storage key| S
    S -->|File bytes returned to FastAPI| API
    API -->|4. Pass file for profiling and analysis| PE[Pandas Engine]
    PE -->|5. Return schema and profile| API
    API -->|6. Save profile and processing status| DB
    API -->|7. Return result| U
```

## 2. First four database tables

| Table | What it stores and how it links |
|---|---|
| `workspaces` | A personal or team workspace, including its `owner_user_id` (foreign key to `users.id`); it is the parent of projects through `projects.workspace_id`. |
| `projects` | A named project and its description, linked to its workspace by `workspace_id` (foreign key to `workspaces.id`); it is the parent of datasets through `datasets.project_id`. |
| `datasets` | An imported source dataset and its file metadata, including `storage_key`, `file_type`, `size_bytes` and `status`; `project_id` is a foreign key to `projects.id`. |
| `dataset_versions` | Immutable snapshots of a dataset, including `version_no`, `storage_key` and `schema_json`; `dataset_id` references `datasets.id`, while optional `parent_version_id` references `dataset_versions.id` to record version lineage. |

### Relationship summary

```text
users
  └── workspaces.owner_user_id
        └── projects.workspace_id
              └── datasets.project_id
                    └── dataset_versions.dataset_id
                          └── dataset_versions.parent_version_id (optional self-reference)
```

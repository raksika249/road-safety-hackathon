create table public.assessments (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  idempotency_key text,
  status text not null default 'processing'
    check (status in ('processing', 'completed', 'failed', 'deleting')),
  overall_state text
    check (overall_state in ('Correct', 'Incorrect', 'Unable to Verify')),
  reason text,
  created_at timestamptz not null default pg_catalog.now(),
  completed_at timestamptz,
  model_provider text,
  model_project text,
  model_version text,
  retention_expires_at timestamptz,
  failure_code text,
  external_inference_acknowledged_at timestamptz not null default pg_catalog.now(),
  external_inference_disclosure_version text not null
    check (
      pg_catalog.length(pg_catalog.btrim(external_inference_disclosure_version))
      between 1 and 64
    ),
  constraint assessments_id_user_id_key unique (id, user_id),
  constraint assessments_owner_idempotency_key_key unique (user_id, idempotency_key),
  constraint assessments_completed_result_check check (
    status <> 'completed'
    or (
      overall_state is not null
      and reason is not null
      and pg_catalog.length(pg_catalog.btrim(reason)) > 0
      and completed_at is not null
    )
  ),
  constraint assessments_incomplete_state_check check (
    status not in ('processing', 'failed') or overall_state is null
  )
);

create index assessments_user_created_at_idx
  on public.assessments (user_id, created_at desc);

create index assessments_status_retention_idx
  on public.assessments (status, retention_expires_at);

create table public.assessment_usage_events (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  user_id uuid not null references auth.users (id) on delete cascade,
  assessment_id uuid
    references public.assessments (id)
    on delete set null,
  idempotency_key text not null,
  accepted_at timestamptz not null default pg_catalog.now(),
  image_count integer not null default 2 check (image_count = 2),
  inference_attempt_count integer not null default 0
    check (inference_attempt_count between 0 and 2),
  expires_at timestamptz not null,
  constraint assessment_usage_events_owner_key
    unique (user_id, idempotency_key)
);

create index assessment_usage_events_user_accepted_idx
  on public.assessment_usage_events (user_id, accepted_at desc);

create index assessment_usage_events_expiry_idx
  on public.assessment_usage_events (expires_at);

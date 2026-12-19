create table public.assessment_images (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  assessment_id uuid not null,
  user_id uuid not null references auth.users (id) on delete cascade,
  perspective text not null check (perspective in ('front', 'side')),
  storage_bucket text not null default 'assessment-images',
  storage_path text,
  media_type text not null check (media_type in ('image/jpeg', 'image/png')),
  byte_size integer not null check (byte_size between 1 and 10000000),
  width integer not null check (width > 0),
  height integer not null check (height > 0),
  quality_status text not null check (quality_status in ('accepted', 'rejected')),
  uploaded_at timestamptz not null default pg_catalog.now(),
  expires_at timestamptz not null,
  deleted_at timestamptz,
  constraint assessment_images_assessment_owner_fkey
    foreign key (assessment_id, user_id)
    references public.assessments (id, user_id)
    on delete cascade,
  constraint assessment_images_assessment_perspective_key
    unique (assessment_id, perspective),
  constraint assessment_images_path_owner_check check (
    storage_path is null
    or storage_path like
      user_id::text || '/' || assessment_id::text || '/' || perspective || '.%'
  ),
  constraint assessment_images_deleted_path_check check (
    (deleted_at is null and storage_path is not null)
    or (deleted_at is not null and storage_path is null)
  )
);

create index assessment_images_owner_parent_idx
  on public.assessment_images (user_id, assessment_id);

create index assessment_images_expiry_idx
  on public.assessment_images (expires_at)
  where deleted_at is null;

create table public.assessment_checks (
  id uuid primary key default pg_catalog.gen_random_uuid(),
  assessment_id uuid not null
    references public.assessments (id)
    on delete cascade,
  check_type text not null check (check_type in ('helmet', 'chin_strap')),
  state text not null
    check (state in ('Correct', 'Incorrect', 'Unable to Verify')),
  reason_code text not null check (pg_catalog.length(pg_catalog.btrim(reason_code)) > 0),
  reason text not null check (pg_catalog.length(pg_catalog.btrim(reason)) > 0),
  confidence_score numeric check (confidence_score between 0 and 1),
  confidence_status text not null
    check (confidence_status in ('available', 'low', 'unavailable', 'not_validated')),
  evidence_perspective text
    check (evidence_perspective in ('front', 'side', 'both')),
  created_at timestamptz not null default pg_catalog.now(),
  constraint assessment_checks_assessment_type_key
    unique (assessment_id, check_type)
);

create index assessment_checks_assessment_idx
  on public.assessment_checks (assessment_id);

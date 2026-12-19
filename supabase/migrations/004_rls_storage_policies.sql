alter table public.assessments enable row level security;
alter table public.assessment_images enable row level security;
alter table public.assessment_checks enable row level security;
alter table public.assessment_usage_events enable row level security;

revoke all on table
  public.assessments,
  public.assessment_images,
  public.assessment_checks,
  public.assessment_usage_events
from public, anon, authenticated, service_role;

grant select on table
  public.assessments,
  public.assessment_images,
  public.assessment_checks
to authenticated;

create policy assessments_owner_select
  on public.assessments
  for select
  to authenticated
  using (user_id = (select auth.uid()));

create policy assessment_images_owner_select
  on public.assessment_images
  for select
  to authenticated
  using (
    user_id = (select auth.uid())
    and exists (
      select 1
      from public.assessments as parent
      where parent.id = assessment_images.assessment_id
        and parent.user_id = (select auth.uid())
    )
  );

create policy assessment_checks_owner_select
  on public.assessment_checks
  for select
  to authenticated
  using (
    exists (
      select 1
      from public.assessments as parent
      where parent.id = assessment_checks.assessment_id
        and parent.user_id = (select auth.uid())
    )
  );

insert into storage.buckets (
  id,
  name,
  public,
  file_size_limit,
  allowed_mime_types
)
values (
  'assessment-images',
  'assessment-images',
  false,
  10000000,
  array['image/jpeg', 'image/png']
)
on conflict (id) do update
set
  public = false,
  file_size_limit = excluded.file_size_limit,
  allowed_mime_types = excluded.allowed_mime_types;

create policy assessment_images_owner_upload
  on storage.objects
  for insert
  to authenticated
  with check (
    bucket_id = 'assessment-images'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1
      from public.assessment_images as image
      join public.assessments as assessment
        on assessment.id = image.assessment_id
       and assessment.user_id = image.user_id
      where image.user_id = (select auth.uid())
        and image.storage_bucket = storage.objects.bucket_id
        and image.storage_path = storage.objects.name
        and image.deleted_at is null
        and assessment.status = 'processing'
    )
  );

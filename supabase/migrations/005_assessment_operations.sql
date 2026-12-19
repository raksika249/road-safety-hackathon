create or replace function public.admit_assessment(
  p_user_id uuid,
  p_idempotency_key text,
  p_disclosure_version text,
  p_active_disclosure_version text,
  p_rate_limit_count integer,
  p_rate_limit_window_seconds integer,
  p_daily_quota integer
)
returns table (
  assessment_id uuid,
  assessment_status text,
  is_replay boolean,
  external_inference_acknowledged_at timestamptz
)
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_now timestamptz := pg_catalog.clock_timestamp();
  v_existing_assessment_id uuid;
  v_existing_status text;
  v_existing_acknowledged_at timestamptz;
  v_recent_count bigint;
  v_daily_count bigint;
  v_assessment_id uuid;
begin
  if p_user_id is null
    or p_idempotency_key is null
    or pg_catalog.length(p_idempotency_key) not between 16 and 128
    or p_disclosure_version is null
    or p_disclosure_version is distinct from p_active_disclosure_version
    or pg_catalog.length(pg_catalog.btrim(p_disclosure_version)) not between 1 and 64
    or p_rate_limit_count <= 0
    or p_rate_limit_window_seconds <= 0
    or p_daily_quota <= 0
  then
    raise exception using
      errcode = '22023',
      message = 'invalid_assessment_admission';
  end if;

  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended(p_user_id::text, 0)
  );

  select event.assessment_id, assessment.status,
      assessment.external_inference_acknowledged_at
    into v_existing_assessment_id, v_existing_status, v_existing_acknowledged_at
  from public.assessment_usage_events as event
  left join public.assessments as assessment
    on assessment.id = event.assessment_id
   and assessment.user_id = event.user_id
  where event.user_id = p_user_id
    and event.idempotency_key = p_idempotency_key;

  if found then
    return query
      select v_existing_assessment_id,
        coalesce(v_existing_status, 'deleted'),
        true,
        v_existing_acknowledged_at;
    return;
  end if;

  select pg_catalog.count(*)
    into v_recent_count
  from public.assessment_usage_events as event
  where event.user_id = p_user_id
    and event.accepted_at >=
      v_now - pg_catalog.make_interval(secs => p_rate_limit_window_seconds);

  if v_recent_count >= p_rate_limit_count then
    raise exception using
      errcode = 'P0001',
      message = 'assessment_rate_limit_exceeded';
  end if;

  select pg_catalog.count(*)
    into v_daily_count
  from public.assessment_usage_events as event
  where event.user_id = p_user_id
    and event.accepted_at >=
      (pg_catalog.date_trunc('day', v_now at time zone 'UTC') at time zone 'UTC');

  if v_daily_count >= p_daily_quota then
    raise exception using
      errcode = 'P0001',
      message = 'daily_assessment_quota_exceeded';
  end if;

  insert into public.assessments (
    user_id,
    idempotency_key,
    status,
    external_inference_acknowledged_at,
    external_inference_disclosure_version
  )
  values (
    p_user_id,
    p_idempotency_key,
    'processing',
    v_now,
    p_disclosure_version
  )
  returning id into v_assessment_id;

  insert into public.assessment_usage_events (
    user_id,
    assessment_id,
    idempotency_key,
    accepted_at,
    image_count,
    inference_attempt_count,
    expires_at
  )
  values (
    p_user_id,
    v_assessment_id,
    p_idempotency_key,
    v_now,
    2,
    0,
    v_now + interval '30 days'
  );

  return query select v_assessment_id, 'processing'::text, false, v_now;
end;
$$;

grant usage on schema public to service_role;

create or replace function public.get_assessment_image_paths_for_owner(
  p_user_id uuid,
  p_assessment_id uuid
)
returns table (
  storage_bucket text,
  storage_path text,
  perspective text
)
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not exists (
    select 1
    from public.assessments as assessment
    where assessment.id = p_assessment_id
      and assessment.user_id = p_user_id
      and assessment.status in ('failed', 'deleting')
  ) then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_deleting';
  end if;

  return query
  select image.storage_bucket, image.storage_path, image.perspective
  from public.assessment_images as image
  where image.assessment_id = p_assessment_id
    and image.user_id = p_user_id
    and image.deleted_at is null
    and image.storage_path is not null;
end;
$$;

create or replace function public.record_inference_attempt(
  p_user_id uuid,
  p_assessment_id uuid
)
returns integer
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_attempt_count integer;
begin
  perform 1
  from public.assessments as assessment
  where assessment.id = p_assessment_id
    and assessment.user_id = p_user_id
    and assessment.status = 'processing'
  for update;

  if not found then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;

  if not exists (
    select 1
    from public.assessments as assessment
    where assessment.id = p_assessment_id
      and assessment.user_id = p_user_id
      and assessment.status = 'processing'
  ) then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;

  update public.assessment_usage_events as event
  set inference_attempt_count = event.inference_attempt_count + 1
  where event.assessment_id = p_assessment_id
    and event.user_id = p_user_id
    and event.inference_attempt_count < event.image_count
  returning event.inference_attempt_count into v_attempt_count;

  if v_attempt_count is null then
    raise exception using
      errcode = 'P0001',
      message = 'inference_attempt_limit_exceeded';
  end if;

  return v_attempt_count;
end;
$$;

create or replace function public.store_assessment_image(
  p_user_id uuid,
  p_assessment_id uuid,
  p_perspective text,
  p_storage_bucket text,
  p_storage_path text,
  p_media_type text,
  p_byte_size integer,
  p_width integer,
  p_height integer
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_image_id uuid;
  v_extension text;
  v_expected_path text;
begin
  perform 1
  from public.assessments as assessment
  where assessment.id = p_assessment_id
    and assessment.user_id = p_user_id
    and assessment.status = 'processing'
  for update;

  if not found then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;

  if p_perspective not in ('front', 'side')
    or p_storage_bucket <> 'assessment-images'
    or p_media_type not in ('image/jpeg', 'image/png')
    or p_byte_size not between 1 and 10000000
    or p_width <= 0
    or p_height <= 0
  then
    raise exception using
      errcode = '22023',
      message = 'invalid_assessment_image';
  end if;

  v_extension := case p_media_type
    when 'image/jpeg' then 'jpg'
    when 'image/png' then 'png'
  end;
  v_expected_path := p_user_id::text || '/' || p_assessment_id::text || '/'
    || p_perspective || '.' || v_extension;

  if p_storage_path is distinct from v_expected_path
    or not exists (
      select 1
      from public.assessments as assessment
      where assessment.id = p_assessment_id
        and assessment.user_id = p_user_id
        and assessment.status = 'processing'
    )
  then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;

  insert into public.assessment_images (
    assessment_id,
    user_id,
    perspective,
    storage_bucket,
    storage_path,
    media_type,
    byte_size,
    width,
    height,
    quality_status,
    expires_at
  )
  values (
    p_assessment_id,
    p_user_id,
    p_perspective,
    p_storage_bucket,
    p_storage_path,
    p_media_type,
    p_byte_size,
    p_width,
    p_height,
    'accepted',
    pg_catalog.clock_timestamp() + interval '30 days'
  )
  returning id into v_image_id;

  return v_image_id;
end;
$$;

create or replace function public.store_assessment_check(
  p_user_id uuid,
  p_assessment_id uuid,
  p_check_type text,
  p_state text,
  p_reason_code text,
  p_reason text,
  p_confidence_score numeric,
  p_confidence_status text,
  p_evidence_perspective text
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_check_id uuid;
begin
  perform 1
  from public.assessments as assessment
  where assessment.id = p_assessment_id
    and assessment.user_id = p_user_id
    and assessment.status = 'processing'
  for update;

  if not found then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;

  if p_check_type not in ('helmet', 'chin_strap')
    or p_state <> 'Unable to Verify'
    or p_reason_code is null
    or pg_catalog.length(pg_catalog.btrim(p_reason_code)) = 0
    or p_reason is null
    or pg_catalog.length(pg_catalog.btrim(p_reason)) = 0
    or p_confidence_status not in ('unavailable', 'not_validated')
    or (p_check_type = 'chin_strap'
      and (p_confidence_status <> 'not_validated' or p_confidence_score is not null))
    or not exists (
      select 1
      from public.assessments as assessment
      where assessment.id = p_assessment_id
        and assessment.user_id = p_user_id
        and assessment.status = 'processing'
    )
  then
    raise exception using
      errcode = '22023',
      message = 'invalid_or_unsupported_assessment_check';
  end if;

  insert into public.assessment_checks (
    assessment_id,
    check_type,
    state,
    reason_code,
    reason,
    confidence_score,
    confidence_status,
    evidence_perspective
  )
  values (
    p_assessment_id,
    p_check_type,
    p_state,
    p_reason_code,
    p_reason,
    p_confidence_score,
    p_confidence_status,
    p_evidence_perspective
  )
  returning id into v_check_id;

  return v_check_id;
end;
$$;

create or replace function public.complete_assessment(
  p_user_id uuid,
  p_assessment_id uuid,
  p_overall_state text,
  p_reason text,
  p_model_provider text,
  p_model_project text,
  p_model_version text
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_check_count integer;
  v_image_count integer;
begin
  perform 1
  from public.assessments as assessment
  where assessment.id = p_assessment_id
    and assessment.user_id = p_user_id
    and assessment.status = 'processing'
  for update;

  if not found then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;

  if p_overall_state <> 'Unable to Verify'
    or p_reason is null
    or pg_catalog.length(pg_catalog.btrim(p_reason)) = 0
  then
    raise exception using
      errcode = '22023',
      message = 'invalid_or_unsupported_assessment_result';
  end if;

  select pg_catalog.count(*) into v_check_count
  from public.assessment_checks as check_row
  where check_row.assessment_id = p_assessment_id
    and check_row.check_type in ('helmet', 'chin_strap')
    and check_row.state = 'Unable to Verify';

  select pg_catalog.count(*) into v_image_count
  from public.assessment_images as image
  where image.assessment_id = p_assessment_id
    and image.user_id = p_user_id
    and image.quality_status = 'accepted'
    and image.deleted_at is null;

  if v_check_count <> 2
    or v_image_count <> 2
    or not exists (
      select 1
      from public.assessments as assessment
      where assessment.id = p_assessment_id
        and assessment.user_id = p_user_id
        and assessment.status = 'processing'
    )
  then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_ready_to_complete';
  end if;

  update public.assessments
  set status = 'completed',
      overall_state = p_overall_state,
      reason = p_reason,
      completed_at = pg_catalog.clock_timestamp(),
      model_provider = p_model_provider,
      model_project = p_model_project,
      model_version = p_model_version
  where id = p_assessment_id
    and user_id = p_user_id
    and status = 'processing';

  if not found then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;
end;
$$;

create or replace function public.fail_assessment(
  p_user_id uuid,
  p_assessment_id uuid,
  p_failure_code text
)
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
  if p_failure_code is null or pg_catalog.length(pg_catalog.btrim(p_failure_code)) = 0 then
    raise exception using
      errcode = '22023',
      message = 'invalid_failure_code';
  end if;

  update public.assessments
  set status = 'failed',
      failure_code = p_failure_code
  where id = p_assessment_id
    and user_id = p_user_id
    and status = 'processing';

  if not found then
    raise exception using
      errcode = 'P0002',
      message = 'assessment_not_found_or_not_processing';
  end if;
end;
$$;

revoke all on table
  public.assessments,
  public.assessment_images,
  public.assessment_checks,
  public.assessment_usage_events
from service_role;

revoke all on function public.admit_assessment(
  uuid, text, text, text, integer, integer, integer
) from public, anon, authenticated;
revoke all on function public.get_assessment_image_paths_for_owner(uuid, uuid)
  from public, anon, authenticated;
revoke all on function public.record_inference_attempt(uuid, uuid)
  from public, anon, authenticated;
revoke all on function public.store_assessment_image(
  uuid, uuid, text, text, text, text, integer, integer, integer
) from public, anon, authenticated;
revoke all on function public.store_assessment_check(
  uuid, uuid, text, text, text, text, numeric, text, text
) from public, anon, authenticated;
revoke all on function public.complete_assessment(
  uuid, uuid, text, text, text, text, text
) from public, anon, authenticated;
revoke all on function public.fail_assessment(uuid, uuid, text)
  from public, anon, authenticated;

grant execute on function public.admit_assessment(
  uuid, text, text, text, integer, integer, integer
) to service_role;
grant execute on function public.get_assessment_image_paths_for_owner(uuid, uuid)
  to service_role;
grant execute on function public.record_inference_attempt(uuid, uuid) to service_role;
grant execute on function public.store_assessment_image(
  uuid, uuid, text, text, text, text, integer, integer, integer
) to service_role;
grant execute on function public.store_assessment_check(
  uuid, uuid, text, text, text, text, numeric, text, text
) to service_role;
grant execute on function public.complete_assessment(
  uuid, uuid, text, text, text, text, text
) to service_role;
grant execute on function public.fail_assessment(uuid, uuid, text) to service_role;

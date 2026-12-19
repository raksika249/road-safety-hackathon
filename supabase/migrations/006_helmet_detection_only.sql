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

  if p_check_type is distinct from 'helmet'
    or p_state is distinct from 'Unable to Verify'
    or p_reason_code is null
    or pg_catalog.length(pg_catalog.btrim(p_reason_code)) = 0
    or p_reason is null
    or pg_catalog.length(pg_catalog.btrim(p_reason)) = 0
    or p_confidence_status not in ('unavailable', 'not_validated')
    or p_evidence_perspective is distinct from 'front'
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
    and check_row.check_type = 'helmet'
    and check_row.state = 'Unable to Verify';

  select pg_catalog.count(*) into v_image_count
  from public.assessment_images as image
  where image.assessment_id = p_assessment_id
    and image.user_id = p_user_id
    and image.quality_status = 'accepted'
    and image.deleted_at is null;

  if v_check_count <> 1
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

revoke all on function public.store_assessment_check(
  uuid, uuid, text, text, text, text, numeric, text, text
) from public, anon, authenticated;
revoke all on function public.complete_assessment(
  uuid, uuid, text, text, text, text, text
) from public, anon, authenticated;
grant execute on function public.store_assessment_check(
  uuid, uuid, text, text, text, text, numeric, text, text
) to service_role;
grant execute on function public.complete_assessment(
  uuid, uuid, text, text, text, text, text
) to service_role;

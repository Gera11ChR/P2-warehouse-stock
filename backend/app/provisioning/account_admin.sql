CREATE OR REPLACE FUNCTION public.manage_organization_account(
  capability text, operation text, payload jsonb
) RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog AS $gate$
DECLARE
  key_value bytea;
  inner_pad bytea := decode(repeat('00',64),'hex');
  outer_pad bytea := decode(repeat('00',64),'hex');
  expected_mac bytea;
  supplied_mac bytea;
  body text;
  proof jsonb;
  difference integer := 0;
  i integer;
  actor_id uuid;
  org_id uuid;
  actor_name text;
  target_id uuid;
  old_record record;
  new_role text;
  new_name text;
  new_active boolean;
  old_grants jsonb;
  requested text[];
  configurable jsonb := {configurable}::jsonb;
  initial_permissions jsonb := {initial}::jsonb;
  gate_now timestamptz := clock_timestamp();
  before_value jsonb;
  after_value jsonb;
BEGIN
  IF payload IS NULL OR jsonb_typeof(payload) IS DISTINCT FROM 'object' THEN
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END IF;
  IF capability IS NULL OR length(capability) NOT BETWEEN 70 AND 1024
     OR substr(capability,length(capability)-64,1) <> '.'
     OR right(capability,64) !~ '^[0-9a-f]{{64}}$' THEN
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END IF;
  body := left(capability,length(capability)-65);
  SELECT pg_read_binary_file(k.file_path,0,32) INTO key_value
    FROM public.account_admin_key k WHERE singleton;
  IF key_value IS NULL THEN
    RAISE EXCEPTION 'account administration unavailable' USING ERRCODE='42501';
  END IF;
  FOR i IN 0..63 LOOP
    inner_pad := set_byte(inner_pad,i,(CASE WHEN i<32 THEN get_byte(key_value,i) ELSE 0 END) # 54);
    outer_pad := set_byte(outer_pad,i,(CASE WHEN i<32 THEN get_byte(key_value,i) ELSE 0 END) # 92);
  END LOOP;
  expected_mac := sha256(outer_pad || sha256(inner_pad || convert_to(body,'UTF8')));
  supplied_mac := decode(right(capability,64),'hex');
  FOR i IN 0..31 LOOP
    difference := difference | (get_byte(expected_mac,i) # get_byte(supplied_mac,i));
  END LOOP;
  IF difference <> 0 THEN
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END IF;
  BEGIN
    proof := body::jsonb;
    actor_id := (proof->>'a')::uuid;
    org_id := (proof->>'o')::uuid;
    IF proof->>'v' <> '1' OR (proof->>'e')::bigint <= extract(epoch FROM gate_now)
       OR (proof->>'e')::bigint > extract(epoch FROM gate_now)+{ttl}+5
       OR proof->>'s' !~ '^[0-9a-f]{{64}}$' THEN
      RAISE EXCEPTION 'invalid proof';
    END IF;
  EXCEPTION WHEN OTHERS THEN
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END;
  -- Serialize all administrative decisions in this organization, including the
  -- last-OA check; no organization selector is accepted from the write payload.
  PERFORM 1 FROM public.organizations o WHERE o.id=org_id AND o.state='ACTIVE' FOR UPDATE;
  IF NOT FOUND THEN
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END IF;
  SELECT a.login INTO actor_name FROM public.accounts a
   JOIN public.sessions s ON s.account_id=a.id
   WHERE a.id=actor_id AND a.organization_id=org_id AND a.role='OA' AND a.active
     AND a.totp_secret_enc IS NOT NULL AND s.token_hash=proof->>'s'
     AND s.revoked_at IS NULL AND s.expires_at>gate_now AND s.elevated_until>gate_now
     AND s.created_at + make_interval(secs=>CASE WHEN s.persistent THEN {persistent_absolute} ELSE {absolute} END)>gate_now
     AND s.last_seen_at + make_interval(secs=>CASE WHEN s.persistent THEN {persistent_idle} ELSE {idle} END)>gate_now;
  IF actor_name IS NULL THEN
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END IF;
  IF operation='create' THEN
    IF payload - ARRAY['login','display_name','role','active','password_hash','unit_ids','correlation_id'] <> '{{}}'::jsonb
       OR NOT (payload ?& ARRAY['login','display_name','role','password_hash'])
       OR jsonb_typeof(payload->'login') IS DISTINCT FROM 'string'
       OR jsonb_typeof(payload->'display_name') IS DISTINCT FROM 'string'
       OR jsonb_typeof(payload->'password_hash') IS DISTINCT FROM 'string'
       OR payload->>'role' IS NULL OR payload->>'role' NOT IN ('OA','SZ','TC')
       OR length(btrim(payload->>'login')) NOT BETWEEN 1 AND 100
       OR length(btrim(payload->>'display_name')) NOT BETWEEN 1 AND 150
       OR length(payload->>'password_hash')>512
       OR payload->>'password_hash' NOT LIKE '$argon2id$%' THEN
      RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
    END IF;
    INSERT INTO public.accounts(login,display_name,role,organization_id,active,password_hash)
    VALUES(payload->>'login',payload->>'display_name',payload->>'role',org_id,
           coalesce((payload->>'active')::boolean,true),payload->>'password_hash')
    ON CONFLICT DO NOTHING RETURNING id INTO target_id;
    IF target_id IS NULL THEN RETURN NULL; END IF;
    before_value := NULL;
    after_value := jsonb_build_object('login',payload->>'login','display_name',payload->>'display_name',
       'role',payload->>'role','active',coalesce((payload->>'active')::boolean,true));
  ELSIF operation IN ('update','permissions') THEN
    target_id := (payload->>'account_id')::uuid;
    IF target_id IS NULL OR target_id=actor_id THEN
      RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
    END IF;
    SELECT * INTO old_record FROM public.accounts a
     WHERE a.id=target_id AND a.organization_id=org_id AND a.role<>'PA' FOR UPDATE;
    IF NOT FOUND THEN
      RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
    END IF;
    SELECT coalesce(jsonb_agg(p.permission ORDER BY p.permission),'[]'::jsonb)
      INTO old_grants FROM public.account_permissions p WHERE p.account_id=target_id;
    before_value := jsonb_build_object('login',old_record.login,'display_name',old_record.display_name,
       'role',old_record.role,'active',old_record.active,'grants',old_grants);
    IF operation='update' THEN
      IF payload - ARRAY['account_id','display_name','role','active','unit_ids','correlation_id'] <> '{{}}'::jsonb THEN
        RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
      END IF;
      new_role := coalesce(payload->>'role',old_record.role);
      new_name := coalesce(payload->>'display_name',old_record.display_name);
      new_active := coalesce((payload->>'active')::boolean,old_record.active);
      IF new_role NOT IN ('OA','SZ','TC') OR length(btrim(new_name)) NOT BETWEEN 1 AND 150 THEN
        RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
      END IF;
      IF old_record.role='OA' AND old_record.active AND (new_role<>'OA' OR NOT new_active)
         AND NOT EXISTS(SELECT FROM public.accounts a WHERE a.organization_id=org_id
                        AND a.role='OA' AND a.active AND a.id<>target_id) THEN
        RAISE EXCEPTION 'last active administrator protected' USING ERRCODE='42501';
      END IF;
      UPDATE public.accounts SET display_name=new_name,role=new_role,active=new_active,
        updated_at=gate_now WHERE id=target_id;
      DELETE FROM public.account_permissions p WHERE p.account_id=target_id
        AND NOT (coalesce(configurable->new_role,'[]'::jsonb) ? p.permission);
      IF NOT new_active THEN
        UPDATE public.sessions SET revoked_at=coalesce(revoked_at,gate_now) WHERE account_id=target_id;
      END IF;
      after_value := jsonb_build_object('login',old_record.login,'display_name',new_name,
        'role',new_role,'active',new_active);
    ELSE
      IF payload - ARRAY['account_id','permissions','correlation_id'] <> '{{}}'::jsonb
         OR old_record.role NOT IN ('SZ','TC') OR jsonb_typeof(payload->'permissions') IS DISTINCT FROM 'array'
         OR jsonb_array_length(payload->'permissions')>100 THEN
        RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
      END IF;
      SELECT array_agg(value) INTO requested FROM jsonb_array_elements_text(payload->'permissions');
      IF EXISTS(SELECT FROM unnest(requested) r WHERE NOT (configurable->old_record.role ? r)) THEN
        RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
      END IF;
      DELETE FROM public.account_permissions WHERE account_id=target_id;
      INSERT INTO public.account_permissions(account_id,permission)
        SELECT target_id,r FROM unnest(requested) r ON CONFLICT DO NOTHING;
      after_value := jsonb_build_object('role',old_record.role,'grants',payload->'permissions',
                                       'initial',initial_permissions->old_record.role);
    END IF;
  ELSE
    RAISE EXCEPTION 'account administration denied' USING ERRCODE='42501';
  END IF;
  INSERT INTO public.security_audit(organization_id,actor,event,result,target,details,correlation_id)
  VALUES(org_id,actor_name,CASE WHEN operation='permissions' THEN 'permission' ELSE 'identity' END,
    'success',target_id::text,jsonb_build_object('action',CASE WHEN operation='permissions' THEN 'replace' ELSE operation END,
    'before',before_value,'after',after_value),payload->>'correlation_id');
  RETURN target_id;
END;
$gate$;

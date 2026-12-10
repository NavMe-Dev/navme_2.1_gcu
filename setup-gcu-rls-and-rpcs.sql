-- Run this in the Supabase SQL Editor for `navme_2.1_gcu` (`fqivwmpjesptnkdrqoyi`).
-- Fixes empty [] REST responses and PGRST202 login errors caused by `navme-schema-from-pasted-text.sql`
-- creating tables without grants, RLS policies, or RPC functions.

BEGIN;

-- 1. Ensure PostgREST roles can access public tables
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO anon, authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO anon, authenticated;

-- 2. Enable RLS and add dashboard policies on all navme_* and core tables
DO $$
DECLARE
  t text;
  tables text[] := ARRAY[
    'navme_logins',
    'navme_project_features',
    'navme_blocks',
    'navme_categories',
    'navme_facilities',
    'navme_floors',
    'navme_media',
    'navme_poi_categories',
    'navme_pois',
    'navme_stair_chains',
    'treasure_items',
    'wayfinding_users',
    'site_settings',
    'languages',
    'buildings',
    'blocks',
    'floors',
    'sweeps',
    'nav_nodes',
    'nav_edges',
    'vertical_connections',
    'categories',
    'pois',
    'media',
    'guided_tours',
    'guided_tour_stops',
    'feedback'
  ];
BEGIN
  FOREACH t IN ARRAY tables LOOP
    EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', t);
    EXECUTE format('DROP POLICY IF EXISTS "Allow dashboard access" ON public.%I;', t);
    EXECUTE format(
      'CREATE POLICY "Allow dashboard access" ON public.%I FOR ALL TO anon, authenticated USING (true) WITH CHECK (true);',
      t
    );
  END LOOP;
END $$;

-- 3. Dashboard login RPC (used by `/` and `/media` / `/wayfinding`)
CREATE OR REPLACE FUNCTION public.authenticate_login_navme(p_email text, p_password text)
RETURNS TABLE(
  id uuid,
  email text,
  poi_type text,
  map_code text,
  navme_map_slug text,
  client_id text,
  client_secret text
)
LANGUAGE sql
SECURITY DEFINER
SET search_path = ''
AS $$
  SELECT
    l.id,
    l.email,
    l.poi_type,
    l.map_code,
    l.navme_map_slug,
    l.client_id,
    l.client_secret
  FROM public.navme_logins AS l
  WHERE lower(l.email) = lower(trim(p_email))
    AND l.password = p_password
  LIMIT 1;
$$;

GRANT EXECUTE ON FUNCTION public.authenticate_login_navme(text, text) TO anon, authenticated;

-- 4. Superadmin feature-flags upsert RPC (used by `/access`)
CREATE OR REPLACE FUNCTION public.admin_upsert_project_features(
  p_login_id uuid DEFAULT NULL::uuid,
  p_email text DEFAULT NULL::text,
  p_password text DEFAULT NULL::text,
  p_poi_type text DEFAULT NULL::text,
  p_assistant boolean DEFAULT false,
  p_block_enabled boolean DEFAULT false,
  p_companion_model text DEFAULT NULL::text,
  p_custom_media boolean DEFAULT false,
  p_facilities boolean DEFAULT false,
  p_feedback boolean DEFAULT false,
  p_fps_display boolean DEFAULT false,
  p_guided_tours boolean DEFAULT false,
  p_languages boolean DEFAULT false,
  p_localization_display boolean DEFAULT false,
  p_matterport_navigation boolean DEFAULT false,
  p_mini3d_gta_embed boolean DEFAULT false,
  p_navme_gmap_enabled boolean DEFAULT false,
  p_navme_robo_companion boolean DEFAULT false,
  p_people_search boolean DEFAULT false,
  p_save_location boolean DEFAULT false,
  p_snapshot boolean DEFAULT false,
  p_treasure boolean DEFAULT false,
  p_walkthrough_mode text DEFAULT NULL::text,
  p_whatsapp boolean DEFAULT false
)
RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
  v_features jsonb;
  v_poi text := COALESCE(NULLIF(trim(p_poi_type), ''), 'GCU');
BEGIN
  v_features := jsonb_build_object(
    'assistant', COALESCE(p_assistant, false),
    'block_enabled', COALESCE(p_block_enabled, false),
    'companion_model', p_companion_model,
    'custom_media', COALESCE(p_custom_media, false),
    'facilities', COALESCE(p_facilities, false),
    'feedback', COALESCE(p_feedback, false),
    'fps_display', COALESCE(p_fps_display, false),
    'guided_tours', COALESCE(p_guided_tours, false),
    'languages', COALESCE(p_languages, false),
    'localization_display', COALESCE(p_localization_display, false),
    'matterport_navigation', COALESCE(p_matterport_navigation, false),
    'mini3d_gta_embed', COALESCE(p_mini3d_gta_embed, false),
    'navme_gmap_enabled', COALESCE(p_navme_gmap_enabled, false),
    'navme_robo_companion', COALESCE(p_navme_robo_companion, false),
    'people_search', COALESCE(p_people_search, false),
    'save_location', COALESCE(p_save_location, false),
    'snapshot', COALESCE(p_snapshot, false),
    'treasure', COALESCE(p_treasure, false),
    'walkthrough_mode', p_walkthrough_mode,
    'whatsapp', COALESCE(p_whatsapp, false)
  );

  INSERT INTO public.navme_project_features (
    poi_type, features, assistant, block_enabled, companion_model, custom_media,
    facilities, feedback, fps_display, guided_tours, languages, localization_display,
    matterport_navigation, mini3d_gta_embed, navme_gmap_enabled, navme_robo_companion,
    people_search, save_location, snapshot, treasure, walkthrough_mode, whatsapp, updated_at
  )
  VALUES (
    v_poi, v_features, COALESCE(p_assistant, false), COALESCE(p_block_enabled, false), p_companion_model, COALESCE(p_custom_media, false),
    COALESCE(p_facilities, false), COALESCE(p_feedback, false), COALESCE(p_fps_display, false), COALESCE(p_guided_tours, false), COALESCE(p_languages, false), COALESCE(p_localization_display, false),
    COALESCE(p_matterport_navigation, false), COALESCE(p_mini3d_gta_embed, false), COALESCE(p_navme_gmap_enabled, false), COALESCE(p_navme_robo_companion, false),
    COALESCE(p_people_search, false), COALESCE(p_save_location, false), COALESCE(p_snapshot, false), COALESCE(p_treasure, false), p_walkthrough_mode, COALESCE(p_whatsapp, false), now()
  )
  ON CONFLICT (poi_type) DO UPDATE SET
    features = COALESCE(public.navme_project_features.features, '{}'::jsonb) || EXCLUDED.features,
    assistant = EXCLUDED.assistant,
    block_enabled = EXCLUDED.block_enabled,
    companion_model = EXCLUDED.companion_model,
    custom_media = EXCLUDED.custom_media,
    facilities = EXCLUDED.facilities,
    feedback = EXCLUDED.feedback,
    fps_display = EXCLUDED.fps_display,
    guided_tours = EXCLUDED.guided_tours,
    languages = EXCLUDED.languages,
    localization_display = EXCLUDED.localization_display,
    matterport_navigation = EXCLUDED.matterport_navigation,
    mini3d_gta_embed = EXCLUDED.mini3d_gta_embed,
    navme_gmap_enabled = EXCLUDED.navme_gmap_enabled,
    navme_robo_companion = EXCLUDED.navme_robo_companion,
    people_search = EXCLUDED.people_search,
    save_location = EXCLUDED.save_location,
    snapshot = EXCLUDED.snapshot,
    treasure = EXCLUDED.treasure,
    walkthrough_mode = EXCLUDED.walkthrough_mode,
    whatsapp = EXCLUDED.whatsapp,
    updated_at = now();

  RETURN v_features;
END;
$$;

GRANT EXECUTE ON FUNCTION public.admin_upsert_project_features(
  uuid, text, text, text, boolean, boolean, text, boolean, boolean, boolean, boolean,
  boolean, boolean, boolean, boolean, boolean, boolean, boolean, boolean, boolean,
  boolean, boolean, text, boolean
) TO anon, authenticated;

-- 5. Ensure a feature-flags row exists for GCU
INSERT INTO public.navme_project_features (poi_type)
SELECT DISTINCT l.poi_type
FROM public.navme_logins AS l
WHERE l.poi_type IS NOT NULL AND trim(l.poi_type) <> ''
ON CONFLICT (poi_type) DO NOTHING;

COMMIT;

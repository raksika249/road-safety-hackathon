import { createClient, type SupabaseClient } from "@supabase/supabase-js";

export interface PublicSupabaseConfig {
  url: string;
  anonKey: string;
}

let client: SupabaseClient | undefined;

export function resolvePublicSupabaseConfig(
  url: string | undefined,
  anonKey: string | undefined,
): PublicSupabaseConfig {
  if (!url?.trim() || !anonKey?.trim()) {
    throw new Error(
      "Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in the local environment.",
    );
  }

  let parsedUrl: URL;
  try {
    parsedUrl = new URL(url);
  } catch {
    throw new Error("VITE_SUPABASE_URL must be a valid HTTP or HTTPS URL.");
  }

  if (parsedUrl.protocol !== "http:" && parsedUrl.protocol !== "https:") {
    throw new Error("VITE_SUPABASE_URL must use HTTP or HTTPS.");
  }

  return { url: parsedUrl.toString().replace(/\/$/, ""), anonKey: anonKey.trim() };
}

export function getSupabaseClient(): SupabaseClient {
  if (!client) {
    const config = resolvePublicSupabaseConfig(
      import.meta.env.VITE_SUPABASE_URL,
      import.meta.env.VITE_SUPABASE_ANON_KEY,
    );
    client = createClient(config.url, config.anonKey, {
      auth: { autoRefreshToken: true, persistSession: true, detectSessionInUrl: true },
    });
  }
  return client;
}

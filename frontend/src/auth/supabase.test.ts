import { describe, expect, it } from "vitest";
import { resolvePublicSupabaseConfig } from "./supabase";

describe("resolvePublicSupabaseConfig", () => {
  it("requires the public Supabase URL and anon key", () => {
    expect(() => resolvePublicSupabaseConfig(undefined, undefined)).toThrow(
      "VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY",
    );
  });

  it("normalizes a valid HTTP(S) URL and trims the public key", () => {
    expect(resolvePublicSupabaseConfig("http://localhost:54321/", " public-key ")).toEqual({
      url: "http://localhost:54321",
      anonKey: "public-key",
    });
  });

  it("rejects non-HTTP protocols", () => {
    expect(() => resolvePublicSupabaseConfig("file:///tmp/project", "public-key")).toThrow(
      "must use HTTP or HTTPS",
    );
  });
});

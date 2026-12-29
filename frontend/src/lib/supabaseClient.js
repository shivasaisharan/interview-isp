import { createClient } from '@supabase/supabase-js';

const supabaseUrl = (import.meta.env.VITE_SUPABASE_URL || '').trim();
const supabaseAnonKey = (
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY ||
  import.meta.env.VITE_SUPABASE_ANON_KEY ||
  ''
).trim();

// Guard against accidentally exposing a Supabase service-role secret in browser env
const isServiceRoleExposed = (() => {
  try {
    const parts = supabaseAnonKey.split('.');
    if (parts.length !== 3) return false;
    let b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/');
    while (b64.length % 4) b64 += '=';
    const payload = JSON.parse(atob(b64));
    return payload?.role === 'service_role';
  } catch {
    return false;
  }
})();

if (isServiceRoleExposed) {
  console.error(
    '[Security Error] A Supabase service_role key was supplied to the browser client. Remove it from VITE_SUPABASE_* immediately.'
  );
}

export const isSupabaseConfigured = Boolean(
  supabaseUrl &&
  !supabaseUrl.includes('your-project') &&
  supabaseAnonKey &&
  !supabaseAnonKey.includes('your-anon-key') &&
  !supabaseAnonKey.includes('YOUR_SUPABASE_') &&
  !isServiceRoleExposed
);

// Graceful fallback dummy client if environment keys are not yet filled
const fallbackClient = {
  auth: {
    getSession: async () => ({ data: { session: null }, error: null }),
    onAuthStateChange: () => ({ data: { subscription: { unsubscribe: () => {} } } }),
    signInWithPassword: async () => ({ data: null, error: new Error('Supabase not configured in .env') }),
    signUp: async () => ({ data: null, error: new Error('Supabase not configured in .env') }),
    signOut: async () => ({ error: null }),
    resetPasswordForEmail: async () => ({ error: null }),
    updateUser: async () => ({ error: null }),
  },
  channel: () => ({
    on: () => ({ subscribe: () => ({ unsubscribe: () => {} }) }),
    subscribe: () => ({ unsubscribe: () => {} }),
    unsubscribe: () => {},
  }),
  storage: {
    from: () => ({
      upload: async () => ({ data: null, error: new Error('Supabase storage not configured') }),
      createSignedUrl: async () => ({ data: null, error: new Error('Supabase storage not configured') }),
      remove: async () => ({ error: null }),
    }),
  },
};

export const supabase = isSupabaseConfigured
  ? createClient(supabaseUrl, supabaseAnonKey, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : fallbackClient;

export default supabase;

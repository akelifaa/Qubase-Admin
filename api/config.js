/**
 * Vercel Serverless Function — Client Configuration
 *
 * GET /api/config
 * Returns public Supabase credentials for the client-side app.
 * Only exposes the anon key (public/safe), never the service key.
 */

export default function handler(req, res) {
  res.setHeader('Cache-Control', 'public, max-age=300');
  res.status(200).json({
    supabaseUrl: process.env.SUPABASE_URL || '',
    supabaseAnonKey: process.env.SUPABASE_ANON_KEY || '',
  });
}

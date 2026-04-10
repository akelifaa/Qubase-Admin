-- ============================================================
-- QuBase V1 — Supabase Postgres Schema
-- Run this in your Supabase SQL Editor (or via psql)
-- ============================================================

-- ── ENUMS ────────────────────────────────────────────────────

CREATE TYPE customer_category AS ENUM (
  'FFF',
  'Stranger',
  'Partner',
  'B2B'
);

CREATE TYPE channel AS ENUM (
  'TikTok',
  'Instagram',
  'Telegram',
  'WhatsApp',
  'Phone Call',
  'Bazaar',
  'Shelf',
  'Unknown'
);

CREATE TYPE order_origin AS ENUM (
  'First-time',
  'Follow-up',
  'Referral'
);

CREATE TYPE order_status AS ENUM (
  'New',
  'Confirmed',
  'Prepared',
  'Out for Delivery',
  'Delivered',
  'Cancelled'
);

CREATE TYPE delivery_status AS ENUM (
  'Not Scheduled',
  'Scheduled',
  'Out for Delivery',
  'Delivered',
  'Failed'
);

CREATE TYPE followup_status AS ENUM (
  'Not Due',
  'Pending',
  'Done',
  'Converted',
  'Skipped'
);

-- ── ORDERS TABLE ─────────────────────────────────────────────

CREATE TABLE orders (
  id                  BIGSERIAL PRIMARY KEY,
  order_id            TEXT UNIQUE NOT NULL,
  order_date          DATE,
  customer_name       TEXT NOT NULL,
  phone               TEXT,
  customer_category   customer_category DEFAULT 'Stranger',
  channel             channel DEFAULT 'Unknown',
  channel_detail      TEXT,
  order_origin        order_origin DEFAULT 'First-time',
  repeat_customer     BOOLEAN DEFAULT FALSE,
  pack_size_g         INTEGER,
  quantity            INTEGER DEFAULT 1,
  total_weight_kg     NUMERIC(10,2),
  unit_price_etb      NUMERIC(10,2),
  discount_pct        NUMERIC(5,2) DEFAULT 0,
  gross_revenue_etb   NUMERIC(10,2),
  total_price_etb     NUMERIC(10,2),
  customer_paid_etb   NUMERIC(10,2),
  payment_status      TEXT DEFAULT 'Pending',
  payment_method      TEXT DEFAULT 'Cash',
  delivery_area       TEXT,
  delivery_distance_km NUMERIC(6,2),
  delivery_cost_etb   NUMERIC(10,2) DEFAULT 0,
  delivery_date       DATE,
  delivery_status     delivery_status DEFAULT 'Not Scheduled',
  on_time             BOOLEAN,
  days_to_delivery    INTEGER,
  order_status        order_status DEFAULT 'New',
  followup_status     followup_status DEFAULT 'Not Due',
  batch_reference     TEXT,
  sprint              TEXT,
  week_number         INTEGER,
  notes               TEXT,
  language            TEXT DEFAULT 'en',
  created_at          TIMESTAMPTZ DEFAULT NOW(),
  updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_orders_order_date    ON orders (order_date DESC);
CREATE INDEX idx_orders_channel       ON orders (channel);
CREATE INDEX idx_orders_order_status  ON orders (order_status);
CREATE INDEX idx_orders_delivery_status ON orders (delivery_status);
CREATE INDEX idx_orders_followup_status ON orders (followup_status);
CREATE INDEX idx_orders_phone         ON orders (phone);

-- ── FOLLOWUPS TABLE ──────────────────────────────────────────

CREATE TABLE followups (
  id              BIGSERIAL PRIMARY KEY,
  order_id        TEXT REFERENCES orders(order_id),
  customer_name   TEXT,
  phone           TEXT,
  channel         channel,
  order_date      DATE,
  days_since_order INTEGER,
  priority        TEXT DEFAULT 'Normal',
  followup_status followup_status DEFAULT 'Pending',
  what_they_said  TEXT,
  reorder         BOOLEAN DEFAULT FALSE,
  action_taken    TEXT,
  created_at      TIMESTAMPTZ DEFAULT NOW(),
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_followups_status ON followups (followup_status);
CREATE INDEX idx_followups_order  ON followups (order_id);

-- ── LEADS TABLE ──────────────────────────────────────────────

CREATE TABLE leads (
  id              BIGSERIAL PRIMARY KEY,
  name            TEXT,
  phone           TEXT,
  source          TEXT,
  channel         channel DEFAULT 'Unknown',
  status          TEXT DEFAULT 'New',
  notes           TEXT,
  created_at      TIMESTAMPTZ DEFAULT NOW(),
  updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_leads_status ON leads (status);

-- ── ORDER-ID SEQUENCE ────────────────────────────────────────
-- Generates QB-XXXXXX style IDs

CREATE SEQUENCE order_id_seq START WITH 1001;

CREATE OR REPLACE FUNCTION generate_order_id()
RETURNS TRIGGER AS $$
BEGIN
  IF NEW.order_id IS NULL OR NEW.order_id = '' THEN
    NEW.order_id := 'QB-' || LPAD(nextval('order_id_seq')::TEXT, 6, '0');
  END IF;
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_generate_order_id
  BEFORE INSERT ON orders
  FOR EACH ROW
  EXECUTE FUNCTION generate_order_id();

-- ── AUTO-UPDATE updated_at ───────────────────────────────────

CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_orders_updated_at
  BEFORE UPDATE ON orders
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_followups_updated_at
  BEFORE UPDATE ON followups
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_leads_updated_at
  BEFORE UPDATE ON leads
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ── ROW-LEVEL SECURITY ──────────────────────────────────────
-- Enable RLS but allow anon inserts for the landing page
-- and full access via service_role key for the admin

ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE followups ENABLE ROW LEVEL SECURITY;
ALTER TABLE leads ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Allow anon insert orders"
  ON orders FOR INSERT
  TO anon
  WITH CHECK (true);

CREATE POLICY "Allow anon read own order"
  ON orders FOR SELECT
  TO anon
  USING (true);

CREATE POLICY "Allow service_role full access orders"
  ON orders FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Allow authenticated full access orders"
  ON orders FOR ALL
  TO authenticated
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Allow service_role full access followups"
  ON followups FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Allow authenticated full access followups"
  ON followups FOR ALL
  TO authenticated
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Allow service_role full access leads"
  ON leads FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Allow authenticated full access leads"
  ON leads FOR ALL
  TO authenticated
  USING (true)
  WITH CHECK (true);

-- ── CAMPAIGN DASHBOARD VIEW ─────────────────────────────────

CREATE OR REPLACE VIEW campaign_stats AS
SELECT
  channel,
  COUNT(*)                                          AS total_orders,
  SUM(total_price_etb)                              AS total_revenue,
  ROUND(AVG(total_price_etb), 2)                    AS avg_order_value,
  COUNT(*) FILTER (WHERE repeat_customer = FALSE)   AS first_time_orders,
  COUNT(*) FILTER (WHERE repeat_customer = TRUE)    AS repeat_orders,
  MAX(created_at)                                   AS last_order_at
FROM orders
GROUP BY channel
ORDER BY total_orders DESC;

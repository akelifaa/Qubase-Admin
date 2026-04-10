# QuBase V1

Database-first operational system for QuBase. Supabase as single source of truth, Vercel for hosting.

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│                     Supabase (Postgres)                  │
│  ┌──────────┐  ┌────────────┐  ┌────────┐               │
│  │  orders   │  │ followups  │  │ leads  │               │
│  └──────────┘  └────────────┘  └────────┘               │
│           ▲            ▲            ▲                    │
└───────────┼────────────┼────────────┼────────────────────┘
            │            │            │
   ┌────────┴────┐  ┌────┴─────┐  ┌──┴──────────────┐
   │ Landing Page │  │  Admin   │  │ Import Script   │
   │  (public/)   │  │ Dashboard│  │ (scripts/)      │
   │  → Supabase  │  │ (public/)│  │ Excel → DB      │
   │  → Telegram  │  │          │  │                  │
   └──────────────┘  └──────────┘  └──────────────────┘
            │
     ┌──────┴──────┐
     │  /api/notify │  Vercel Serverless
     │  → Telegram  │
     └─────────────┘
```

## Project Structure

```
├── public/
│   ├── index.html        # Landing page (order form → Supabase)
│   ├── admin.html         # Admin dashboard (3 tabs)
│   └── images/            # Product images (add your own)
├── api/
│   └── notify.js          # Vercel serverless: Telegram notification
├── sql/
│   └── 001_schema.sql     # Full Postgres schema (enums, tables, views, RLS)
├── scripts/
│   ├── import_historical.py   # Excel workbook → Supabase importer
│   └── requirements.txt       # Python dependencies for import script
├── vercel.json            # Vercel config (rewrites, CORS)
├── package.json
├── .env.example           # Required environment variables
└── README.md
```

## Setup Instructions

### 1. Supabase Project

1. Go to [supabase.com](https://supabase.com) and create a new project.
2. In the SQL Editor, run the contents of `sql/001_schema.sql`.
3. Note your **Project URL** and **anon key** (Settings → API).
4. Also note the **service_role key** for the import script.

### 2. Configure Credentials

**In the HTML files**, replace the placeholder values:
- In `public/index.html`, find `__SUPABASE_URL__` and `__SUPABASE_ANON_KEY__` and replace them with your Supabase project URL and anon key.
- In `public/admin.html`, do the same.

**For Vercel deployment**, set these as environment variables instead (see below).

### 3. Import Historical Data

```bash
cd scripts
pip install -r requirements.txt

export SUPABASE_URL=https://your-project.supabase.co
export SUPABASE_SERVICE_KEY=eyJ...

python import_historical.py /path/to/QuBase_Workbook.xlsx
```

The script auto-detects sheet names:
- **Orders** / **Order** / **Sales** → `orders` table
- **Follow Ups** / **Follow-ups** / **Followups** → `followups` table
- **Leads Pipeline** / **Leads** → `leads` table

It preserves original `order_id`, `sprint`, and `week_number` values and converts formula cells to stored values.

### 4. Telegram Bot

1. Message [@BotFather](https://t.me/BotFather) on Telegram to create a bot.
2. Note the bot token.
3. Add the bot to your notification group/channel.
4. Get the chat ID (message the bot, then check `https://api.telegram.org/bot<TOKEN>/getUpdates`).

### 5. Deploy to Vercel

```bash
# Install Vercel CLI
npm i -g vercel

# Link and deploy
vercel

# Set environment variables
vercel env add SUPABASE_URL
vercel env add SUPABASE_ANON_KEY
vercel env add TELEGRAM_BOT_TOKEN
vercel env add TELEGRAM_CHAT_ID

# Deploy to production
vercel --prod
```

After deployment, update the Supabase URL and anon key in your HTML files, or set up a build step that injects them.

### 6. Vercel Environment Variables

| Variable | Description |
|----------|-------------|
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anon/public key |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token |
| `TELEGRAM_CHAT_ID` | Telegram chat/group ID |

## Admin Dashboard

Access at `/admin`. Three tabs:

### Orders Tab
- **Cards**: Total Orders, Active Orders, Out for Delivery, Follow-ups Pending, Total Revenue
- **Table**: Full order list with search, status/channel filters, sorting, pagination
- **Actions**: View/edit order details, create new orders, export CSV

### Campaign Dashboard Tab
- Orders by channel (bar chart)
- Revenue by channel (bar chart)
- Average order value by channel (bar chart)
- First-time vs repeat by channel (stacked bar)
- Summary table with all metrics

### Follow-ups Tab
- Filter by follow-up status
- Edit individual follow-ups (status, priority, notes, reorder flag)

## Landing Page

Access at `/` (root). Preserves existing UI including:
- PostHog analytics and event tracking
- EN/AM language toggle
- Source/channel attribution via `?ref=` URL parameter
- Pack selection, quantity, delivery details
- Order submission → Supabase insert → Telegram notification

## Database Schema

### Tables
- **orders** — All order data (32+ fields)
- **followups** — Follow-up tracking per order
- **leads** — Lead pipeline

### Enums
- `customer_category`: FFF, Stranger, Partner, B2B
- `channel`: TikTok, Instagram, Telegram, WhatsApp, Phone Call, Bazaar, Shelf, Unknown
- `order_origin`: First-time, Follow-up, Referral
- `order_status`: New, Confirmed, Prepared, Out for Delivery, Delivered, Cancelled
- `delivery_status`: Not Scheduled, Scheduled, Out for Delivery, Delivered, Failed
- `followup_status`: Not Due, Pending, Done, Converted, Skipped

### Views
- **campaign_stats** — Aggregated channel metrics for the Campaign Dashboard

### Triggers
- Auto-generates `QB-XXXXXX` order IDs
- Auto-updates `updated_at` timestamps

### RLS Policies
- Anon users can insert and read orders (for the landing page)
- Authenticated/service_role users have full access

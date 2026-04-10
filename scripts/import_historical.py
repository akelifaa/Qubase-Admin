#!/usr/bin/env python3
"""
QuBase V1 — Historical Data Import Script
==========================================
Reads an Excel workbook and imports:
  1. "Orders" sheet       → orders table
  2. "Follow Ups" sheet   → followups table
  3. "Leads Pipeline" sheet → leads table

Usage:
  pip install openpyxl supabase
  export SUPABASE_URL=https://xxx.supabase.co
  export SUPABASE_SERVICE_KEY=eyJ...
  python import_historical.py path/to/workbook.xlsx

Preserves original order_id, sprint, and week_number values.
Converts any formula-driven cells to their cached values.
"""

import os
import sys
import json
from datetime import datetime, date
from decimal import Decimal

try:
    import openpyxl
except ImportError:
    sys.exit("Missing dependency: pip install openpyxl")

try:
    from supabase import create_client
except ImportError:
    sys.exit("Missing dependency: pip install supabase")


SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_KEY")

VALID_CHANNELS = {
    "tiktok", "instagram", "telegram", "whatsapp",
    "phone call", "bazaar", "shelf", "unknown"
}
VALID_CUSTOMER_CATEGORIES = {"fff", "stranger", "partner", "b2b"}
VALID_ORDER_ORIGINS = {"first-time", "follow-up", "referral"}
VALID_ORDER_STATUSES = {"new", "confirmed", "prepared", "out for delivery", "delivered", "cancelled"}
VALID_DELIVERY_STATUSES = {"not scheduled", "scheduled", "out for delivery", "delivered", "failed"}
VALID_FOLLOWUP_STATUSES = {"not due", "pending", "done", "converted", "skipped"}


def safe_str(val):
    if val is None:
        return None
    return str(val).strip()


def safe_num(val):
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def safe_int(val):
    if val is None:
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


def safe_bool(val):
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    return s in ("yes", "true", "1", "y")


def safe_date(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    try:
        return datetime.strptime(str(val).strip(), "%Y-%m-%d").date().isoformat()
    except ValueError:
        pass
    for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%m-%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(str(val).strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def match_enum(val, valid_set, default=None):
    if val is None:
        return default
    s = str(val).strip()
    lower = s.lower()
    for v in valid_set:
        if v == lower:
            return s.title() if "-" not in v else v.title().replace("-T", "-t").replace("-U", "-u")
    for v in valid_set:
        if v == lower:
            lookup = {item.lower(): item for item in valid_set}
            return next(
                (orig for orig in [
                    "FFF", "Stranger", "Partner", "B2B",
                    "TikTok", "Instagram", "Telegram", "WhatsApp",
                    "Phone Call", "Bazaar", "Shelf", "Unknown",
                    "First-time", "Follow-up", "Referral",
                    "New", "Confirmed", "Prepared", "Out for Delivery", "Delivered", "Cancelled",
                    "Not Scheduled", "Scheduled", "Out for Delivery", "Delivered", "Failed",
                    "Not Due", "Pending", "Done", "Converted", "Skipped"
                ] if orig.lower() == lower),
                default
            )
    return default


ENUM_CANONICAL = {
    "fff": "FFF", "stranger": "Stranger", "partner": "Partner", "b2b": "B2B",
    "tiktok": "TikTok", "instagram": "Instagram", "telegram": "Telegram",
    "whatsapp": "WhatsApp", "phone call": "Phone Call", "bazaar": "Bazaar",
    "shelf": "Shelf", "unknown": "Unknown",
    "first-time": "First-time", "follow-up": "Follow-up", "referral": "Referral",
    "new": "New", "confirmed": "Confirmed", "prepared": "Prepared",
    "out for delivery": "Out for Delivery", "delivered": "Delivered", "cancelled": "Cancelled",
    "not scheduled": "Not Scheduled", "scheduled": "Scheduled", "failed": "Failed",
    "not due": "Not Due", "pending": "Pending", "done": "Done",
    "converted": "Converted", "skipped": "Skipped",
}


def canonicalize(val, valid_set, default=None):
    if val is None:
        return default
    key = str(val).strip().lower()
    if key in ENUM_CANONICAL and ENUM_CANONICAL[key].lower() in valid_set:
        return ENUM_CANONICAL[key]
    return default


def header_map(row):
    """Build column-name -> index map from the header row."""
    mapping = {}
    for idx, cell in enumerate(row):
        if cell.value:
            key = str(cell.value).strip().lower().replace(" ", "_").replace("-", "_")
            mapping[key] = idx
    return mapping


def get_cell(row, hmap, *keys):
    for k in keys:
        if k in hmap:
            return row[hmap[k]].value
    return None


def import_orders(ws, supabase):
    rows = list(ws.iter_rows(min_row=1))
    if not rows:
        print("  ⚠ Orders sheet is empty")
        return 0

    hmap = header_map(rows[0])
    print(f"  Found columns: {list(hmap.keys())}")

    records = []
    for row in rows[1:]:
        oid = safe_str(get_cell(row, hmap, "order_id", "orderid", "order_ref", "id"))
        name = safe_str(get_cell(row, hmap, "customer_name", "name", "customer"))
        if not name:
            continue

        pack_raw = get_cell(row, hmap, "pack_size_g", "pack_size", "pack", "size")
        pack_size = safe_int(pack_raw)
        if pack_size is None and pack_raw:
            s = str(pack_raw).lower().replace("g", "").replace("kg", "000").strip()
            pack_size = safe_int(s)

        record = {
            "customer_name": name,
            "phone": safe_str(get_cell(row, hmap, "phone", "phone_number", "tel")),
            "customer_category": canonicalize(
                get_cell(row, hmap, "customer_category", "category"), VALID_CUSTOMER_CATEGORIES, "Stranger"
            ),
            "channel": canonicalize(
                get_cell(row, hmap, "channel", "source"), VALID_CHANNELS, "Unknown"
            ),
            "channel_detail": safe_str(get_cell(row, hmap, "channel_detail", "source_detail")),
            "order_origin": canonicalize(
                get_cell(row, hmap, "order_origin", "origin"), VALID_ORDER_ORIGINS, "First-time"
            ),
            "repeat_customer": safe_bool(get_cell(row, hmap, "repeat_customer", "repeat", "returning")),
            "pack_size_g": pack_size,
            "quantity": safe_int(get_cell(row, hmap, "quantity", "qty")) or 1,
            "total_weight_kg": safe_num(get_cell(row, hmap, "total_weight_kg", "total_weight")),
            "unit_price_etb": safe_num(get_cell(row, hmap, "unit_price_etb", "unit_price", "price")),
            "discount_pct": safe_num(get_cell(row, hmap, "discount_pct", "discount")) or 0,
            "gross_revenue_etb": safe_num(get_cell(row, hmap, "gross_revenue_etb", "gross_revenue")),
            "total_price_etb": safe_num(get_cell(row, hmap, "total_price_etb", "total_price", "total")),
            "customer_paid_etb": safe_num(get_cell(row, hmap, "customer_paid_etb", "customer_paid", "paid")),
            "payment_status": safe_str(get_cell(row, hmap, "payment_status")) or "Pending",
            "payment_method": safe_str(get_cell(row, hmap, "payment_method")) or "Cash",
            "delivery_area": safe_str(get_cell(row, hmap, "delivery_area", "area", "landmark", "location")),
            "delivery_distance_km": safe_num(get_cell(row, hmap, "delivery_distance_km", "distance")),
            "delivery_cost_etb": safe_num(get_cell(row, hmap, "delivery_cost_etb", "delivery_cost")) or 0,
            "delivery_date": safe_date(get_cell(row, hmap, "delivery_date")),
            "delivery_status": canonicalize(
                get_cell(row, hmap, "delivery_status"), VALID_DELIVERY_STATUSES, "Not Scheduled"
            ),
            "on_time": safe_bool(get_cell(row, hmap, "on_time")),
            "days_to_delivery": safe_int(get_cell(row, hmap, "days_to_delivery")),
            "order_status": canonicalize(
                get_cell(row, hmap, "order_status", "status"), VALID_ORDER_STATUSES, "Delivered"
            ),
            "followup_status": canonicalize(
                get_cell(row, hmap, "followup_status"), VALID_FOLLOWUP_STATUSES, "Not Due"
            ),
            "batch_reference": safe_str(get_cell(row, hmap, "batch_reference", "batch")),
            "sprint": safe_str(get_cell(row, hmap, "sprint")),
            "week_number": safe_int(get_cell(row, hmap, "week_number", "week")),
            "notes": safe_str(get_cell(row, hmap, "notes", "note")),
            "order_date": safe_date(get_cell(row, hmap, "order_date", "date")),
        }

        if oid:
            record["order_id"] = oid

        records.append(record)

    if not records:
        print("  ⚠ No valid order rows found")
        return 0

    BATCH = 100
    total = 0
    for i in range(0, len(records), BATCH):
        batch = records[i:i + BATCH]
        res = supabase.table("orders").upsert(batch, on_conflict="order_id").execute()
        total += len(batch)
        print(f"  Imported orders {i + 1}–{i + len(batch)}")

    return total


def import_followups(ws, supabase):
    rows = list(ws.iter_rows(min_row=1))
    if not rows:
        print("  ⚠ Follow Ups sheet is empty")
        return 0

    hmap = header_map(rows[0])
    print(f"  Found columns: {list(hmap.keys())}")

    records = []
    for row in rows[1:]:
        name = safe_str(get_cell(row, hmap, "customer_name", "name", "customer"))
        if not name:
            continue

        records.append({
            "order_id": safe_str(get_cell(row, hmap, "order_id", "orderid", "order_ref")),
            "customer_name": name,
            "phone": safe_str(get_cell(row, hmap, "phone", "phone_number")),
            "channel": canonicalize(
                get_cell(row, hmap, "channel", "source"), VALID_CHANNELS, "Unknown"
            ),
            "order_date": safe_date(get_cell(row, hmap, "order_date", "date")),
            "days_since_order": safe_int(get_cell(row, hmap, "days_since_order", "days_since")),
            "priority": safe_str(get_cell(row, hmap, "priority")) or "Normal",
            "followup_status": canonicalize(
                get_cell(row, hmap, "followup_status", "status"), VALID_FOLLOWUP_STATUSES, "Pending"
            ),
            "what_they_said": safe_str(get_cell(row, hmap, "what_they_said", "feedback", "response")),
            "reorder": safe_bool(get_cell(row, hmap, "reorder", "reordered")),
            "action_taken": safe_str(get_cell(row, hmap, "action_taken", "action")),
        })

    if not records:
        print("  ⚠ No valid follow-up rows found")
        return 0

    BATCH = 100
    total = 0
    for i in range(0, len(records), BATCH):
        batch = records[i:i + BATCH]
        supabase.table("followups").insert(batch).execute()
        total += len(batch)
        print(f"  Imported followups {i + 1}–{i + len(batch)}")

    return total


def import_leads(ws, supabase):
    rows = list(ws.iter_rows(min_row=1))
    if not rows:
        print("  ⚠ Leads sheet is empty")
        return 0

    hmap = header_map(rows[0])
    print(f"  Found columns: {list(hmap.keys())}")

    records = []
    for row in rows[1:]:
        name = safe_str(get_cell(row, hmap, "name", "lead_name", "customer_name"))
        if not name:
            continue

        records.append({
            "name": name,
            "phone": safe_str(get_cell(row, hmap, "phone", "phone_number")),
            "source": safe_str(get_cell(row, hmap, "source", "lead_source")),
            "channel": canonicalize(
                get_cell(row, hmap, "channel"), VALID_CHANNELS, "Unknown"
            ),
            "status": safe_str(get_cell(row, hmap, "status")) or "New",
            "notes": safe_str(get_cell(row, hmap, "notes", "note")),
        })

    if not records:
        print("  ⚠ No valid lead rows found")
        return 0

    BATCH = 100
    total = 0
    for i in range(0, len(records), BATCH):
        batch = records[i:i + BATCH]
        supabase.table("leads").insert(batch).execute()
        total += len(batch)
        print(f"  Imported leads {i + 1}–{i + len(batch)}")

    return total


def main():
    if len(sys.argv) < 2:
        sys.exit("Usage: python import_historical.py <path/to/workbook.xlsx>")

    filepath = sys.argv[1]
    if not os.path.exists(filepath):
        sys.exit(f"File not found: {filepath}")

    if not SUPABASE_URL or not SUPABASE_SERVICE_KEY:
        sys.exit("Set SUPABASE_URL and SUPABASE_SERVICE_KEY environment variables")

    print(f"📂 Opening workbook: {filepath}")
    wb = openpyxl.load_workbook(filepath, data_only=True)
    print(f"   Sheets found: {wb.sheetnames}")

    supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

    sheet_map = {name.lower().strip(): name for name in wb.sheetnames}

    orders_sheet = None
    for key in ["orders", "order", "sales"]:
        if key in sheet_map:
            orders_sheet = sheet_map[key]
            break

    followups_sheet = None
    for key in ["follow ups", "follow-ups", "followups", "follow_ups"]:
        if key in sheet_map:
            followups_sheet = sheet_map[key]
            break

    leads_sheet = None
    for key in ["leads pipeline", "leads", "lead pipeline", "pipeline"]:
        if key in sheet_map:
            leads_sheet = sheet_map[key]
            break

    total_imported = 0

    if orders_sheet:
        print(f"\n🛒 Importing Orders from '{orders_sheet}'...")
        count = import_orders(wb[orders_sheet], supabase)
        print(f"   ✅ {count} orders imported")
        total_imported += count
    else:
        print("⚠ No 'Orders' sheet found")

    if followups_sheet:
        print(f"\n📞 Importing Follow-ups from '{followups_sheet}'...")
        count = import_followups(wb[followups_sheet], supabase)
        print(f"   ✅ {count} follow-ups imported")
        total_imported += count
    else:
        print("⚠ No 'Follow Ups' sheet found")

    if leads_sheet:
        print(f"\n🎯 Importing Leads from '{leads_sheet}'...")
        count = import_leads(wb[leads_sheet], supabase)
        print(f"   ✅ {count} leads imported")
        total_imported += count
    else:
        print("⚠ No 'Leads Pipeline' sheet found")

    print(f"\n{'='*50}")
    print(f"🎉 Import complete! Total records: {total_imported}")


if __name__ == "__main__":
    main()

/**
 * Vercel Serverless Function — Telegram Order Notification
 *
 * POST /api/notify
 * Body: { order_id, customer_name, phone, delivery_area, pack_size_g, quantity, total_price_etb, channel, language, timestamp }
 *
 * Environment variables:
 *   TELEGRAM_BOT_TOKEN  — Bot token from @BotFather
 *   TELEGRAM_CHAT_ID    — Chat/group ID to send to
 */

export default async function handler(req, res) {
  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const {
    order_id,
    customer_name,
    phone,
    delivery_area,
    pack_size_g,
    quantity,
    total_price_etb,
    channel,
    language,
    timestamp,
  } = req.body;

  const token = process.env.TELEGRAM_BOT_TOKEN;
  const chatId = process.env.TELEGRAM_CHAT_ID;

  if (!token || !chatId) {
    console.error("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID");
    return res.status(500).json({ error: "Telegram not configured" });
  }

  const ts = timestamp || new Date().toISOString();

  const message = [
    `🛒 New Order — ${order_id}`,
    `👤 ${customer_name}`,
    `📞 ${phone}`,
    `📍 ${delivery_area || "N/A"}`,
    `📦 ${pack_size_g}g × ${quantity}`,
    `💰 ETB ${total_price_etb}`,
    `📣 Source: ${channel || "Unknown"}`,
    `🌐 Lang: ${language || "en"}`,
    `🕐 ${ts}`,
  ].join("\n");

  try {
    const tgRes = await fetch(
      `https://api.telegram.org/bot${token}/sendMessage`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: chatId,
          text: message,
          parse_mode: "HTML",
        }),
      }
    );

    const tgData = await tgRes.json();

    if (!tgData.ok) {
      console.error("Telegram API error:", tgData);
      return res.status(502).json({ error: "Telegram send failed", detail: tgData.description });
    }

    return res.status(200).json({ success: true });
  } catch (err) {
    console.error("Telegram request failed:", err);
    return res.status(500).json({ error: "Internal error" });
  }
}

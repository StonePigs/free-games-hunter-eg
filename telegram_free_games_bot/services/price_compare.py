"""Cross-platform price comparison for /search.

Uses the ITAD plain id to link the same game across Steam/Epic/GOG.
Rows: one per platform with price + discount; best (lowest current price)
is highlighted by the caller. Never invents a price — a missing row is
shown as '—', never guessed.
"""
from __future__ import annotations


def build_comparison(title: str, rows: list[dict]) -> dict:
    """rows: [{platform, original_price, current_price, currency, discount_pct, store_url}]"""
    best = None
    for row in rows:
        if row.get("current_price") is None:
            continue
        if best is None or row["current_price"] < best["current_price"]:
            best = row
    return {"title": title, "rows": rows,
            "best_platform": best["platform"] if best else None}


def comparison_text(comp: dict, lang: str = "ar") -> str:
    ar = lang == "ar"
    lines = [f"<b>{comp['title']}</b>", "💰 " + ("المقارنة بين المنصات:" if ar else "Price comparison:")]
    for row in comp["rows"]:
        plat = str(row["platform"]).upper()
        cur = row.get("current_price")
        orig = row.get("original_price")
        disc = row.get("discount_pct") or 0
        if cur == 0:
            price_txt = "مجاني" if ar else "FREE"
        elif cur is not None:
            price_txt = f"{cur:,.2f} {row.get('currency', '')}"
        else:
            price_txt = "—"
        orig_txt = f" ({'كان' if ar else 'was'} {orig:,.2f})" if orig else ""
        disc_txt = f"خصم {disc}%" if ar else f"{disc}% OFF"
        star = " ⭐" if row["platform"] == comp["best_platform"] else ""
        lines.append(f"• {plat}: <b>{price_txt}</b>{orig_txt} — {disc_txt}{star}")
    if comp["best_platform"]:
        lines.append("🏆 " + (f"أفضل عرض: {comp['best_platform'].upper()}" if ar else f"Best deal: {comp['best_platform'].upper()}"))
    return "\n".join(lines)

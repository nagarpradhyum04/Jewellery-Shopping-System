"""Gemini AI integration for real-time metal rates and weight-based jewellery pricing."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import ipaddress
import json
import os
import re
import socket
from typing import Any
from urllib.parse import urljoin, urlparse
import urllib.request

from google import genai
from google.genai import types

DEFAULT_METAL_RATES = [
    ("Gold", "24K", "per_gram", Decimal("7850.00"), "Seeded", "999 Pure Gold (per gram)"),
    ("Gold", "22K", "per_gram", Decimal("7200.00"), "Seeded", "916 Hallmark Gold (per gram)"),
    ("Gold", "18K", "per_gram", Decimal("5890.00"), "Seeded", "750 Gold (per gram)"),
    ("Gold", "14K", "per_gram", Decimal("4580.00"), "Seeded", "585 Gold (per gram)"),
    ("Silver", "999", "per_gram", Decimal("95.00"), "Seeded", "Fine Silver (per gram)"),
    ("Silver", "925", "per_gram", Decimal("88.00"), "Seeded", "Sterling Silver (per gram)"),
    ("Platinum", "950", "per_gram", Decimal("3100.00"), "Seeded", "950 Platinum (per gram)"),
    ("Platinum", "900", "per_gram", Decimal("2950.00"), "Seeded", "900 Platinum (per gram)"),
    ("Diamond", "VVS1", "per_carat", Decimal("65000.00"), "Seeded", "Natural Diamond VVS1 (per carat, 0.2g)"),
]

PURITY_OPTIONS = {
    "Gold": ["24K", "22K", "18K", "14K"],
    "Silver": ["999", "925"],
    "Platinum": ["950", "900"],
    "Diamond": ["VVS1", "VS1", "SI1", "18K"],
    "Gemstone": ["Natural", "22K", "18K", "925"],
}


def ensure_pricing_tables(cursor) -> None:
    """Create metal_rates and app_settings tables if missing and seed defaults."""
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS metal_rates (
            rate_id INT NOT NULL AUTO_INCREMENT,
            metal_type VARCHAR(30) NOT NULL,
            purity VARCHAR(20) NOT NULL,
            unit VARCHAR(20) NOT NULL DEFAULT 'per_gram',
            rate_inr DECIMAL(12,2) NOT NULL,
            source VARCHAR(100) NOT NULL DEFAULT 'Seeded',
            notes VARCHAR(255) DEFAULT NULL,
            updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (rate_id),
            UNIQUE KEY uq_metal_purity (metal_type, purity)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            setting_key VARCHAR(80) NOT NULL,
            setting_value TEXT,
            updated_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (setting_key)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """
    )
    cursor.execute("SELECT COUNT(*) AS cnt FROM metal_rates")
    row = cursor.fetchone()
    count = row["cnt"] if isinstance(row, dict) else row[0]
    if count == 0:
        cursor.executemany(
            """
            INSERT IGNORE INTO metal_rates (metal_type, purity, unit, rate_inr, source, notes)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            DEFAULT_METAL_RATES,
        )

    # Safely add image_url and source_url columns to jewellery_items if missing
    cursor.execute(
        """
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'jewellery_items'
        """
    )
    cols = {
        (c["COLUMN_NAME"] if isinstance(c, dict) else c[0]).lower()
        for c in cursor.fetchall()
    }
    if "image_url" not in cols:
        cursor.execute("ALTER TABLE jewellery_items ADD COLUMN image_url VARCHAR(500) NULL")
    if "source_url" not in cols:
        cursor.execute("ALTER TABLE jewellery_items ADD COLUMN source_url VARCHAR(500) NULL")


def get_setting(cursor, key: str, default: str = "") -> str:
    """Fetch a setting value from app_settings."""
    cursor.execute(
        "SELECT setting_value FROM app_settings WHERE setting_key = %s",
        (key,),
    )
    row = cursor.fetchone()
    if not row:
        return default
    val = row["setting_value"] if isinstance(row, dict) else row[0]
    return val if val is not None else default


def set_setting(cursor, key: str, value: str) -> None:
    """Upsert a setting value into app_settings."""
    cursor.execute(
        """
        INSERT INTO app_settings (setting_key, setting_value)
        VALUES (%s, %s)
        ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value)
        """,
        (key, value),
    )


def get_gemini_api_key(cursor=None, config_key: str = "") -> str:
    """Resolve Gemini API key from DB setting first, then env/config."""
    if cursor is not None:
        db_key = get_setting(cursor, "gemini_api_key", "").strip()
        if db_key:
            return db_key
    env_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or config_key or ""
    return env_key.strip()


def get_metal_rates(cursor) -> list[dict[str, Any]]:
    """Return all configured metal rates serialized for JSON/templates."""
    cursor.execute(
        """
        SELECT rate_id, metal_type, purity, unit, rate_inr, source, notes, updated_at
        FROM metal_rates
        ORDER BY FIELD(metal_type, 'Gold', 'Silver', 'Platinum', 'Diamond'), rate_inr DESC
        """
    )
    rows = cursor.fetchall()
    serialized = []
    for r in rows:
        serialized.append(
            {
                "rate_id": r["rate_id"],
                "metal_type": r["metal_type"],
                "purity": r["purity"],
                "unit": r["unit"],
                "rate_inr": float(r["rate_inr"]),
                "source": r["source"],
                "notes": r.get("notes") or "",
                "updated_at": r["updated_at"].strftime("%Y-%m-%d %H:%M") if r.get("updated_at") else "",
            }
        )
    return serialized


def upsert_metal_rate(
    cursor,
    metal_type: str,
    purity: str,
    rate_inr: Decimal,
    unit: str = "per_gram",
    source: str = "Manual",
    notes: str | None = None,
) -> None:
    """Insert or update a metal rate row."""
    cursor.execute(
        """
        INSERT INTO metal_rates (metal_type, purity, unit, rate_inr, source, notes)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            unit = VALUES(unit),
            rate_inr = VALUES(rate_inr),
            source = VALUES(source),
            notes = VALUES(notes)
        """,
        (metal_type.strip(), purity.strip(), unit, rate_inr, source, notes),
    )


def _extract_json_object(text: str) -> dict[str, Any]:
    """Extract the first JSON object from a Gemini text response."""
    cleaned = (text or "").strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"(\{.*\})", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(1)
    return json.loads(cleaned)


def _to_decimal(val: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    """Safely convert numeric-like values to Decimal."""
    if val is None or val == "":
        return default
    try:
        cleaned = str(val).replace(",", "").replace("₹", "").strip()
        return Decimal(cleaned)
    except (InvalidOperation, ValueError):
        return default


def refresh_metal_rates_with_gemini(
    cursor,
    api_key: str,
    model_name: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    """Fetch today's live Indian precious metal rates using Gemini + Google Search."""
    if not api_key:
        raise ValueError("Gemini API key is not configured. Add it in Settings or GEMINI_API_KEY.")

    client = genai.Client(api_key=api_key)
    prompt = (
        "Search for today's live bullion and jewellery market rates in India (in INR ₹). "
        "Return ONLY a single valid JSON object (no markdown commentary outside JSON) with this exact shape:\n"
        "{\n"
        '  "market_summary": "short 1-sentence summary with date/source",\n'
        '  "rates": [\n'
        '    {"metal_type": "Gold", "purity": "24K", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Gold", "purity": "22K", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Gold", "purity": "18K", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Gold", "purity": "14K", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Silver", "purity": "999", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Silver", "purity": "925", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Platinum", "purity": "950", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Platinum", "purity": "900", "unit": "per_gram", "rate_inr": 0},\n'
        '    {"metal_type": "Diamond", "purity": "VVS1", "unit": "per_carat", "rate_inr": 0}\n'
        "  ]\n"
        "}\n"
        "Use numeric INR values only (e.g. 24K gold per 1 gram in India, NOT per 10 grams; "
        "Silver per 1 gram in India, NOT per kg; Diamond VVS1 natural retail average per 1 carat in INR)."
    )

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            temperature=0.1,
        ),
    )

    payload = _extract_json_object(response.text)
    rates = payload.get("rates") or []
    updated_count = 0

    for item in rates:
        metal = str(item.get("metal_type", "")).strip()
        purity = str(item.get("purity", "")).strip()
        unit = str(item.get("unit", "per_gram")).strip() or "per_gram"
        rate = _to_decimal(item.get("rate_inr"))
        if not metal or not purity or rate <= 0:
            continue
        # Guard against per-10g Gold or per-kg Silver confusion
        if metal == "Gold" and rate > Decimal("25000"):
            rate = (rate / Decimal("10")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if metal == "Silver" and rate > Decimal("2000"):
            rate = (rate / Decimal("1000")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        upsert_metal_rate(
            cursor,
            metal_type=metal,
            purity=purity,
            rate_inr=rate.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            unit=unit,
            source="Gemini Live",
            notes=payload.get("market_summary", "Updated via Gemini Google Search")[:250],
        )
        updated_count += 1

    if updated_count == 0:
        raise ValueError("Gemini returned no valid metal rates.")

    sources = []
    try:
        candidates = getattr(response, "candidates", None) or []
        if candidates:
            gm = getattr(candidates[0], "grounding_metadata", None)
            chunks = getattr(gm, "grounding_chunks", None) or []
            for ch in chunks[:5]:
                web = getattr(ch, "web", None)
                if web and getattr(web, "uri", None):
                    sources.append({"title": getattr(web, "title", web.uri), "uri": web.uri})
    except Exception:
        pass

    summary = str(payload.get("market_summary") or "Live Indian metal rates updated via Gemini.").strip()
    set_setting(cursor, "last_rate_sync_summary", summary)
    set_setting(cursor, "last_rate_sync_sources", json.dumps(sources))

    return {
        "updated_count": updated_count,
        "market_summary": summary,
        "sources": sources,
        "rates": get_metal_rates(cursor),
    }


def _find_rate_for_spec(
    rates: list[dict[str, Any]],
    metal_type: str,
    purity: str,
) -> tuple[Decimal, str]:
    """Find best matching per-gram (or per-carat) INR rate from stored rates."""
    m_norm = (metal_type or "Gold").strip().lower()
    p_norm = (purity or "").strip().lower()

    for r in rates:
        if r["metal_type"].lower() == m_norm and r["purity"].lower() == p_norm:
            return Decimal(str(r["rate_inr"])), r["unit"]

    # Derive Gold purity ratio from 24K if exact karat isn't stored
    if m_norm == "gold":
        karat_match = re.match(r"(\d{1,2})\s*k", p_norm)
        base_24k = next(
            (Decimal(str(r["rate_inr"])) for r in rates if r["metal_type"].lower() == "gold" and r["purity"].upper() == "24K"),
            None,
        )
        if karat_match and base_24k:
            karats = min(max(Decimal(karat_match.group(1)), Decimal("1")), Decimal("24"))
            return (base_24k * karats / Decimal("24")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), "per_gram"

    # Fallback to first matching metal_type
    for r in rates:
        if r["metal_type"].lower() == m_norm:
            return Decimal(str(r["rate_inr"])), r["unit"]

    return Decimal("0.00"), "per_gram"


def calculate_deterministic_price(
    rates: list[dict[str, Any]],
    metal_type: str,
    purity: str,
    gross_weight: Decimal,
    stone_weight: Decimal = Decimal("0"),
    making_charges: Decimal | None = None,
    mode: str = "selling",
) -> dict[str, Any]:
    """Deterministic fallback pricing using the latest stored metal rates."""
    net_weight = max(gross_weight - stone_weight, Decimal("0"))
    rate, unit = _find_rate_for_spec(rates, metal_type, purity)

    diamond_rate, _ = _find_rate_for_spec(rates, "Diamond", "VVS1")
    stone_carats = stone_weight * Decimal("5")

    if metal_type.strip().lower() == "diamond" and unit == "per_carat":
        # Diamond-primary piece: weight in grams (or stone_weight if set) converted to carats (1g = 5ct)
        carat_weight = stone_carats if stone_weight > 0 else gross_weight * Decimal("5")
        metal_val = Decimal("0.00")
        stone_val = (carat_weight * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        rate_display = rate
    else:
        metal_val = (net_weight * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        stone_val = (stone_carats * diamond_rate * Decimal("0.20")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if stone_weight > 0 else Decimal("0.00")
        rate_display = rate

    base_value = metal_val + stone_val

    if making_charges is None or making_charges <= 0:
        # Suggest standard 10% making charges for selling, 4% wholesale for purchase
        pct = Decimal("0.04") if mode == "purchase" else Decimal("0.10")
        suggested_making = (base_value * pct).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        suggested_making = making_charges.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if mode == "purchase":
        # Wholesale purchase estimate ~92% of retail metal+making
        total = ((base_value * Decimal("0.92")) + suggested_making).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        total = (base_value + suggested_making).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "metal_type": metal_type,
        "purity": purity,
        "gross_weight": float(gross_weight),
        "stone_weight": float(stone_weight),
        "net_weight": float(net_weight),
        "rate_per_unit": float(rate_display),
        "rate_unit": unit,
        "metal_value": float(metal_val),
        "stone_value": float(stone_val),
        "making_charges": float(suggested_making),
        "calculated_price": float(total),
        "powered_by": "rate_engine",
        "explanation": (
            f"Net {net_weight:.3f}g × ₹{rate_display:,.2f}/{unit.replace('per_', '')} "
            f"+ Stone ₹{stone_val:,.2f} + Making ₹{suggested_making:,.2f} = ₹{total:,.2f}"
        ),
    }


def calculate_price_with_gemini(
    rates: list[dict[str, Any]],
    metal_type: str,
    purity: str,
    gross_weight: Decimal,
    stone_weight: Decimal = Decimal("0"),
    making_charges: Decimal | None = None,
    mode: str = "selling",
    item_name: str = "",
    api_key: str = "",
    model_name: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    """Calculate jewellery price from weight using Gemini AI and current metal rates."""
    baseline = calculate_deterministic_price(
        rates=rates,
        metal_type=metal_type,
        purity=purity,
        gross_weight=gross_weight,
        stone_weight=stone_weight,
        making_charges=making_charges,
        mode=mode,
    )

    if not api_key:
        return baseline

    rates_summary = "\n".join(
        f"- {r['metal_type']} {r['purity']}: ₹{r['rate_inr']} ({r['unit']}, source: {r['source']})"
        for r in rates
    )
    making_hint = (
        f"Fixed making charges provided by user: ₹{making_charges}"
        if making_charges is not None and making_charges > 0
        else "Making charges not fixed (suggest realistic Indian jewellery making charges in INR)."
    )

    prompt = (
        "You are an expert Indian jewellery pricing assistant for LUXE JEWELS.\n"
        "Use the following current store metal rates (in INR):\n"
        f"{rates_summary}\n\n"
        "Item specification:\n"
        f"- Item Name: {item_name or 'Jewellery Piece'}\n"
        f"- Metal Type: {metal_type}\n"
        f"- Purity: {purity}\n"
        f"- Gross Weight: {gross_weight} grams\n"
        f"- Stone Weight: {stone_weight} grams (1 gram = 5 carats)\n"
        f"- Net Metal Weight: {max(gross_weight - stone_weight, Decimal('0'))} grams\n"
        f"- Pricing Mode: {mode} ({'retail selling price' if mode == 'selling' else 'wholesale supplier purchase cost'})\n"
        f"- {making_hint}\n\n"
        "Return ONLY a valid JSON object with numeric fields:\n"
        "{\n"
        '  "rate_per_unit": 0.0,\n'
        '  "rate_unit": "per_gram",\n'
        '  "metal_value": 0.0,\n'
        '  "stone_value": 0.0,\n'
        '  "making_charges": 0.0,\n'
        '  "calculated_price": 0.0,\n'
        '  "explanation": "1 short line showing weight × rate + stone + making = total in ₹"\n'
        "}"
    )

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1),
        )
        data = _extract_json_object(response.text)
        calc_price = _to_decimal(data.get("calculated_price"))
        if calc_price <= 0:
            return baseline

        mk = _to_decimal(data.get("making_charges"), Decimal(str(baseline["making_charges"])))
        if making_charges is not None and making_charges > 0:
            mk = making_charges

        return {
            "metal_type": metal_type,
            "purity": purity,
            "gross_weight": float(gross_weight),
            "stone_weight": float(stone_weight),
            "net_weight": float(max(gross_weight - stone_weight, Decimal("0"))),
            "rate_per_unit": float(_to_decimal(data.get("rate_per_unit"), Decimal(str(baseline["rate_per_unit"])))),
            "rate_unit": str(data.get("rate_unit") or baseline["rate_unit"]),
            "metal_value": float(_to_decimal(data.get("metal_value"), Decimal(str(baseline["metal_value"])))),
            "stone_value": float(_to_decimal(data.get("stone_value"), Decimal(str(baseline["stone_value"])))),
            "making_charges": float(mk.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "calculated_price": float(calc_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            "powered_by": "gemini",
            "explanation": str(data.get("explanation") or baseline["explanation"]).strip(),
        }
    except Exception as exc:
        baseline["gemini_warning"] = str(exc)
        return baseline


def _clamp_float(val: Any, low: float, high: float, default: float) -> float:
    try:
        num = float(val)
        return max(low, min(high, num))
    except (TypeError, ValueError):
        return default


def _clamp_int(val: Any, low: int, high: int, default: int) -> int:
    try:
        num = int(round(float(val)))
        return max(low, min(high, num))
    except (TypeError, ValueError):
        return default


def analyze_jewellery_photo_for_3d(
    image_bytes: bytes,
    mime_type: str,
    api_key: str = "",
    model_name: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    """Use Gemini Vision to extract a parametric 3D CAD blueprint and specs from a jewellery photo."""
    if not api_key:
        return {
            "powered_by": "photo_relief",
            "gemini_configured": False,
            "message": "Gemini API key not set. Generated 3D relief model directly from your photo in browser; add a Gemini API key in Settings for AI CAD reconstruction.",
        }

    prompt = (
        "Analyze this jewellery photograph and produce a 3D CAD parametric blueprint JSON so our Three.js studio "
        "can reconstruct a 3D model matching its silhouette, metal, gemstones, and proportions.\n"
        "Return ONLY a single valid JSON object (no extra text) with these exact keys:\n"
        "{\n"
        '  "design_type": "ring | necklace | bracelet | anklet | earring | pendant",\n'
        '  "metal_alloy": "Gold22K | Gold18K | RoseGold | Platinum | Silver",\n'
        '  "metal_type": "Gold | Silver | Platinum | Diamond | Gemstone",\n'
        '  "purity": "22K | 18K | 14K | 925 | 950 | VVS1",\n'
        '  "gem_type": "Diamond | Ruby | Emerald | Sapphire | None",\n'
        '  "gem_shape": "round | oval | emerald_cut | pear | cushion",\n'
        '  "band_thickness": 0.14,\n'
        '  "center_gem_scale": 0.95,\n'
        '  "prong_count": 6,\n'
        '  "halo_ring": true,\n'
        '  "side_stones_count": 8,\n'
        '  "pendant_drops": 3,\n'
        '  "engraved_ridge": true,\n'
        '  "suggested_name": "short luxury product title",\n'
        '  "estimated_gross_weight": 6.5,\n'
        '  "estimated_stone_weight": 0.35,\n'
        '  "description": "2-sentence craftsmanship description matching the photo",\n'
        '  "ai_notes": "short summary of detected visual geometry"\n'
        "}\n"
        "Guidelines: band_thickness 0.06..0.28; center_gem_scale 0.0 (if plain metal with no center stone) to 1.5; "
        "prong_count 0, 4, 6, or 8; side_stones_count 0..16; pendant_drops 0..12."
    )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            prompt,
        ],
        config=types.GenerateContentConfig(temperature=0.15),
    )
    raw = _extract_json_object(response.text)

    allowed_designs = {"ring", "necklace", "bracelet", "anklet", "earring", "pendant"}
    design_type = str(raw.get("design_type") or "ring").strip().lower()
    if design_type not in allowed_designs:
        design_type = "ring"

    allowed_alloys = {"Gold22K", "Gold18K", "RoseGold", "Platinum", "Silver"}
    metal_alloy = str(raw.get("metal_alloy") or "Gold22K").strip()
    if metal_alloy not in allowed_alloys:
        metal_alloy = "Gold22K"

    allowed_metals = {"Gold", "Silver", "Platinum", "Diamond", "Gemstone"}
    metal_type = str(raw.get("metal_type") or "Gold").strip()
    if metal_type not in allowed_metals:
        metal_type = "Gold"

    allowed_gems = {"Diamond", "Ruby", "Emerald", "Sapphire", "None"}
    gem_type = str(raw.get("gem_type") or "Diamond").strip()
    if gem_type not in allowed_gems:
        gem_type = "Diamond"

    allowed_shapes = {"round", "oval", "emerald_cut", "pear", "cushion"}
    gem_shape = str(raw.get("gem_shape") or "round").strip().lower()
    if gem_shape not in allowed_shapes:
        gem_shape = "round"

    gross_est = round(_clamp_float(raw.get("estimated_gross_weight"), 0.5, 500.0, 6.5), 3)
    stone_est = round(_clamp_float(raw.get("estimated_stone_weight"), 0.0, gross_est, 0.25), 3)
    if metal_type in ("Gold", "Silver", "Platinum") and stone_est >= gross_est:
        stone_est = round(gross_est * 0.1, 3)

    blueprint = {
        "design_type": design_type,
        "metal_alloy": metal_alloy,
        "metal_type": metal_type,
        "purity": str(raw.get("purity") or "22K").strip()[:20],
        "gem_type": gem_type,
        "gem_shape": gem_shape,
        "band_thickness": round(_clamp_float(raw.get("band_thickness"), 0.06, 0.28, 0.135), 3),
        "center_gem_scale": round(_clamp_float(raw.get("center_gem_scale"), 0.0, 1.5, 0.9), 2),
        "prong_count": _clamp_int(raw.get("prong_count"), 0, 8, 6),
        "halo_ring": bool(raw.get("halo_ring", False)),
        "side_stones_count": _clamp_int(raw.get("side_stones_count"), 0, 16, 8),
        "pendant_drops": _clamp_int(raw.get("pendant_drops"), 0, 12, 3),
        "engraved_ridge": bool(raw.get("engraved_ridge", False)),
        "suggested_name": str(raw.get("suggested_name") or f"Custom {metal_type} {design_type.title()}").strip()[:100],
        "estimated_gross_weight": gross_est,
        "estimated_stone_weight": stone_est,
        "description": str(raw.get("description") or "").strip(),
        "ai_notes": str(raw.get("ai_notes") or "3D parametric CAD blueprint generated by Gemini Vision.").strip(),
    }

    return {
        "powered_by": "gemini",
        "gemini_configured": True,
        "blueprint": blueprint,
    }


def _is_safe_public_url(raw_url: str) -> str:
    """Validate HTTP(S) URL and block private/loopback addresses."""
    parsed = urlparse((raw_url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Please enter a valid http:// or https:// product URL.")
    hostname = parsed.hostname or ""
    if hostname.lower() in ("localhost", "127.0.0.1", "::1"):
        raise ValueError("Localhost URLs cannot be imported.")
    try:
        ip_str = socket.gethostbyname(hostname)
        ip_obj = ipaddress.ip_address(ip_str)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            raise ValueError("Private or internal network URLs are not permitted.")
    except socket.gaierror as exc:
        raise ValueError(f"Could not resolve hostname '{hostname}'.") from exc
    return parsed.geturl()


def _extract_meta(html_text: str, prop_names: list[str]) -> str:
    for prop in prop_names:
        m = re.search(
            rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']',
            html_text,
            re.IGNORECASE,
        )
        if not m:
            m = re.search(
                rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']',
                html_text,
                re.IGNORECASE,
            )
        if m:
            return m.group(1).strip()
    return ""


def import_product_from_url(
    url: str,
    api_key: str = "",
    model_name: str = "gemini-2.5-flash",
) -> dict[str, Any]:
    """Fetch a real jewellery product link and extract name, image, specs, and 3D cues."""
    clean_url = _is_safe_public_url(url)
    req = urllib.request.Request(
        clean_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        content_type = (resp.headers.get("Content-Type") or "").lower()
        raw_bytes = resp.read(1_500_000)

    # Direct image URL pasted by user
    if content_type.startswith("image/"):
        return {
            "source_url": clean_url,
            "image_url": clean_url,
            "suggested_name": os.path.splitext(os.path.basename(urlparse(clean_url).path))[0].replace("-", " ").replace("_", " ").title() or "Luxury Jewellery Piece",
            "metal_type": "Gold",
            "purity": "22K",
            "estimated_gross_weight": 6.5,
            "estimated_stone_weight": 0.0,
            "selling_price": None,
            "description": "Imported directly from jewellery reference image URL.",
            "powered_by": "direct_image",
        }

    html_text = raw_bytes.decode("utf-8", errors="replace")
    title = _extract_meta(html_text, ["og:title", "twitter:title"])
    if not title:
        t_match = re.search(r"<title[^>]*>(.*?)</title>", html_text, re.IGNORECASE | re.DOTALL)
        title = re.sub(r"\s+", " ", t_match.group(1)).strip() if t_match else ""

    image_url = _extract_meta(html_text, ["og:image", "twitter:image", "og:image:secure_url"])
    if image_url:
        image_url = urljoin(clean_url, image_url)

    description = _extract_meta(html_text, ["og:description", "description", "twitter:description"])
    price_raw = _extract_meta(html_text, ["product:price:amount", "og:price:amount"])

    # Parse JSON-LD Product blocks if present
    ld_snippets = []
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html_text, re.IGNORECASE | re.DOTALL):
        ld_snippets.append(m.group(1).strip()[:2000])
        try:
            ld = json.loads(m.group(1).strip())
            items = ld if isinstance(ld, list) else [ld]
            for obj in items:
                if isinstance(obj, dict) and str(obj.get("@type", "")).lower() == "product":
                    title = title or str(obj.get("name") or "")
                    description = description or str(obj.get("description") or "")
                    img = obj.get("image")
                    if isinstance(img, list) and img:
                        img = img[0]
                    if isinstance(img, str) and not image_url:
                        image_url = urljoin(clean_url, img)
                    offers = obj.get("offers")
                    if isinstance(offers, list) and offers:
                        offers = offers[0]
                    if isinstance(offers, dict) and not price_raw:
                        price_raw = str(offers.get("price") or "")
        except Exception:
            pass

    # Heuristic fallback
    combined = f"{title} {description}".lower()
    metal_type = "Gold"
    if "platinum" in combined:
        metal_type = "Platinum"
    elif "silver" in combined or "925" in combined:
        metal_type = "Silver"
    elif "diamond" in combined and "gold" not in combined:
        metal_type = "Diamond"

    purity = "22K" if metal_type == "Gold" else ("925" if metal_type == "Silver" else ("950" if metal_type == "Platinum" else "VVS1"))
    for k in ("24K", "22K", "18K", "14K", "925", "950"):
        if k.lower() in combined:
            purity = k
            break

    weight_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|gm|gms|gram|grams)\b", combined)
    est_weight = float(weight_match.group(1)) if weight_match else 6.5
    est_price = None
    try:
        if price_raw:
            est_price = float(re.sub(r"[^\d.]", "", str(price_raw)))
    except ValueError:
        est_price = None

    fallback = {
        "source_url": clean_url,
        "image_url": image_url,
        "suggested_name": (title or "Luxury Jewellery Piece")[:100],
        "metal_type": metal_type,
        "purity": purity,
        "estimated_gross_weight": est_weight,
        "estimated_stone_weight": 0.0,
        "selling_price": est_price,
        "description": (description or f"Imported from {urlparse(clean_url).netloc}")[:500],
        "powered_by": "url_metadata",
    }

    if not api_key:
        return fallback

    try:
        stripped_text = re.sub(r"<[^>]+>", " ", html_text)
        stripped_text = re.sub(r"\s+", " ", stripped_text)[:3500]
        prompt = (
            "Extract jewellery product details from this webpage metadata and return ONLY a JSON object:\n"
            f"URL: {clean_url}\n"
            f"Title: {title}\n"
            f"Image: {image_url}\n"
            f"Description: {description}\n"
            f"JSON-LD: {' | '.join(ld_snippets)[:1500]}\n"
            f"Page Text: {stripped_text[:2000]}\n\n"
            "Return JSON keys:\n"
            '{"suggested_name": "", "metal_type": "Gold|Silver|Platinum|Diamond|Gemstone", '
            '"purity": "22K|18K|14K|925|950|VVS1", "estimated_gross_weight": 6.5, '
            '"estimated_stone_weight": 0.0, "selling_price": null, '
            '"design_type": "ring|necklace|pendant|bracelet|anklet|earring", '
            '"metal_alloy": "Gold22K|Gold18K|RoseGold|Platinum|Silver", '
            '"gem_type": "Diamond|Ruby|Emerald|Sapphire|None", "description": ""}'
        )
        client = genai.Client(api_key=api_key)
        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(temperature=0.1),
        )
        ai_data = _extract_json_object(resp.text)
        fallback["suggested_name"] = str(ai_data.get("suggested_name") or fallback["suggested_name"])[:100]
        if ai_data.get("metal_type") in ("Gold", "Silver", "Platinum", "Diamond", "Gemstone"):
            fallback["metal_type"] = ai_data["metal_type"]
        fallback["purity"] = str(ai_data.get("purity") or fallback["purity"])[:20]
        fallback["estimated_gross_weight"] = round(_clamp_float(ai_data.get("estimated_gross_weight"), 0.2, 500.0, est_weight), 3)
        fallback["estimated_stone_weight"] = round(_clamp_float(ai_data.get("estimated_stone_weight"), 0.0, fallback["estimated_gross_weight"], 0.0), 3)
        if ai_data.get("selling_price"):
            p_val = _clamp_float(ai_data.get("selling_price"), 1.0, 99_999_999.0, 0.0)
            if p_val > 0:
                fallback["selling_price"] = p_val
        fallback["design_type"] = str(ai_data.get("design_type") or "ring")
        fallback["metal_alloy"] = str(ai_data.get("metal_alloy") or "Gold22K")
        fallback["gem_type"] = str(ai_data.get("gem_type") or "Diamond")
        fallback["description"] = str(ai_data.get("description") or fallback["description"])[:500]
        fallback["powered_by"] = "gemini"
    except Exception:
        pass

    return fallback


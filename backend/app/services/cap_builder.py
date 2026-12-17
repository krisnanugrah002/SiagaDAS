from datetime import datetime, timedelta, timezone
from typing import Any
from xml.sax.saxutils import escape

from app.models import Alert

WIB = timezone(timedelta(hours=7))
CAP_SENDER = "pusdalops@siagadas.bpbd.sumbar.go.id"
CAP_XMLNS = "urn:oasis:names:tc:emergency:cap:1.2"

_URGENCY_MAP: dict[str, str] = {
    "AWAS": "Immediate",
    "SIAGA": "Expected",
    "WASPADA": "Future",
}

_SEVERITY_MAP: dict[str, str] = {
    "AWAS": "Extreme",
    "SIAGA": "Severe",
    "WASPADA": "Moderate",
}


def _format_cap_datetime(dt: datetime | None) -> str:
    """Memformat datetime ke ISO-8601 WIB (+07:00) sesuai standar CAP v1.2."""
    target = dt or datetime.now(WIB)
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    return target.astimezone(WIB).isoformat(timespec="seconds")


def _extract_cap_fields(
    *,
    alert: Alert,
    das_name: str,
    nagari_name: str | None = None,
    description_override: str | None = None,
) -> dict[str, Any]:
    """Mengekstrak field standar OASIS CAP v1.2 untuk XML maupun JSON."""
    is_cancel = alert.confirmation_status == "CANCELLED_FALSE_ALARM"
    msg_type = "Cancel" if is_cancel else "Alert"
    sent_ts = _format_cap_datetime(
        alert.resolved_at if is_cancel else (alert.confirmed_at or alert.triggered_at)
    )

    area_desc = f"{das_name} - {nagari_name}" if nagari_name else das_name
    urgency = "Past" if is_cancel else _URGENCY_MAP.get(alert.alert_level, "Expected")
    severity = "Minor" if is_cancel else _SEVERITY_MAP.get(alert.alert_level, "Moderate")
    if is_cancel:
        certainty = "Unlikely"
    elif alert.confirmation_status == "FAILSAFE_SENT":
        certainty = "Likely"
    else:
        certainty = "Observed"

    if is_cancel:
        headline = f"KLARIFIKASI ALARM PALSU ({alert.alert_level}) - {area_desc}"
        default_desc = (
            "Peringatan dini sebelumnya dinyatakan sebagai alarm palsu dan telah dicabut. "
            "Kondisi sungai berada dalam pemantauan normal."
        )
    else:
        headline = f"STATUS {alert.alert_level} BANJIR BANDANG - {area_desc}"
        default_desc = (
            f"Peringatan {alert.alert_level} untuk wilayah {area_desc} "
            f"(sumber: {alert.source_type}, status: {alert.confirmation_status})."
        )

    summary_msg = None
    if isinstance(alert.validation_summary, dict):
        summary_msg = (
            alert.validation_summary.get("false_alarm_reason")
            if is_cancel
            else (
                alert.validation_summary.get("message")
                or alert.validation_summary.get("manual_reason")
            )
        )
    description_text = description_override or (str(summary_msg) if summary_msg else default_desc)

    references_str: str | None = None
    if is_cancel:
        ref_ts = _format_cap_datetime(alert.confirmed_at or alert.triggered_at)
        references_str = f"{CAP_SENDER},{alert.cap_identifier},{ref_ts}"

    identifier_str = (
        f"{alert.cap_identifier}:cancel" if is_cancel else alert.cap_identifier
    )

    return {
        "identifier": identifier_str,
        "sender": CAP_SENDER,
        "sent": sent_ts,
        "status": "Actual",
        "msgType": msg_type,
        "scope": "Public",
        "references": references_str,
        "urgency": urgency,
        "severity": severity,
        "certainty": certainty,
        "headline": headline,
        "description": description_text,
        "areaDesc": area_desc,
    }


def build_cap_xml_payload(
    *,
    alert: Alert,
    das_name: str,
    nagari_name: str | None = None,
    description_override: str | None = None,
) -> str:
    """Menghasilkan payload XML standar OASIS CAP v1.2 untuk peringatan SiagaDAS."""
    f = _extract_cap_fields(
        alert=alert,
        das_name=das_name,
        nagari_name=nagari_name,
        description_override=description_override,
    )
    reference_tag = (
        f"\n  <references>{escape(f['references'])}</references>"
        if f["references"]
        else ""
    )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<alert xmlns="{CAP_XMLNS}">\n'
        f"  <identifier>{escape(f['identifier'])}</identifier>\n"
        f"  <sender>{escape(f['sender'])}</sender>\n"
        f"  <sent>{escape(f['sent'])}</sent>\n"
        f"  <status>{f['status']}</status>\n"
        f"  <msgType>{f['msgType']}</msgType>\n"
        f"  <scope>{f['scope']}</scope>{reference_tag}\n"
        "  <info>\n"
        "    <language>id-ID</language>\n"
        "    <category>Met</category>\n"
        "    <category>Geo</category>\n"
        "    <event>Banjir Bandang</event>\n"
        f"    <urgency>{f['urgency']}</urgency>\n"
        f"    <severity>{f['severity']}</severity>\n"
        f"    <certainty>{f['certainty']}</certainty>\n"
        f"    <headline>{escape(f['headline'])}</headline>\n"
        f"    <description>{escape(f['description'])}</description>\n"
        "    <area>\n"
        f"      <areaDesc>{escape(f['areaDesc'])}</areaDesc>\n"
        "    </area>\n"
        "  </info>\n"
        "</alert>"
    )


def build_cap_json_payload(
    *,
    alert: Alert,
    das_name: str,
    nagari_name: str | None = None,
    description_override: str | None = None,
) -> dict[str, Any]:
    """Menghasilkan representasi JSON standar OASIS CAP v1.2 untuk pertukaran data mitra."""
    f = _extract_cap_fields(
        alert=alert,
        das_name=das_name,
        nagari_name=nagari_name,
        description_override=description_override,
    )
    payload: dict[str, Any] = {
        "xmlns": CAP_XMLNS,
        "identifier": f["identifier"],
        "sender": f["sender"],
        "sent": f["sent"],
        "status": f["status"],
        "msgType": f["msgType"],
        "scope": f["scope"],
    }
    if f["references"]:
        payload["references"] = f["references"]

    payload["info"] = [
        {
            "language": "id-ID",
            "category": ["Met", "Geo"],
            "event": "Banjir Bandang",
            "urgency": f["urgency"],
            "severity": f["severity"],
            "certainty": f["certainty"],
            "headline": f["headline"],
            "description": f["description"],
            "parameter": [
                {"valueName": "alert_id", "value": str(alert.alert_id)},
                {"valueName": "das_id", "value": alert.das_id},
                {"valueName": "nagari_id", "value": alert.nagari_id or ""},
                {"valueName": "alert_level", "value": alert.alert_level},
                {"valueName": "confirmation_status", "value": alert.confirmation_status},
            ],
            "area": [{"areaDesc": f["areaDesc"]}],
        }
    ]
    return payload


def build_cap_xml_feed(alert_xml_list: list[str]) -> str:
    """Membungkus nol atau beberapa dokumen <alert> menjadi satu XML feed CAP v1.2 yang valid."""
    if not alert_xml_list:
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<alerts xmlns="{CAP_XMLNS}" />'
        )
    stripped_blocks: list[str] = []
    for raw_xml in alert_xml_list:
        body = raw_xml.strip()
        if body.startswith("<?xml"):
            newline_idx = body.find("\n")
            body = body[newline_idx + 1 :].strip() if newline_idx != -1 else body
        stripped_blocks.append(body)

    joined = "\n".join(stripped_blocks)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<alerts xmlns="{CAP_XMLNS}">\n'
        f"{joined}\n"
        "</alerts>"
    )

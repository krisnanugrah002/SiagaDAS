from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

from app.models import Alert

WIB = timezone(timedelta(hours=7))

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


def build_cap_xml_payload(
    *,
    alert: Alert,
    das_name: str,
    nagari_name: str | None = None,
    description_override: str | None = None,
) -> str:
    """Menghasilkan payload XML standar OASIS CAP v1.2 untuk peringatan SiagaDAS."""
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

    reference_tag = ""
    if is_cancel:
        ref_ts = _format_cap_datetime(alert.confirmed_at or alert.triggered_at)
        reference_tag = (
            f"\n  <references>{escape('pusdalops@siagadas.bpbd.sumbar.go.id')},"
            f"{escape(alert.cap_identifier)},{escape(ref_ts)}</references>"
        )

    identifier_str = (
        f"{alert.cap_identifier}:cancel" if is_cancel else alert.cap_identifier
    )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">\n'
        f"  <identifier>{escape(identifier_str)}</identifier>\n"
        "  <sender>pusdalops@siagadas.bpbd.sumbar.go.id</sender>\n"
        f"  <sent>{escape(sent_ts)}</sent>\n"
        "  <status>Actual</status>\n"
        f"  <msgType>{msg_type}</msgType>\n"
        f"  <scope>Public</scope>{reference_tag}\n"
        "  <info>\n"
        "    <language>id-ID</language>\n"
        "    <category>Met</category>\n"
        "    <category>Geo</category>\n"
        "    <event>Banjir Bandang</event>\n"
        f"    <urgency>{urgency}</urgency>\n"
        f"    <severity>{severity}</severity>\n"
        f"    <certainty>{certainty}</certainty>\n"
        f"    <headline>{escape(headline)}</headline>\n"
        f"    <description>{escape(description_text)}</description>\n"
        "    <area>\n"
        f"      <areaDesc>{escape(area_desc)}</areaDesc>\n"
        "    </area>\n"
        "  </info>\n"
        "</alert>"
    )

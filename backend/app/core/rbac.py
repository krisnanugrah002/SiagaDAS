"""Matriks RBAC resmi SiagaDAS untuk aktor A1-A7 sesuai PRD Bagian 5."""

from collections.abc import Mapping

ALL_ACTOR_ROLES: tuple[str, ...] = ("A1", "A2", "A3", "A4", "A4_KOORD", "A6", "A7")

# Matriks hak akses per modul: C=Create, R=Read, U=Update, D=Delete, E=Execute
RBAC_MATRIX: Mapping[str, Mapping[str, frozenset[str]]] = {
    "telemetry_health": {
        "A1": frozenset({"R"}),
        "A2": frozenset({"R"}),
        "A3": frozenset({"R"}),
        "A4": frozenset({"R"}),
        "A4_KOORD": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "sync_batch": {
        "A1": frozenset({"R"}),
        "A2": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "maintenance": {
        "A1": frozenset({"R"}),
        "A2": frozenset({"C", "R", "U"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U"}),
    },
    "upstream_report": {
        "A1": frozenset({"R", "E"}),
        "A2": frozenset({"R"}),
        "A3": frozenset({"R"}),
        "A4": frozenset({"C", "R"}),
        "A4_KOORD": frozenset({"C", "R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "alert": {
        "A1": frozenset({"R", "E"}),
        "A2": frozenset({"R"}),
        "A3": frozenset({"R"}),
        "A4": frozenset({"R"}),
        "A4_KOORD": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "alert_delivery": {
        "A1": frozenset({"R"}),
        "A3": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "resident": {
        "A1": frozenset({"R"}),
        "A3": frozenset({"C", "R", "U", "D"}),
        "A4": frozenset({"R"}),
        "A4_KOORD": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U", "D"}),
    },
    "volunteer_assignment": {
        "A1": frozenset({"R"}),
        "A3": frozenset({"C", "R", "U", "D"}),
        "A4": frozenset({"R"}),
        "A4_KOORD": frozenset({"C", "R", "U"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U", "D"}),
    },
    "evacuation": {
        "A1": frozenset({"R"}),
        "A3": frozenset({"C", "R", "U", "D"}),
        "A4": frozenset({"R"}),
        "A4_KOORD": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U", "D"}),
    },
    "drill": {
        "A1": frozenset({"R"}),
        "A3": frozenset({"R"}),
        "A4": frozenset({"R"}),
        "A4_KOORD": frozenset({"C", "R", "U", "E"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "readiness_report": {
        "A1": frozenset({"R"}),
        "A3": frozenset({"C", "R", "U"}),
        "A4_KOORD": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "dashboard": {
        "A1": frozenset({"R"}),
        "A2": frozenset({"R"}),
        "A3": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"R"}),
    },
    "master_data": {
        "A1": frozenset({"R"}),
        "A2": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U", "D"}),
    },
    "threshold": {
        "A1": frozenset({"R"}),
        "A2": frozenset({"R"}),
        "A6": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U", "E"}),
    },
    "template": {
        "A1": frozenset({"R"}),
        "A7": frozenset({"C", "R", "U"}),
    },
    "audit_log": {
        "A7": frozenset({"R"}),
    },
    "user_management": {
        "A7": frozenset({"C", "R", "U", "D"}),
    },
}


def has_permission(role_code: str, resource: str, action: str) -> bool:
    """Memeriksa apakah role_code berwenang melakukan action (C/R/U/D/E) pada resource."""
    resource_rules = RBAC_MATRIX.get(resource)
    if not resource_rules:
        return False
    allowed_actions = resource_rules.get(role_code)
    if not allowed_actions:
        return False
    return action.upper() in allowed_actions

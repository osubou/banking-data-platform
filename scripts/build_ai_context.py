"""
Genera el AI Context Layer (semantic_catalog.json + ai_system_context.md)
de forma determinística a partir de dbt target/manifest.json y target/catalog.json.
Expone únicamente los Data Products certificados de Gold (uae_bank_gold).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DBT_TARGET_DIR = REPO_ROOT / "dbt_banking" / "target"
OUTPUT_DIR = REPO_ROOT / "ai_context"


def load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(
            f"No se encontró {path}. Ejecuta primero 'dbt docs generate --profiles-dir .' dentro de dbt_banking/."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def index_tests_by_model(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Extrae tests por modelo: accepted_values, unique, not_null y conteo total."""
    model_tests: dict[str, dict[str, Any]] = {}

    for node in manifest.get("nodes", {}).values():
        if node.get("resource_type") != "test":
            continue

        attached = node.get("attached_node")
        depends = node.get("depends_on", {}).get("nodes", [])
        target_models = [attached] if attached else [d for d in depends if d.startswith("model.")]

        meta = node.get("test_metadata") or {}
        test_name = meta.get("name", "singular_test")
        kwargs = meta.get("kwargs") or {}
        col_name = kwargs.get("column_name")

        for model_id in target_models:
            entry = model_tests.setdefault(
                model_id,
                {"test_count": 0, "unique_columns": [], "not_null_columns": [], "accepted_values": {}},
            )
            entry["test_count"] += 1

            if test_name == "unique" and col_name:
                entry["unique_columns"].append(col_name)
            elif test_name == "not_null" and col_name:
                entry["not_null_columns"].append(col_name)
            elif test_name == "accepted_values" and col_name and "values" in kwargs:
                entry["accepted_values"][col_name] = kwargs["values"]
            elif test_name == "unique_combination_of_columns":
                combo = kwargs.get("combination_of_columns") or []
                if combo:
                    entry["unique_columns"].append(" + ".join(combo))

    return model_tests


def build_semantic_catalog(manifest: dict[str, Any], catalog: dict[str, Any]) -> dict[str, Any]:
    tests_index = index_tests_by_model(manifest)
    catalog_nodes = catalog.get("nodes", {})

    gold_products: list[dict[str, Any]] = []

    for unique_id, node in sorted(manifest.get("nodes", {}).items()):
        if node.get("resource_type") != "model":
            continue
        fqn = node.get("fqn", [])
        if "gold" not in fqn and not node.get("name", "").startswith("dp_"):
            continue

        cat_cols_raw = catalog_nodes.get(unique_id, {}).get("columns", {})
        cat_cols = {k.lower(): v for k, v in cat_cols_raw.items()}
        manifest_cols = {k.lower(): v for k, v in (node.get("columns") or {}).items()}
        model_test_info = tests_index.get(unique_id, {})

        all_col_names = list(cat_cols.keys()) or list(manifest_cols.keys())
        columns_out: list[dict[str, Any]] = []

        for col_key in all_col_names:
            c_cat = cat_cols.get(col_key, {})
            c_man = manifest_cols.get(col_key, {})
            col_display = c_cat.get("name") or c_man.get("name") or col_key
            col_type = c_cat.get("type") or c_man.get("data_type") or "unknown"

            col_record: dict[str, Any] = {
                "name": col_display,
                "athena_type": col_type,
                "description": (c_man.get("description") or "").strip(),
                "not_null": col_display in model_test_info.get("not_null_columns", []),
            }
            if col_display in model_test_info.get("accepted_values", {}):
                col_record["allowed_values"] = model_test_info["accepted_values"][col_display]
            columns_out.append(col_record)

        upstream_refs = [
            dep.split(".")[-1]
            for dep in node.get("depends_on", {}).get("nodes", [])
            if dep.startswith(("model.", "snapshot."))
        ]

        config = node.get("config") or {}
        contract_enforced = bool((config.get("contract") or {}).get("enforced", False))

        gold_products.append(
            {
                "model_name": node["name"],
                "fully_qualified_table": f'"{node.get("database", "awsdatacatalog")}"."{node.get("schema")}"."{node.get("alias", node["name"])}"',
                "schema": node.get("schema"),
                "table_type": config.get("table_type", "iceberg"),
                "materialization": config.get("materialized"),
                "contract_enforced": contract_enforced,
                "description": (node.get("description") or "").strip(),
                "primary_or_unique_keys": sorted(set(model_test_info.get("unique_columns", []))),
                "data_quality_tests_count": model_test_info.get("test_count", 0),
                "upstream_lineage": sorted(set(upstream_refs)),
                "columns": columns_out,
            }
        )

    exposures_out: list[dict[str, Any]] = []
    for exp in sorted(manifest.get("exposures", {}).values(), key=lambda x: x.get("name", "")):
        exposures_out.append(
            {
                "name": exp.get("name"),
                "label": exp.get("label"),
                "type": exp.get("type"),
                "maturity": exp.get("maturity"),
                "description": (exp.get("description") or "").strip(),
                "depends_on": [
                    dep.split(".")[-1] for dep in exp.get("depends_on", {}).get("nodes", [])
                ],
            }
        )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "platform": "UAE Banking Data Platform (AWS Athena + Apache Iceberg + dbt)",
        "query_dialect": "AWS Athena Engine v3 (Trino SQL)",
        "governance_rules": [
            "Query ONLY certified Gold Data Products in schema uae_bank_gold.",
            "NEVER query uae_bank_bronze directly (contains raw duplicates and uncleaned PII/IBANs).",
            "All monetary KPIs are normalized to AED (United Arab Emirates Dirham).",
            "Respect banking book segregation: ISLAMIC, CONVENTIONAL, and CRYPTO must not be silently merged without explicit user request.",
            "Use exact allowed_values listed on enum columns; never invent filter strings.",
        ],
        "gold_data_products": gold_products,
        "downstream_exposures": exposures_out,
    }


def render_markdown_context(semantic: dict[str, Any]) -> str:
    lines: list[str] = [
        "# UAE Banking Data Platform — AI System Context (Gold Layer)",
        "",
        f"- **Generated (UTC):** `{semantic['generated_at_utc']}`",
        f"- **SQL Dialect:** {semantic['query_dialect']}",
        "- **Source of Truth:** Auto-generated from `dbt` `manifest.json` + `catalog.json`.",
        "",
        "## Governance & SQL Guardrails",
    ]
    for rule in semantic["governance_rules"]:
        lines.append(f"- {rule}")

    lines.extend(["", "## Certified Gold Data Products", ""])

    for dp in semantic["gold_data_products"]:
        lines.append(f"### `{dp['model_name']}`")
        lines.append(f"- **Athena Table:** `{dp['fully_qualified_table']}`")
        lines.append(
            f"- **Storage / Mode:** `{dp['table_type']}` | `{dp['materialization']}` | Contract Enforced: `{dp['contract_enforced']}` | Tests: `{dp['data_quality_tests_count']}`"
        )
        if dp["primary_or_unique_keys"]:
            lines.append(f"- **Grain / Unique Key:** `{', '.join(dp['primary_or_unique_keys'])}`")
        if dp["upstream_lineage"]:
            lines.append(f"- **Upstream Sources:** `{', '.join(dp['upstream_lineage'])}`")
        if dp["description"]:
            lines.append(f"- **Business Meaning:** {dp['description']}")
        lines.append("")
        lines.append("| Column | Athena Type | Not Null | Allowed Values / Notes |")
        lines.append("| :--- | :--- | :---: | :--- |")
        for col in dp["columns"]:
            notes_parts = []
            if col.get("allowed_values"):
                vals = ", ".join(f"`{v}`" for v in col["allowed_values"])
                notes_parts.append(f"Allowed: {vals}")
            if col.get("description"):
                notes_parts.append(col["description"])
            notes = " — ".join(notes_parts) if notes_parts else "-"
            nn = "Yes" if col["not_null"] else "No"
            lines.append(f"| `{col['name']}` | `{col['athena_type']}` | {nn} | {notes} |")
        lines.append("")

    if semantic["downstream_exposures"]:
        lines.extend(["## Downstream Consumers (Exposures)", ""])
        for exp in semantic["downstream_exposures"]:
            deps = ", ".join(f"`{d}`" for d in exp["depends_on"])
            lines.append(
                f"- **{exp['label'] or exp['name']}** (`{exp['type']}`, maturity: `{exp['maturity']}`): consumes {deps}. {exp['description']}"
            )
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    manifest = load_json(DBT_TARGET_DIR / "manifest.json")
    catalog = load_json(DBT_TARGET_DIR / "catalog.json")

    semantic = build_semantic_catalog(manifest, catalog)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUTPUT_DIR / "semantic_catalog.json"
    md_path = OUTPUT_DIR / "ai_system_context.md"

    json_path.write_text(json.dumps(semantic, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown_context(semantic), encoding="utf-8")

    print(f"OK -> {json_path} ({len(semantic['gold_data_products'])} Gold Data Products)")
    print(f"OK -> {md_path} ({len(semantic['downstream_exposures'])} Exposures)")


if __name__ == "__main__":
    main()
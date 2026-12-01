"""
Valida en CI que el AI Context Layer cumple las reglas de gobernanza:
- Existen los 3 Data Products Gold y los 3 Exposures.
- Todos los Data Products tienen contract_enforced=True y pertenecen a uae_bank_gold.
- Ninguna tabla Bronze o Silver está expuesta directamente a agentes de IA.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOG_PATH = REPO_ROOT / "ai_context" / "semantic_catalog.json"
MARKDOWN_PATH = REPO_ROOT / "ai_context" / "ai_system_context.md"

EXPECTED_PRODUCTS = {
    "dp_aml_compliance_alerts",
    "dp_customer_360",
    "dp_islamic_vs_conventional_kpis",
}


def main() -> int:
    if not CATALOG_PATH.exists() or not MARKDOWN_PATH.exists():
        print("ERROR: Faltan archivos en ai_context/. Ejecuta build_ai_context.py.")
        return 1

    data = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    products = data.get("gold_data_products", [])
    exposures = data.get("downstream_exposures", [])

    found_names = {p["model_name"] for p in products}
    if found_names != EXPECTED_PRODUCTS:
        print(f"ERROR: Data Products esperados {EXPECTED_PRODUCTS}, encontrados {found_names}")
        return 1

    for p in products:
        if p.get("schema") != "uae_bank_gold":
            print(f"ERROR: Modelo fuera de uae_bank_gold expuesto a IA: {p['model_name']}")
            return 1
        if not p.get("contract_enforced"):
            print(f"ERROR: Data Product sin Model Contract enforced: {p['model_name']}")
            return 1
        if not p.get("columns"):
            print(f"ERROR: Data Product sin columnas documentadas: {p['model_name']}")
            return 1

    if len(exposures) < 3:
        print(f"ERROR: Se esperaban al menos 3 exposures, encontrados {len(exposures)}")
        return 1

    print(
        f"OK: Gobernanza AI Context verificada "
        f"({len(products)} Gold Data Products con contrato + {len(exposures)} Exposures)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
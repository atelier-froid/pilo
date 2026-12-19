"""Stage the runtime and synthetic fixtures under .local without project secrets."""

import shutil
import tempfile
from pathlib import Path

from evidence import DATA, ROOT

MODULES = [
    "access",
    "app",
    "booking",
    "customer",
    "dispatch",
    "documents",
    "evidence",
    "field",
    "finance",
    "followup",
    "i18n",
    "leaks",
    "messages",
    "missions",
    "operations",
    "pilot",
    "planning",
    "predictions",
    "reconcile",
    "replay_codec",
    "replay_db",
    "roads",
    "tracking",
    "warranty",
]

FIXTURES = [
    "commerce/devis.csv",
    "contrats/contrats_maintenance.csv",
    "crm/clients_idf_sellsy.csv",
    "crm/clients_lyon_ebp.csv",
    "finance/factures_idf_sage.csv",
    "finance/factures_lyon_ebp.csv",
    "interventions/interventions_idf.csv",
    "interventions/interventions_lyon.csv",
    "interventions/interventions_planifiees.csv",
    "interventions/pieces_utilisees.csv",
    "messagerie/courriels.jsonl",
    "parc/parc_equipements.csv",
    "rh/planning_techniciens.csv",
    "rh/salaries.csv",
    "stock/catalogue_pieces.csv",
    "stock/garanties_constructeur.csv",
    "stock/stock_magasins.csv",
    "stock/stock_vehicules.csv",
]


def stage() -> Path:
    if not (DATA / "interventions/interventions_planifiees.csv").is_file():
        raise FileNotFoundError("Prepare the pinned synthetic export per README first.")
    (ROOT / ".local").mkdir(exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix="pilo-", dir=ROOT / ".local"))
    (target / ".vercelignore").write_text(".env*\n__pycache__/\n", encoding="utf-8")
    for name in MODULES:
        shutil.copyfile(ROOT / f"{name}.py", target / f"{name}.py")
    for item in ("requirements.txt", "roads.json", "outputs/pilo-design/03-client.png"):
        (target / item).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / item, target / item)
    for folder in ("templates", "translations", "static"):
        dest = target / "public" / folder if folder == "static" else target / folder
        shutil.copytree(ROOT / folder, dest)
    for item in FIXTURES:
        dest = target / "replay_data" / item
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DATA / item, dest)
    (target / ".python-version").write_text("3.13\n", encoding="utf-8")
    (target / "vercel.json").write_text(
        '{"framework":"flask","regions":["cdg1"]}\n', encoding="utf-8"
    )
    return target


if __name__ == "__main__":
    print(stage())

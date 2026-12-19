"""Frequency baseline trained only on earlier completed Paris breakdowns."""

from collections import Counter, defaultdict
from functools import lru_cache

import dispatch
from evidence import read_csv
from messages import Alert

VERSION = "Fréquences Paris · avant septembre 2026"
THRESHOLD = 0.60


def family(text: str) -> str:
    text = text.casefold()
    for label, symptoms in (
        ("fuite", ("fuite", "coule", "flaque")),
        ("bruit", ("bruit", "vibre")),
        ("électricité", ("disjonct", "s'allume", "s’allume", "démarre")),
        (
            "blocage",
            (
                "ne fait plus",
                "plus de",
                "ne chauffe",
                "ne refroidit",
                "en panne",
                "bloqu",
            ),
        ),
        ("température", ("température", "chaud", "froid", "glace")),
    ):
        if any(term in text for term in symptoms):
            return label
    return "autre"


@lru_cache(maxsize=1)
def _fleet() -> dict:
    return {row["equipement_id"]: row for row in read_csv("parc/parc_equipements")}


def group(job: dict) -> tuple[str, str, str]:
    machine = _fleet().get(job.get("equipement_id"), {})
    return (
        job.get("machine_type") or machine.get("type", ""),
        job.get("machine_brand") or machine.get("marque", ""),
        family(
            job.get("symptom")
            or job.get("symptome_client")
            or job.get("notes_dispatch", "")
        ),
    )


@lru_cache(maxsize=1)
def _baseline() -> tuple[dict, dict, dict]:
    parts: dict = defaultdict(set)
    for row in read_csv("interventions/pieces_utilisees"):
        parts[row["intervention_id"]].add(row["ref_piece"])
    usage: dict = defaultdict(Counter)
    samples: Counter = Counter()
    failures: Counter = Counter()
    for visit in read_csv("interventions/interventions_idf"):
        if (
            visit["type"] != "depannage"
            or visit["statut"] != "terminee"
            or not visit["debut_intervention"]
            or visit["debut_intervention"] >= "2026-09-01"
        ):
            continue
        key = group(visit)
        samples[key] += 1
        failures[key] += visit["resultat"] != "resolu"
        usage[key].update(sorted(parts[visit["intervention_id"]]))
    return dict(usage), dict(samples), dict(failures)


def difficult(job: dict) -> bool:
    if job.get("blocking") or job.get("senior_required"):
        return True
    if job.get("type") != "depannage":
        return False
    key = group(job)
    _, samples, failures = _baseline()
    return (samples.get(key, 0) >= 5 and failures[key] / samples[key] >= 0.40) or (
        samples.get(key, 0) < 5 and ("glaçons" in key[0].lower() or key[2] == "blocage")
    )


def sources(job: dict, ref: str) -> list[dict]:
    tech = job.get("technicien", "")
    branch = job["agence"]
    vans = dispatch._vans().get(ref, {})
    result = []
    for site in (branch, dispatch.OTHER_BRANCH[branch]):
        for owner in sorted(vans, key=lambda x: (x != tech, x)):
            if dispatch._tech_branch().get(owner) == site and vans[owner] > 0:
                result.append(
                    {
                        "key": f"van:{owner}:{ref}",
                        "location": f"Véhicule {owner} · {site}",
                        "quantity": vans[owner],
                        "transfer": owner != tech,
                        "floor": 0,
                    }
                )
        qty = dispatch._warehouse_count(ref, site)
        if qty:
            result.append(
                {
                    "key": f"magasin:{site}:{ref}",
                    "location": f"Dépôt · {site}",
                    "quantity": qty,
                    "transfer": site != branch,
                    "floor": 1,
                }
            )
    return result


def suggestions(job: dict) -> list[dict]:
    if job.get("type") != "depannage" or job.get("piece_attendue"):
        return []
    key = group(job)
    usage, samples, _ = _baseline()
    result = []
    for ref, count in usage.get(key, Counter()).most_common(3):
        places = sources(job, ref)
        result.append(
            {
                "ref": ref,
                "location": places[0]["location"] if places else "Stock à vérifier",
                "confidence": count / samples[key],
            }
        )
    return result


def release(s: dict, job: dict) -> None:
    job.pop("reservation", None)


def reserve(s: dict, job: dict) -> None:
    """Reserve one unit, yielding a provisional hold only when firm demand needs it."""
    # The receipt allocator stores a firm hold directly on the job. A retry
    # must neither replace that allocation nor touch already collected stock.
    if job.get("picked") or job.get("held"):
        return
    ref = job.get("piece_attendue")
    existing = job.get("reservation", {})
    if ref and existing.get("ref") == ref and not existing["provisional"]:
        return
    release(s, job)
    provisional = not ref
    if provisional:
        options = suggestions(job)
        if not options or options[0]["confidence"] < s.get(
            "prediction_threshold", THRESHOLD
        ):
            return
        ref = options[0]["ref"]
    assert ref
    # A confirmed count takes precedence over every older inventory snapshot.
    if ref in s.get("supply", {}) or any(
        j.get("held") and j.get("piece_attendue")==ref for j in s["jobs"].values()
    ):
        if not provisional:
            job["statut"]="en_attente_piece"
            s.setdefault("alerts", {})["part:" + job["planif_id"]] = Alert(
                "{ref} · Vérifier la répartition des unités confirmées.", ref=ref
            )
        return
    displaced: list[tuple[dict, dict]] = []
    for source in sources(job, ref):
        key = source["key"]
        holders = [
            other
            for other in s["jobs"].values()
            if other.get("reservation", {}).get("key") == key
        ]
        used = s.get("stock_collected", {}).get(key, 0)
        free = source["quantity"] - len(holders) - used
        if free > (source["floor"] if provisional else 0):
            break
        if not provisional and free == 0:
            displaced.extend(
                (source, h) for h in holders if h["reservation"]["provisional"]
            )
    else:
        if not displaced:
            if not provisional:
                job["statut"] = "en_attente_piece"
                s.setdefault("alerts", {})["part:" + job["planif_id"]] = Alert(
                    "{ref} · Vérifier la disponibilité ou préparer l’achat.", ref=ref
                )
            return
        source, other = displaced[0]
        release(s, other)
        s.setdefault("alerts", {})["suggestion:" + other["planif_id"]] = Alert(
            "{ref} · Réservation provisoire libérée pour un retour. Diagnostic possible sans la pièce.",
            ref=ref,
        )
    job["reservation"] = {
        **source,
        "ref": ref,
        "provisional": provisional,
        "confirmed": not source["transfer"],
    }


def collect(s: dict, job: dict) -> None:
    hold = job.get("reservation")
    if not hold or not hold["confirmed"]:
        raise ValueError("Le transfert doit être confirmé avant le retrait.")
    ledger = s.setdefault("stock_collected", {})
    key = hold["key"]
    if ledger.get(key, 0) >= hold["quantity"]:
        raise ValueError("Stock épuisé. Vérifiez le retrait.")
    ledger[key] = ledger.get(key, 0) + 1
    consumed = s.setdefault("consumed", {})
    consumed[hold["ref"]] = consumed.get(hold["ref"], 0) + 1
    job["collected"] = job.pop("reservation")

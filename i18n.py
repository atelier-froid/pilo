"""Presentation-only translations. Replay records and messages stay in French."""

import json
import re
from collections.abc import Iterable
from pathlib import Path

from flask import request

from messages import Alert, money

ENGLISH: dict[str, str] = json.loads(
    Path(__file__)
    .with_name("translations")
    .joinpath("en.json")
    .read_text(encoding="utf-8")
)
REPORT_MESSAGES = {
    "attempt": "Signer la tentative de visite",
    "sign": "Signer et faire signer",
    "outcome": "Résultat",
    "reason": "Motif",
    "minutes": "Minutes",
    "work": "Travail",
    "details": "Précisions",
    "diagnosis": "Diagnostic",
    "order": "Pièce à commander",
    "quantity": "Quantité",
    "technician": "Technicien",
    "photo": "Photo",
    "plate": "Plaque",
    "retained": "Pièce conservée",
    "reference": "Référence",
    "changed": "Le dossier a changé. Comparez votre copie locale avec le bon actuel avant de le modifier.",
    "offline": "Brouillon sur cet appareil. Nouvelle tentative à la reconnexion.",
    "failed": "Le bon n’a pas été enregistré. Votre copie reste disponible sur cet appareil.",
    "disconnected": "Connexion interrompue. Le brouillon reste sur cet appareil.",
    "older": "Un ancien brouillon est conservé. Comparez puis écartez cette copie avant d’enregistrer.",
}


def language() -> str:
    """Follow the browser's quality order, including regional language tags."""
    for tag, quality in request.accept_languages:
        primary = tag.partition("-")[0].lower()
        if quality > 0 and primary in ("fr", "en"):
            return primary
    return "fr"


def translate(message: str, **values: object) -> str:
    text = ENGLISH.get(message, message)
    return text.format(**values) if values else text


def english_label(message: str) -> str:
    """Translate display labels composed by the replay, never entire HTML or inputs."""
    if message in ENGLISH:
        return ENGLISH[message]

    reference, separator, instruction = message.partition(" · ")
    if separator and instruction in ENGLISH and re.fullmatch(r"[A-Z0-9-]+", reference):
        return reference + separator + translate(instruction)

    # Booking and assignment labels can include a day and a time slot.
    day = message.partition(" ")[0]
    if day == "Aujourd’hui" or day.lower() in (
        "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"
    ):
        title = translate(day if day == "Aujourd’hui" else day.lower())
        return " ".join([title, *map(translate, message.split()[1:])])

    if message.startswith("Position simulée à "):
        return translate(
            "Position simulée à {time}", time=message[-7:].replace(" h ", ":")
        )
    if message.startswith("Départ estimé depuis "):
        origin, separator, time = message.partition(" · dernière estimation à ")
        return translate(origin) + translate(separator) + time.replace(" h ", ":")
    if re.fullmatch(r"\d\d h \d\d – \d\d h \d\d", message):
        return message.replace(" h ", ":")

    reminder, separator, days = message.partition(" dans ")
    if separator and reminder in ENGLISH and days.endswith(" j"):
        count = days[:-2]
        return (
            translate(reminder)
            + translate(separator)
            + count
            + (" day" if count == "1" else " days")
        )

    for prefix in (
        "Véhicule ",
        "Dépôt · ",
        "Contrat ",
        "Main-d'œuvre retour ",
        "Main-d'œuvre ",
        "Déplacement inclus — ",
        "Main-d'œuvre incluse — ",
        "Pièce ",
        "Déplacement ",
        "Contrôle d'étanchéité ",
        "Devis accepté ",
        "Garantie ",
        "Reporté au ",
        "Visite confirmée le ",
        "Quantité invalide pour ",
        "Pièce inconnue : ",
    ):
        if message.startswith(prefix):
            result = translate(prefix) + message[len(prefix) :]
            for part in (
                " expiré le ",
                " non valide le ",
                " introuvable ou rattaché à un autre client",
                " demi-heures)",
                " · astreinte +50 %",
            ):
                result = result.replace(part, translate(part))
            return result
    if message.endswith(" actif"):
        return message[:-6] + translate(" actif")
    return message


def candidate_reason(reason: str) -> str:
    """Keep qualifications distinct from travel estimates and reference IDs."""
    fields = reason.split(" · ")
    if len(fields) != 4:
        return reason
    role, experience, timing, travel = fields
    for part in ("Disponible sur le créneau", "Arrivée estimée", " après "):
        timing = timing.replace(part, translate(part))
    for part in (
        "trajet confirmé",
        "trajet estimé",
        "min de retrait",
        "(hypothèse de replay)",
    ):
        travel = travel.replace(part, translate(part))
    return " · ".join(
        (translate(role), translate(experience), timing.replace(" h ", ":"), travel)
    )


def english_price_detail(detail: str) -> str:
    """Format the saved unit price without consulting the current price list."""
    match = re.fullmatch(r"(\d+) × (\d[\d ]*),(\d{2}) €( par demi-heure)?", detail)
    if not match:
        return detail
    qty, euros, fraction, labour = match.groups()
    cents = int(euros.replace(" ", "")) * 100 + int(fraction)
    return f"{qty} × {money(cents, 'en')}" + translate(labour or "")


def context() -> dict:
    return template_context(language())


def template_context(lang: str) -> dict:

    def localize(message: object, **values: object) -> str:
        if isinstance(message, Alert) and lang == "en":
            fields = message.fields.copy()
            if "label" in fields:
                fields["label"] = english_label(fields["label"])
            if message.price is not None:
                fields["price"] = money(message.price, lang)
            return translate(message.template, **fields)
        source = str(message)
        text = english_label(source) if lang == "en" else source
        return text.format(**values) if values else text

    def decimal_label(number: object) -> str:
        value = str(number)
        return value.replace(",", ".") if lang == "en" else value.replace(".", ",")

    def report_messages(outcomes: list[dict], subreasons: list[dict]) -> dict:
        return {
            **{key: localize(value) for key, value in REPORT_MESSAGES.items()},
            "choices": {
                choice["value"]: localize(choice["label"])
                for choice in outcomes + subreasons
            },
        }

    def symptom_options(labels: Iterable[str]) -> list[tuple[str, str]]:
        return [(label, localize(label)) for label in labels]

    return {
        "lang": lang,
        "_": localize,
        "decimal_label": decimal_label,
        "price_detail": english_price_detail if lang == "en" else str,
        "symptom_options": symptom_options,
        "candidate_reason": candidate_reason if lang == "en" else str,
        "report_messages": report_messages,
    }

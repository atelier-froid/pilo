"""Job-scoped PDF downloads in a single replay, under the workspace lock."""

from datetime import timedelta
from io import BytesIO
from secrets import compare_digest, randbelow
from textwrap import wrap

from flask import Response, send_file
from reportlab.pdfgen.canvas import Canvas  # type: ignore[import-untyped]

TITLES = {"report": "Rapport signé", "invoice": "Facture"}


def _money(cents: int) -> str:
    units, fraction = divmod(abs(cents), 100)
    value = f"{units:,}".replace(",", " ")
    return ("-" if cents < 0 else "") + f"{value},{fraction:02d} €"


def _documents(s: dict, link: dict) -> dict[str, tuple]:
    """Keep only customer-visible fields. The tuple also identifies the version."""
    jid = link["job"]
    job = s["jobs"][jid]
    if (
        link["scope"] != "documents"
        or s["links"].get(jid + ":documents") is not link
        or link.get("client", job["client_ref"]) != job["client_ref"]
        or s["now"] >= link["expires"]
        or job.get("phase") != "signed"
    ):
        return {}
    client = job["client_ref"]
    header = (jid, job["client_nom"], client)
    docs: dict[str, tuple] = {}
    report = s["reports"].get(jid, {})
    if report.get("summary") and report.get("client", client) == client:
        docs["report"] = (*header, report["summary"])
    draft = s["drafts"].get(report.get("draft_id") or jid, {})
    if (
        draft.get("status") in ("issued", "sent")
        and draft.get("number")
        and draft.get("client") == client
    ):
        total = draft["total"]
        tax = (total * 20 + 50) // 100
        docs["invoice"] = (
            *header,
            f"N° {draft['number']} · Intervention du {draft['date']:%d/%m/%Y}",
            *(
                f"{label} · {_money(cents)} HT"
                for label, cents in draft["lines"].items()
            ),
            f"Total HT · {_money(total)}",
            f"TVA 20 % · {_money(tax)}",
            f"Total TTC · {_money(total + tax)}",
        )
    return docs


def _revision(s: dict, jid: str, kind: str, rows: tuple) -> tuple:
    report = s["reports"].get(jid, {})
    record = report if kind == "report" else s["drafts"][report.get("draft_id") or jid]
    return record.get("id"), record.get("version"), rows


def context(s: dict, link: dict) -> dict:
    docs = _documents(s, link)
    pending = link.get("challenge", {})
    kind = pending.get("kind")
    current = (
        kind in docs
        and s["now"] < pending["until"]
        and pending["revision"] == _revision(s, link["job"], kind, docs[kind])
    )
    return {
        "documents": {kind: TITLES[kind] for kind in docs},
        "pending": kind if current else None,
    }


def _pdf(kind: str, rows: tuple) -> Response:
    data = BytesIO()
    pdf = Canvas(data, pagesize=(595, 842))
    pdf.setTitle(TITLES[kind])
    pdf.setFillColorRGB(0.04, 0.13, 0.23)
    pdf.setFont("Helvetica-Bold", 22)
    pdf.drawString(48, 770, f"Pilo   /   {TITLES[kind]}")
    pdf.setFont("Helvetica", 11)
    pdf.drawString(48, 740, "Simulation · Document sans valeur comptable")
    pdf.setStrokeColorRGB(1, 0.53, 0.1)
    pdf.line(48, 725, 547, 725)
    y = 693
    for row in rows:
        for paragraph in row.splitlines():
            for line in wrap(paragraph, width=65):
                if y < 50:
                    pdf.showPage()
                    pdf.setFont("Helvetica", 11)
                    y = 777
                pdf.drawString(48, y, line)
                y -= 18
        y -= 8
    pdf.save()
    data.seek(0)
    name = "rapport" if kind == "report" else "facture"
    return send_file(
        data,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"{name}-{rows[0]}.pdf",
    )


def handle(s: dict, link: dict, form: dict) -> Response | None:
    kind = form.get("document", "")
    rows = _documents(s, link).get(kind)
    if not rows or form.get("action") not in ("code", "download"):
        raise ValueError("Document indisponible.")
    jid = link["job"]
    key = jid + ":documents"
    now = s["now"]
    revision = _revision(s, jid, kind, rows)
    response = None
    if form["action"] == "code":
        link.pop("customer_challenge", None)
        s["inbox"].pop(key, None)
        code = f"{randbelow(1_000_000):06d}"
        link["challenge"] = {
            "kind": kind,
            "revision": revision,
            "code": code,
            "until": min(link["expires"], now + timedelta(minutes=10)),
        }
        s["inbox"][key] = f"{jid} · {TITLES[kind]} · Code à usage unique {code}"
        event = "Code envoyé"
    else:
        pending = link.pop("challenge", None)
        s["inbox"].pop(key, None)
        supplied = form.get("code", "")
        if (
            not pending
            or now >= pending["until"]
            or pending["kind"] != kind
            or pending["revision"] != revision
            or not supplied.isascii()
            or not compare_digest(pending["code"], supplied)
        ):
            raise ValueError("Code invalide ou expiré. Demandez un nouveau code.")
        response = _pdf(kind, rows)
        event = "Code vérifié"
    s["version"] += 1
    s["audit"].append(
        (now, "customer", f"{event} · {TITLES[kind]}", jid, s["version"], "")
    )
    return response

"""Isolated Pilo replay with optional durable storage."""

import importlib
import os
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from functools import cache
from io import BytesIO
from secrets import token_urlsafe
from threading import RLock

import qrcode
from flask import (
    Flask,
    Response,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from jinja2 import pass_context
from jinja2.runtime import Context

import access
import customer
import dispatch
import documents
import finance
import i18n
import leaks
import missions
import operations
import planning
import predictions
import roads
import tracking
import warranty
from evidence import read_csv
from messages import Alert, money

database = None
if dsn := os.environ.get("DATABASE_URL"):
    from replay_db import ReplayDB

    database = ReplayDB(dsn)
elif os.environ.get("VERCEL_ENV") == "production":
    raise RuntimeError("DATABASE_URL required in production")

app = Flask(__name__)
app.context_processor(i18n.context)
app.jinja_env.globals["map_view"] = roads.map_view
app.config.update(
    SECRET_KEY=database.secret if database else token_urlsafe(32),
    SESSION_COOKIE_SECURE=bool(os.environ.get("VERCEL")),
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=2_000_000,
)
pages = {"dispatch": "À traiter", "tech": "Terrain"}
pages["booking"] = "Rendez-vous"
modules: dict[str, str] = {"booking": "booking"}
pages["field"] = "Bons"
modules["field"] = "field"
PROFILES = (
    ("premium@example.invalid", "Premium", "411LY1886"),
    ("morel@example.invalid", "Maison Morel", "411LY1704"),
    ("lycee@example.invalid", "Contrat échu", "411LY2090"),
    ("devis@example.invalid", "Devis DLY-260388", "411LY2132"),
    ("gerance@fournilmorandparis-20e.fr", "Contact partagé", "CLI-10106"),
)
pages["finance"] = "Finance"
modules["finance"] = "finance"
guests: OrderedDict[str, dict] = OrderedDict()
pages.update(
    office="Suivi financier", access="Demandes", leaks="Étanchéité", pilot="Pilote"
)
modules.update(office="followup", access="access", leaks="leaks", pilot="pilot")
lock = RLock()
MOREL = "PLAN-2026-0031"
CONFLICT = "PLAN-2026-0009"


@app.template_filter("money")
@pass_context
def display_money(context: Context, cents: int) -> str:
    return money(cents, context.get("lang", "fr"))


@cache
def directory() -> dict:
    return {
        **{
            r["Code"]: (r["Adresse 1"], r["Ville"], r["Tél"])
            for r in read_csv("crm/clients_lyon_ebp")
        },
        **{
            r["id_client"]: (r["adresse"], r["ville"], r["telephone"])
            for r in read_csv("crm/clients_idf_sellsy")
        },
    }


staff = {r["matricule"]: r["prenom"] + " " + r["nom"] for r in read_csv("rh/salaries")}


catalog = {
    row["ref"]: int(Decimal(row["prix_achat_ht"]) * 100)
    for row in read_csv("stock/catalogue_pieces")
}


def fresh() -> dict:
    return {
        "now": datetime(2026, 12, 1, 7, 30),
        "jobs": {
            j["planif_id"]: j
            for j in read_csv("interventions/interventions_planifiees")
        },
        "version": 0,
        "guard": token_urlsafe(),
        "outbox": {},
        "alerts": {},
        "drafts": {},
        "reports": {},
        "links": {},
        "audit": [],
        "inbox": {},
        "booking_rights": {email: [ref] for email, _, ref in PROFILES},
    }


@contextmanager
def replays(token: str | None = None) -> Iterator[OrderedDict[str, dict]]:
    if database:
        with database.open(session.get("guest", ""), token) as states:
            yield states
    else:
        with lock:
            yield guests


def guest(states: OrderedDict[str, dict]) -> dict:
    key = str(session.get("guest", ""))
    if key not in states:
        # Never recreate a stale session key. Concurrent first visits each get
        # a fresh random key, and an expired cookie cannot reclaim a reset replay.
        session["guest"] = key = token_urlsafe()
        states[key] = fresh()
        if len(states) > 128:
            states.popitem(last=False)
    states.move_to_end(key)
    return states[key]


@app.get("/healthz")
def health():
    if database:
        with database.connect() as db:
            db.execute("SELECT 1 FROM pilo_settings LIMIT 1")
    return {"ok": True, "storage": "postgresql" if database else "memory"}


@app.after_request
def private(response: Response) -> Response:
    if response.mimetype == "text/html":
        response.vary.add("Accept-Language")
        response.content_language = i18n.language()
    response.headers.update(
        {
            "Cache-Control": "public, max-age=3600"
            if request.endpoint == "static" and request.path.endswith(".webp")
            else "no-store",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
        }
    )
    return response


def contact(job: dict) -> str:
    number = job.get("mobile") or directory().get(job["client_ref"], ("", "", ""))[2]
    digits = "".join(c for c in number if c.isdigit())
    return digits if len(digits) == 10 and digits.startswith(("06", "07")) else ""


def update(s: dict, page: str, f: dict) -> None:
    action = f["action"]
    if action == "clock":
        when = datetime.fromisoformat(f["when"])
        if when.tzinfo or when < s["now"] or when > datetime(2027, 4, 1):
            raise ValueError("Avancez l’horloge ou réinitialisez la démonstration.")
        s["now"] = when
    elif page == "pilot":
        abort(400)
    elif page in modules:
        if page == "field":
            job = s["jobs"][f["job"]]
            if action == "arrive" or job.get("phase") not in ("arrived", "signed"):
                raise ValueError("Confirmez votre arrivée depuis la mission.")
        importlib.import_module(modules[page]).handle(s, f)
        if page == "field" and action in {
            "sign_technician",
            "sign_customer",
            "submit_report",
            "save_offline",
            "sync_offline",
            "reopen_report",
        }:
            leaks.record(s, job, s["reports"][f["job"]], f)
    else:
        job = s["jobs"][f["job"]]
        if action == "send":
            if f["scope"] not in ("tracking", "documents"):
                abort(400)
            if f.get("mobile"):
                mobile = f["mobile"]
                if not contact({"mobile": mobile}) or not f.get("verified"):
                    raise ValueError("Vérifiez le mobile avant l’envoi.")
                if contact(job) != contact({"mobile": mobile}):
                    s["links"] = {
                        k: v for k, v in s["links"].items() if v["job"] != f["job"]
                    }
                job["mobile"] = mobile
            tracking.issue(s, job, f["scope"], contact(job), "Lien de suivi")
        elif action == "revoke":
            s["links"].pop(f["job"] + ":" + f["scope"], None)
            s["inbox"].pop(f["job"] + ":" + f["scope"], None)
            if not any(x["job"] == f["job"] for x in s["links"].values()):
                job.pop("mobile", None)
        elif action == "confirm_transfer":
            hold = job.get("reservation")
            if not hold or hold["confirmed"] or f.get("key") != hold["key"]:
                raise ValueError("Transfert remplacé ou déjà confirmé.")
            hold["confirmed"] = True
        elif action == "collect_optional":
            if (
                not job.get("reservation", {}).get("provisional")
                or job.get("phase", "planned") != "planned"
            ):
                raise ValueError("Cette pièce n’est plus réservée.")
            predictions.collect(s, job)
        elif action == "supply":
            ref = job["piece_attendue"]
            if (
                not ref
                or job["statut"] != "en_attente_piece"
                or job.get("picked")
                or job.get("held")
            ):
                raise ValueError("Aucune demande nécessaire.")
            s["alerts"]["purchase:" + f["job"]] = Alert(
                "{job} · {ref} · Vérifier le transfert ou autoriser l’achat de 1 unité à {price} HT. Délai fournisseur inconnu.",
                job=f["job"],
                ref=ref,
                price=catalog[ref],
            )
        elif action == "cancel" and not f.get("reason", "").strip():
            raise ValueError("Motif d’annulation requis.")
        else:
            previous = job.get("technicien")
            operations.handle(s, f)
            if action == "accept" and previous:
                job["assignment"] = job.get("assignment", 0) + 1
            if action == "cancel":
                s["links"] = {
                    k: v for k, v in s["links"].items() if v["job"] != f["job"]
                }
    operations.tick(s)
    if action == "clock" or page == "finance":
        finance.tick(s)
    for jid, job in s["jobs"].items():
        if job.get("held") or job.get("picked") or job.get("phase") == "cancelled":
            s["alerts"].pop("purchase:" + jid, None)


def board(s: dict, args: dict) -> dict:
    jobs = s["jobs"]
    jid = args.get("job", MOREL)
    if jid not in jobs:
        abort(404)
    scan = dispatch.scan(jobs)
    conflicts = {i for group in scan["overlaps"] for i in group}

    def rank(i: str) -> tuple:
        j = jobs[i]
        return (
            i != jid,
            i not in (MOREL, "PLAN-2026-0001", CONFLICT, "PLAN-2026-0173"),
            j["date_prevue"],
            j["priorite"],
            j["creneau_prevu"],
        )

    schedule = planning.context(
        jobs, sorted(jobs, key=rank), args, staff, conflicts, scan["waiting"]
    )
    ids = schedule["ids"]
    if ids and jid not in ids and schedule["view"] != "detail":
        jid = ids[0]
    job = jobs[jid]
    part = job["piece_attendue"]
    return {
        **schedule,
        "job": job,
        "jid": jid,
        "scan": scan,
        "conflicts": conflicts,
        "staff": staff,
        "candidates": [
            c
            for c in (dispatch.candidates(s, job) if job.get("date_prevue") else [])
            if c["tech"] != job["technicien"]
        ],
        "purchase": catalog.get(part),
        "info": operations.info(s, job),
        "address": directory().get(job["client_ref"], ("", "", "")),
        "claims": [
            j
            for j in jobs.values()
            if part
            and j["piece_attendue"] == part
            and j["statut"] == "en_attente_piece"
        ],
        "mobile": contact(job),
    }


def terrain(s: dict, args: dict) -> dict:
    if "job" not in args:
        if args.get("tech") and args["tech"] not in staff:
            abort(404)
        return missions.context(s, args, staff, directory())
    jid = args["job"]
    if jid not in s["jobs"]:
        abort(404)
    job = s["jobs"][jid]
    info = operations.info(s, job)
    offer = info["offer"]
    viewer = args.get("tech") or (
        next(iter(offer["techs"]), "") if offer else job["technicien"]
    )
    return {
        "job": job,
        "jid": jid,
        "viewer": viewer,
        "day": args.get("day"),
        "info": info,
        "scan": dispatch.scan(s["jobs"]),
        "staff": staff,
        "address": directory().get(job["client_ref"], ("", "", "")),
    }


@app.route("/", defaults={"page": "dispatch"}, methods=["GET", "POST"])
@app.route("/<page>", methods=["GET", "POST"])
def workspace(page: str):
    if page not in pages:
        abort(404)
    with replays() as states:
        s = guest(states)
        if request.method == "POST":
            f = request.form.to_dict()
            if f.get("guard") != s["guard"]:
                abort(403)
            if f.get("version") != str(s["version"]):
                task = s["jobs"].get(f.get("job"), {})
                if (
                    f.get("action") == "accept"
                    and task.get("accepted_by")
                    and not task.get("offer")
                ):
                    return render_template(
                        "error.html", message="Mission déjà prise"
                    ), 409
                return render_template(
                    "error.html",
                    message="Le planning a changé. Rechargez la page pour continuer.",
                ), 409
            if f.get("action") == "reset_replay":
                states.pop(session.pop("guest"))
                return redirect("/")
            trial = deepcopy(s)
            try:
                update(trial, page, f)
            except ValueError as exc:
                flash(str(exc))
            except (KeyError, TypeError, OverflowError):
                abort(400)
            else:
                trial["version"] += 1
                trial["audit"].append(
                    (
                        trial["now"],
                        page,
                        f["action"],
                        f.get("job", ""),
                        trial["version"],
                        f.get("reason", "")[:160] if f["action"] == "cancel" else "",
                    )
                )
                states[session["guest"]] = trial
            return redirect("/booking" if page == "booking" else request.full_path)
        if page == "finance" and "finance" not in s:
            finance.tick(s)
        args = request.args.to_dict()
        if page == "field":
            jid = args.get("job", MOREL)
            if jid not in s["jobs"]:
                abort(404)
            if s["jobs"][jid].get("phase") not in ("arrived", "signed"):
                return redirect(url_for("workspace", page="tech", job=jid))
        if page in modules:
            ctx = importlib.import_module(modules[page]).context(s, args)
        elif page == "tech":
            ctx = terrain(s, args)
        else:
            ctx = board(s, args)
        if page == "finance":
            ctx["live_claims"] = warranty.claims(s)
        if page == "booking":
            ctx.update(
                profiles=PROFILES,
                booking_link=s["links"].get(s.get("booked", "") + ":tracking"),
            )
        ctx["message_links"] = {
            key: link["token"]
            for link in s["links"].values() if s["now"] < link["expires"]
            for key in link["messages"]
        }
        return render_template(
            "base.html", **{**ctx, "page": page, "pages": pages, "s": s}
        )


@app.route("/demande/<token>", methods=["GET", "POST"])
def requested_visit(token: str):
    """Show only the verified request, with no access to the staff workspace."""
    with replays(token) as states:
        for workspace_state in states.values():
            link = access.lookup(workspace_state, token)
            if not link:
                continue
            error = ""
            if request.method == "POST":
                trial = deepcopy(workspace_state)
                try:
                    access.request_handle(
                        trial, access.lookup(trial, token), request.form.to_dict()
                    )
                except ValueError as exc:
                    error = str(exc)
                else:
                    workspace_state.clear()
                    workspace_state.update(trial)
                    return redirect(request.path)
            return render_template(
                "request.html",
                error=error,
                **access.request_context(workspace_state, link),
            )
        if request.method == "POST" and request.form.get("action") == "renew":
            for workspace_state in states.values():
                if access.renew(workspace_state, token):
                    break
            # The replacement is delivered to the verified contact only.
            return render_template(
                "error.html",
                message="Demande de renouvellement reçue",
                renew=False,
                detail="Si vos coordonnées sont confirmées, consultez votre boîte de réception pour le nouveau lien.",
            ), 410
        return render_template(
            "error.html", message="Lien indisponible", renew=True
        ), 410


@app.get("/illustration")
def illustration():
    return send_file("outputs/pilo-design/03-client.png")


@app.get("/qr/<token>")
def qr(token: str):
    with replays() as states:
        if not any(x["token"] == token for x in guest(states)["links"].values()):
            abort(404)
        image = BytesIO()
        qrcode.make(url_for("track", token=token, _external=True)).save(image)
        image.seek(0)
        return send_file(image, mimetype="image/png")


def lookup(states: OrderedDict[str, dict], token: str):
    for s in states.values():
        for link in s["links"].values():
            if link["token"] == token:
                return s, link
    return None, None


@app.route("/suivi/<token>", methods=["GET", "POST"])
def track(token: str):
    with replays(token) as states:
        s, link = lookup(states, token)
        if not link or s["now"] >= link["expires"]:
            if (
                link
                and request.method == "POST"
                and request.form.get("action") == "renew"
            ):
                tracking.issue(
                    s, s["jobs"][link["job"]], link["scope"], link["contact"], "Nouveau lien"
                )
                s["version"] += 1
            return render_template(
                "error.html", message="Lien indisponible", renew=bool(link)
            ), 410
        j = s["jobs"][link["job"]]
        info = operations.info(s, j)
        if link["assignment"] != j.get("assignment", 0):
            info["marker"] = False
        error = ""
        if request.method == "POST":
            form = request.form.to_dict()
            if form.get("action", "").startswith("customer_"):
                trial = deepcopy(s)
                key = link["job"] + ":" + link["scope"]
                try:
                    customer.handle(trial, trial["links"][key], form)
                    if form["action"] == "customer_sign":
                        jid = link["job"]
                        leaks.record(
                            trial, trial["jobs"][jid], trial["reports"][jid], {}
                        )
                except ValueError as exc:
                    if "customer_challenge" not in trial["links"][key]:
                        link.pop("customer_challenge", None)
                        s["inbox"].pop(key, None)
                    error = str(exc)
                else:
                    s.clear()
                    s.update(trial)
                    return redirect(request.path)
            elif link["scope"] != "documents":
                abort(403)
            else:
                try:
                    result = documents.handle(s, link, form)
                    return result if result is not None else redirect(request.path)
                except ValueError as exc:
                    error = str(exc)
        return render_template(
            "track.html",
            link=link,
            error=error,
            **documents.context(s, link),
            **customer.context(s, link),
            job=j,
            info=info,
            now=s["now"],
            version=s["version"],
            name=staff.get(j["technicien"], "").split(" ")[0],
            address=directory().get(j["client_ref"], ("", "")),
        )


@app.get("/version/<token>")
def version(token: str):
    if database:
        return database.version(session.get("guest", ""), token)
    with lock:
        if token == "workspace":
            return str(guest(guests)["version"])
        s, link = lookup(guests, token)
        return str(s["version"]) if link and s["now"] < link["expires"] else "expired"

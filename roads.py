"""Cached IGN driving routes anchored at public town or arrondissement centres."""

import json
from functools import cache
from pathlib import Path

from evidence import read_csv


@cache
def _towns() -> dict[str, str]:
    return {
        **{r["Code"]: r["Ville"] for r in read_csv("crm/clients_lyon_ebp")},
        **{r["id_client"]: r["ville"] for r in read_csv("crm/clients_idf_sellsy")},
    }


@cache
def _routes() -> dict:
    return json.loads(
        Path(__file__).with_name("roads.json").read_text(encoding="utf-8")
    )


def leg(job: dict, prior: list[dict]) -> dict:
    towns = _towns()
    origin = (
        towns.get(prior[-1].get("client_ref", ""), "")
        if prior
        else job.get("agence", "")
    )
    area = towns.get(job.get("client_ref", ""), "")
    if "drive_origin" in job:
        origin = job["drive_origin"]
    return {
        "origin": origin,
        "area": area,
        "depot": job.get("drive_depot", not prior),
        "route": None if origin == area else _routes().get(f"{origin}|{area}"),
    }


def minutes(job: dict, prior: list[dict]) -> int:
    if "drive_minutes" in job:
        return job["drive_minutes"]
    if "travel_minutes" in job:
        return job["travel_minutes"]
    route = leg(job, prior)["route"]
    return route["minutes"] if route else job.get("minutes", 44)


def _local_area(data: dict, message: str, marker: bool) -> dict:
    """A sector reference is not a street position or a travel estimate."""
    result: dict = {"message": message}
    if not marker or not data.get("area"):
        return result
    for pair, row in _routes().items():
        places = pair.split("|")
        if data["area"] not in places:
            continue
        point = row["line"].split()[0 if places[0] == data["area"] else -1]
        x, y = map(float, point.split(","))
        width, height = (3584, 5376) if row["area"] == "lyon" else (6272, 8064)
        result.update(
            marker=point,
            area=data["area"],
            region=row["area"],
            width=width,
            height=height,
            box=f"{x - 110} {y - 110} 220 220",
        )
        break
    return result


def map_view(info: dict, shared: bool = False) -> dict:
    """The public view only receives the final portion of the road to this site."""
    data = info.get("leg", {})
    route = data.get("route")
    if not route:
        same = bool(data.get("area")) and data.get("origin") == data["area"]
        return _local_area(
            data,
            "Même secteur · trajet local à confirmer"
            if same
            else "Itinéraire à confirmer",
            info.get("marker", False),
        )
    points = route["line"].split()
    # Show only a short final section on private tracking links. Use the same
    # simulated fix on both maps without revealing the previous site.
    tail = points[-max(2, len(points) // 5) :] if len(points) >= 6 else []
    x, y = map(float, points[-1].split(","))
    for index in range(len(tail) - 2, -1, -1):
        a, b = map(float, tail[index].split(","))
        if (a - x) ** 2 + (b - y) ** 2 > 85**2:
            tail = tail[index + 1 :]
            break
    if shared:
        if len(tail) < 2:
            return _local_area(data, "Trajet local à confirmer", info["marker"])
        points = tail
    xs, ys = zip(*(map(float, point.split(",")) for point in points))
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    margin = max(22 if shared else 42, 0.16 * max(width, height))
    w, h = (3584, 5376) if route["area"] == "lyon" else (6272, 8064)
    return {
        "box": f"{min(xs) - margin:.1f} {min(ys) - margin:.1f} {width + 2 * margin:.1f} {height + 2 * margin:.1f}",
        "width": w,
        "height": h,
        "region": route["area"],
        "line": " ".join(points),
        "start": points[0],
        "end": points[-1],
        "marker": tail[0] if info["marker"] and len(tail) >= 2 else "",
        "distance": f"{route['metres'] / 1000:.1f}".replace(".", ","),
        "duration": route["minutes"],
        "area": data["area"],
        "origin": "" if shared else data["origin"],
        "depot": data["depot"],
    }

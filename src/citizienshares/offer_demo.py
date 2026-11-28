"""Versioned specimen documents and a read-only fictional provider handoff."""

import re
from html import escape
from string import Template

from werkzeug.exceptions import BadRequest, MethodNotAllowed, NotFound
from werkzeug.wrappers import Request, Response

from citizienshares.offer_repository import OfferRepository
from citizienshares.responses import LAYOUT, page_response

DOCUMENT = re.compile(
    r"/projects/([a-zA-Z0-9_-]+)/offer/versions/([1-9][0-9]{0,15})/(specimen|risks)"
)
PROVIDER = re.compile(r"/projects/([a-zA-Z0-9_-]+)/offer/provider")
TITLES = {
    "specimen": "Specimen offer document",
    "risks": "Risk disclosure",
    "provider": "Simulated subscription desk",
    "rehearsal": "Rehearsal completed",
}


def _euros(minor: int) -> str:
    euros, cents = divmod(minor, 100)
    return f"€{euros:,}.{cents:02d}"


def _argument(request: Request, name: str, default: str = "") -> str:
    values = request.args.getlist(name)
    if len(values) > 1:
        raise BadRequest(f"Supply {name} only once.")
    return values[0] if values else default


def _whole_number(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]{0,15}", value):
        raise BadRequest("Use a positive whole number for the version and share quantity.")
    return int(value)


def handle_offer_demo(request: Request, repository: OfferRepository) -> Response | None:
    document = DOCUMENT.fullmatch(request.path)
    provider = PROVIDER.fullmatch(request.path)
    if not (document or provider):
        return None
    if request.method not in {"GET", "HEAD"}:
        raise MethodNotAllowed(valid_methods=["GET", "HEAD"])

    if document:
        project_id, raw_version, section = document.groups()
    else:
        assert provider is not None
        project_id, raw_version, section = provider[1], _argument(request, "version"), "provider"
    version = _whole_number(raw_version)
    offer = repository.offer(project_id, str(version))
    if offer is None:
        raise NotFound("This archived offer version could not be found.")

    price = offer["unit_price_minor"]
    minimum = offer["minimum_units"]
    maximum = offer["target_minor"] // price
    units = minimum
    if provider:
        if offer["offer_id"] != _argument(request, "offer_id"):
            raise NotFound("The offer reference does not match these archived terms.")
        step = _argument(request, "step", "review")
        if step not in {"review", "complete"}:
            raise BadRequest("Unknown rehearsal step.")
        units = _whole_number(
            _argument(request, "units", "" if step == "complete" else str(minimum))
        )
        if not minimum <= units <= maximum:
            raise BadRequest(f"Choose between {minimum} and {maximum} shares for this version.")
        if step == "complete":
            section = "rehearsal"

    # Every value sourced from the archived record is escaped before insertion in HTML.
    terms = {key: escape(value) for key, value in offer.items() if isinstance(value, str)}
    offer_path = f"/projects/{project_id}/offer"
    archive = f"{offer_path}/versions/{version}"
    terms.update(
        title=TITLES[section],
        version=str(version),
        back=f"{offer_path}?version={version}",
        risks=f"{archive}/risks",
        specimen=f"{archive}/specimen",
        provider=f"{offer_path}/provider",
        price=_euros(price),
        price_minor=str(price),
        minimum_units=str(minimum),
        minimum_quantity="1 share" if minimum == 1 else f"{minimum:,} shares",
        minimum_cost=_euros(minimum * price),
        minimum_raise=_euros(offer["minimum_raise_minor"]),
        target=_euros(offer["target_minor"]),
        maximum_units=str(maximum),
        units=str(units),
        amount=_euros(units * price),
        milestones="".join(f"<li>{escape(item)}</li>" for item in offer["milestones"]),
    )
    body = Template((LAYOUT / f"offer-{section}.html").read_text(encoding="utf-8"))
    page = page_response(LAYOUT / "offer-demo.html")
    page.set_data(
        Template(page.get_data(as_text=True)).substitute(terms, body=body.substitute(terms))
    )
    return page

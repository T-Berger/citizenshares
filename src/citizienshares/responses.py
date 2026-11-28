"""HTTP responses shared by the catalog and organizer views."""

import json
from pathlib import Path

from werkzeug.wrappers import Response


def json_response(data: object, status: int = 200) -> Response:
    return Response(
        json.dumps(data, ensure_ascii=False) + "\n", status, mimetype="application/json"
    )


LAYOUT = Path(__file__).with_name("layout")
HEADER = (LAYOUT / "header.html").read_text(encoding="utf-8")
FOOTER = (LAYOUT / "footer.html").read_text(encoding="utf-8")


def page_response(file: Path, *, organizer_enabled: bool = False, portfolio: str = "") -> Response:
    current = ' aria-current="page"'
    header = HEADER.format(
        compare_current=current if file.name == "compare.html" else "",
        ideas_current=current if file.name == "ideas.html" else "",
        cooperatives_current=current if file.name == "cooperatives.html" else "",
        resident_label=(
            '<span id="resident-access">Sign in</span>'
            if file.name == "index.html"
            else "My account"
        ),
        account_current=current if file.name == "account.html" else "",
    )
    organizer_link = (
        '<a class="compare-link" href="/admin/offers/new">Create an offer</a>'
        '<a href="/admin/offers/new#project-donations">Manage project donations</a>'
        if organizer_enabled
        else ""
    )
    html = (
        file.read_text(encoding="utf-8")
        .replace("<!-- site-header -->", header)
        .replace("<!-- site-footer -->", FOOTER)
        .replace("<!-- organizer-link -->", organizer_link)
        .replace("<!-- project-portfolio -->", portfolio)
    )
    return Response(html, mimetype="text/html")

"""Local starting points for project owners and the CitizenShares founding team."""

from dataclasses import dataclass, replace

from .legal_topics import TOPICS, LegalTopic
from .offer_repository import Record

type Source = tuple[str, str]

_WORLD: Source = (
    "Law Library of Congress guides by country",
    "https://guides.loc.gov/nations-world",
)
_FR_PLANNING: Source = (
    "Service Public guide to building work and the mairie",
    "https://entreprendre.service-public.gouv.fr/vosdroits/F34671?lang=en",
)
_FR_COMPANY: Source = (
    "Service Public guide to registering a company",
    "https://entreprendre.service-public.gouv.fr/vosdroits/F35934?lang=en",
)
_AMF: Source = (
    "French financial regulator's guide for crowdfunding providers",
    "https://www.amf-france.org/fr/espace-professionnels/fintech/mes-relations-avec-lamf/"
    "exercer-une-activite-de-prestataire-de-services-de-financement-participatif-psfp-en-france",
)
_DE_BUSINESS: Source = (
    "German federal portal on trade registration and premises",
    "https://verwaltung.bund.de/leistungsverzeichnis/EN/rechte-und-pflichten/102837982",
)
_DE_REGULATOR: Source = (
    "ESMA list of national crowdfunding regulators, including BaFin (PDF)",
    "https://www.esma.europa.eu/sites/default/files/regulation_2020-1503.pdf",
)
_DE_DONATIONS: Source = (
    "German finance ministry guidance on charitable gifts",
    "https://www.bundesfinanzministerium.de/Web/DE/Themen/Steuern/Steuerliche_Themengebiete/"
    "Buergerschaftliches-Engagement/buergerschaftliches_engagement.html",
)
_IE_PLANNING: Source = (
    "Local Government Ireland guide to planning permission",
    "https://www.localgov.ie/services/planning-and-building/planning-permission",
)
_IE_COMPANY: Source = ("Irish Companies Registration Office", "https://cro.ie/registration/")
_IE_CROWDFUNDING: Source = (
    "Central Bank of Ireland guidance for crowdfunding providers",
    "https://www.centralbank.ie/regulation/industry-market-sectors/crowdfunding-service-providers",
)
_IE_DONATIONS: Source = (
    "Irish Revenue guidance on charitable donations",
    "https://www.revenue.ie/en/personal-tax-credits-reliefs-and-exemptions/"
    "donations-and-covenants/charitable-donations/index.aspx",
)
_UK_PLANNING: Source = (
    "GOV.UK planning permission and links for each UK nation",
    "https://www.gov.uk/planning-permission-england-wales",
)
_UK_COMPANY: Source = ("GOV.UK guide to business structures", "https://www.gov.uk/set-up-business")
_FCA: Source = (
    "Financial Conduct Authority guidance for investment platforms",
    "https://www.fca.org.uk/firms/authorisation/consumer-investments",
)
_UK_DONATIONS: Source = (
    "Charity Commission fundraising guide with links for Scotland and Northern Ireland",
    "https://www.gov.uk/government/publications/charity-fundraising-a-guide-to-trustee-duties-cc20",
)
_UK_PAYMENTS: Source = (
    "Financial Conduct Authority guidance on providing payment services",
    "https://www.fca.org.uk/firms/consider-if-you-provide-payment-services",
)
_ICO: Source = (
    "UK Information Commissioner's Office guide for small organizations",
    "https://ico.org.uk/for-organisations/advice-for-small-organisations/"
    "getting-started-with-gdpr/getting-started-with-data-protection/",
)


@dataclass(frozen=True)
class Jurisdiction:
    title: str
    organizer: str
    founder: str
    question: str
    sources: tuple[Source, ...]


JURISDICTIONS: dict[str, Jurisdiction] = {
    "undecided": Jurisdiction(
        "Choose a starting location",
        "Shortlist the villages where the work could happen. For each one, note who controls "
        "the site and which municipality handles the proposed activity. A site plan and a "
        "short description of the work will help the planning office answer your first questions.",
        "Choose a candidate country for the platform, a first project and the residents "
        "you plan to reach. Give local counsel the three locations and a sketch showing "
        "who publishes project pages, handles orders and receives money.",
        "Which location and activity could you confirm first?",
        (_WORLD,),
    ),
    "france": Jurisdiction(
        "Start a project in France",
        "Take the site address, a sketch and the proposed use to the mairie. Ask whether a "
        "prior declaration or building permit is needed. If a company will run the project, "
        "use the guichet unique checklist to prepare its statutes and signing authority.",
        "Prepare the company's statutes and registration details for the guichet unique. "
        "For a share pilot, ask the crowdfunding partner which services it can provide in "
        "France. Use the AMF guidance to check who may publish an offer and take orders.",
        "Which permission or agreement needs to be in place before inviting residents?",
        (_FR_PLANNING, _FR_COMPANY, _AMF),
    ),
    "germany": Jurisdiction(
        "Start a project in Germany",
        "Describe the activity to the local trade office (Gewerbeamt) and ask whether it "
        "requires trade registration. For a shop, workshop or café, give the building office "
        "(Bauamt) the existing and proposed use before budgeting for conversion.",
        "Clarify where the platform will be established and which trade or company filings "
        "apply. Ask German counsel to review the proposed instrument and verify the partner's "
        "permissions for Germany. BaFin is the German crowdfunding regulator.",
        "Which local office or regulated partner can confirm the next step in writing?",
        (_DE_BUSINESS, _DE_REGULATOR),
    ),
    "ireland": Jurisdiction(
        "Start a project in Ireland",
        "Take the site address and intended use to the city or county council's planning "
        "department. Ask whether the work needs permission or qualifies for an exemption. "
        "If forming a company, use the Companies Registration Office to check filing options.",
        "Choose the company structure and signing directors before filing with the Companies "
        "Registration Office. Check a proposed share partner's Irish authorization or "
        "cross-border permissions using the Central Bank of Ireland's crowdfunding guidance.",
        "Who will confirm the project's planning position and the issuer's authority to act?",
        (_IE_PLANNING, _IE_COMPANY, _IE_CROWDFUNDING),
    ),
    "uk": Jurisdiction(
        "Start a project in the United Kingdom",
        "Identify whether the site is in England, Wales, Scotland or Northern Ireland. Ask "
        "the local planning authority about the proposed use or works. If forming a limited "
        "company, use the GOV.UK setup guide to prepare the Companies House filing.",
        "Describe who will run the UK platform, publish invitations to invest and handle "
        "orders. Ask UK counsel which activities need Financial Conduct Authority (FCA) "
        "permission and check the partner's UK permissions before publishing an offer.",
        "Which UK nation hosts the site, and who will review any invitation to invest?",
        (_UK_PLANNING, _UK_COMPANY, _FCA),
    ),
    "other": Jurisdiction(
        "Find the authorities for your country",
        "Record the village, municipality and country where the work will happen. Bring the "
        "proposed use, the owner's permission and a sketch to the local planning office. Ask "
        "which permits, registrations and public notices apply to this site.",
        "List the countries where the platform, project owner and intended contributors are "
        "based. Find the official business register and financial regulator for each market "
        "and ask local counsel to review the proposed funding method.",
        "Which country, local authority and funding method should the team investigate?",
        (_WORLD,),
    ),
}


def jurisdiction_card(code: str, role: str) -> Record:
    country = JURISDICTIONS[code]
    return {
        "title": country.title,
        "action": country.founder if role == "founder" else country.organizer,
        "question": country.question,
        "sources": [{"label": label, "url": url} for label, url in country.sources],
    }


def _topic(
    name: str,
    source: Source,
    *,
    organizer: str = "",
    founder: str = "",
    keywords: tuple[str, ...] = (),
) -> LegalTopic:
    base = TOPICS[name]
    return replace(
        base,
        organizer=organizer or base.organizer,
        founder=founder or base.founder,
        source_label=source[0],
        source_url=source[1],
        keywords=base.keywords + keywords,
    )


def topics_for(code: str) -> dict[str, LegalTopic]:
    country = JURISDICTIONS[code]
    topics = TOPICS.copy()
    topics["jurisdiction"] = replace(
        TOPICS["jurisdiction"],
        title="Map where the project will operate",
        source_label=country.sources[0][0],
        source_url=country.sources[0][1],
        keywords=TOPICS["jurisdiction"].keywords + ("site", "municipality", "planning"),
        founder=(
            "List where the platform is based, where each project operates and where residents "
            "will see its fundraising pages. Ask local counsel which activities, advertisements "
            "and partner permissions need review in each place."
        ),
    )
    if code in {"other", "undecided"}:
        topics["entity"] = _topic("entity", _WORLD)
        topics["privacy"] = _topic("privacy", _WORLD)
        topics["shares"] = _topic(
            "shares",
            _WORLD,
            organizer=(
                "Describe what a resident would own, how votes work and how the investment "
                "could lose value. Ask local counsel which entity can issue the shares and "
                "what disclosures and approvals the offer would need."
            ),
            founder=(
                "Sketch the steps from reading an offer to entering an order. Ask the local "
                "financial regulator or counsel which steps require permission, which partners "
                "could perform them and how to check their authorization."
            ),
        )
        topics["payments"] = _topic(
            "payments",
            _WORLD,
            founder=(
                "Draw each transfer from contributor to recipient, including fees, withdrawals "
                "and refunds. Ask local counsel which steps require a licensed provider. Get "
                "the provider's written acceptance of the proposed funds flow."
            ),
        )
        topics["donations"] = _topic(
            "donations",
            _WORLD,
            founder=(
                "Identify the recipient and publish what it will do if the appeal falls short. "
                "Ask the local charity authority about fundraising registration, fees and "
                "handling gifts. Confirm who can issue a receipt and what it may say."
            ),
        )
        return topics
    if code == "uk":
        topics["entity"] = _topic("entity", _UK_COMPANY)
        topics["privacy"] = _topic("privacy", _ICO, keywords=("ico",))
        topics["shares"] = _topic(
            "shares",
            _FCA,
            keywords=("fca", "promotion", "promotions"),
            organizer=(
                "Describe the share's voting, transfer and repayment rights and the risk of "
                "losing the investment. Take the terms and draft invitation to UK counsel to "
                "check which offer and financial promotion rules apply."
            ),
            founder=(
                "Have UK counsel review the platform's activities and who can communicate or "
                "approve each financial promotion. Check the proposed partner's exact FCA "
                "permissions for arranging investments before taking orders."
            ),
        )
        topics["payments"] = _topic(
            "payments",
            _UK_PAYMENTS,
            founder=(
                "Trace whether contributors' money ever enters an account controlled by the "
                "platform. Ask UK counsel which steps fall under payment services rules and "
                "have the provider confirm who can release or refund the money."
            ),
        )
        topics["donations"] = _topic(
            "donations",
            _UK_DONATIONS,
            founder=(
                "Agree the appeal wording, fees, recipient and shortfall policy with the "
                "charity's trustees. Use the fundraising guidance for the relevant UK nation "
                "and check eligibility before describing any Gift Aid treatment."
            ),
        )
        return topics

    if code == "france":
        topics["entity"] = _topic("entity", _FR_COMPANY)
        topics["scic"] = LegalTopic(
            title="Form the founding group for a French SCIC",
            organizer=(
                "Identify the regular beneficiaries, employees (or producers if the cooperative "
                "has no employees), and a third group of contributing members. Ask what each "
                "will contribute and who is willing to join. Bring this list to the founders."
            ),
            founder=(
                "Ask the organizer which member categories are represented, who can admit "
                "members and who will maintain the membership record. Review the proposed "
                "voting rules and any public fundraising route with French counsel."
            ),
            question="Which groups will join, and will all members vote in one assembly?",
            source_label="French cooperative law on SCIC member categories",
            source_url="https://www.legifrance.gouv.fr/loda/article_lc/LEGIARTI000045214234",
            keywords=("scic", "one member one vote", "voting colleges", "member categories"),
        )
    elif code == "germany":
        topics["entity"] = _topic("entity", _DE_BUSINESS, keywords=("gewerbeamt",))
        topics["donations"] = _topic(
            "donations",
            _DE_DONATIONS,
            keywords=("spende", "spenden"),
            founder=(
                "Ask the recipient to confirm its charitable purpose and whether it may "
                "issue German donation confirmations. Check its status with the tax adviser "
                "and official recipient register before describing any tax benefit."
            ),
        )
    elif code == "ireland":
        topics["entity"] = _topic("entity", _IE_COMPANY)
        topics["donations"] = _topic(
            "donations",
            _IE_DONATIONS,
            organizer=(
                "Name the recipient and publish the appeal's purpose, fees and shortfall plan. "
                "Ask whether the recipient is an approved body under Irish Revenue's Charitable "
                "Donation Scheme before mentioning tax relief."
            ),
            founder=(
                "Record which organization receives the gifts. Have it confirm with Irish "
                "Revenue whether it can claim relief on qualifying donations and what donor "
                "authorization it needs. Use its confirmed wording on the appeal page."
            ),
        )
    return topics

"""Questions to prepare with local counsel before a first EU village project."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LegalTopic:
    title: str
    organizer: str
    founder: str
    question: str
    source_label: str
    source_url: str
    keywords: tuple[str, ...]


TOPICS: dict[str, LegalTopic] = {
    "project_plan": LegalTopic(
        title="Prepare the project brief",
        organizer=(
            "Start a draft with the village, proposed site, what neighbors need and who would "
            "run the project. Describe one milestone and how you would pay for it. In the "
            "plan, distinguish confirmed site access and funding from permissions or money "
            "you still need. Review the public details before you publish."
        ),
        founder=(
            "Ask the project team for a short public description, a proposed site, the "
            "organization responsible for the work and its first milestone. Record which "
            "permissions and funding decisions still need review before an offer is prepared."
        ),
        question="Who should approve the first milestone, and what evidence would they need?",
        source_label="CitizenShares project creation form",
        source_url="/projects/new",
        keywords=(
            "create",
            "creating",
            "draft",
            "first steps",
            "get started",
            "getting started",
            "idea",
            "milestone",
            "new project",
            "project brief",
            "project plan",
            "proposal",
            "start",
            "start a project",
            "starting a project",
            "from scratch",
        ),
    ),
    "jurisdiction": LegalTopic(
        title="Choose the launch country",
        organizer=(
            "Write down where the project operates, where its owner is registered and where "
            "you plan to invite residents to contribute. Take that list to local counsel. "
            "Ask the municipality which permits the work needs before you publish a timeline."
        ),
        founder=(
            "Choose one country for the first pilot. France is a candidate in the solar "
            "example. Tell local counsel where CitizenShares would operate and advertise, "
            "which pages it would publish and who would take orders. Ask which activities "
            "need permission before launch."
        ),
        question="Which countries and activities should local counsel review first?",
        source_label="Your Europe guide to national registration and permits",
        source_url=(
            "https://europa.eu/youreurope/business/lifecycle/starting/"
            "registration-permits-licences/index_en.htm"
        ),
        keywords=(
            "jurisdiction",
            "country",
            "countries",
            "cross border",
            "france",
            "french",
            "permit",
            "permits",
            "licence",
            "license",
            "launch",
            "marketing",
        ),
    ),
    "entity": LegalTopic(
        title="Set up the legal entity",
        organizer=(
            "Identify the organization that will own the project and sign its contracts. "
            "Bring its governing documents, proof of access to the site and any member or "
            "board approvals. Ask who can sign a lease, raise funds and approve spending."
        ),
        founder=(
            "Write down who will own CitizenShares, how founders will make decisions and "
            "who can sign on its behalf. Ask local counsel and an accountant to compare "
            "legal forms, liability, registration costs and tax obligations before filing."
        ),
        question="Which document gives someone authority to sign for the organization?",
        source_label="Your Europe guide to business structures and registration",
        source_url="https://europa.eu/youreurope/business/lifecycle/starting/startups/index_en.htm",
        keywords=(
            "entity",
            "formation",
            "incorporation",
            "incorporate",
            "register",
            "registration",
            "company",
            "cooperative",
            "association",
            "governance",
            "board",
            "liability",
            "contract",
            "contracts",
            "lease",
            "ownership",
            "sign",
            "tax",
        ),
    ),
    "shares": LegalTopic(
        title="Prepare a share offer",
        organizer=(
            "Draft a page explaining what one share buys, who can vote, when dividends could "
            "be paid and whether a resident could sell. Explain how an investor could lose "
            "everything. Bring it to counsel and the proposed crowdfunding provider to check "
            "eligibility and prepare the key investment information sheet if required."
        ),
        founder=(
            "For the proposed EU share pilot, check the provider's authorized services and "
            "countries in ESMA's register. Agree who hosts the offer, gives residents the "
            "investment information sheet, checks investor knowledge, handles withdrawals "
            "and receives complaints. Have counsel review CitizenShares' publishing role."
        ),
        question="Who can accept investor orders, and which record proves who owns each share?",
        source_label="EU Crowdfunding Regulation, Articles 14 and 21–23 (PDF)",
        source_url=(
            "https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?from=EN&uri=CELEX%3A32020R1503"
        ),
        keywords=(
            "share",
            "shares",
            "equity",
            "offer",
            "securities",
            "stock",
            "investment",
            "subscription",
            "investor",
            "investors",
            "voting",
            "vote",
            "dividend",
            "dividends",
            "dilution",
            "disclosure",
            "kiis",
            "ecspr",
            "esma",
            "reflection",
            "orders",
        ),
    ),
    "donations": LegalTopic(
        title="Plan a donation appeal",
        organizer=(
            "Name the charity receiving the gifts, the work they will fund and what happens "
            "if the appeal falls short. Give donors the fees, refund terms and a contact. "
            "Ask a local tax adviser whether the charity can issue tax receipts before "
            "promising donors a deduction."
        ),
        founder=(
            "Give the appeal its own page and records, with gifts paid to the named charity's "
            "approved account. Keep donations out of the share register. For a French pilot, "
            "ask counsel whether the platform's role requires registration with ORIAS as a "
            "crowdfunding intermediary."
        ),
        question="Who receives a gift, and what has the charity promised if it misses the goal?",
        source_label="French consumer authority guidance on crowdfunding and donations",
        source_url=(
            "https://www.economie.gouv.fr/dgccrf/les-fiches-pratiques/"
            "financement-participatif-comment-est-il-encadre"
        ),
        keywords=(
            "donate",
            "donation",
            "donations",
            "donor",
            "donors",
            "gift",
            "gifts",
            "charity",
            "charitable",
            "fundraiser",
            "fundraising",
            "deduction",
            "receipt",
            "orias",
        ),
    ),
    "payments": LegalTopic(
        title="Trace payments and refunds",
        organizer=(
            "Draw the journey of one resident's payment. Name the recipient, the account "
            "holding the money, the fee and the person who can release or return it. Ask "
            "the provider to confirm the steps for a withdrawal or a missed funding target."
        ),
        founder=(
            "For investments, agree the funds flow with the crowdfunding partner and its "
            "licensed payment provider. Using Mollie for subscriptions would require "
            "written acceptance of that flow from both Mollie and the partner. Rehearse "
            "a refund and reconcile settlement with the issuer's allotment record."
        ),
        question="Who holds the money before closing, and who can send it back?",
        source_label="ESMA guidance on payment services for crowdfunding",
        source_url="https://www.esma.europa.eu/publications-data/questions-answers/802",
        keywords=(
            "pay",
            "payment",
            "payments",
            "refund",
            "refunds",
            "mollie",
            "checkout",
            "payout",
            "settlement",
            "withdrawal",
            "money",
            "escrow",
            "funds",
            "bank",
            "holds",
        ),
    ),
    "privacy": LegalTopic(
        title="Protect personal data",
        organizer=(
            "List the donor and investor details you need and why. Decide who can see names "
            "and holdings, how long to keep them and how a resident can request a correction. "
            "Use aggregate figures for public project updates."
        ),
        founder=(
            "Map which personal records the platform, project owner and providers each use. "
            "For each purpose, document the lawful basis, access and retention period. Name "
            "the contact who handles a privacy request and explain the process to residents "
            "before collecting their details."
        ),
        question="If a resident asks to see their data, who can locate it and respond?",
        source_label="European Data Protection Board guide to GDPR principles",
        source_url="https://www.edpb.europa.eu/sme/learn-the-basics/data-protection-basics_en",
        keywords=(
            "privacy",
            "gdpr",
            "data",
            "personal",
            "retention",
            "delete",
            "deletion",
            "access",
            "consent",
            "confidential",
            "identity",
            "correction",
            "controller",
            "processor",
        ),
    ),
}

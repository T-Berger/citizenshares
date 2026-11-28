# Offer terms and disclosures

**Purpose.** Let a resident understand what one ordinary share in the fictional Mill roof solar operating company buys and what could go wrong. This slice delivers a read-only offer.

**Dependencies.** Use the solar project identifier from [project discovery](01-project-discovery.md) and the investor journey in the [platform plan](../platform-plan.md). [Subscriptions and closing](03-subscriptions-and-closing.md) will use the published terms version.

## Read the example

With the local app running, open `/projects/mill-roof/offer`. The issuer, signatory and dates are fictional. The current JSON is at `/api/v1/projects/mill-roof/offer`. Version 1 is permanently identified by `/api/v1/projects/mill-roof/offer/versions/1`. Publish later revisions as new records so the original remains readable. [Version 1 record](../../src/citizienshares/offers/mill-roof/1.json)

The offer links to a printable specimen and risk disclosure. Both carry the offer reference, version and publication date. Open `/projects/mill-roof/offer/versions/1/specimen` or `/projects/mill-roof/offer/versions/1/risks` to read version 1 directly, including when a later edition is current. The fictional Village Funding Desk explains the proposed partner’s subscription and complaints roles.

## Resident user story

As a Feldheim resident, I can open Mill roof solar from its map pin or its entry under **Energetic Projects** and read the same fictional share offer. I can see which company I would own shares in, what four shares would cost me, and what would happen to my money if the project raised too little.

1. Select the solar pin and follow **Read the share offer** in the map popup. To take the directory route with a keyboard, use **Skip to project list**, find the **Mill roof solar** card and tab to its offer link. This route also works when the street map tiles are unavailable.
2. Find Mill Roof Solar Company as the issuer. Four ordinary voting shares at €25 each cost €100. The company would earn money from electricity sales, and roof problems could leave shareholders with a loss.
3. Read what happens at closing. Below €60,000, subscribers would get their money back. Between the minimum and the €100,000 target, the company would fit a smaller array and publish a revised budget.

## Tasks

- [x] **OFFER-01** Link one fictional offer to `mill-roof` in the project catalog. Each share costs €25. The minimum subscription is four shares (€100), the minimum raise is €60,000 and the target is €100,000.
- [x] **OFFER-02** Show the use of proceeds, fees, milestones and missed-target policy from the same record. A resident can see how a smaller raise would change the array and what happens below the minimum.
- [x] **OFFER-03** Describe voting, dividends, dilution, transfer restrictions and downside risk. A resident can read why electricity revenue might yield no dividend and how roof repairs could cause a loss.
- [x] **OFFER-04** Publish a dated, versioned specimen offer document and risk disclosure. Link both from the offer. Verify that publishing a revised disclosure leaves the earlier version available through its original reference.
- [x] **OFFER-05** Show who would host subscriptions and handle complaints in the proposed partner model. Verify that a reviewer can identify the fictional offer, sample documents and provider role without supplying payment details.

## Acceptance scenario

Open Mill roof solar from the list, read the terms and find the downside scenario. After a sample revision, open the original version by its reference and compare its disclosure with the current one. Apply the [EU launch brief](../eu-launch.md) when replacing examples with an actual offer.

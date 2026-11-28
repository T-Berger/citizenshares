# Community participation

A neighbor can suggest what a project should do, attend a meeting, volunteer or give the organizer feedback. A resident account is enough to contribute. Guests can read the public activities and discussions.

**Baseline and dependencies.** The village ideas board is public. Signed-in residents can publish and remove their own ideas, and maintain a private saved-project list. The project pages describe how residents could help. Organizers publish meetings, volunteer tasks and advisory polls from the local community desk. Residents participate on the project page. Attach each activity to the stable project ID from the [project catalog](01-project-discovery.md). Formal shareholder decisions belong in [shareholder reporting](06-shareholder-reporting.md). Optional gifts use the [charitable donations flow](08-charitable-donations.md).

## Tasks

- [x] **COMMUNITY-01** Let an organizer publish a village meeting. The public listing shows the local date, time zone, venue or joining instructions, accessibility information and a contact for questions.
- [x] **COMMUNITY-02** Support meeting updates. A changed time appears with a dated notice, and a cancelled meeting is clearly marked wherever it is listed.
- [x] **COMMUNITY-03** Publish a volunteer request with a named coordinator and number of places. A signed-out neighbor can read the task, date and remaining places.
- [x] **COMMUNITY-04** Let a neighbor claim or release one place. Repeating a claim consumes one place and the last place cannot be claimed twice.
- [x] **COMMUNITY-05** Run an advisory poll with one response per participating supporter regardless of donation amount. A closed poll shows aggregate counts and accepts no further responses.
- [x] **COMMUNITY-06** Publish the organizer’s dated response alongside the poll result. The shareholder voting record stays independent.
- [x] **COMMUNITY-07** Limit access to volunteer contact details to the volunteer and designated coordinator. An unrelated organizer cannot retrieve them. The volunteer can see when those details will be deleted.
- [x] **COMMUNITY-08** Show a separate donation link only when a project has a charitable appeal. A project with no appeal still offers its full investment and community participation flows.

**Acceptance scenario.** A neighbor offers to set out chairs for the solar meeting and answers its advisory poll. The organizer sees the offer of help. The public sees the poll totals, and the neighbor receives no shares or shareholder votes.

## Try the Saturday opening pilot

1. Sign in and publish a fictional village café through **Add a project**. On **Village ideas**, a resident can post a suggestion such as “Open on Saturday mornings” and choose **Add to a project profile** to attach it to that café. Follow **View project conversation** to open the suggestion. [Publish a resident project](../running-locally.md#publish-a-resident-project)
2. As the resident who published the project, open **Create a demand check** under the suggestion. Ask “Would you visit on Saturday mornings?”, set a target of 12 interested neighbors, choose a response deadline and time zone, and enter the date you expect to announce a decision.
3. Open the same project as another resident. Register your interest, reload the page to see your response, or withdraw it before the deadline. Each account contributes at most one to the total. Guests can see the question, dates and aggregate count. Each neighbor sees their own response when signed in.
4. Once the deadline passes, the total is final. As the organizer, choose whether to proceed, revise the proposal or pause. Publish your reason and next action. Anyone following the original suggestion can see the dated decision alongside the closing total.

A response is a nonbinding expression of interest. Removing the original idea also removes its project conversation, including the demand check and its decision.

**Acceptance scenario.** Eleven fictional residents have expressed interest in a Saturday café trial. One more resident responds twice and the count reaches 12. They withdraw before the deadline and the count returns to 11. After closing, another response leaves the total at 11. A signed-out neighbor follows the original idea and reads why the organizer chose to try a smaller market-day opening. The demand check can finish here, without a payment or a member ballot. [Trial roadmap](../platform-plan.md#village-crowdsourcing-pilot)

## Coordinate trial contributions

Open **Trial contributions** on a resident project. The resident who published the project can request time, equipment or materials. Give each request a target in a single unit, such as six hours of setup help, 20 folding chairs or three kilograms of coffee.

1. A signed-in neighbor opens the chair request and pledges 12 chairs. The public totals show 12 promised and eight more to find. The neighbor can later change their total or withdraw the outstanding part.
2. When five chairs arrive, the organizer finds that neighbor’s pledge and records five received. Seven chairs are still expected from that neighbor and eight still need a supplier. Enter the total received to date for that pledge. If three more chairs arrive later, enter eight. For a time request, record the hours actually worked.
3. If only five arrived and the neighbor can no longer bring the other seven, they can withdraw the remainder. The five delivered chairs stay in the count, and the project now needs offers for 15 more.

Guests can follow the totals. Each contributor can see their own pledge, and the project organizer can see the contributor list to record individual deliveries.

## Publish a trial report

On a resident project you organized, open **Trial report** and choose **Write trial report**. Enter the expected turnout, the number of people who came, the budget and actual costs in euros, and what neighbors can expect next. The turnout estimate is the organizer’s forecast. Use the attendance count from the trial for the actual figure.

For a fictional café morning, enter 24 expected visitors, 31 actual visitors, a €180 budget and €164.50 in costs. For the next step, enter “We’ll run another market-day opening and add a second coffee volunteer.” Choose **Publish report**. A signed-out neighbor can now see seven more visitors than expected, €15.50 under budget, and the plan for the next opening. The organizer can use **Edit trial report** to correct a figure or update the next step.

## Try the local community desk

Choose an illustrative project or a resident proposal for new activities. Documented third-party projects remain reference listings. Register the fictional coordinator `ExampleCoordinator` in My account first. Use a future date with the correct offset for the named time zone. Run the desk and server with the same `CITIZENSHARES_DATA_DIR`.

```sh
uv run citizenshares community meeting mill-roof --title "Solar open evening" --starts 2030-05-12T18:00+02:00 --zone Europe/Berlin --venue "Example village hall" --accessibility "Step-free entrance" --contact "Village information desk"
uv run citizenshares community volunteer mill-roof --task "Set out chairs" --starts 2030-05-12T17:00+02:00 --zone Europe/Berlin --coordinator ExampleCoordinator --places 2
uv run citizenshares community poll mill-roof --question "Which day works for the next meeting?" --option Friday --option Saturday
```

Open **Community support** on the Mill roof solar project page as a different fictional resident. Claim a place and answer the advisory poll. Only the designated coordinator and the volunteer see the private contact. The booking and contact expire seven days after the task starts. The next community request deletes expired records. Operators can also run `uv run citizenshares community purge-contacts` during maintenance.

Use the IDs printed by the desk to manage published activities. For example, `community reschedule mill-roof 1` accepts `--starts`, `--zone` and `--notice`. Use `community cancel mill-roof 1 --notice "Hall unavailable"` to cancel a meeting, `community close-poll mill-roof 1` to publish counts, and `community respond mill-roof 1 --response "We will meet on Saturday."` to publish the organizer’s dated response.

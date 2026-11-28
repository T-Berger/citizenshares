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

## Proposed demand check

Residents can already attach a suggestion to a resident project and the organizer can reply publicly. Build the first demand check on that conversation. A neighbor can take part with a resident account, before applying for membership or buying a share. [Village ideas](../../README.md#share-a-village-idea-or-try-an-investment)

- [ ] From the attached suggestion, let the project organizer publish one question, a target number of interested residents, a response deadline with time zone, and a date to expect a decision. Show these details and the aggregate count to guests.
- [ ] Let a signed-in resident express or withdraw interest until the deadline. Count each account once per question, including after a retry. Close responses at the deadline and preserve the closing total. Only the resident sees their own response status.
- [ ] Let the organizer publish a dated decision to proceed, revise or pause, with the reason and next action. Display it with the closing total on the project and make it reachable from the original idea. Reaching the target leaves the decision with the organizer.

**Acceptance scenario.** Eleven fictional residents have expressed interest in a Saturday café trial. One more resident responds twice and the count reaches 12. They withdraw before the deadline and the count returns to 11. After closing, another response leaves the total at 11. A signed-out neighbor follows the original idea and reads why the organizer chose to try a smaller market-day opening. The demand check can finish here, without a payment or a member ballot. [Later work on pledges, member decisions and reporting](../platform-plan.md#village-crowdsourcing-pilot)

## Try the local community desk

Choose an illustrative project or a resident proposal for new activities. Documented third-party projects remain reference listings. Register the fictional coordinator `ExampleCoordinator` in My account first. Use a future date with the correct offset for the named time zone. Run the desk and server with the same `CITIZENSHARES_DATA_DIR`.

```sh
uv run citizenshares community meeting mill-roof --title "Solar open evening" --starts 2030-05-12T18:00+02:00 --zone Europe/Berlin --venue "Example village hall" --accessibility "Step-free entrance" --contact "Village information desk"
uv run citizenshares community volunteer mill-roof --task "Set out chairs" --starts 2030-05-12T17:00+02:00 --zone Europe/Berlin --coordinator ExampleCoordinator --places 2
uv run citizenshares community poll mill-roof --question "Which day works for the next meeting?" --option Friday --option Saturday
```

Open **Community support** on the Mill roof solar project page as a different fictional resident. Claim a place and answer the advisory poll. Only the designated coordinator and the volunteer see the private contact. The booking and contact expire seven days after the task starts. The next community request deletes expired records. Operators can also run `uv run citizenshares community purge-contacts` during maintenance.

Use the IDs printed by the desk to manage published activities. For example, `community reschedule mill-roof 1` accepts `--starts`, `--zone` and `--notice`. Use `community cancel mill-roof 1 --notice "Hall unavailable"` to cancel a meeting, `community close-poll mill-roof 1` to publish counts, and `community respond mill-roof 1 --response "We will meet on Saturday."` to publish the organizer’s dated response.

# Community participation

A neighbor can attend a meeting, volunteer or give the organizer feedback before deciding whether to invest. On the project page, the investment offer comes first. Community supporters can participate without buying shares.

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

## Try the local community desk

Choose an illustrative project or a resident proposal for new activities. Documented third-party projects remain reference listings. Register the fictional coordinator `ExampleCoordinator` in My account first. Use a future date with the correct offset for the named time zone. Run the desk and server with the same `CITIZENSHARES_DATA_DIR`.

```sh
uv run citizenshares community meeting mill-roof --title "Solar open evening" --starts 2030-05-12T18:00+02:00 --zone Europe/Berlin --venue "Example village hall" --accessibility "Step-free entrance" --contact "Village information desk"
uv run citizenshares community volunteer mill-roof --task "Set out chairs" --starts 2030-05-12T17:00+02:00 --zone Europe/Berlin --coordinator ExampleCoordinator --places 2
uv run citizenshares community poll mill-roof --question "Which day works for the next meeting?" --option Friday --option Saturday
```

Open **Community support** on the Mill roof solar project page as a different fictional resident. Claim a place and answer the advisory poll. Only the designated coordinator and the volunteer see the private contact. The booking and contact expire seven days after the task starts. The next community request deletes expired records. Operators can also run `uv run citizenshares community purge-contacts` during maintenance.

Use the IDs printed by the desk to manage published activities. For example, `community reschedule mill-roof 1` accepts `--starts`, `--zone` and `--notice`. Use `community cancel mill-roof 1 --notice "Hall unavailable"` to cancel a meeting, `community close-poll mill-roof 1` to publish counts, and `community respond mill-roof 1 --response "We will meet on Saturday."` to publish the organizer’s dated response.

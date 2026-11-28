from test_cooperatives import HEADERS, ROOT, create_project, invitation, resident
from test_cooperatives import store as store


def test_statute_editions_review_authority_and_external_signature_reference() -> None:
    manager, adviser, outsider = resident("SolarChair"), resident("SolarAdviser"), resident("Other")
    project = create_project(manager)
    statutes = project + "/statutes"
    token = invitation(manager, project)
    assert adviser.post(ROOT + "/redeem", headers=HEADERS, json={"token": token}).status_code == 200
    assert manager.get(statutes).get_json() == {"versions": [], "reviewers": ["SolarAdviser"]}
    assert adviser.get(statutes).get_json() == {"versions": []}
    assert outsider.get(statutes).status_code == 404
    initial_text = "Each admitted member has one vote."
    draft = {
        "base_version": 0,
        "title": "Solar founding assembly",
        "body": initial_text,
        "reviewer": "SolarAdviser",
    }
    assert adviser.post(statutes, headers=HEADERS, json=draft).status_code == 403
    assert (
        manager.post(statutes, headers=HEADERS, json=draft | {"reviewer": "Other"}).status_code
        == 400
    )
    assert (
        manager.post(statutes, headers=HEADERS, json=draft | {"reviewer": "SolarChair"}).status_code
        == 400
    )
    assert manager.post(statutes, headers=HEADERS, json=draft).status_code == 201
    assert manager.post(statutes, headers=HEADERS, json=draft).status_code == 200
    one = statutes + "/1"
    assert adviser.get(one).get_json()["body"] == draft["body"]
    assert outsider.get(one).status_code == 404
    decision = {"decision": "returned", "note": "Clarify withdrawal."}
    signature = {"reference": "Restricted founding minutes, signed copy 2."}
    assert manager.post(one + "/review", headers=HEADERS, json=decision).status_code == 403
    assert manager.post(one + "/signature", headers=HEADERS, json=signature).status_code == 409
    assert adviser.post(one + "/review", headers=HEADERS, json=decision).status_code == 200
    assert adviser.post(one + "/review", headers=HEADERS, json=decision).status_code == 200
    updated = draft | {"body": initial_text + " Members may request withdrawal in writing."}
    assert manager.post(statutes, headers=HEADERS, json=updated).status_code == 409
    assert (
        manager.post(statutes, headers=HEADERS, json=updated | {"base_version": 1}).status_code
        == 201
    )
    two = statutes + "/2"
    approved = {"decision": "approved", "note": "Draft reviewed for the pilot meeting."}
    assert adviser.post(one + "/review", headers=HEADERS, json=approved).status_code == 409
    assert adviser.post(two + "/review", headers=HEADERS, json=approved).status_code == 200
    assert adviser.post(two + "/signature", headers=HEADERS, json=signature).status_code == 403
    assert manager.post(two + "/signature", headers=HEADERS, json=signature).status_code == 200
    assert manager.post(two + "/signature", headers=HEADERS, json=signature).status_code == 200
    changed = {"reference": "A different file"}
    assert manager.post(two + "/signature", headers=HEADERS, json=changed).status_code == 409
    assert adviser.get(one).get_json()["body"] == draft["body"]
    newest, old = adviser.get(statutes).get_json()["versions"]
    assert newest["decision"] == "approved" and newest["recorder"] == "SolarChair"
    assert newest["signature_ref"] == signature["reference"] and newest["reviewed_at"]
    assert old["decision"] == "returned" and old["digest"] != newest["digest"]

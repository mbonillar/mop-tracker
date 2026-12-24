"""HTTP-level smoke tests for the Flask app."""

from flask.testing import FlaskClient

SAMPLE_NOTE = """Submitted:
VRSPHI12 CHG020957517 03/12/26 Ready for TMO TR.
Passed:
Tech review for CHG020957517 - VRSPHI12 has been marked as Passed.
Failed:
N/A
"""


def test_dashboard_renders(client: FlaskClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert b"MOP Tracker" in response.data


def test_paste_note_creates_events(client: FlaskClient) -> None:
    response = client.post(
        "/reviews/paste", data={"note_date": "2026-03-12", "raw_text": SAMPLE_NOTE}
    )
    assert response.status_code == 200
    assert b"1 submitted" in response.data and b"1 passed" in response.data

    table = client.get("/reviews/table")
    assert b"CHG020957517" in table.data


def test_add_event_rejects_bad_chg(client: FlaskClient) -> None:
    response = client.post(
        "/reviews/add",
        data={"event_date": "2026-03-12", "event_type": "passed", "chg": "NOTACHG"},
    )
    assert b"invalid" in response.data.lower()


def test_add_and_list_correction(client: FlaskClient) -> None:
    response = client.post(
        "/corrections/add",
        data={
            "chg": "CHG000000123",
            "hostname": "HOSTXX01",
            "correction_date": "2026-03-12",
            "category": "Technical",
            "fault_summary": "Missed disabled ports",
        },
    )
    assert response.status_code == 200
    assert b"CHG000000123" in response.data


def test_chart_endpoints_return_png(client: FlaskClient) -> None:
    client.post(
        "/reviews/paste", data={"note_date": "2026-03-12", "raw_text": SAMPLE_NOTE}
    )
    for name in ("pass-rate", "pass-fail", "fpy", "categories"):
        response = client.get(f"/charts/{name}.png?period=week")
        assert response.status_code == 200
        assert response.data[:8] == b"\x89PNG\r\n\x1a\n"


def test_unknown_chart_404s(client: FlaskClient) -> None:
    assert client.get("/charts/nope.png").status_code == 404
    assert client.get("/charts/nope").status_code == 404


def test_csv_upload_imports_events(client: FlaskClient) -> None:
    import io

    csv_bytes = b"event_date,event_type,chg,hostname\n2026-03-12,passed,CHG000000777,HOSTZZ01\n"
    response = client.post(
        "/reviews/csv",
        data={"csv_file": (io.BytesIO(csv_bytes), "events.csv")},
        content_type="multipart/form-data",
    )
    assert b"1 event(s) added" in response.data
    assert b"CHG000000777" in client.get("/reviews/table").data


def test_csv_upload_rejects_bad_file_with_row_errors(client: FlaskClient) -> None:
    import io

    csv_bytes = b"event_date,event_type,chg\nbad-date,passed,CHG000000001\n"
    response = client.post(
        "/reviews/csv",
        data={"csv_file": (io.BytesIO(csv_bytes), "events.csv")},
        content_type="multipart/form-data",
    )
    assert b"nothing was imported" in response.data
    assert b"Row 2" in response.data


def test_csv_template_downloads(client: FlaskClient) -> None:
    response = client.get("/reviews/csv-template")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert b"event_date,event_type,chg" in response.data


def test_chart_page_renders_large_image(client: FlaskClient) -> None:
    response = client.get("/charts/pass-rate?period=month")
    assert response.status_code == 200
    assert b"size=large" in response.data
    assert b"Tech Review Pass Rate" in response.data


def test_large_png_is_bigger_than_normal(client: FlaskClient) -> None:
    client.post(
        "/reviews/paste", data={"note_date": "2026-03-12", "raw_text": SAMPLE_NOTE}
    )
    normal = client.get("/charts/pass-fail.png?period=week").data
    large = client.get("/charts/pass-fail.png?period=week&size=large").data
    assert len(large) > len(normal)

from datetime import datetime, timezone
from io import BytesIO
from zipfile import ZipFile
from xml.etree import ElementTree as ET

import pytest
from app.api import audit
from test_auth import accounts

pytestmark = pytest.mark.integration
today = datetime.now(timezone.utc).date()
path = f"/api/audit/export.xlsx?start={today}&end={today}"


def test_excel_scope_controls_and_quota(accounts, monkeypatch):
    client, signup = accounts
    _, owner = signup()
    _, other = signup()
    assert client.get(path).status_code == 401
    foreign = client.get("/api/audit/logs",headers=other).json()[0]
    sample = "test@example.org"
    client.post("/api/privacy/analyze", headers=owner, json={"text":sample})
    entries = client.get("/api/audit/logs", headers=owner).json()
    monkeypatch.setattr(audit, "EXPORT_ROWS", 2)
    response = client.get(path,headers=owner)
    assert response.status_code == 200 and response.headers["cache-control"]=="no-store"
    assert response.headers["x-next-before"] == str(entries[1]["sequence"])
    with ZipFile(BytesIO(response.content)) as book:
        strings = book.read("xl/sharedStrings.xml").decode()
        sheet = ET.fromstring(book.read("xl/worksheets/sheet1.xml"))
        assert len(sheet.findall(".//{*}row")) == 3
        assert not sheet.findall(".//{*}f")
        assert all(x in strings for x in ["Outcome","Date and time (UTC)","Privacy personal","Detected",entries[0]["id"]])
        assert all(x not in strings for x in [foreign["id"],sample,entries[0]["owner_id"]])
    second = client.get(path+"&before="+response.headers["x-next-before"],headers=owner)
    assert second.status_code == 200 and "x-next-before" not in second.headers
    assert client.get(path,headers=owner).status_code == 200
    limited = client.get(path,headers=owner)
    assert limited.status_code == 429 and 1 <= int(limited.headers["retry-after"]) <= 60
    assert client.get(path,headers=other).status_code == 200
    assert client.get("/api/audit/logs",headers=owner).json()[0]["kind"]=="audit_export_generated"


def test_excel_date_boundaries(accounts):
    client, signup = accounts
    _, owner = signup()
    assert client.get(path+"&owner_id=other",headers=owner).status_code == 400
    base = "/api/audit/export.xlsx?start=2000-01-01&end="
    assert client.get(base+"2000-02-01",headers=owner).status_code == 422
    assert client.get(base+"2000-01-31",headers=owner).status_code == 404


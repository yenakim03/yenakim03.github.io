"""Build a static archive using only anonymously readable Drive metadata."""
import json
import os
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

SEOUL = ZoneInfo("Asia/Seoul")
FOLDER = "application/vnd.google-apps.folder"


def children(parent):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", parent):
        raise ValueError("Expected a Drive folder ID")
    query = dict(q=f"'{parent}' in parents and trashed=false",
                 fields="nextPageToken,incompleteSearch,files(id,name,mimeType,createdTime,modifiedTime)",
                 pageSize=1000)
    while True:
        url = "https://www.googleapis.com/drive/v3/files?" + urlencode(query)
        request = Request(url, headers={"X-Goog-Api-Key": os.environ["DRIVE_API_KEY"]})
        with urlopen(request, timeout=30) as response:
            page = json.load(response)
        if page.get("incompleteSearch"):
            raise RuntimeError("Incomplete Drive search")
        yield from page["files"]
        if not page.get("nextPageToken"):
            return
        query["pageToken"] = page["nextPageToken"]


def collect(root, listing=children):
    folders = list(listing(root))
    notes, studies = {}, []

    def section(name):
        matches = [f["id"] for f in folders if f["mimeType"] == FOLDER and f["name"] == name]
        if len(matches) != 1:
            raise ValueError(f"Expected one readable {name} folder")
        return matches[0]

    def entry(file):
        created = datetime.fromisoformat(file["createdTime"].replace("Z", "+00:00"))
        modified = datetime.fromisoformat(file.get("modifiedTime", file["createdTime"]).replace("Z", "+00:00"))
        return dict(id=file["id"], uploaded=created.astimezone(SEOUL).date().isoformat(),
                    updated=max(created, modified).astimezone(SEOUL).isoformat())

    def pdf(file):
        return file["mimeType"] == "application/pdf" and file["name"].lower().endswith(".pdf")

    def daily(folder, year=None):
        for f in listing(folder):
            if year is None and f["mimeType"] == FOLDER and re.fullmatch("[0-9]{4}", f["name"]):
                daily(f["id"], f["name"])
            elif f["mimeType"] == "application/pdf":
                match = re.fullmatch(
                    r"([0-9]{4}-[0-9]{2}-[0-9]{2})\s+Note(?:\.pdf)?",
                    f["name"].strip(), re.I)
                if not match:
                    print("Skipped a PDF with an invalid daily filename", file=sys.stderr)
                    continue
                day = date.fromisoformat(match[1])
                if day.year < 2027 or (year and str(day.year) != year):
                    raise ValueError(f"Unexpected year for {day}")
                key = day.isoformat()
                if key in notes:
                    raise ValueError(f"Duplicate daily note for {key}")
                notes[key] = entry(f)

    daily(section("Daily Notes"))
    def selected(folder, path):
        for f in listing(folder):
            if f["mimeType"] == FOLDER:
                selected(f["id"], path + [f["name"]])
            elif pdf(f) and path:
                studies.append(dict(**entry(f), subject=path[0], categories=path[1:],
                                    title=f["name"][:-4]))

    selected(section("Selected Notes"), [])
    studies.sort(key=lambda s: (s["subject"], s["categories"], s["title"], s["id"]))
    return notes, studies


def build(template, notes, studies):
    for name, empty, data in [("notes", "{}", notes), ("studies", "[]", studies)]:
        marker = f"const {name} = {empty}"
        if template.count(marker) != 1:
            raise ValueError("Unexpected archive template")
        safe = json.dumps(data).replace("<", r"\u003c")
        template = template.replace(marker, f"const {name} = {safe}")
    return template


if __name__ == "__main__":
    folder = os.getenv("DRIVE_FOLDER_ID")
    if not folder and Path(".env").is_file():
        folder = next((line.split("=", 1)[1].strip() for line in Path(".env").read_text().splitlines()
                       if line.startswith("DRIVE_FOLDER_ID=")), None)
    if not folder or not os.getenv("DRIVE_API_KEY"):
        sys.exit("Missing " + ("DRIVE_FOLDER_ID" if not folder else "DRIVE_API_KEY"))
    notes, studies = collect(folder)
    print(f"Drive folders verified. Daily Notes: {len(notes)}, Selected Notes: {len(studies)}")
    html = build(Path("index.html").read_text(), notes, studies)
    for directory in ("", "daily", "selected"):
        target = Path("_site") / directory
        target.mkdir(parents=True, exist_ok=True)
        (target / "index.html").write_text(html)

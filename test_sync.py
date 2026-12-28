import unittest
from pathlib import Path
from sync import build, collect, FOLDER


def folder(name):
    return dict(id=name, name=name, mimeType=FOLDER)


def pdf(name):
    return dict(id="file123", name=name, mimeType="application/pdf",
                createdTime="2027-01-03T16:00:00Z")


def sample():
    return {"root": [folder("Daily Notes"), folder("Selected Notes")],
            "Daily Notes": [folder("2027")],
            "2027": [pdf("2027-01-01 Note.PDF")],
            "Selected Notes": [folder("Topology")],
            "Topology": [dict(pdf("Compactness.pdf"), id="topic456")]}


class TestArchive(unittest.TestCase):
    def test_dates(self):
        notes, selected = collect("root", sample().__getitem__)
        self.assertEqual(notes["2027-01-01"]["uploaded"], "2027-01-04")
        self.assertEqual(selected[0]["subject"], "Topology")
        self.assertEqual(selected[0]["title"], "Compactness")

    def test_revision(self):
        data = sample()
        data["2027"][0]["modifiedTime"] = "2027-01-08T16:00:00Z"
        notes, _ = collect("root", data.__getitem__)
        self.assertEqual(notes["2027-01-01"]["updated"], "2027-01-09T01:00:00+09:00")
        self.assertEqual(notes["2027-01-01"]["uploaded"], "2027-01-04")

    def test_conflicts(self):
        for name in ["2027-01-01 Note.pdf", "2027-02-29 Note.pdf", "2028-01-01 Note.pdf"]:
            data = sample()
            data["2027"].append(pdf(name))
            with self.assertRaises(ValueError):
                collect("root", data.__getitem__)

    def test_export_name(self):
        data = sample()
        data["2027"] = [pdf("2027-01-01 Note"), pdf("2027-01-01 Private.pdf")]
        self.assertIn("2027-01-01", collect("root", data.__getitem__)[0])

    def test_categories(self):
        data = sample()
        data["Topology"].extend([folder("General"), folder("Empty")])
        data["Empty"] = []
        data["General"] = [folder("Spaces")]
        data["Spaces"] = [pdf("Metric spaces.PDF")]
        _, items = collect("root", data.__getitem__)
        self.assertEqual([s["categories"] for s in items], [[], ["General", "Spaces"]])
        self.assertEqual(items[1]["title"], "Metric spaces")

    def test_escape(self):
        data = sample()
        data["Topology"] = [pdf("</script>.pdf")]
        html = build(Path("index.html").read_text(), *collect("root", data.__getitem__))
        self.assertEqual(html.count("</script>"), 1)

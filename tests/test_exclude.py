"""`kicadverify exclude`: a requirement that does not apply, recorded with its reason."""
import yaml

from kicadverify import cli, config


def test_exclude_appends_to_the_template_and_keeps_comments(tmp_path):
    (tmp_path / "b.kicad_pro").write_text("{}")
    config.init_project(tmp_path)
    f = tmp_path / "verification" / "pcb" / "requirements.yaml"
    before = f.read_text()
    assert cli.main(["exclude", "ISO-SEP-001", "--reason", "No hazardous voltage: 5 V USB only", "--by", "Migue",
                     "--path", str(tmp_path)]) == 0
    assert cli.main(["exclude", "PCB-KEEPOUT-001", "--reason", "No enclosure", "--by", "Migue",
                     "--path", str(tmp_path)]) == 0
    text = f.read_text()
    assert "# - {id: ISO-SEP-001" in text and len(text) > len(before)
    got = yaml.safe_load(text)["disable"]
    assert [d["id"] for d in got] == ["ISO-SEP-001", "PCB-KEEPOUT-001"] and got[0]["by"] == "Migue"
    proj = config.load_project(tmp_path)
    assert {"ISO-SEP-001", "PCB-KEEPOUT-001", "PCB-HOLE-001"} <= proj["disabled"]  # HOLE: nothing declared
    assert cli.main(["exclude", "ISO-SEP-001", "--reason", "x", "--by", "y", "--path", str(tmp_path)]) == 2
    assert cli.main(["exclude", "NOPE-001", "--reason", "x", "--by", "y", "--path", str(tmp_path)]) == 2

"""Seeded defects: the operators that plant one defect in any KiCad board's text."""
PCB = """(kicad_pcb (version 20240108) (generator "pcbnew")
\t(net 0 "")
\t(net 1 "A")
\t(net 2 "B")
\t(footprint "R:R_0603" (layer "F.Cu") (at 10 10)
\t\t(property "Reference" "R1") (property "Value" "10k")
\t\t(attr smd)
\t\t(pad "1" smd roundrect (at -0.8 0) (size 0.8 0.9) (layers "F.Cu" "F.Mask") (net 1 "A"))
\t\t(pad "2" smd roundrect (at 0.8 0) (size 0.8 0.9) (layers "F.Cu" "F.Mask") (net 2 "B")))
\t(footprint "R:R_0603" (layer "F.Cu") (at 20 10 90)
\t\t(property "Reference" "C1") (property "Value" "100n")
\t\t(attr smd)
\t\t(pad "1" smd roundrect (at -0.8 0) (size 0.8 0.9) (layers "F.Cu" "F.Mask") (net 2 "B"))
\t\t(pad "2" smd roundrect (at 0.8 0) (size 0.8 0.9) (layers "F.Cu" "F.Mask") (net 1 "A")))
\t(footprint "J:Header" (layer "F.Cu") (at 30 10)
\t\t(property "Reference" "J1") (property "Value" "Conn")
\t\t(attr through_hole)
\t\t(pad "1" thru_hole circle (at 0 0) (size 1.7 1.7) (drill 1) (layers "*.Cu") (net 1 "A")))
\t(gr_line (start 0 0) (end 50 0) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts"))
\t(gr_line (start 50 0) (end 50 30) (stroke (width 0.1) (type solid)) (layer "Edge.Cuts"))
\t(segment (start 10.8 10) (end 19.2 10) (width 0.25) (layer "F.Cu") (net 2))
\t(via (at 15 12) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 1))
)
"""


def test_every_seeded_operator_applies_to_a_small_board_and_changes_what_it_says():
    from kicadverify import seeding
    from kicadverify.sexp import parse
    for name in seeding.OPERATORS:
        got = seeding.apply(name, PCB)
        assert got, name
        text, what, names = got
        assert text != PCB and what, name
        parse(text)  # still one balanced s-expression
    assert "(width 0.05)" in seeding.apply("track_too_thin", PCB)[0]
    assert "(drill 0.08)" in seeding.apply("via_drill_tiny", PCB)[0]
    assert "(drill 7)" in seeding.apply("pth_drill_huge", PCB)[0]
    swapped = seeding.apply("pad_nets_swapped", PCB)[0]
    assert swapped.count('(net 2 "B"))') == PCB.count('(net 2 "B"))')  # moved, none lost
    assert swapped.count('(net 1 "A"))') == PCB.count('(net 1 "A"))')
    gone = seeding.apply("footprint_removed", PCB)
    assert f'"Reference" "{gone[2][0]}"' not in gone[0]
    moved = seeding.apply("footprint_off_board", PCB)[0]
    assert "(at 310 10)" in moved or "(at 320 10 90)" in moved
    assert "dnp" in seeding.apply("dnp_on_pcb_only", PCB)[0]
    assert seeding.apply("outline_gap", PCB)[0].count("Edge.Cuts") == 1


def test_seeded_operators_skip_a_board_without_a_target():
    from kicadverify import seeding
    bare = '(kicad_pcb (version 20240108)\n\t(net 0 "")\n)\n'
    assert all(seeding.apply(n, bare) is None for n in seeding.OPERATORS)


def test_a_track_takes_the_net_number_alone_on_a_kicad_8_board():
    from kicadverify import seeding
    assert seeding._segment_net('(net 3 "GND")') == "(net 3)"
    assert seeding._segment_net('(net "GND")') == '(net "GND")'
    text = seeding.apply("short_across_part", PCB)[0]
    assert '(layer "F.Cu") (net 1))' in text or '(layer "F.Cu") (net 2))' in text

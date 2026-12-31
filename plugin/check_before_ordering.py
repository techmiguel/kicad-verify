"""KiCad runs this when the "Check before ordering" button is pressed (see kicadverify/kicad_plugin.py)."""
import sys

from kicadverify.kicad_plugin import main

sys.exit(main())

#!/usr/bin/env python3
"""Pet etwas sagen lassen:  pet-say "Download fertig"   |   pet-say -w "Build kaputt!"  (-w = wichtig, Pet guckt hervor)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pet_spool import sag  # noqa: E402

args = sys.argv[1:]
wichtig = "-w" in args
text = " ".join(a for a in args if a != "-w")
if not text:
    print(__doc__)
    sys.exit(1)
sys.exit(0 if sag(text, wichtig, "cli") else 2)

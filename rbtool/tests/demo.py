"""Lance l'interface sur la bibliothèque de démonstration :
python3 tests/demo.py   (rien ne touche une vraie bibliothèque)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fixtures import build_scenario
e = build_scenario()
print("bibliothèque simulée :", e.root)
from rbt import server
server.serve(int(os.environ.get("PORT", "8765")), open_browser="--sans-navigateur" not in sys.argv)

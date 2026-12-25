"""Community Cloud entry point. The adjacent requirements install only the UI."""

from pathlib import Path
import os
import sys
import streamlit as st

root = str(Path(__file__).resolve().parents[1])
if root not in sys.path:
    sys.path.insert(0, root)

for name in ("ORBIT_API_URL", "ORBIT_API_TOKEN"):
    if not os.getenv(name):
        try:
            os.environ[name] = st.secrets[name]
        except (FileNotFoundError, KeyError):
            st.error("Configure ORBIT_API_URL and ORBIT_API_TOKEN in the app's secret settings.")
            st.stop()

from app import main

main()

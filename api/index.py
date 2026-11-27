"""
Vercel serverless entrypoint for the Amazon Products Analytics Dashboard.

Adds the project root to sys.path and exports the Flask `app` instance from app.py.
"""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app import app  # noqa: E402, F401

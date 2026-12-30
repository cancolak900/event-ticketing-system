#!/usr/bin/env python3
"""Saves the OpenAPI documents of a running system in docs/openapi: scripts/export_openapi.py [URL]"""
import json
import sys
import urllib.request
from pathlib import Path

base = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000").rstrip("/")
target = Path(__file__).parent.parent / "docs" / "openapi"
for service in ("catalog", "booking", "notification"):
    with urllib.request.urlopen(f"{base}/api/v1/{service}/openapi.json", timeout=10) as response:
        document = json.load(response)
    (target / f"{service}.v1.json").write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n")
    print(f"{service}.v1.json  {len(document['paths'])} paths")

#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
exec python -m streamlit run app.py --server.address=127.0.0.1 --server.enableXsrfProtection=true --server.enableCORS=true --browser.gatherUsageStats=false

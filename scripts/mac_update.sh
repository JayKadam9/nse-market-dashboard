#!/bin/zsh
# Mac fallback: fetch NSE data from your own internet connection and push it to GitHub.
# The push triggers the GitHub workflow, which rebuilds and publishes the dashboard URL.
# Use this only if the GitHub workflow cannot reach NSE (NSE sometimes blocks cloud servers).
set -e
export PATH="$HOME/miniconda3/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
cd "$(dirname "$0")/.."
echo "=== $(date) ==="
git pull --rebase --quiet
cd scripts
python3 fetch_history.py
python3 analyze.py
cd ..
git add data
if git diff --cached --quiet; then
  echo "No new data."
else
  git commit -m "Data update $(date +%F) (Mac)" --quiet
  git push --quiet
  echo "Pushed. GitHub will publish the dashboard in about 2 minutes."
fi

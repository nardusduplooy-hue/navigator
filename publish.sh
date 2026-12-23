#!/bin/bash
# Daily publish for the Cotrugli Navigator briefing (added 22 Dec 2026).
# Run AFTER the test-send looks good:   bash publish.sh 2026-12-24
# Copies the new files from Downloads, saves the eX archive file, commits and pushes.
set -e
cd ~/Documents/navigator

DATE="$1"
MSG="$2"
if [[ ! "$DATE" =~ ^2[0-9]{3}-[0-9]{2}-[0-9]{2}$ ]]; then
  echo "Please give the date, like this:  bash publish.sh 2026-12-24"
  exit 1
fi
[ -z "$MSG" ] && MSG="$DATE: daily briefing"
for f in daily_briefing.py jarvis_content.py; do
  [ -f ~/Downloads/$f ] || { echo "Missing ~/Downloads/$f - nothing was changed."; exit 1; }
done

echo "Publishing the briefing for $(venv/bin/python -c "import datetime;print(datetime.date.fromisoformat('$DATE').strftime('%A %-d %B %Y'))")"
cp ~/Downloads/daily_briefing.py ~/Downloads/jarvis_content.py .
venv/bin/python daily_briefing.py --date "$DATE" --archive
git add daily_briefing.py jarvis_content.py briefings publish.sh
git commit -m "$MSG"
git push
echo
echo "=== CHECK ==="
git show --stat HEAD | tail -1
git log --oneline -2

#!/bin/bash
# ONE-TIME setup for BME406 Class Forms (runs as duke.bme406@gmail.com). Written 2026-12-17.
#   bash setup.sh "<Turnstile site key>"
#   1. writes the Turnstile site key into src/Code.gs
#   2. creates the standalone Apps Script project (in a temp folder, then writes .clasp.json here with rootDir src)
#   3. pushes src/ and creates the web app deployment (.deployment_id)
#   4. writes the /exec URL into SYL_FORMS_GATE_URL in ../../scripts/sync_syllabus.py
# Safe to rerun: an existing .clasp.json or .deployment_id is reused, nothing is created twice.
set -e
CLASP_ACCOUNT="duke.bme406@gmail.com"                  # account that runs this project
USER_HOME="$(eval echo "~$(id -un)")"                  # real home folder, even if HOME was already overridden
export HOME="$USER_HOME/.clasp-${CLASP_ACCOUNT%%@*}"   # ~/.clasp-duke.bme406
mkdir -p "$HOME"
cd "$(dirname "$0")"
SYNC="$(cd ../.. && pwd)/scripts/sync_syllabus.py"     # syllabus build script that shows the Forms button
SITE_KEY="$1"

c() { # clasp 2.x only, clasp 3 renamed the deploy commands
  if command -v clasp >/dev/null 2>&1 && clasp --version 2>/dev/null | grep -q '^2\.'; then clasp "$@"; else npx --yes @google/clasp@2.4.2 "$@"; fi
}
count() { ls src/*.js src/*.gs src/*.html src/appsscript.json 2>/dev/null | wc -l | tr -d " "; }

S="$(c login --status 2>&1 || true)"
echo "Should be logged in as: $CLASP_ACCOUNT"; echo "Currently: $S"
[[ "$S" == *"$CLASP_ACCOUNT"* ]] || { echo "Wrong clasp account. Run: bash webapp-deploy.sh login   Nothing done."; exit 1; }
[ -f "$SYNC" ] || { echo "Missing $SYNC. Nothing done."; exit 1; }

echo "== 1. Turnstile site key"
if [ -n "$SITE_KEY" ]; then
  sed -i '' "s|TURNSTILE_SITE_KEY: '[^']*'|TURNSTILE_SITE_KEY: '$SITE_KEY'|" src/Code.gs
  grep -q "TURNSTILE_SITE_KEY: '$SITE_KEY'" src/Code.gs || { echo "Site key not written in src/Code.gs. Nothing pushed."; exit 1; }
  echo "   written"
elif grep -q "TURNSTILE_SITE_KEY: ''" src/Code.gs; then
  echo "No site key. Run: bash setup.sh \"<Turnstile site key>\"   Nothing done."; exit 1
else
  echo "   already set"
fi

if [ ! -s .clasp.json ]; then
  echo "== 2. creating the BME406 Class Forms project"
  TMP="$(mktemp -d)"
  (cd "$TMP" && c create --type standalone --title "BME406 Class Forms")
  SID="$(sed -n 's/.*"scriptId" *: *"\([^"]*\)".*/\1/p' "$TMP/.clasp.json")"
  [ -n "$SID" ] || { echo "Could not read the new script id from $TMP/.clasp.json"; exit 1; }
  printf '{\n  "scriptId": "%s",\n  "rootDir": "src",\n  "scriptExtensions": [".js", ".gs"],\n  "htmlExtensions": [".html"],\n  "jsonExtensions": [".json"],\n  "skipSubdirectories": true\n}\n' "$SID" > .clasp.json
  echo "   script id $SID"
else
  echo "== 2. project already exists: $(sed -n 's/.*"scriptId" *: *"\([^"]*\)".*/\1/p' .clasp.json)"
fi
SID="$(sed -n 's/.*"scriptId" *: *"\([^"]*\)".*/\1/p' .clasp.json)"

echo "== 3. push and deploy"
c push -f; count > .min_files
if [ ! -s .deployment_id ]; then
  OUT="$(c deploy -d "BME406 Class Forms web app")"; echo "$OUT"
  DEPLOY_ID="$(echo "$OUT" | grep -o 'AKfy[A-Za-z0-9_-]*' | head -1)"
  [ -n "$DEPLOY_ID" ] || { echo "Could not read the deployment id from clasp. Run: clasp deployments"; exit 1; }
  echo "$DEPLOY_ID" > .deployment_id
else
  DEPLOY_ID="$(tr -d '[:space:]' < .deployment_id)"
  c deploy -i "$DEPLOY_ID" -d "BME406 Class Forms web app"
fi
URL="https://script.google.com/macros/s/$DEPLOY_ID/exec"
echo "   web app $URL"

echo "== 4. writing the URL into sync_syllabus.py"
sed -i '' "s|^SYL_FORMS_GATE_URL  = \"[^\"]*\"|SYL_FORMS_GATE_URL  = \"$URL\"|" "$SYNC"
grep -q "$URL" "$SYNC" || { echo "URL not written in $SYNC. Set SYL_FORMS_GATE_URL to $URL by hand."; exit 1; }
echo "   done"

echo
echo "== ALL DONE. Last steps in https://script.google.com/home/projects/$SID/edit (signed in as $CLASP_ACCOUNT):"
echo "   1. Project Settings > Script Properties: add TURNSTILE_SECRET = the Turnstile secret key"
echo "   2. file Code.gs, run lockAllForms, click Authorize (sets every form to require Google sign-in)"
echo "   Then push the syllabus site so the Forms button appears."

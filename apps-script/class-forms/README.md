# BME406 Class Forms web app (clasp, runs as duke.bme406@gmail.com)

The syllabus site's Forms button opens this page. Google sign-in is required to open it (deployed for "Anyone with Google account"), then a Cloudflare Turnstile check, then it lists the open Google Forms in the Class Forms folder, live. src/ is the only live copy. Never edit it in the browser editor.

This folder is not published to the site (build.yml excludes apps-script/).

| What | Value |
|---|---|
| Login | duke.bme406@gmail.com, clasp HOME `~/.clasp-duke.bme406` (set by the scripts) |
| Script ID | in `.clasp.json` after setup |
| Deployment | in `.deployment_id` after setup; the /exec URL never changes |
| Forms folder | `1R2t_FdmPEq5ZrHfqY4uT3I3x7OmTs3C0` (CONFIG in src/Code.gs) |
| Turnstile | site key in CONFIG; secret key in Script Property `TURNSTILE_SECRET` |

## First time

1. Get the Turnstile keys (free, no domain needed): sign in at https://dash.cloudflare.com, click Turnstile in the left sidebar (or search "Turnstile" at the top), then Add widget. Name it "BME406 Class Forms", add the hostname `googleusercontent.com`, leave the mode on Managed, and click Create. The next screen shows the Site Key (used in step 3) and the Secret Key (used in step 4). Both stay available later under Turnstile > the widget > Settings.
2. Apps Script API on for duke.bme406 at https://script.google.com/home/usersettings.
3. `cd "<this folder>" && bash setup.sh "<site key>"`. It creates the project, pushes, deploys, and writes the /exec URL into SYL_FORMS_GATE_URL in scripts/sync_syllabus.py. If clasp is not logged in as duke.bme406, run `./webapp-deploy.sh login` first.
4. In the editor link setup.sh prints: Script Properties > `TURNSTILE_SECRET`; then run `lockAllForms` in Code.gs and authorize.
5. Push the syllabus site.

## Every update

`cd "<this folder>" && ./webapp-deploy.sh "short note"`

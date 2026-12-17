/**
 * BME406 Class Forms (Apps Script web app)
 *
 * The syllabus site's "Forms" button opens this page. Deploy it with
 * "Who has access: Anyone with Google account", so Google makes every visitor
 * sign in first. The page then shows a Cloudflare Turnstile human check, and
 * only after the check passes (verified here on the server) does it list the
 * Google Forms in the Class Forms folder, live, with links to fill them in.
 *
 * Setup: see the README in this folder.
 */

// ============================ CONFIG ==============================
const CONFIG = {
  FORMS_FOLDER_ID: '1R2t_FdmPEq5ZrHfqY4uT3I3x7OmTs3C0',                       // "Class Forms (Public)" Drive folder
  PAGE_TITLE: 'BME 406 Class Forms',                                            // browser tab and page heading
  TURNSTILE_SITE_KEY: '0x4AAAAAAG0JT4jLe0PxhoDj',                                                        // Cloudflare Turnstile site key (public)
  TURNSTILE_SECRET_PROP: 'TURNSTILE_SECRET',                                     // Script Property that holds the Turnstile secret key
  TURNSTILE_VERIFY_URL: 'https://challenges.cloudflare.com/turnstile/v0/siteverify',
  ONLY_OPEN_FORMS: true,                                                         // list only forms that are accepting responses
  REQUIRE_SIGNIN_ON_FORMS: true,                                                 // set each listed form to collect verified emails, so responding needs a Google sign-in
  FORM_URL_FALLBACK: 'https://docs.google.com/forms/d/%s/viewform',              // used if a form's published URL cannot be read
};

// ============================ WEB APP =============================

function doGet(e) {
  Logger.log('doGet: page requested');                                         // debug
  const t = HtmlService.createTemplateFromFile('Index');
  t.title = CONFIG.PAGE_TITLE;
  t.siteKey = CONFIG.TURNSTILE_SITE_KEY;
  if (!CONFIG.TURNSTILE_SITE_KEY) Logger.log('doGet: WARNING TURNSTILE_SITE_KEY is blank'); // debug
  return t.evaluate()
    .setTitle(CONFIG.PAGE_TITLE)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/** Called by the page after the human check. Returns [{title, url}] or throws. */
function getForms(token) {
  Logger.log('getForms: called, token length=%s', token ? token.length : 0);  // debug
  verifyHuman_(token);
  const folder = DriveApp.getFolderById(CONFIG.FORMS_FOLDER_ID);
  Logger.log('getForms: folder "%s"', folder.getName());                       // debug
  const it = folder.getFilesByType(MimeType.GOOGLE_FORMS);
  const out = [];
  while (it.hasNext()) {
    const f = it.next();
    const id = f.getId();
    let url = CONFIG.FORM_URL_FALLBACK.replace('%s', id);
    try {
      const form = FormApp.openById(id);
      if (CONFIG.ONLY_OPEN_FORMS && !form.isAcceptingResponses()) {
        Logger.log('getForms: skipped (closed) %s', f.getName());               // debug
        continue;
      }
      if (CONFIG.REQUIRE_SIGNIN_ON_FORMS) requireSignin_(form, f.getName());
      url = form.getPublishedUrl() || url;
    } catch (err) {
      Logger.log('getForms: could not open %s as a form (%s); using fallback link', f.getName(), err); // debug
    }
    out.push({ title: f.getName(), url: url });
    Logger.log('getForms: listed %s', f.getName());                             // debug
  }
  out.sort(function (a, b) { return a.title.localeCompare(b.title, undefined, { numeric: true }); });
  Logger.log('getForms: returning %s forms', out.length);                       // debug
  return out;
}

// ============================ HELPERS =============================

/** Throws unless Cloudflare confirms the Turnstile token. */
function verifyHuman_(token) {
  const secret = PropertiesService.getScriptProperties().getProperty(CONFIG.TURNSTILE_SECRET_PROP);
  if (!secret) {
    Logger.log('verifyHuman_: ERROR no %s Script Property', CONFIG.TURNSTILE_SECRET_PROP); // debug
    throw new Error('The human check is not set up yet.');
  }
  if (!token) throw new Error('Please complete the human check.');
  const res = UrlFetchApp.fetch(CONFIG.TURNSTILE_VERIFY_URL, {
    method: 'post',
    payload: { secret: secret, response: token },
    muteHttpExceptions: true,
  });
  Logger.log('verifyHuman_: HTTP %s %s', res.getResponseCode(), res.getContentText()); // debug
  let ok = false;
  try { ok = JSON.parse(res.getContentText()).success === true; } catch (err) { ok = false; }
  if (!ok) throw new Error('The human check did not go through. Please try again.');
  Logger.log('verifyHuman_: passed');                                           // debug
}

/** Makes a form collect verified emails, which requires Google sign-in to respond. */
function requireSignin_(form, name) {
  try {
    if (form.getEmailCollectionType() !== FormApp.EmailCollectionType.VERIFIED) {
      form.setEmailCollectionType(FormApp.EmailCollectionType.VERIFIED);
      Logger.log('requireSignin_: %s now requires sign-in (verified emails)', name); // debug
    }
  } catch (err) {
    Logger.log('requireSignin_: could not update %s (%s)', name, err);          // debug
  }
}

/** Run once from the editor to set every form in the folder to require sign-in. */
function lockAllForms() {
  const it = DriveApp.getFolderById(CONFIG.FORMS_FOLDER_ID).getFilesByType(MimeType.GOOGLE_FORMS);
  while (it.hasNext()) {
    const f = it.next();
    Logger.log('lockAllForms: %s', f.getName());                               // debug
    requireSignin_(FormApp.openById(f.getId()), f.getName());
  }
  Logger.log('lockAllForms: done');                                             // debug
}

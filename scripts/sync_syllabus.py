#!/usr/bin/env python3
"""
sync_syllabus.py
Builds the BME 406 syllabus page (/syllabus/) and the lectures page
(/syllabus/lectures/) from the live syllabus Google Doc and the lectures
Drive folder. Same build as chorylab.com/bme590 (Chory Lab website,
scripts/sync_syllabus.py), adapted for this site.

  - Course links (Google Docs, Calendar, Forms) are KEPT. Email addresses are
    removed from the syllabus text. The only emails on the site are the
    teaching team's, shown in the "Teaching team" dropdown.
  - Everything in the doc above the "Course Overview" heading is left off the
    page (class times, rooms, instructor and TA details).
  - The doc uses Heading 1 for its main sections and Heading 2/3 below that,
    so no level shift is needed (BME 590 used Heading 2/3).
  - Teaching team dropdown: names, titles, emails, office hours and "About me"
    for the instructors, TAs and lab staff, read from the doc's sections above
    "Course Overview" (SYL_TEAM_GROUPS). Class times and rooms stay off the page.
  - Forms button: opens the class forms page (SYL_FORMS_GATE_URL), an Apps
    Script web app that requires Google sign-in and a human check before it
    lists the forms. No form links are published on this site.
  - Lectures: PDFs in a subfolder of the lectures folder whose name has the
    current year in it, e.g. "BME406 2026 Lectures".

The doc and the lectures folder must stay shared as "Anyone with the link can
view" or the export fails. On any doc fetch failure the existing page is left
untouched.

Run by .github/workflows/build.yml on every push, once a day, and on demand.
Run locally: python3 scripts/sync_syllabus.py
"""

import html as htmlmod
import json
import logging
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

sys.dont_write_bytecode = True                               # keep the tracked __pycache__ untouched
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import doc_render as hb                                     # shared renderer (copy of the lab site handbook renderer)
import drive_folder as drive                                 # no-auth Drive folder listing

# ----------------------------------------------------------------------------
# CONFIG (edit these)
# ----------------------------------------------------------------------------
SYL_DOC_ID       = "16YwbUC_vxF-wXNH2CB64cXvJsggbE5OYP4J6Eio0oiw"   # live BME406 syllabus doc ("Syllabus BME406L Sp26")
SYL_DOC_HTML_URL = "https://docs.google.com/document/d/%s/export?format=html" % SYL_DOC_ID
SYL_DOC_VIEW_URL = "https://docs.google.com/document/d/%s/edit" % SYL_DOC_ID
SYL_DOC_PDF_URL  = "https://docs.google.com/document/d/%s/export?format=pdf" % SYL_DOC_ID
SYL_TITLE        = "BME 406L/706L: Biotechnology Design II"   # page title; the doc's title line sits above Course Overview and is not published
SYL_SHORT        = "BME 406"                                  # used in the bar and browser tab
SYL_ORDERING_URL   = "/ordering/"                             # syllabus bar button to the ordering app guide
SYL_ORDERING_LABEL = "Ordering app"
SYL_LECTURES_FOLDER_ID = "1-MFmKr6rdeIaAiH5Myf7i4JVuHXBv_-B"   # "BME406L Lectures": holds one subfolder per year
SYL_LECTURES_YEAR = None       # None = current year at build time; set e.g. 2026 to pin it
SYL_LECTURES_BUTTON  = "Lectures"   # syllabus bar button that opens the lectures page; only shown when there are lectures
SYL_LECTURES_URL     = "/syllabus/lectures/"   # lectures page: list on the left, the chosen PDF rendered on the right
SYL_PDFJS_URL        = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js"          # renders PDFs in the page on every browser, phones included
SYL_PDFJS_WORKER_URL = "https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js"
SYL_PDF_DOWNLOAD_URL = "https://drive.google.com/uc?export=download&id=%s"   # each lecture PDF is copied onto the site at build time
SYL_PDF_TIMEOUT      = 90
SYL_START_HEADING = "Course Overview"   # everything in the doc above this heading is left off the page (class details, rooms, people)
SYL_TEAM_BUTTON  = "Teaching team"   # syllabus bar button that opens the teaching team dropdown
SYL_TEAM_GROUPS  = [                 # (doc heading above Course Overview, label in the dropdown); people are read from under these headings only, shown in doc order
    ("Instructors Information", "Instructors"),
    ("Teaching Assistants",     "Teaching Assistants"),
    ("Teaching Laboratory",     "Teaching Laboratory"),
    ("Laboratory Staff",        "Laboratory Staff"),
]
SYL_TEAM_PHOTOS_FOLDER_ID = "1fSrSgUD_8dnrUEI3l0ZhnaLOzmRx7Y9a"   # "Teaching Team Photos": a photo whose file name contains a person's last name (or first name) is shown beside them
SYL_TEAM_PHOTO_URL  = "https://drive.google.com/thumbnail?id=%s&sz=w320"   # Drive returns a small JPEG of any image (iPhone HEIC too)
SYL_TEAM_PHOTO_DIR  = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "syllabus", "img", "team")
SYL_TEAM_PHOTO_WEB  = "/syllabus/img/team"
SYL_FORMS_BUTTON    = "Forms"   # syllabus bar button to the class forms page; hidden while SYL_FORMS_GATE_URL is blank
SYL_FORMS_GATE_URL  = "https://script.google.com/macros/s/AKfycbzShwLpssiAEqQCMZDCrDxtC05FYEtsrPOFJZDaj0lpdgE-Gi0N0cVsQ89RMMzjaiCL7g/exec"        # /exec URL of the "BME406 Class Forms" Apps Script web app (apps-script/class-forms/)
SYL_LEVEL_SHIFT  = False       # this doc already uses H1 for main sections; True would read H2 as top level (BME 590 doc)

SYL_BASE_DIR      = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SYL_TEMPLATE_HTML = os.path.join(SYL_BASE_DIR, "templates", "syllabus.template.html")
SYL_OUTPUT_HTML   = os.path.join(SYL_BASE_DIR, "syllabus", "index.html")
SYL_IMG_DIR       = os.path.join(SYL_BASE_DIR, "syllabus", "img")   # images from the doc, if any
SYL_IMG_WEB       = "/syllabus/img"
SYL_PDF_DIR       = os.path.join(SYL_BASE_DIR, "syllabus", "lectures")   # served at /syllabus/lectures/<name>.pdf
SYL_PDF_WEB       = "/syllabus/lectures"
SYL_LECTURES_TEMPLATE = os.path.join(SYL_BASE_DIR, "templates", "lectures.template.html")
SYL_LECTURES_HTML     = os.path.join(SYL_BASE_DIR, "syllabus", "lectures", "index.html")

log = logging.getLogger("syllabus")
logging.basicConfig(level=logging.DEBUG, format="[syllabus] %(levelname)s %(message)s")


def cut_before_start(doc):
    """Drop everything in the doc above the SYL_START_HEADING heading, so Emma
    can keep class details and locations at the top of the doc without them
    reaching the site. The heading itself is kept. The <style> block is kept
    because it carries the formatting classes.

    If the heading is missing, NOTHING from the doc body is published (rather
    than everything), so private details can never leak through a typo."""
    body_at = doc.find("<body")
    if body_at < 0:
        log.warning("no <body> in export; publishing no syllabus text")
        return doc[:0]
    body_open_end = doc.find(">", body_at) + 1
    want = re.sub(r"\s+", " ", SYL_START_HEADING).strip().lower()
    for m in re.finditer(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]>", doc[body_open_end:], re.DOTALL):
        if hb.plain(m.group(1)).lower().rstrip(":") == want:
            start = body_open_end + m.start()
            log.debug("starting at the '%s' heading; dropped %d characters above it",
                      SYL_START_HEADING, start - body_open_end)
            return doc[:body_open_end] + doc[start:]
    log.warning("no '%s' heading found in the doc; publishing no syllabus text "
                "(add a heading with exactly that text)", SYL_START_HEADING)
    return doc[:body_open_end] + "</body></html>"


def shift_levels(doc):
    """Read doc H1/H2 as top sections and H3 as subsections (H2 -> H1, H3 -> H2).
    Tags only; no text is changed."""
    if not SYL_LEVEL_SHIFT:
        return doc
    body_at = doc.find("<body")
    if body_at < 0:
        return doc
    head, body = doc[:body_at], doc[body_at:]
    body = re.sub(r"<(/?)h([23])\b", lambda m: "<%sh%d" % (m.group(1), int(m.group(2)) - 1), body)
    log.debug("shifted H2/H3 up one level")
    return head + body


EMAIL_FIND = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PRONOUNS_RE = re.compile(r"\s*\(((?:she|he|they|ze|xe)\b[^)]*)\)", re.I)


def para_links(frag):
    """Web links in one paragraph of the export -> [(link text, url)]. Google
    wraps every link in google.com/url?q=..., which is undone here."""
    out = []
    for m in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', frag, re.S | re.I):
        url = hb.unwrap_link(htmlmod.unescape(m.group(1)))
        text = hb.plain(m.group(2))
        if url.lower().startswith(("http://", "https://")) and text:
            out.append((text, url))
    return out


def team_lines(frag):
    """One paragraph of the export -> its lines, each split into fields at tab
    stops. The export writes person chips as mailto links (the email is taken
    from the link), tabs as runs of &nbsp;, and line breaks as <br>."""
    frag = re.sub(r'<a\b[^>]*href="mailto:([^"?]+)[^"]*"[^>]*>.*?</a>',
                  lambda m: " " + urllib.parse.unquote(htmlmod.unescape(m.group(1))) + " ",
                  frag, flags=re.S | re.I)
    frag = re.sub(r"<br\s*/?>", "\n", frag, flags=re.I)
    text = htmlmod.unescape(re.sub(r"<[^>]+>", "", frag))
    lines = []
    for line in text.split("\n"):
        fields = [re.sub(r"\s+", " ", f).strip() for f in re.split(r"\t|\u00a0{2,}| {3,}", line)]
        lines.append([f for f in fields if f])
    return lines


def extract_team(doc):
    """Read the people listed above SYL_START_HEADING into
    [(group label, [person])], person = {name, pronouns, title, email, office, bio}.

    Works on the layout the doc uses: a name line, a title line, "Email:",
    "Office Hours:" (a following room line is added to it when the hours end
    in "in"), and an "About me:" paragraph. A "Primary Instructor:" style
    label or an empty paragraph ends a person."""
    body_at = doc.find("<body")
    if body_at < 0:
        return []
    body = doc[doc.find(">", body_at) + 1:]
    labels = {h.lower(): lab for h, lab in SYL_TEAM_GROUPS}
    want_stop = re.sub(r"\s+", " ", SYL_START_HEADING).strip().lower()
    groups, people = {}, None
    st = {"cur": None, "office_open": False, "gap": False, "links": []}

    def close():
        cur = st["cur"]
        if cur and people is not None and cur["name"]:
            people.append(cur)
            log.debug("team: %s (%s) email=%s", cur["name"], cur["title"], cur["email"] or "-")
        st["cur"], st["office_open"] = None, False

    def field(f):
        cur = st["cur"]
        gap, st["gap"] = st["gap"], False
        m_mail = EMAIL_FIND.search(f)
        link = next((u for t, u in st["links"] if t == f), None)
        if link:                                         # a line that is only a link, e.g. "Website"
            if cur and link not in [u for _, u in cur["links"]]:
                cur["links"].append((f, link))
                log.debug("team: link for %s: %s -> %s", cur["name"], f, link)
        elif re.match(r"about me\b", f, re.I):
            if cur:
                bio = re.sub(r"^about me\s*:?\s*", "", f, flags=re.I)
                cur["bio"] = (cur["bio"] + " " + bio).strip()
            st["office_open"] = False
        elif re.match(r"e-?mail\s*:", f, re.I):
            if cur and m_mail:
                cur["email"] = m_mail.group(0)
            st["office_open"] = False
        elif re.match(r"office hours?\s*:", f, re.I):
            if cur:
                cur["office"] = re.sub(r"^office hours?\s*:\s*", "", f, flags=re.I)
                st["office_open"] = cur["office"] == "" or cur["office"].lower().endswith(" in")
        elif m_mail and m_mail.group(0) == f:            # email on its own after "Email:" and a tab
            if cur:
                cur["email"] = f
        elif f.endswith(":"):                            # a role label such as "Primary Instructor:"
            close()
        elif cur and st["office_open"]:                  # the room after "By appointment in"
            cur["office"] = (cur["office"] + " " + f).strip()
            st["office_open"] = cur["office"].lower().endswith(" in")
        elif cur and cur["bio"] and len(f) > 80:         # a bio that runs on into a second paragraph
            cur["bio"] += " " + f
        elif cur is None or cur["bio"] or (gap and (cur["email"] or cur["office"])):
            close()
            pm = PRONOUNS_RE.search(f)
            st["cur"] = {"name": PRONOUNS_RE.sub("", f).strip(), "pronouns": pm.group(1) if pm else "",
                         "title": "", "email": "", "office": "", "bio": "", "links": []}
        elif not cur["title"]:
            cur["title"] = f
        else:
            log.debug("team: extra line for %s left off: %s", cur["name"], f[:60])

    for m in re.finditer(r"<(h[1-6]|p)\b[^>]*>(.*?)</\1>", body, re.S):
        tag, inner = m.group(1), m.group(2)
        if tag.startswith("h"):
            text = hb.plain(inner).rstrip(":").lower()
            if text == want_stop:
                break
            close()
            if text in labels:
                people = groups.setdefault(labels[text], [])
                log.debug("team: reading '%s'", labels[text])
            elif text:
                people = None
            continue
        if people is None:
            continue
        lines = team_lines(inner)
        if not any(lines):                               # empty paragraph: ends a person once their About is read;
            if st["cur"] and st["cur"]["bio"]:           # before that it is only a gap (e.g. between Website and About me)
                close()
            else:
                st["gap"] = True
            continue
        st["links"] = para_links(inner)
        for fields in lines:
            for f in fields:
                field(f)
    close()
    out = [(lab, ppl) for lab, ppl in groups.items() if ppl]   # dicts keep insertion order = order in the doc
    log.debug("team: %d people in %d groups", sum(len(p) for _, p in out), len(out))
    return out


NAME_SKIP = {"prof", "dr", "ms", "md", "phd", "mph", "mba", "jr", "sr"}   # titles and degrees ignored when matching photo file names


def name_words(name):
    """'Prof. Emma Chory' -> ['emma', 'chory']; 'Maggie Gatongi, MS' -> ['maggie', 'gatongi']."""
    return [w for w in re.findall(r"[a-z]+", name.lower()) if w not in NAME_SKIP and len(w) > 1]


def collect_team_photos(groups):
    """Copy each person's photo from the Teaching Team Photos folder onto the
    site and set person["photo"]. A photo matches when its file name contains
    the person's last name as a word; for a one-word name, the first name."""
    items, live = drive.entries(SYL_TEAM_PHOTOS_FOLDER_ID, "bme406-team-photos")
    images = [e for e in items if e["kind"] != "folder" and
              (re.search(r"\.(jpe?g|png|heic|heif|webp|gif|avif)$", e["title"], re.I) or "image" in e["mime"].lower())]
    log.debug("team photos: %d images in the folder (live=%s)", len(images), live)
    if not images:
        return
    def stem(t):                                         # "20230321_GatongiMargaret_EDIT.jpg" -> "gatongi margaret edit"
        t = re.sub(r"\.[A-Za-z0-9]+$", "", t)
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t).lower()
    words = {e["id"]: set(re.findall(r"[a-z]+", stem(e["title"]))) for e in images}
    joined = {e["id"]: re.sub(r"[^a-z]", "", e["title"].lower()) for e in images}
    def has(e, w):                                       # whole word, or inside a run like "gatongimargaret" for names of 4+ letters
        return w in words[e["id"]] or (len(w) >= 4 and w in joined[e["id"]])
    os.makedirs(SYL_TEAM_PHOTO_DIR, exist_ok=True)
    for _, people in groups:
        for p in people:
            nw = name_words(p["name"])
            if not nw:
                continue
            match = [e for e in images if has(e, nw[-1])]
            if not match and len(nw) == 1:
                match = [e for e in images if has(e, nw[0])]
            if len(match) > 1:                                   # two people share a last name: use the first name too
                match = [e for e in match if has(e, nw[0])] or match
            if not match:
                log.debug("team photos: none for %s", p["name"])
                continue
            e = sorted(match, key=lambda x: x["title"].lower())[0]
            slug = re.sub(r"[^a-z0-9]+", "-", " ".join(nw)).strip("-")
            try:
                req = urllib.request.Request(SYL_TEAM_PHOTO_URL % e["id"], headers=drive.UA)
                with urllib.request.urlopen(req, timeout=SYL_PDF_TIMEOUT) as r:
                    data = r.read()
                if not (data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"):
                    raise ValueError("not an image (is the folder shared with anyone who has the link?)")
                ext = "png" if data[:4] == b"\x89PNG" else "jpg"
                with open(os.path.join(SYL_TEAM_PHOTO_DIR, "%s.%s" % (slug, ext)), "wb") as fh:
                    fh.write(data)
                p["photo"] = "%s/%s.%s" % (SYL_TEAM_PHOTO_WEB, slug, ext)
                log.debug("team photos: %s <- %s (%d bytes)", p["name"], e["title"], len(data))
            except Exception as err:
                log.warning("team photos: could not copy %s for %s (%s)", e["title"], p["name"], err)


def initials(name):
    nw = name_words(name)
    return (nw[0][0] + (nw[-1][0] if len(nw) > 1 else "")).upper() if nw else ""


def photo_html(p):
    """Photo (or initials) beside a name; it opens the person's first website when they have one."""
    e = htmlmod.escape
    pic = (('<img class="sy-person-photo" src="%s" alt="%s" loading="lazy">' % (e(p["photo"]), e(p["name"])))
           if p.get("photo") else
           '<span class="sy-person-photo sy-person-initials" aria-hidden="true">%s</span>' % e(initials(p["name"])))
    if p.get("links"):
        return '<a class="sy-person-photo-link" href="%s" target="_blank" rel="noopener">%s</a>' % (e(p["links"][0][1]), pic)
    return pic


def links_html(p):
    e = htmlmod.escape
    if not p.get("links"):
        return ""
    return '<p class="sy-person-links">%s</p>' % " &middot; ".join(
        '<a href="%s" target="_blank" rel="noopener">%s</a>' % (e(u), e(t)) for t, u in p["links"])


def render_team(groups):
    """The teaching team panel: one column per group (in doc order), one equal-width card per person."""
    e = htmlmod.escape
    parts = []
    for label, people in groups:
        rows = []
        for i, p in enumerate(people):
            bid = "syBio-%s-%d" % (re.sub(r"[^a-z]+", "", label.lower()), i)
            rows.append(
                '<li class="sy-person">'
                '<div class="sy-person-who">%s<div><p class="sy-person-name">%s%s</p>%s</div></div>'
                '<div class="sy-person-cell"><span class="sy-person-label">Email</span>%s</div>'
                '<div class="sy-person-cell"><span class="sy-person-label">Office hours</span>%s</div>'
                '%s</li>' % (
                    photo_html(p),
                    e(p["name"]),
                    (' <span class="sy-person-pro">%s</span>' % e(p["pronouns"])) if p["pronouns"] else "",
                    (('<p class="sy-person-title">%s</p>' % e(p["title"])) if p["title"] else "") + links_html(p),
                    ('<a href="mailto:%s">%s</a>' % (e(p["email"]), e(p["email"]))) if p["email"] else "",
                    e(p["office"]),
                    ('<button type="button" class="sy-person-more" aria-expanded="false" aria-controls="%s">About</button>'
                     '<div class="sy-person-bio" id="%s" hidden><p>%s</p></div>' % (bid, bid, e(p["bio"])))
                    if p["bio"] else '<span></span>'))
        parts.append('<section class="sy-team-group"><h3>%s</h3><ul class="sy-team-list">%s</ul></section>'
                     % (e(label), "".join(rows)))
    return dropdown("syTeam", SYL_TEAM_BUTTON,
                    '<div class="sy-team-groups" style="--groups:%d">%s</div>' % (len(parts), "".join(parts)))


def dropdown(pid, label, inner):
    """A panel that drops down under the syllabus bar (opened by its bar button)."""
    return ('<div class="sy-dd" id="%s" hidden><div class="sy-dd-wrap"><div class="sy-dd-panel">'
            '<div class="sy-dd-head"><h2>%s</h2><button type="button" class="sy-dd-close">Close</button></div>'
            '%s</div></div></div>' % (pid, htmlmod.escape(label), inner))


def dd_button(pid, label):
    return ('<button class="sy-dd-toggle" type="button" aria-expanded="false" aria-controls="%s">%s</button>'
            % (pid, htmlmod.escape(label)))


def natural_key(s):
    """Sort "Lecture 2" before "Lecture 10"."""
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", s)]


def copy_pdf(entry, name, used):
    """Download one lecture PDF from Drive into syllabus/lectures so it
    opens straight from this site. Returns the site path, or "" on failure."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:80] or "lecture"
    base, i = slug, 2
    while slug in used:
        slug = "%s-%d" % (base, i); i += 1
    used.add(slug)
    try:
        req = urllib.request.Request(SYL_PDF_DOWNLOAD_URL % entry["id"], headers=drive.UA)
        with urllib.request.urlopen(req, timeout=SYL_PDF_TIMEOUT) as r:
            data = r.read()
        if not data.startswith(b"%PDF"):
            raise ValueError("not a PDF (is the file shared with anyone who has the link?)")
        with open(os.path.join(SYL_PDF_DIR, slug + ".pdf"), "wb") as fh:
            fh.write(data)
        log.debug("copied %s (%d bytes) -> %s/%s.pdf", name, len(data), SYL_PDF_WEB, slug)
        return "%s/%s.pdf" % (SYL_PDF_WEB, slug)
    except Exception as e:
        log.warning("could not copy %s (%s); left off the page", name, e)
        return ""


def collect_lectures():
    """This year's lecture PDFs, copied onto the site.

    Lists the subfolders of the lectures folder, keeps those whose name has the
    current year in it (e.g. "BME406 2026 Lectures"), copies every PDF inside
    onto the site, and returns [{slug, name, href, folder}] in lecture order.
    Returns [] until Emma adds this year's folder.
    """
    year = str(SYL_LECTURES_YEAR or datetime.now(timezone.utc).year)
    log.debug("looking for lecture folders with %s in the name", year)
    items, live = drive.entries(SYL_LECTURES_FOLDER_ID, "bme406-lectures")
    log.debug("lectures folder: %d items (live=%s)", len(items), live)
    folders = [e for e in items if e["kind"] == "folder"
               and re.search(r"(?<!\d)%s(?!\d)" % year, e["title"])]
    if not folders:
        log.debug("no %s lecture folder yet", year)
        return []
    folders.sort(key=lambda e: natural_key(e["title"]))
    os.makedirs(SYL_PDF_DIR, exist_ok=True)
    used, lectures = set(), []
    for f in folders:
        files, _ = drive.entries(f["id"], "bme406-lectures-%s" % f["id"])
        files = sorted(files, key=lambda e: natural_key(e["title"]))
        log.debug("folder %s: %d files", f["title"], len(files))
        for e in files:
            if not (e["title"].lower().endswith(".pdf") or "pdf" in e["mime"].lower()):
                log.debug("skipping non-PDF %s", e["title"])
                continue
            name = re.sub(r"\.pdf$", "", e["title"], flags=re.I)   # file extension only, not content
            href = copy_pdf(e, name, used)
            if href:
                lectures.append({"slug": href.rsplit("/", 1)[1][:-4], "name": name,
                                 "href": href, "folder": f["title"]})
    log.debug("lectures: %d PDFs on the site", len(lectures))
    return lectures


def write_lectures_page(lectures, title):
    """/syllabus/lectures/: the lecture list on the left, the chosen PDF drawn on
    the right by PDF.js, with previous/next. Each lecture has its own address
    (/syllabus/lectures/#<slug>) so a link can open one directly."""
    with open(SYL_LECTURES_TEMPLATE, encoding="utf-8") as f:
        tpl = f.read()
    items = "\n".join(
        '        <li><a class="lec-item" href="%s" data-slug="%s">%s</a></li>'
        % (htmlmod.escape(l["href"]), htmlmod.escape(l["slug"]), htmlmod.escape(l["name"]))
        for l in lectures)
    options = "\n".join('        <option value="%s">%s</option>'
                        % (htmlmod.escape(l["slug"]), htmlmod.escape(l["name"])) for l in lectures)
    data = json.dumps([{"slug": l["slug"], "name": l["name"], "href": l["href"]} for l in lectures])
    out = (tpl.replace("{{TITLE}}", title)
              .replace("{{SYLLABUS_URL}}", "/syllabus/")
              .replace("{{SHORT}}", htmlmod.escape(SYL_SHORT))
              .replace("{{ORDERING_URL}}", SYL_ORDERING_URL)
              .replace("{{ORDERING_LABEL}}", htmlmod.escape(SYL_ORDERING_LABEL))
              .replace("{{ITEMS}}", items or '        <li class="lec-none">No lectures posted yet.</li>')
              .replace("{{OPTIONS}}", options)
              .replace("{{DATA}}", data.replace("</", "<\\/"))
              .replace("{{PDFJS}}", SYL_PDFJS_URL)
              .replace("{{PDFJS_WORKER}}", SYL_PDFJS_WORKER_URL))
    os.makedirs(os.path.dirname(SYL_LECTURES_HTML), exist_ok=True)
    with open(SYL_LECTURES_HTML, "w", encoding="utf-8") as f:
        f.write(out)
    log.debug("wrote %s (%d lectures)", SYL_LECTURES_HTML, len(lectures))


def main():
    log.debug("starting syllabus sync")
    hb.DOC_HTML_URL = SYL_DOC_HTML_URL                    # point the shared fetcher at the syllabus
    hb.IMG_DIR, hb.IMG_WEB = SYL_IMG_DIR, SYL_IMG_WEB     # never overwrite handbook images
    hb.STRIP_PATTERNS = []                                # keep course links; mailto/tel still dropped
    hb.GUIDE_SECTION = "\x00no-guide-section"             # handbook-only city-guide layout off

    doc = hb.fetch_doc()
    if not doc:
        log.warning("no document; leaving existing page untouched")
        return
    log.debug("fetched %d bytes", len(doc))

    title = htmlmod.escape(SYL_TITLE)                    # fixed title (the doc's title line is above Course Overview)
    team = extract_team(doc)                             # read before the top of the doc is cut off
    if team:
        collect_team_photos(team)
    doc = cut_before_start(doc)                          # hide everything above "Course Overview"
    doc = shift_levels(doc)

    with open(SYL_TEMPLATE_HTML, encoding="utf-8") as f:
        tpl = f.read()

    lectures = collect_lectures()
    write_lectures_page(lectures, title)
    lectures_button = ('<a href="%s">%s</a>' % (SYL_LECTURES_URL, htmlmod.escape(SYL_LECTURES_BUTTON))) if lectures else ""
    team_button = dd_button("syTeam", SYL_TEAM_BUTTON) if team else ""
    forms_button = ('<a href="%s" target="_blank" rel="noopener">%s</a>'
                    % (htmlmod.escape(SYL_FORMS_GATE_URL), htmlmod.escape(SYL_FORMS_BUTTON))) if SYL_FORMS_GATE_URL else ""
    log.debug("forms button: %s", SYL_FORMS_GATE_URL or "hidden (no gate URL set)")
    dropdowns = render_team(team) if team else ""
    content, toc, n = hb.build(doc, strip_links=True)    # strip_links=True also removes email addresses
    out = (tpl.replace("{{CONTENT}}", content)
              .replace("{{TOC}}", toc)
              .replace("{{TITLE}}", title)
              .replace("{{DOC_VIEW}}", SYL_DOC_VIEW_URL)
              .replace("{{DOC_PDF}}", SYL_DOC_PDF_URL)
              .replace("{{SHORT}}", htmlmod.escape(SYL_SHORT))
              .replace("{{ORDERING_URL}}", SYL_ORDERING_URL)
              .replace("{{ORDERING_LABEL}}", htmlmod.escape(SYL_ORDERING_LABEL))
              .replace("{{LECTURES_BUTTON}}", lectures_button)
              .replace("{{TEAM_BUTTON}}", team_button)
              .replace("{{FORMS_BUTTON}}", forms_button)
              .replace("{{DROPDOWNS}}", dropdowns)
              .replace("{{BUILD}}", datetime.now(timezone.utc).strftime("%Y%m%d%H%M"))   # new CSS/JS address each build, so browsers never mix old styles with new pages
              .replace("{{REFRESH}}", hb.refresh_button()))       # empty unless doc_render.HB_REFRESH_ENDPOINT is set
    os.makedirs(os.path.dirname(SYL_OUTPUT_HTML), exist_ok=True)
    with open(SYL_OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(out)
    log.debug("wrote %s (%d TOC entries)", SYL_OUTPUT_HTML, n)


if __name__ == "__main__":
    main()

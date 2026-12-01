"""Build a reading quiz for a stretch of Don Quixote.

    python gen_dq.py dq_quiz_p1_12.json dq-p1-12

WHY THIS ONE IS DIFFERENT. Every other reader on this site has a text layer,
so a question can be checked straight against the book's own words. The Core
Classics Don Quixote is a scan: 262 of its 265 pages carry no text at all,
only JBIG2 images. Nothing on this machine can read it automatically.

So the pages were rendered and read by eye, and what was read is written down
in dq_pages_1_12.json. That file is the source of record, and every question
is checked against it: an answer or a hint that talks about something not on
its page stops the build. This does not prove the reading was right -- nothing
here can -- but it does stop a question drifting away from the page it cites,
which is the fault that got shipped in the explorers quiz and had to be found
by a ten-year-old's father.

The honest limit is worth stating plainly: for this book, "verified" means
"matches what was transcribed", not "matches the book".

TWO THINGS THE QUIZ OWES THE READING, both enforced here rather than trusted:

  The questions run in page order. The app used to shuffle them, which meant
  studying a stretch of a novel began with working out where in the plot each
  card had landed. It now asks them lowest page first -- and it asks them in
  the order this file lists them, so a file out of order is a quiz out of
  order. The order is checked.

  Every question is written twice. Form A is in "q"/"opts"/"a"; form B is the
  same question asked another way, in "b", with its own four options and its
  own wording of the right answer. Form B is what the retest asks, and it is
  only worth asking if it is genuinely different -- a retest he can pass by
  remembering which sentence was true last time tests his memory of the quiz
  instead of his memory of the book. So form B is held to every rule form A
  is held to, and then to three more: a different stem, a differently worded
  right answer, and distractors that are not simply form A's shuffled.
"""
import io, json, os, re, sys

ROOT = r"C:\Users\kl\projects\study"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "_build"))
MINE = sys.argv[1:]
sys.argv = ["x"]
import build_theme as B                                           # noqa: E402

STOP = set("""the a an and or of to in on at for from with by is was were be been
it he she his her they them that this these those as but not no so had has have
will would could do did you your i we us our him me my if when then than there
their into out up down over all any one two more most some such only own same
very can just what which who whom how why where did does done about after before
again still even ever never now once upon his him said says say told tell asked
ask made make making made got get gets getting go goes going went gone come came
first last next other another each every both either neither""".split())


def words(s):
    return set(w for w in re.findall(r"[a-z]{4,}", str(s).lower()) if w not in STOP)


def norm(s):
    """Down to the words, so a reworded option is told apart from a retyped
    one. "He climbed a tree" and "he climbed a tree." must not count as two
    different ways of asking."""
    return " ".join(re.findall(r"[a-z0-9]+", str(s).lower()))


# A question is either about the book or about Ms. Santos's guide -- the
# RACES toolkit and the Week 1 word list. Both cite a page, and they are
# different books, so an item that does not say which would send him to
# page 2 of Cervantes looking for the word "paraphrase".
GUIDE_PAGES = {2: "the RACES toolkit", 3: "the Week 1 page"}


def one(it, form, known, bad):
    """Check a single written form of a question. Form A and form B are the
    same kind of thing and get the same reading, so they share this."""
    stem = it.get("q") or ""
    pg = str(it.get("page"))
    label = "%r%s" % (stem[:40], "" if form == "a" else " [retest]")

    if not stem:
        bad.append("a form-%s question on page %s has no stem" % (form, pg))
        return

    if it.get("src") == "guide":
        if it.get("page") not in GUIDE_PAGES:
            bad.append("%s cites guide page %r, and the guide has %s"
                       % (label, it.get("page"),
                          " and ".join(str(k) for k in sorted(GUIDE_PAGES))))
    elif pg not in known:
        bad.append("%s cites page %s, which is not in the transcription"
                   % (label, pg))
        return

    if not (0 <= it.get("a", -1) < len(it.get("opts") or [])):
        bad.append("%s has no answer at index %r" % (label, it.get("a")))
        return
    ans = it["opts"][it["a"]]

    if len(it["opts"]) < 4:
        bad.append("%s offers only %d options" % (label, len(it["opts"])))
    if len(set(it["opts"])) != len(it["opts"]):
        bad.append("%s repeats an option" % label)
    others = [o for i, o in enumerate(it["opts"]) if i != it["a"]]
    if others and len(ans) > max(len(o) for o in others):
        bad.append("on %s the correct option is the longest one" % label)
    if not it.get("hint"):
        bad.append("%s has no hint" % label)
    if not it.get("why"):
        bad.append("%s never says why" % label)

    # The answer and the explanation have to be about what is on that page.
    # Only for the book: the guide is not transcribed here, and checking a
    # RACES question against Cervantes would fail every time.
    if it.get("src") == "guide":
        return
    page = known[pg]
    onpage = words(" ".join(page["facts"]) + " " +
                   " ".join("%s %s" % (k, v) for k, v in
                            (page.get("glossary") or {}).items()))
    for field, text in (("answer", ans), ("why", it.get("why", "")),
                        ("hint", it.get("hint", ""))):
        if not (words(text) & onpage):
            bad.append("the %s for %s shares nothing with what was read on "
                       "page %s" % (field, label, pg))


def shape(items, form, bad):
    """The checks that are about the set rather than any one question: where
    the answers sit, and how long they are next to their distractors."""
    live = [it for it in items
            if 0 <= it.get("a", -1) < len(it.get("opts") or [])]
    if not live:
        return

    # Refusing only the longest answer catches half of the tell. A right
    # answer that is the shortest thing on the card reads as the plain one
    # among four elaborate guesses, and the pages 63-70 draft had six of them
    # out of thirteen before anyone looked. One is chance; a third of the
    # quiz is a rule he can learn instead of the book.
    shortest = [it for it in live
                if len(it["opts"][it["a"]]) < min(
                    [len(o) for i, o in enumerate(it["opts"]) if i != it["a"]]
                    or [0])]
    if len(shortest) * 3 > len(items):
        bad.append("in form %s the right answer is the shortest option on %d "
                   "of %d questions, which is a habit he will find before he "
                   "finds the story: %s"
                   % (form, len(shortest), len(items),
                      "; ".join(i["q"][:34] for i in shortest[:4])))

    spread = set(it["a"] for it in live)
    if len(spread) < 3:
        bad.append("in form %s the answers only ever sit at %s, which is a "
                   "pattern he will find before he finds the story"
                   % (form, sorted(spread)))

    # The questions are no longer shuffled, so the answer indices in the file
    # are a fixed sequence rather than a bag. A run of the same index is a
    # pattern sitting in the source. The four options are still shuffled at
    # render, so this never reached him -- but the rule covers the data as
    # well as the page, and the data is what the next person reads.
    ix = [it["a"] for it in live]
    runs = [i + 1 for i in range(1, len(ix)) if ix[i] == ix[i - 1]]
    if runs:
        bad.append("in form %s the answer sits at the same index two "
                   "questions running, at question(s) %s: %s"
                   % (form, ", ".join(str(r) for r in runs), ix))


def check(spec, src):
    bad = []
    for f in ("title", "sub", "cite", "note", "items"):
        if not spec.get(f):
            bad.append("no %s" % f)
    if bad:
        raise SystemExit("  refusing to build:\n    " + "\n    ".join(bad))

    known = src["pages"]
    pages_used = set()
    items = spec["items"]

    for it in items:
        one(it, "a", known, bad)
        if it.get("src") != "guide" and str(it.get("page")) in known:
            pages_used.add(int(it["page"]))

        # ---- the retest wording ----
        b = it.get("b")
        if not b:
            bad.append("%r has no retest wording, and every question needs "
                       "one: a `b` with its own q, opts, a, hint and why"
                       % (it.get("q", "?")[:40]))
            continue
        merged = dict(it)
        merged.pop("b", None)
        merged.update(b)
        one(merged, "b", known, bad)

        # A retest has to be a second question, not the first one retyped.
        if norm(b.get("q", "")) == norm(it.get("q", "")):
            bad.append("the retest wording of %r is the same sentence as the "
                       "first one" % it["q"][:40])
        if not (0 <= merged.get("a", -1) < len(merged.get("opts") or [])):
            continue
        if not (0 <= it.get("a", -1) < len(it.get("opts") or [])):
            continue
        a_ans, b_ans = it["opts"][it["a"]], merged["opts"][merged["a"]]
        if norm(a_ans) == norm(b_ans):
            bad.append("the retest of %r offers the right answer in exactly "
                       "the same words, so he can pick it without reading the "
                       "question" % it["q"][:40])
        # Distractors: at least two of the three have to be new. Reshuffling
        # the same four options is not a different question, it is the same
        # card dealt again.
        a_set = set(norm(o) for o in it["opts"])
        fresh = [o for i, o in enumerate(merged["opts"])
                 if i != merged["a"] and norm(o) not in a_set]
        if len(fresh) < 2:
            bad.append("the retest of %r reuses %d of the first set's wrong "
                       "answers, and may keep at most one"
                       % (it["q"][:40], 3 - len(fresh)))

    shape(items, "a", bad)
    shape([dict(dict(it), **(it.get("b") or {})) for it in items
           if it.get("b")], "b", bad)

    # ---- page order ----
    # The app asks the questions in the order this file lists them, lowest
    # page first, and it does not quietly re-sort a file that is out of
    # order -- it just asks them out of order. So the order is checked here,
    # where it can still be fixed.
    seq = [int(it["page"]) for it in items
           if it.get("src") != "guide" and str(it.get("page")) in known]
    back = [i + 1 for i in range(1, len(seq)) if seq[i] < seq[i - 1]]
    if back:
        bad.append("the questions are not in page order: question(s) %s step "
                   "back to an earlier page. The pages run %s"
                   % (", ".join(str(b_) for b_ in back), seq))

    # Ten minutes was asked for explicitly, so the build enforces it rather
    # than trusting whoever adds the next question to keep count.
    mins = len(items) * 0.45
    if mins > 10:
        bad.append("%d questions is about %.0f minutes, and ten was the limit"
                   % (len(items), mins))

    # The blurb and the subtitle are the only two places that say the size of
    # the quiz in words, and they are the two places that go stale when a
    # question is added. The subtitle of pages 63-70 said "Thirteen questions"
    # over fourteen of them, while the hub tile and the card badge both said
    # 14 -- a thing no test could see and only looking at the page caught.
    WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
             "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
             "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
             "twenty": 20}

    def spoken(n):
        return re.compile(r"\b(%s|\d+)\s+%s\b"
                          % ("|".join(WORDS), n), re.I)

    for field in ("sub", "blurb"):
        text = spec.get(field) or ""
        for noun, want in (("questions", len(items)),
                           ("minutes", int(round(mins)))):
            for said in spoken(noun).findall(text):
                got = WORDS.get(said.lower(), None)
                got = int(said) if got is None and said.isdigit() else got
                if got is not None and got != want:
                    bad.append("the %s says %s %s, and there are %d"
                               % (field, said, noun, want))

    # The app shuffled the questions for most of this book's life, and three
    # of the notes said so in as many words. The behaviour is gone; a note
    # that still promises it is a page telling him something untrue about
    # itself, which is worse than a note that says nothing.
    for field in ("sub", "blurb", "note"):
        text = spec.get(field) or ""
        if re.search(r"question\w*\b[^.]{0,60}\bshuffl", text, re.I) or \
           re.search(r"shuffl\w*\b[^.]{0,30}\bquestion", text, re.I):
            bad.append("the %s says the questions are shuffled, and they are "
                       "not any more -- they run in page order: %r"
                       % (field, text[:70]))

    # The evidence rows are what he draws on for a piece of writing, and only
    # a quiz that sets a big question needs them. A later segment read purely
    # for what happened in the story has nothing to collect evidence for, and
    # asking for three unconditionally would refuse to build every one of them.
    if spec.get("bigq"):
        ev = [it for it in items if it.get("evidence")]
        if len(ev) < 3:
            bad.append("only %d questions are marked as evidence, and the big "
                       "question needs three examples" % len(ev))

    # A quiz that skips pages he was told to read leaves him guessing which
    # parts mattered. The one exception is a page that is nothing but a
    # full-page plate: there is no story on it to ask about, and pages 63-70
    # has one at 65. It is still transcribed, so the record of what was read
    # has no silent hole in it, and it carries "art": true rather than being
    # quietly left out of the file.
    # The second exemption is a page with no story on it that is not a
    # picture either: pages 116-124 contains the half-title that divides the
    # book, printed with the title and PART 2 and nothing else. Calling that
    # "art" would put a falsehood in the record of what was read, so it
    # carries "divider" and is transcribed like every other page.
    art = set(int(p) for p, v in known.items() if v.get("art"))
    blank = set(int(p) for p, v in known.items() if v.get("divider"))
    missing = sorted(set(int(p) for p in known) - pages_used - art - blank)
    if missing:
        bad.append("no question touches page(s) %s"
                   % ", ".join(str(m) for m in missing))

    # The exemption only runs one way. A question that cites the plate is a
    # question about a caption, which is looking at a picture rather than
    # reading the story, and the caption only repeats a line from the page
    # before it anyway.
    for p in sorted(art & pages_used):
        bad.append("page %d is a full-page illustration, and a question cites "
                   "it as though there were a story on it" % p)

    for p in sorted(blank & pages_used):
        bad.append("page %d is a half-title with no story on it, and a question "
                   "cites it as though there were" % p)

    if bad:
        raise SystemExit("  refusing to build:\n    " + "\n    ".join(bad))


def main():
    args = [a for a in MINE if not a.startswith("--")]
    pin = None
    for i, a in enumerate(MINE):
        if a == "--pin" and i + 1 < len(MINE):
            pin = MINE[i + 1]
            args = [x for x in args if x != pin]
        elif a.startswith("--pin="):
            pin = a.split("=", 1)[1]
    spec_name = args[0] if args else "dq_quiz_p1_12.json"
    out_dir = args[1] if len(args) > 1 else "dq-p1-12"
    spec_path = os.path.join(HERE, spec_name)
    spec = json.load(io.open(spec_path, encoding="utf-8"))

    # A spec that has been replaced by another build of the same folder. The
    # 151-158 quiz was rebuilt in mastery mode from its own bank, and the old
    # spec still sits here as the record of what was asked before -- running
    # it would quietly put the old app back over the new one.
    if spec.get("retired"):
        raise SystemExit("  %s is retired: %s" % (spec_name, spec["retired"]))

    # Mastery mode is a different shell and a different set of rules, opted
    # into per section by one flag. Everything without the flag goes the way
    # it always has.
    if spec.get("mode") == "mastery":
        import dq_mastery
        return dq_mastery.build(spec, HERE, ROOT, out_dir, pin=pin,
                                spec_path=spec_path)
    if pin is not None:
        raise SystemExit("  --pin only means something in mastery mode")

    src = json.load(io.open(os.path.join(HERE, spec["from"]), encoding="utf-8"))
    check(spec, src)

    spec["source"] = src
    shell = io.open(os.path.join(HERE, "dq_shell.html"), encoding="utf-8").read()
    out = shell.replace("DATA_GOES_HERE", json.dumps(spec, ensure_ascii=False, indent=1))
    out = out.replace("TITLE_GOES_HERE", "%s \u2014 Don Quixote" % spec["title"])
    out = out.replace("H1_GOES_HERE", spec["title"])
    for leftover in ("DATA_GOES_HERE", "TITLE_GOES_HERE", "H1_GOES_HERE"):
        if leftover in out:
            raise SystemExit("  %s was never filled in" % leftover)

    d = os.path.join(ROOT, "reading", out_dir)
    os.makedirs(d, exist_ok=True)
    io.open(os.path.join(d, "index.html"), "w", encoding="utf-8",
            newline="\r\n").write(out)

    print("  reading/%s  %.1f KB" % (out_dir, len(out) / 1024))
    print("    %d questions, about %d minutes"
          % (len(spec["items"]), round(len(spec["items"]) * 0.45)))
    pg = [it["page"] for it in spec["items"]]
    print("    asked in page order, %s to %s" % (pg[0], pg[-1]))
    print("    %d of them have a retest wording"
          % len([it for it in spec["items"] if it.get("b")]))
    ev = [it for it in spec["items"] if it.get("evidence")]
    if ev:
        print("    %d of them collect on the sheet for the writing: pages %s"
              % (len(ev), ", ".join(str(i["page"]) for i in ev)))
    print("    every page from %s to %s is asked about"
          % (min(src["pages"], key=int), max(src["pages"], key=int)))


main()

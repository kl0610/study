# -*- coding: utf-8 -*-
"""Mastery mode: one Don Quixote section he cannot leave with a hole in it.

Driven from gen_dq.py, which hands any spec carrying `"mode": "mastery"` over
to this module:

    python gen_dq.py dqm_quiz_p151_158.json dq-p151-158 --pin 1234

WHAT IS DIFFERENT, AND WHY IT IS A SEPARATE SHELL

Every other reading section on this site is ten minutes of practice. It asks
twelve questions in the order the book tells the story, it never blocks, and a
miss costs a corner of a heart and a note at the end. That shape is deliberate
and it stays.

Mastery mode is the other thing: a section he is held to. It was asked for on
30 November 2026 for pages 151-158 and it is opt-in per section, because
turning it on everywhere would turn a study aid into an exam every night.

  Three Stop and Think cards first, in order: the same three reading-habit
  questions on each, asked as multiple choice. Ten seconds before the answers
  can be tapped, one tap each, and a wrong tap names the pages rather than the
  answer -- the quiz's rules, on practice that is not scored. They do not count
  towards the ten and a miss on one owes no reread. The quiz does not open
  until all three cards are answered.

  (They were three boxes he typed into until 30 November 2026, gated on a word
  count. Nothing could read what he wrote, so nothing could tell a sentence
  about the reading from five words about anything at all, and the only thing
  the gate really measured was whether he had typed. Multiple choice can at
  least be wrong.)

  Ten questions, one per idea, questions AND options shuffled. Ten seconds
  before the answers can be tapped. One tap each, and a wrong tap does not
  reveal the right answer -- it names the page.

  Eight of ten passes. Any miss, pass or fail, owes a review: two minutes with
  the real book, then the same idea asked in words he has not seen, and again
  if he gets it wrong again, until every one is right.

  Two attempts under eight and the section locks until a parent opens it with
  four digits. That is the one place on this site where something blocks, and
  it is the point of the mode.

WHAT IS CHECKED HERE RATHER THAN TRUSTED

The bank is a bank of ideas, not questions: ten ideas, each written three or
four ways, and the mode spends those wordings as it goes -- version 1 on the
first attempt, something unseen on a re-check, never the same wording twice
running. Three is therefore a floor, not a style: an idea with two wordings
would ask a re-check in the words he just got wrong.

THE ONE EXEMPTION, AND WHY IT IS WRITTEN DOWN

The usual rule on this site is that an answer must not be findable from its
shape -- not the longest option, not habitually the shortest, not always in
the same place. The 151-158 bank was handed over finished, with "use the
questions exactly as written", and it does not pass that rule: the correct
answer is the longest option on most of its multiple-choice wordings. Fixing
it means rewriting what was handed over, so it is not fixed. It is measured,
and the measurement is in the spec under `verbatim`, and the build refuses the
moment the measurement stops matching -- so this is an exemption for one known
bank rather than a hole in the rule.
"""
import io
import json
import os
import re

M32 = 0xFFFFFFFF

# Shared with gen_dq.py, which imports them from here rather than keeping a
# second copy: two word lists that are meant to be the same are two word lists
# that will stop being the same.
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


def imul(a, b):
    return ((a & M32) * (b & M32)) & M32


def pin_hash(pin, salt):
    """The same two words the page computes, digit for digit.

    It is FNV-1a twice over with a thousand rounds of mixing, which is not
    cryptography and is not pretending to be: four digits is ten thousand
    guesses and the function is sitting in the page. What it buys is that the
    plain number is in neither this repository nor the page, so the ten-year-old
    it is meant to stop cannot read it off the screen.

    Written with an explicit 32-bit multiply because the page has to use
    Math.imul for the same reason -- a 32-bit FNV step overflows a double, and
    plain multiplication would give a different answer on each side.
    """
    s = str(salt) + str(pin)
    h1, h2 = 0x811c9dc5, 0x01000193
    for ch in s:
        h1 = imul(h1 ^ ord(ch), 16777619)
        h2 = imul(h2 + ord(ch), 2246822519)
    for _ in range(1000):
        h1 = imul(h1 ^ h2, 16777619)
        h2 = imul(h2 ^ h1, 2246822519)
    return "%08x%08x" % (h1, h2)


def opts_of(v):
    return [v.get("answer", "")] + list(v.get("wrong") or [])


def spread(pages):
    """"159-160" -> ["159", "160"]. A card covers a stretch, not a page."""
    s = str(pages or "").strip()
    m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", s)
    if m:
        return [str(n) for n in range(int(m.group(1)), int(m.group(2)) + 1)]
    return [p for p in re.findall(r"\d+", s)]


def onpage(src, nums):
    """Every word that was read on those pages, facts and glossary together."""
    out = set()
    for n in nums:
        page = (src.get("pages") or {}).get(str(n))
        if not page:
            continue
        out |= words(" ".join(page.get("facts") or []))
        out |= words(" ".join("%s %s" % (k, v) for k, v in
                              (page.get("glossary") or {}).items()))
    return out


def check(spec, src=None):
    """Refuse to build anything that would ask him something unanswerable, or
    that would run out of wordings part way through a review.

    `src` is the transcription, when the spec names one with `from`. The Core
    Classics reader is a scan with no text layer, so the pages were read by eye
    into that file and it is the only record of what is on them. A question
    whose answer shares nothing with what was read on the page it cites has
    drifted away from the book, which is the fault that got shipped in the
    explorers quiz and had to be found by a ten-year-old's father.

    A bank handed over finished names no transcription and gets no such check:
    there is nothing to check it against, and inventing one after the fact
    would be checking the questions against themselves."""
    bad = []

    for f in ("id", "title", "h1", "pages", "note", "sub", "blurb", "cite",
              "pinSalt", "pinHash", "rules", "ideas", "checkpoints",
              "checkpointRules"):
        if not spec.get(f):
            bad.append("no %s" % f)
    if bad:
        raise SystemExit("  refusing to build:\n    " + "\n    ".join(bad))

    if not re.fullmatch(r"[0-9a-f]{16}", str(spec["pinHash"])):
        bad.append("pinHash is %r, and it has to be the sixteen hex digits "
                   "pin_hash() returns -- pass --pin to set it"
                   % spec["pinHash"])

    R = spec["rules"]
    for f, lo in (("questionsPerAttempt", 1), ("passScore", 1),
                  ("answerDelaySeconds", 1), ("rereadSeconds", 1),
                  ("maxFailedAttemptsBeforeParent", 1)):
        if not isinstance(R.get(f), int) or R[f] < lo:
            bad.append("rules.%s is %r, and it has to be a whole number of at "
                       "least %d" % (f, R.get(f), lo))
    if bad:
        raise SystemExit("  refusing to build:\n    " + "\n    ".join(bad))

    ideas = spec["ideas"]
    if len(ideas) != R["questionsPerAttempt"]:
        bad.append("there are %d ideas and an attempt asks %d questions, one "
                   "per idea -- those have to be the same number"
                   % (len(ideas), R["questionsPerAttempt"]))
    if R["passScore"] > R["questionsPerAttempt"]:
        bad.append("the pass mark is %d out of %d questions"
                   % (R["passScore"], R["questionsPerAttempt"]))

    seen_ids = set()
    pages = []
    nmc = ntf = 0
    longest = []
    shortest = []
    tf_ans = {}

    for idea in ideas:
        iid = idea.get("id")
        label = repr(iid)
        if not iid:
            bad.append("an idea has no id")
            continue
        if iid in seen_ids:
            bad.append("two ideas are both called %s, and the miss ledger is "
                       "keyed on the id" % label)
        seen_ids.add(iid)
        if not isinstance(idea.get("page"), int):
            bad.append("idea %s has page %r, and the reread names that number "
                       "out loud" % (label, idea.get("page")))
        else:
            pages.append(idea["page"])

        vs = idea.get("versions") or []
        # Three is the floor, and it is arithmetic rather than taste: attempt
        # one spends one wording, the re-check after a miss spends a second,
        # and the retake needs a third he has not seen. With two, a re-check
        # would have to ask him the sentence he has just got wrong.
        if len(vs) < 3:
            bad.append("idea %s has %d wording(s). A review spends one on the "
                       "re-check and the retake needs an unseen one, so three "
                       "is the fewest that works" % (label, len(vs)))
        stems = set()
        for k, v in enumerate(vs):
            vl = "%s v%d" % (label, k + 1)
            t = v.get("type")
            if t not in ("mc", "tf"):
                bad.append("%s is type %r, and the page can draw mc and tf"
                           % (vl, t))
                continue
            if not str(v.get("q") or "").strip():
                bad.append("%s has no question" % vl)
            if not str(v.get("answer") or "").strip():
                bad.append("%s has no answer" % vl)
            wrong = v.get("wrong") or []
            want = 1 if t == "tf" else 3
            if len(wrong) != want:
                bad.append("%s is type %s and offers %d wrong answer(s), "
                           "which has to be %d" % (vl, t, len(wrong), want))
            o = opts_of(v)
            if len(set(o)) != len(o):
                bad.append("%s offers the same option twice: %s" % (vl, o))
            stem = " ".join(re.findall(r"[a-z0-9]+", str(v.get("q", "")).lower()))
            if stem in stems:
                bad.append("%s asks the same sentence as an earlier wording of "
                           "the same idea, so a re-check could repeat it" % vl)
            stems.add(stem)

            if t == "tf":
                ntf += 1
                tf_ans[v.get("answer")] = tf_ans.get(v.get("answer"), 0) + 1
            else:
                nmc += 1
                if wrong:
                    ans = str(v.get("answer", ""))
                    if len(ans) > max(len(str(w)) for w in wrong):
                        longest.append(vl)
                    if len(ans) < min(len(str(w)) for w in wrong):
                        shortest.append(vl)

            # Against the book, where there is a record of the book.
            #
            # For a multiple choice that is the answer. For a true/false it is
            # the question: "True" shares nothing with any page ever written,
            # and the claim being judged is in the stem, which is the thing
            # that can actually drift away from the book.
            if src and isinstance(idea.get("page"), int):
                have = onpage(src, [idea["page"]])
                what, text = ("question", v.get("q", "")) if t == "tf"                     else ("answer", v.get("answer", ""))
                if not have:
                    bad.append("%s cites page %s, which is not in the "
                               "transcription" % (vl, idea["page"]))
                elif not (words(text) & have):
                    bad.append("the %s of %s shares nothing with what was "
                               "read on page %s: %r"
                               % (what, vl, idea["page"], str(text)[:60]))

    # The ideas are listed in page order even though the mode asks them in a
    # shuffled order. The file is read by people; a jumbled file is read
    # against the book, and the book is in page order.
    back = [i + 1 for i in range(1, len(pages)) if pages[i] < pages[i - 1]]
    if back:
        bad.append("the ideas are not listed in page order: idea(s) %s step "
                   "back to an earlier page. The pages run %s"
                   % (", ".join(str(b) for b in back), pages))

    # ---- the checkpoints ----
    # They were three boxes he typed into until 30 November 2026, counted by
    # words and never read by anything. They are multiple choice now, asked
    # and marked like a quiz question -- but still practice: they do not count
    # towards the ten, and a miss on one does not send him back to the book.
    cps = spec["checkpoints"]
    CPR = spec["checkpointRules"]
    cp_n = cp_long = cp_short = 0
    if len(cps) < 1:
        bad.append("mastery mode gates the quiz behind the Stop and Think "
                   "cards, and there are none")
    if CPR.get("graded"):
        bad.append("checkpointRules.graded is true. These are practice at a "
                   "reading habit, and a page that calls them a grade is "
                   "telling him something untrue about itself")
    if CPR.get("countsTowardScore"):
        bad.append("checkpointRules.countsTowardScore is true. The pass mark "
                   "is out of the %d quiz questions and nothing else"
                   % R["questionsPerAttempt"])
    if not CPR.get("oneTry"):
        bad.append("checkpointRules.oneTry is %r, and the card gives one tap "
                   "like every other question here" % CPR.get("oneTry"))
    if not isinstance(CPR.get("answerDelaySeconds"), int) or \
            CPR["answerDelaySeconds"] < 1:
        bad.append("checkpointRules.answerDelaySeconds is %r"
                   % CPR.get("answerDelaySeconds"))
    if "minWordsPerAnswer" in CPR:
        bad.append("checkpointRules still carries minWordsPerAnswer. The "
                   "cards are multiple choice now; nothing counts words, and "
                   "a rule nothing enforces is a rule the next person will "
                   "trust")

    first_habits = None
    for n, c in enumerate(cps):
        cl = "checkpoint %d" % (n + 1)
        if not isinstance(c.get("after"), int):
            bad.append("%s has after %r, and the card prints that page number"
                       % (cl, c.get("after")))
        if not str(c.get("pages") or "").strip():
            bad.append("%s names no page range" % cl)
        qs = c.get("questions") or []
        if not qs:
            bad.append("%s asks nothing" % cl)
        if len(qs) > 3:
            bad.append("%s has %d questions, and the card draws three"
                       % (cl, len(qs)))
        if any(isinstance(q, str) for q in qs):
            bad.append("%s is still in the old shape -- a list of sentences "
                       "to type answers to. A question is an object now, with "
                       "habit, type, q, answer, wrong and pages" % cl)
            continue

        habits = []
        for k, q in enumerate(qs):
            ql = "%s q%d" % (cl, k + 1)
            habits.append(q.get("habit"))
            # The habit is the heading the card prints word for word. It is
            # the routine he does with the book, and a card that paraphrased
            # it would be teaching him a different one.
            if not str(q.get("habit") or "").strip():
                bad.append("%s has no habit heading" % ql)
            if q.get("type") not in ("mc", "tf"):
                bad.append("%s is type %r, and the card draws mc and tf"
                           % (ql, q.get("type")))
                continue
            if not str(q.get("q") or "").strip():
                bad.append("%s has no question" % ql)
            if not str(q.get("answer") or "").strip():
                bad.append("%s has no answer" % ql)
            # A wrong tap says "Check pages 151-152" and nothing else, so the
            # pages are the only way back and every question needs them.
            if not str(q.get("pages") or "").strip():
                bad.append("%s names no pages, and a wrong tap has nothing "
                           "to send him to" % ql)
            wrong = q.get("wrong") or []
            want = 1 if q.get("type") == "tf" else 3
            if len(wrong) != want:
                bad.append("%s is type %s and offers %d wrong answer(s), "
                           "which has to be %d"
                           % (ql, q.get("type"), len(wrong), want))
            o = opts_of(q)
            if len(set(o)) != len(o):
                bad.append("%s offers the same option twice: %s" % (ql, o))
            # A card covers a stretch rather than one page, so its answer is
            # checked against everything read across that stretch.
            if src and q.get("pages"):
                have = onpage(src, spread(q["pages"]))
                if not have:
                    bad.append("%s cites pages %r, which are not in the "
                               "transcription" % (ql, q["pages"]))
                else:
                    what, text = ("question", q.get("q", ""))                         if q.get("type") == "tf"                         else ("answer", q.get("answer", ""))
                    if not (words(text) & have):
                        bad.append("the %s of %s shares nothing with what was "
                                   "read on pages %s: %r"
                                   % (what, ql, q["pages"], str(text)[:60]))
            if wrong:
                cp_n += 1
                ans = str(q.get("answer", ""))
                if len(ans) > max(len(str(w)) for w in wrong):
                    cp_long += 1
                if len(ans) < min(len(str(w)) for w in wrong):
                    cp_short += 1

        # The same three habits on every card, in the same order, because the
        # routine is the point: he is learning to stop and ask himself these.
        if first_habits is None:
            first_habits = habits
        elif habits != first_habits:
            bad.append("%s asks a different set of habits from the first "
                       "card. Every card asks the same three on purpose: %s"
                       % (cl, first_habits))

    # ---- the one exemption, measured ----
    V = spec.get("verbatim") or {}
    want_long = V.get("longestAnswer")
    cap = max(1, nmc // 3)
    if len(longest) > cap:
        if want_long == len(longest) and V.get("ofMc") == nmc:
            pass                      # a known, declared, counted exemption
        else:
            bad.append(
                "the correct answer is the longest option on %d of %d "
                "multiple-choice wordings, and %d is the most this allows. "
                "Either lengthen the distractors, or -- if the bank was handed "
                "over finished and may not be rewritten -- declare it: "
                '"verbatim": {"longestAnswer": %d, "ofMc": %d, ...}. '
                "The declaration is checked against the count, so it stops "
                "matching the moment the bank changes. First few: %s"
                % (len(longest), nmc, cap, len(longest), nmc,
                   ", ".join(longest[:5])))
    if len(shortest) > cap:
        if V.get("shortestAnswer") == len(shortest) and V.get("ofMc") == nmc:
            pass
        else:
            bad.append("the correct answer is the shortest option on %d of %d "
                       "multiple-choice wordings, and %d is the most this "
                       "allows: %s"
                       % (len(shortest), nmc, cap, ", ".join(shortest[:5])))
    # The Stop and Think cards are counted on their own, because they are a
    # separate bank written at a separate time and lumping them in would let a
    # pattern in one hide behind the other's total.
    cp_cap = max(1, cp_n // 3)
    if cp_long > cp_cap:
        if V.get("cpLongestAnswer") == cp_long and V.get("ofCp") == cp_n:
            pass
        else:
            bad.append("on the Stop and Think cards the correct answer is the "
                       "longest option on %d of %d questions, and %d is the "
                       "most this allows. Declare it as "
                       '"verbatim": {"cpLongestAnswer": %d, "ofCp": %d} if '
                       "the cards may not be rewritten"
                       % (cp_long, cp_n, cp_cap, cp_long, cp_n))
    if cp_short > cp_cap:
        if V.get("cpShortestAnswer") == cp_short and V.get("ofCp") == cp_n:
            pass
        else:
            bad.append("on the Stop and Think cards the correct answer is the "
                       "shortest option on %d of %d questions" % (cp_short, cp_n))

    if ntf:
        top = max(tf_ans.values())
        if top * 3 > ntf * 2:
            which = [k for k, n in tf_ans.items() if n == top][0]
            if V.get("tfMajority") == top and V.get("ofTf") == ntf:
                pass
            else:
                bad.append("%d of the %d true/false wordings answer %r, so "
                           "%r is worth guessing. Declare it as "
                           '"verbatim": {"tfMajority": %d, "ofTf": %d} if the '
                           "bank may not be rewritten"
                           % (top, ntf, which, which, top, ntf))

    if bad:
        raise SystemExit("  refusing to build:\n    " + "\n    ".join(bad))

    return {"nmc": nmc, "ntf": ntf, "longest": longest, "shortest": shortest,
            "tf": tf_ans, "pages": pages, "cp_n": cp_n, "cp_long": cp_long}


def build(spec, here, root, out_dir, pin=None, spec_path=None):
    stats = None

    # The transcription, where the spec names one. A bank written here cites
    # it; a bank handed over finished does not, and is checked only for shape.
    src = None
    if spec.get("from"):
        src = json.load(io.open(os.path.join(here, spec["from"]),
                                encoding="utf-8"))

    if pin is not None:
        pin = str(pin).strip()
        if not re.fullmatch(r"\d{4}", pin):
            raise SystemExit("  --pin takes four digits, not %r" % pin)
        spec["pinHash"] = pin_hash(pin, spec.get("pinSalt") or "")
        if spec_path:
            # Written back so a rebuild without --pin keeps the same lock. The
            # hash goes in the file; the four digits do not, here or anywhere.
            io.open(spec_path, "w", encoding="utf-8", newline="\n").write(
                json.dumps(spec, ensure_ascii=False, indent=1) + "\n")
            print("  pin set: %s holds the hash, not the number"
                  % os.path.basename(spec_path))

    stats = check(spec, src)

    page = dict(spec)
    page.pop("verbatim", None)        # build-time bookkeeping, not page data
    page.pop("from", None)            # the transcription is checked against,
                                      # not shipped: the app never reads it

    shell = io.open(os.path.join(here, "dqm_shell.html"),
                    encoding="utf-8").read()
    out = shell.replace("DATA_GOES_HERE",
                        json.dumps(page, ensure_ascii=False, indent=1))
    out = out.replace("TITLE_GOES_HERE",
                      "%s — Don Quixote" % spec["title"])
    out = out.replace("H1_GOES_HERE", spec["h1"])
    for leftover in ("DATA_GOES_HERE", "TITLE_GOES_HERE", "H1_GOES_HERE"):
        if leftover in out:
            raise SystemExit("  %s was never filled in" % leftover)

    d = os.path.join(root, "reading", out_dir)
    os.makedirs(d, exist_ok=True)
    io.open(os.path.join(d, "index.html"), "w", encoding="utf-8",
            newline="\r\n").write(out)

    R = spec["rules"]
    nv = sum(len(i["versions"]) for i in spec["ideas"])
    print("  reading/%s  %.1f KB   [mastery]" % (out_dir, len(out) / 1024))
    print("    %d ideas, %d wordings between them (%s per idea)"
          % (len(spec["ideas"]), nv,
             "/".join(str(len(i["versions"])) for i in spec["ideas"])))
    print("    %d questions an attempt, %d to pass, %ds before the answers "
          "wake up" % (R["questionsPerAttempt"], R["passScore"],
                       R["answerDelaySeconds"]))
    print("    a miss costs %d:%02d with the book and an unseen wording, "
          "until it is right"
          % (R["rereadSeconds"] // 60, R["rereadSeconds"] % 60))
    print("    %d attempts under %d and it locks behind four digits"
          % (R["maxFailedAttemptsBeforeParent"], R["passScore"]))
    print("    %d Stop and Think cards gate it, %d multiple-choice questions "
          "between them, not scored"
          % (len(spec["checkpoints"]), stats["cp_n"]))
    print("    ideas listed in page order, %s to %s"
          % (stats["pages"][0], stats["pages"][-1]))
    if src:
        print("    every answer checked against %s" % spec["from"])
        asked = set(stats["pages"])
        art = set(int(p) for p, v in src["pages"].items() if v.get("art"))
        miss = sorted(set(int(p) for p in src["pages"]) - asked - art)
        if miss:
            print("    NOTE: no idea touches page(s) %s"
                  % ", ".join(str(m) for m in miss))
    else:
        print("    no transcription to check against: the bank was supplied")
    if stats["longest"]:
        print("    NOTE: the answer is the longest option on %d of %d "
              "multiple-choice wordings" % (len(stats["longest"]), stats["nmc"]))
    if stats["cp_long"]:
        print("    NOTE: and on %d of the %d Stop and Think questions"
              % (stats["cp_long"], stats["cp_n"]))
    if stats["ntf"]:
        print("    NOTE: true/false answers run %s"
              % ", ".join("%s x%d" % (k, v) for k, v in
                          sorted(stats["tf"].items())))
    if spec.get("verbatim"):
        print("          counted in the spec's `verbatim` block: that bank "
              "was supplied finished and may not be rewritten")

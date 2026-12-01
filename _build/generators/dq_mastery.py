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

  Three Stop and Think cards first, in order, five words a box, nobody marking
  them. The quiz does not open until all three are done.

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


def check(spec, src=None):
    """Refuse to build anything that would ask him something unanswerable, or
    that would run out of wordings part way through a review."""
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

    # The ideas are listed in page order even though the mode asks them in a
    # shuffled order. The file is read by people; a jumbled file is read
    # against the book, and the book is in page order.
    back = [i + 1 for i in range(1, len(pages)) if pages[i] < pages[i - 1]]
    if back:
        bad.append("the ideas are not listed in page order: idea(s) %s step "
                   "back to an earlier page. The pages run %s"
                   % (", ".join(str(b) for b in back), pages))

    # ---- the checkpoints ----
    cps = spec["checkpoints"]
    CPR = spec["checkpointRules"]
    if len(cps) < 1:
        bad.append("mastery mode gates the quiz behind the Stop and Think "
                   "cards, and there are none")
    if CPR.get("graded"):
        bad.append("checkpointRules.graded is true. Nothing here marks a "
                   "written answer, and a page that says it does is lying "
                   "to him")
    if not isinstance(CPR.get("minWordsPerAnswer"), int) or \
            CPR["minWordsPerAnswer"] < 1:
        bad.append("checkpointRules.minWordsPerAnswer is %r"
                   % CPR.get("minWordsPerAnswer"))
    first_qs = None
    for n, c in enumerate(cps):
        cl = "checkpoint %d" % (n + 1)
        if not isinstance(c.get("after"), int):
            bad.append("%s has after %r, and the card prints that page number"
                       % (cl, c.get("after")))
        if not str(c.get("pages") or "").strip():
            bad.append("%s names no page range" % cl)
        qs = c.get("questions") or []
        hs = c.get("hints") or []
        if not qs:
            bad.append("%s asks nothing" % cl)
        if len(hs) != len(qs):
            bad.append("%s has %d questions and %d hints"
                       % (cl, len(qs), len(hs)))
        # Three boxes on every card, the same three, because the routine is
        # the point: he is learning to stop and ask himself these, and a card
        # that asked something else would break the habit it is building.
        if first_qs is None:
            first_qs = list(qs)
        elif list(qs) != first_qs:
            bad.append("%s asks a different set of questions from the first "
                       "card. Every card asks the same three on purpose" % cl)
        if len(qs) > 3:
            bad.append("%s has %d boxes, and the page draws three" % (cl, len(qs)))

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
            "tf": tf_ans, "pages": pages}


def build(spec, here, root, out_dir, pin=None, spec_path=None):
    stats = None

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

    stats = check(spec)

    page = dict(spec)
    page.pop("verbatim", None)        # build-time bookkeeping, not page data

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
    print("    %d Stop and Think cards gate it, %d words a box"
          % (len(spec["checkpoints"]),
             spec["checkpointRules"]["minWordsPerAnswer"]))
    print("    ideas listed in page order, %s to %s"
          % (stats["pages"][0], stats["pages"][-1]))
    if stats["longest"]:
        print("    NOTE: the answer is the longest option on %d of %d "
              "multiple-choice wordings" % (len(stats["longest"]), stats["nmc"]))
    if stats["ntf"]:
        print("    NOTE: true/false answers run %s"
              % ", ".join("%s x%d" % (k, v) for k, v in
                          sorted(stats["tf"].items())))
    if stats["longest"] or stats["ntf"]:
        print("          both declared in the spec's `verbatim` block: the "
              "bank was supplied finished and may not be rewritten")

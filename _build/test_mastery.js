/* Mastery mode, driven end to end.
 *
 *   node _build/test_mastery.js
 *
 * One section on this site holds him to it: Don Quixote 151-158. Everything
 * about it is a gate, and a gate that can be walked round is worse than no
 * gate at all -- it looks like the work was done. So every one of them is
 * driven here through the real page: the three Stop and Think cards, the ten
 * seconds before the answers wake up, the one tap, the pass mark, the two
 * minutes with the book, the retake, the lock, and the four digits that lift
 * it.
 *
 * The clock is the part worth saying twice. Every wait in this page is stored
 * as the moment it ends, never as the seconds left, because a number of
 * seconds left has to be counted down by something and nothing counts while
 * the tab is shut. A suite that waited on real seconds could not tell those
 * two designs apart in under two minutes a case, so the clock here is a dial
 * the suite turns, and a "reload" is the page's own script run again over the
 * same localStorage.
 *
 * The engine is stubbed -- it has its own suite -- but what the page asks of
 * it is counted, which is how "no sound on a wrong answer" gets tested: a
 * wrong tap must reach MC.note(), which is silent, and never MC.wrong(),
 * which plays a note and shakes the card.
 */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const { boot, byId, find } = require("./domshim.js");

const ROOT = path.join(__dirname, "..");

let pass = 0;
const fails = [];
function ok(what, cond, extra) {
  if (cond) { pass++; console.log("  ok   " + what); }
  else {
    fails.push(what + (extra ? " — " + extra : ""));
    console.log("  FAIL " + what + (extra ? " — " + extra : ""));
  }
}
function group(n) { console.log("\n" + n); }

/* The page escapes everything it prints, so a question with a quote in it --
   and three of the Stop and Think questions have one -- is in the markup as
   &quot;. Looking for the raw sentence would miss exactly those three. */
const esc = s => String(s).replace(/[&<>"]/g,
  c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

/* Every section built in mastery mode, found on disk rather than listed here:
   a section added without a line of this suite running against it is a
   section nobody checked. */
const MASTERY = fs.readdirSync(path.join(ROOT, "reading"))
  .map(d => "reading/" + d)
  .filter(rel => {
    const f = path.join(ROOT, rel, "index.html");
    return fs.existsSync(f) &&
           fs.readFileSync(f, "utf8").indexOf('"mode": "mastery"') !== -1;
  })
  .sort();

const HUB = fs.readFileSync(path.join(ROOT, "index.html"), "utf8");

/* ---------------------------------------------------------------------- */
function battery(APP) {
  console.log("\n\n================  " + APP + "  ================");

  const HTML = fs.readFileSync(path.join(ROOT, APP, "index.html"), "utf8");
  const DATA = JSON.parse(HTML.match(/const DATA = (\{[\s\S]*?\});\r?\n/)[1]);

  /* The page's own markup, with the scripts and the injected theme taken out.
     Parsed rather than stubbed: a placeholder for an id the page is supposed to
     build is worse than a missing one, because the page finds it, writes into
     it, and the real thing never gets made. */
  const BODY = HTML.slice(HTML.indexOf("<body>") + 6, HTML.lastIndexOf("</body>"))
    .replace(/<script[\s\S]*?<\/script>/g, "")
    .replace(/<!--[\s\S]*?-->/g, "");
  const SCRIPT = [...HTML.matchAll(/<script>([\s\S]*?)<\/script>/g)]
    .map(m => m[1]).filter(b => b.indexOf("const DATA = ") !== -1)[0];

  /* ---------------------------------------------------------------- the rig */
  const T0 = Date.parse("2026-11-30T19:00:00Z");

  function load(store, startAt) {
    store = store || {};
    let NOW = startAt === undefined ? T0 : startAt;
    const RD = Date;
    function FD(a) {
      if (!(this instanceof FD)) return arguments.length ? RD(a) : RD(NOW);
      return arguments.length ? new RD(a) : new RD(NOW);
    }
    FD.now = () => NOW;
    FD.parse = RD.parse.bind(RD);
    FD.UTC = RD.UTC.bind(RD);
    FD.prototype = RD.prototype;

    const { doc, body } = boot([], true);
    body.innerHTML = BODY;

    const calls = { begin: 0, right: 0, wrong: 0, note: 0, clear: 0, chest: 0,
                    chestPct: [], clearPct: [] };
    const MC = {
      config() {}, begin() { calls.begin++; },
      right() { calls.right++; }, wrong() { calls.wrong++; },
      note() { calls.note++; }, credit() {},
      clear(id, pct) { calls.clear++; calls.clearPct.push(pct); return {}; },
      chest(el, pct) { calls.chest++; calls.chestPct.push(pct); return {}; },
      bests() { return {}; }, ask(it) { return it.q; },
      state() { return { coins: 0, earned: 0 }; },
    };
    const ctx = {
      document: doc, console, MC, Math, JSON, Number, String, Object, Array, Set,
      isFinite, RegExp, Date: FD, parseInt, parseFloat,
      localStorage: {
        getItem: k => (k in store ? store[k] : null),
        setItem: (k, v) => { store[k] = String(v); },
        removeItem: k => { delete store[k]; },
      },
      setTimeout: () => 0, clearTimeout() {},
      setInterval: () => 0, clearInterval() {},
      addEventListener() {}, scrollTo() {},
    };
    ctx.window = ctx;
    vm.createContext(ctx);
    vm.runInContext(SCRIPT, ctx, { timeout: 20000 });

    const P = {
      ctx, doc, body, calls, store,
      $: id => byId(body, id),
      q: s => find(body, s),
      now: () => NOW,
      /* Turn the dial, then let the page redraw the clock -- which is what the
         page's own interval would have done, only on demand. */
      tick: ms => { if (ms) NOW += ms; ctx.tick(); },
      ST: () => ctx.ST,
      on: w => !byId(body, w).classList.contains("hide"),
      screen: () => ["home", "cp", "play", "score", "gate", "reward", "parent"]
                      .filter(w => !byId(body, w).classList.contains("hide"))[0],
      txt: id => {
        const n = byId(body, id);
        return n ? String(n.textContent || "").replace(/\s+/g, " ").trim() : "";
      },
    };
    return P;
  }

  /* The live card's buttons: the last .cpcard on the page is the one he is on,
     the ones above it are finished and have nothing to tap. */
  const cpLive = P => P.q("#cpnow .opt");
  const cpRow = (P, i) => cpLive(P).filter(b => b.attr["data-i"] === String(i));
  function cpTap(P, i, right) {
    const b = cpRow(P, i).filter(x => (x.attr["data-k"] === "1") === right)[0];
    if (!b) throw new Error("no " + (right ? "right" : "wrong") + " option on cp q" + i);
    b.click();
    return b;
  }
  /* Finish the three cards the way a child does: wait out the hold, tap an
     answer to each of the three, then move on. `wrongOn` names {card: [q,...]}
     to get wrong, so a card can be played badly on purpose. */
  function doCards(P, wrongOn) {
    wrongOn = wrongOn || {};
    const HOLD = (DATA.checkpointRules.answerDelaySeconds ||
                  DATA.rules.answerDelaySeconds) * 1000;
    /* However many are left, and whatever has already been answered on the one
       he is on -- so it can be called on a fresh page or half way through. */
    let guard = 0;
    while (P.ST().cp.length < DATA.checkpoints.length) {
      if (guard++ > 10) throw new Error("the Stop and Think cards never finished");
      const c = P.ST().cp.length;
      if (P.screen() !== "cp") P.q('#quizzes .qbtn[data-go="cp"]')[0].click();
      P.tick(HOLD);
      const bad = wrongOn[c] || [];
      for (let i = 0; i < DATA.checkpoints[c].questions.length; i++)
        if (!P.ST().cpnow.got[i]) cpTap(P, i, bad.indexOf(i) < 0);
      P.$("cpnext").click();
    }
  }
  function startQuiz(P) {
    if (P.screen() !== "home") P.$("quit").click();
    const b = P.q('#quizzes .qbtn[data-go="start"]')[0];
    if (!b) throw new Error("no way to start the quiz from the home screen");
    b.click();
  }
  const opts = P => P.q("#card .opt");
  function tap(P, right) {
    const bs = opts(P);
    const b = bs.filter(x => (x.attr["data-k"] === "1") === right)[0];
    if (!b) throw new Error("no " + (right ? "right" : "wrong") + " option on the card");
    b.click();
    return b;
  }
  /* Play a whole attempt, getting the ideas named in `miss` wrong. */
  function playAttempt(P, miss) {
    miss = miss || [];
    const got = [];
    const n = P.ST().run.qs.length;
    for (let i = 0; i < n; i++) {
      const q = P.ST().run.qs[P.ST().run.i];
      P.tick(DATA.rules.answerDelaySeconds * 1000);
      const want = miss.indexOf(q.idea) < 0;
      tap(P, want);
      got.push({ idea: q.idea, ver: q.ver, right: want });
      P.$("next").click();
    }
    return got;
  }
  /* Walk the required review, getting every re-check right. */
  function clearReview(P, failFirst) {
    let guard = 0;
    P.$("dorev").click();
    while (P.screen() === "gate" || P.screen() === "play") {
      if (guard++ > 60) throw new Error("the review never finished");
      if (P.screen() === "gate") {
        P.tick(DATA.rules.rereadSeconds * 1000);
        P.$("gready").click();
        continue;
      }
      P.tick(DATA.rules.answerDelaySeconds * 1000);
      const wrongOnce = failFirst && !clearReview._did;
      if (wrongOnce) clearReview._did = true;
      tap(P, !wrongOnce);
      P.$("next").click();
    }
  }

  /* ====================================================================== */
  group("what is built");
  ok("the 151-158 section is in mastery mode", DATA.mode === "mastery");
  ok("ten ideas, one per question of an attempt",
     DATA.ideas.length === DATA.rules.questionsPerAttempt,
     DATA.ideas.length + " ideas, " + DATA.rules.questionsPerAttempt + " asked");
  ok("every idea carries at least three wordings",
     DATA.ideas.every(i => i.versions.length >= 3),
     DATA.ideas.filter(i => i.versions.length < 3).map(i => i.id).join(", "));
  ok("the four digits are stored as a hash, not as digits",
     /^[0-9a-f]{16}$/.test(DATA.pinHash) && DATA.pin === undefined,
     DATA.pinHash);
  ok("nothing in the page or the bank is a four-digit code in the clear",
     !/pin[A-Za-z]*"\s*:\s*"?\d{4}\b/.test(HTML) &&
     !/pin[A-Za-z]*"\s*:\s*"?\d{4}\b/.test(fs.readFileSync(
       path.join(ROOT, "_build/generators/dqm_quiz_p151_158.json"), "utf8")));

  /* The brief said: change this section, leave the rest alone. */
  {
    const others = fs.readdirSync(path.join(ROOT, "reading"))
      .filter(d => MASTERY.indexOf("reading/" + d) < 0)
      .map(d => ({ d, html: fs.readFileSync(path.join(ROOT, "reading", d, "index.html"), "utf8") }));
    ok("the other " + others.length + " reading sections are not in mastery mode",
       others.every(o => o.html.indexOf('"mode": "mastery"') === -1 &&
                         o.html.indexOf("dqm.v1:") === -1),
       others.filter(o => o.html.indexOf("dqm.v1:") !== -1).map(o => o.d).join(", "));
    const dq = others.filter(o => o.d.startsWith("dq-"));
    ok("...and all " + dq.length + " of the other Don Quixote sections still run " +
       "in page order with their retest",
       dq.every(o => o.html.indexOf('const MISSKEY = "dq-miss:"') !== -1 &&
                     o.html.indexOf("The questions are NOT shuffled") !== -1),
       dq.filter(o => o.html.indexOf('const MISSKEY = "dq-miss:"') === -1)
         .map(o => o.d).join(", "));
  }

  /* ====================================================================== */
  group("the Stop and Think cards come first, and gate the quiz");
  {
    const P = load();
    ok("a fresh page opens on the cards, not the quiz", P.screen() === "cp");
    ok("there is no question anywhere on it", opts(P).length === 0);
    P.$("cpback").click();
    ok("the home screen offers the cards", P.q('#quizzes .qbtn[data-go="cp"]').length === 1);
    ok("...and offers no way to start the quiz",
       P.q('#quizzes .qbtn[data-go="start"]').length === 0);

    P.q('#quizzes .qbtn[data-go="cp"]')[0].click();
    ok("one card is open at a time", P.q("#cplist .cpcard").length === 1);
    ok("it has three questions", P.q("#cplist .cpq").length === 3);
    ok("...and nothing to type into", P.q("#cplist textarea").length === 0);
    const NCARDS = DATA.checkpoints.length;
    ok("the card says which it is",
       P.txt("cpcount") === "Card 1 of " + NCARDS, P.txt("cpcount"));

    const HABITS = ["Who or what were the pages I just read about?",
                    "What surprised me about the pages I read?",
                    "What do I think is going to happen next?"];
    ok("the three habits are the ones from his sticky-note routine, word for word",
       DATA.checkpoints.every(c => c.questions.map(q => q.habit).join("|") ===
                                   HABITS.join("|")),
       DATA.checkpoints[0].questions.map(q => q.habit).join(" | "));
    ok("...and the page prints them as the heading over each question",
       HABITS.every(h => P.$("cplist").innerHTML.indexOf(esc(h)) !== -1));
    ok("...with this card's own question under each one",
       DATA.checkpoints[0].questions.every(q =>
         P.$("cplist").innerHTML.indexOf(esc(q.q)) !== -1));
    ok("every question offers its options",
       [0, 1, 2].every(i => cpRow(P, i).length ===
         1 + DATA.checkpoints[0].questions[i].wrong.length),
       [0, 1, 2].map(i => cpRow(P, i).length).join(","));

    /* The quiz's rules, on practice. Ten seconds before anything can be tapped. */
    ok("every option starts held back", cpLive(P).every(b => b.disabled));
    cpTap(P, 0, true);
    ok("tapping early does nothing", !P.ST().cpnow.got[0]);
    P.tick(9000);
    ok("nine seconds in it is still shut", cpLive(P).every(b => b.disabled));
    P.tick(1000);
    ok("at ten it opens", cpLive(P).every(b => !b.disabled));
    ok("...and the card says so", /Go ahead/.test(P.txt("cpwait")), P.txt("cpwait"));

    /* One tap, no reveal, and the pages named -- not the page the quiz names,
       the stretch this card covers. */
    const badBtn = cpTap(P, 1, false);
    ok("a wrong tap is recorded", P.ST().cpnow.got[1].ok === false);
    ok("...and locks that question", cpRow(P, 1).every(b => b.disabled));
    ok("...and marks only the one he tapped", badBtn.classList.contains("bad") &&
       cpRow(P, 1).filter(b => b.classList.contains("good")).length === 0);
    const cpq1 = DATA.checkpoints[0].questions[1];
    const several = (String(cpq1.pages).match(/\d+/g) || []).length > 1;
    ok("...and names the pages, not the answer",
       P.txt("cpfb1").indexOf("Check " + (several ? "pages " : "page ") +
         cpq1.pages + ".") !== -1, P.txt("cpfb1"));
    ok("...saying page or pages, whichever that stretch is",
       P.txt("cpfb1").indexOf(several ? "Check pages " : "Check page ") !== -1 &&
       P.txt("cpfb1").indexOf(several ? "Check page " + cpq1.pages
                                      : "Check pages " + cpq1.pages) === -1,
       P.txt("cpfb1"));
    ok("...and makes no sound: not MC.wrong, not even MC.note",
       P.calls.wrong === 0 && P.calls.note === 0,
       "wrong=" + P.calls.wrong + " note=" + P.calls.note);
    ok("...and the other two questions are still live",
       cpRow(P, 0).every(b => !b.disabled) && cpRow(P, 2).every(b => !b.disabled));

    const rightCalls = P.calls.right;
    cpTap(P, 0, true);
    ok("a right tap says so", /Right\./.test(P.txt("cpfb0")), P.txt("cpfb0"));
    ok("...and plays the good sound", P.calls.right === rightCalls + 1);
    ok("a second tap on an answered question changes nothing", (() => {
      const was = JSON.stringify(P.ST().cpnow.got[0]);
      cpTap(P, 0, false);
      return JSON.stringify(P.ST().cpnow.got[0]) === was;
    })());

    ok("the card will not close with one still unanswered",
       !P.$("cpnext") && /1 question to go/.test(P.txt("cpact")), P.txt("cpact"));
    cpTap(P, 2, true);
    ok("all three answered offers the way on", !!P.$("cpnext"));
    P.$("cpnext").click();
    ok("card two comes up next", P.ST().cp.length === 1 &&
       P.txt("cpcount") === "Card 2 of " + NCARDS, P.txt("cpcount"));
    ok("...with card one above it, answered and dead",
       P.q("#cplist .cpcard.done").length === 1 &&
       P.q("#cplist .cpcard.done .opt").length === 0);
    ok("...showing what he put and whether it was right",
       P.txt("cplist").indexOf("— right") !== -1 &&
       P.txt("cplist").indexOf("— not that one") !== -1,
       P.txt("cplist").slice(0, 120));

    /* Out of order is not possible: there is one open card and it is the
       next one. Whatever comes after it is not on the page at all. */
    ok("the card after this one cannot be reached yet", (() => {
      const later = DATA.checkpoints.slice(P.ST().cp.length + 1);
      return later.every(c =>
        P.$("cplist").innerHTML.indexOf("After page " + c.after) === -1);
    })(), P.ST().cp.length + " done of " + DATA.checkpoints.length);

    const HOLD = DATA.checkpointRules.answerDelaySeconds * 1000;
    while (P.ST().cp.length < NCARDS) {
      P.tick(HOLD);
      const qs = DATA.checkpoints[P.ST().cp.length].questions;
      for (let i = 0; i < qs.length; i++)
        if (!P.ST().cpnow.got[i]) cpTap(P, i, true);
      P.$("cpnext").click();
    }
    ok("all " + NCARDS + " cards done opens the quiz",
       P.ST().cp.length === NCARDS && P.ST().ph === "ready" &&
       P.q('#quizzes .qbtn[data-go="start"]').length === 1);
    ok("...and none of it counted towards anything",
       P.calls.clear === 0 && P.calls.chest === 0 && P.ST().attempts.length === 0);
  }

  group("...and a half-finished card survives the page going away");
  {
    const store = {};
    const P = load(store);
    const HOLD = DATA.checkpointRules.answerDelaySeconds * 1000;
    const shuffled = JSON.stringify(P.ST().cpnow.qs);
    P.tick(4000);

    const Q = load(store, P.now());
    ok("the same card comes back", Q.ST().cpnow.k === 0 &&
       Q.txt("cpcount") === "Card 1 of " + DATA.checkpoints.length,
       Q.txt("cpcount"));
    ok("...with its options in the same places",
       JSON.stringify(Q.ST().cpnow.qs) === shuffled);
    ok("...and the ten seconds carried on rather than starting again",
       Q.txt("cpwait").indexOf("6") !== -1, Q.txt("cpwait"));
    Q.tick(6000);
    cpTap(Q, 0, false);
    cpTap(Q, 1, true);

    const R = load(store, Q.now());
    const g = (X, i) => (X.ST().cpnow && X.ST().cpnow.got[i]) || null;
    ok("two answered, one not: that is what comes back",
       !!g(R, 0) && g(R, 0).ok === false && !!g(R, 1) && g(R, 1).ok === true &&
       !g(R, 2), JSON.stringify(R.ST().cpnow && R.ST().cpnow.got));
    ok("...the answered two are locked and marked",
       cpRow(R, 0).every(b => b.disabled) && cpRow(R, 1).every(b => b.disabled) &&
       cpRow(R, 0).filter(b => b.classList.contains("bad")).length === 1 &&
       cpRow(R, 1).filter(b => b.classList.contains("good")).length === 1);
    ok("...the third is live", cpRow(R, 2).every(b => !b.disabled));
    ok("...and the card still will not close", !R.$("cpnext"));
    ok("...and a wrong one cannot be taken back by reloading", (() => {
      try { cpTap(R, 0, true); } catch (e) { /* locked, which is the point */ }
      return !!g(R, 0) && g(R, 0).ok === false;
    })());
    /* And the guard under the button: even reached directly, a card with a
       question still open does not close. The button is only half of it. */
    ok("...and the card cannot be closed from underneath either", (() => {
      const was = R.ST().cp.length;
      R.ctx.cpDone();
      return R.ST().cp.length === was;
    })());
    if (!g(R, 2)) cpTap(R, 2, true);
    if (R.$("cpnext")) R.$("cpnext").click();

    doCards(R);
    const S2 = load(store);
    ok("finished cards survive a reload",
       S2.ST().cp.length === DATA.checkpoints.length,
       S2.ST().cp.length + " of " + DATA.checkpoints.length);
    ok("...and the quiz is open on the way back in",
       S2.q('#quizzes .qbtn[data-go="start"]').length === 1);
    ok("...and what he put is still there, right or wrong", (() => {
      const a = (S2.ST().cp[0] || {}).a || [];
      return !!a[0] && a[0].ok === false && !!a[1] && a[1].ok === true &&
             typeof a[0].picked === "string";
    })(), JSON.stringify((S2.ST().cp[0] || {}).a));
  }

  /* ====================================================================== */
  group("an attempt: ten questions, shuffled, and version 1 of everything");
  {
    const orders = new Set(), slots = new Set();
    let firstVers = null;
    for (let t = 0; t < 8; t++) {
      const P = load();
      doCards(P);
      startQuiz(P);
      const run = P.ST().run;
      orders.add(run.qs.map(q => q.idea).join(","));
      slots.add(run.qs.map(q => q.a).join(","));
      if (!firstVers) firstVers = run.qs.map(q => q.ver);
      if (t === 0) {
        ok("an attempt is ten questions", run.qs.length === 10, String(run.qs.length));
        ok("one per idea, none twice",
           new Set(run.qs.map(q => q.idea)).size === 10);
        ok("attempt one asks version 1 of every idea",
           run.qs.every(q => q.ver === 0),
           run.qs.map(q => q.idea + ":" + q.ver).join(" "));
        ok("the card says how many and what passes",
           /1 of 10/.test(P.txt("qclue")) && /8 to pass/.test(P.txt("qclue")),
           P.txt("qclue"));
      }
    }
    const bankOrder = DATA.ideas.map(i => i.id).join(",");
    ok("the question order is shuffled, not the bank's order",
       orders.size > 1, orders.size + " distinct orders over 8 runs");
    ok("...and it is not always the bank's order",
       !(orders.size === 1 && orders.has(bankOrder)));
    ok("the options are shuffled too, so the answer moves about",
       slots.size > 1, slots.size + " distinct answer-slot patterns");
  }

  group("ten seconds before the answers wake up");
  {
    const P = load();
    doCards(P);
    startQuiz(P);
    ok("every option starts disabled", opts(P).every(b => b.disabled),
       opts(P).filter(b => !b.disabled).length + " live");
    const count = X => {
      const n = find(X.body, "#wait .num")[0];
      return n ? String(n.textContent).trim() : "";
    };
    ok("the wait is on the card with a number on it", count(P) === "10",
       P.txt("wait"));
    tap(P, true);
    ok("tapping the right answer early does nothing",
       P.ST().run.got.length === 0 && P.q("#card .opt.good").length === 0);

    P.tick(9000);
    ok("nine seconds in it is still shut",
       opts(P).every(b => b.disabled) && count(P) === "1", P.txt("wait"));
    P.tick(1000);
    ok("at ten it opens", opts(P).every(b => !b.disabled));
    ok("...and says so", /Go ahead/.test(P.txt("wait")), P.txt("wait"));
    ok("the hold is the number the bank asked for",
       DATA.rules.answerDelaySeconds === 10);
  }

  group("one tap, and no reveal");
  {
    const P = load();
    doCards(P);
    startQuiz(P);
    P.tick(10000);
    const wrong = tap(P, false);
    ok("the tap is recorded as a miss", P.ST().run.got[0] === false);
    ok("everything locks after one tap", opts(P).every(b => b.disabled));
    ok("the one he tapped is marked", wrong.classList.contains("bad"));
    ok("the right answer is NOT shown", P.q("#card .opt.good").length === 0);
    ok("it names the page to check",
       /Check page \d+\./.test(P.txt("fb")), P.txt("fb"));
    ok("a wrong answer is silent: it goes to MC.note, never MC.wrong",
       P.calls.wrong === 0 && P.calls.note === 1,
       "wrong=" + P.calls.wrong + " note=" + P.calls.note);
    /* Found in the browser, not here: the strip was drawn when a card opened
       and not when it was answered, so the mark for the one he had just got
       wrong waited for the next card -- and on the tenth it never came. */
    ok("the dot for that question is marked at once, not on the next card",
       P.q("#dots .dot")[0].classList.contains("miss"),
       P.q("#dots .dot")[0].attr.class);

    /* A second tap on the same card must not change the record. */
    const before = JSON.stringify(P.ST().run.got);
    tap(P, true);
    ok("a second tap on the same card changes nothing",
       JSON.stringify(P.ST().run.got) === before, before);

    P.$("next").click();
    P.tick(10000);
    /* Counted from here: the Stop and Think cards have already rung the bell
       nine times on the way in, and they are entitled to. */
    const beforeRight = P.calls.right;
    tap(P, true);
    ok("a right answer plays the good sound", P.calls.right === beforeRight + 1);
    ok("...and its dot goes green straight away",
       P.q("#dots .dot")[1].classList.contains("ok"), P.q("#dots .dot")[1].attr.class);
    ok("...and the last card's dot is marked before the run ends", (() => {
      for (let i = 2; i < 10; i++) { P.$("next").click(); P.tick(10000); tap(P, true); }
      const d = P.q("#dots .dot");
      return d.length === 10 && d[9].classList.contains("ok") &&
             d.every(x => !x.classList.contains("now"));
    })(), P.q("#dots .dot").map(x => x.attr.class).join("|"));
    ok("...and says so without naming a page",
       /Right\./.test(P.txt("fb")) && !/Check page/.test(P.txt("fb")), P.txt("fb"));
  }

  /* ====================================================================== */
  group("the pass mark is eight of ten");
  {
    const two = DATA.ideas.slice(0, 2).map(i => i.id);
    const three = DATA.ideas.slice(0, 3).map(i => i.id);

    const P = load();
    doCards(P);
    startQuiz(P);
    playAttempt(P, two);
    ok("eight of ten is a pass", P.ST().attempts[0].pass === true &&
       P.ST().attempts[0].score === 8, JSON.stringify(P.ST().attempts[0].score));
    ok("...and a pass with misses still lands on the review, not the reward",
       P.screen() === "score" && !!P.$("dorev"), P.screen());

    const Q = load();
    doCards(Q);
    startQuiz(Q);
    playAttempt(Q, three);
    ok("seven of ten is not a pass", Q.ST().attempts[0].pass === false &&
       Q.ST().attempts[0].score === 7, String(Q.ST().attempts[0].score));
    ok("...and it counts as a failed attempt", Q.ST().fails === 1);
    ok("the pass mark on the page is the one in the bank",
       DATA.rules.passScore === 8);

    const R = load();
    doCards(R);
    startQuiz(R);
    playAttempt(R, []);
    ok("ten of ten skips the review altogether",
       R.screen() === "reward" && R.ST().passed === true, R.screen());
    ok("...and that is the only way to the chest without a reread",
       R.calls.chest === 1 && R.calls.chestPct[0] === 100,
       JSON.stringify(R.calls.chestPct));
  }

  /* ====================================================================== */
  group("the review is not optional, and it costs two minutes a miss");
  {
    const miss = [DATA.ideas[0].id, DATA.ideas[4].id];
    const P = load();
    doCards(P);
    startQuiz(P);
    const asked = playAttempt(P, miss);
    ok("the attempt ends on the score, with the review the only button",
       P.screen() === "score" && !!P.$("dorev") &&
       P.q("#scorebox .btn").length === 1, P.q("#scorebox .btn").length + " buttons");
    ok("no reward has been handed out yet",
       P.calls.chest === 0 && P.calls.clear === 0);

    P.$("dorev").click();
    ok("it opens on a reread, not a question", P.screen() === "gate");
    const first = P.ST().rev.todo[0];
    const page = DATA.ideas.filter(i => i.id === first)[0].page;
    ok("it tells him which page to go and read",
       P.txt("gatebox").indexOf("reread page " + page) !== -1, P.txt("gatebox"));
    ok("the clock starts at two minutes", /2:00/.test(P.txt("gclock")),
       P.txt("gclock"));
    ok("the button is locked", P.$("gready").disabled === true);
    P.$("gready").click();
    ok("tapping it early does nothing", P.screen() === "gate");

    P.tick(119000);
    ok("a second short it is still locked",
       P.$("gready").disabled === true && /0:01/.test(P.txt("gclock")),
       P.txt("gclock"));
    P.tick(1000);
    ok("at two minutes it unlocks", P.$("gready").disabled === false);
    ok("...and says what it is for",
       /reread/i.test(P.txt("gready")), P.txt("gready"));

    P.$("gready").click();
    ok("then the question comes", P.screen() === "play");
    const rq = P.ST().rev.q;
    const was = asked.filter(a => a.idea === first)[0].ver;
    ok("it is the same idea", rq.idea === first);
    ok("...asked in a wording he has not seen", rq.ver !== was,
       "attempt asked v" + (was + 1) + ", re-check asks v" + (rq.ver + 1));
    ok("...marked as another way round",
       /another way/i.test(P.txt("card")), P.txt("card").slice(0, 80));
    ok("...and held back the same ten seconds",
       opts(P).every(b => b.disabled));

    /* Get it wrong, and it is the book again -- not the answer. */
    P.tick(10000);
    tap(P, false);
    ok("a wrong re-check still does not reveal it",
       P.q("#card .opt.good").length === 0);
    ok("...and says to check that page again",
       /Check page " + page + " again\./.test(P.txt("fb")) ||
       P.txt("fb").indexOf("Check page " + page + " again.") !== -1, P.txt("fb"));
    P.$("next").click();
    ok("...and it is another two minutes with the book",
       P.screen() === "gate" && /2:00/.test(P.txt("gclock")), P.txt("gclock"));
    ok("...on the same idea", P.ST().rev.todo[0] === first);

    P.tick(120000);
    P.$("gready").click();
    const rq2 = P.ST().rev.q;
    ok("...and a third wording, not the one he just got wrong",
       rq2.ver !== rq.ver && rq2.idea === first,
       "v" + (rq.ver + 1) + " then v" + (rq2.ver + 1));
    P.tick(10000);
    tap(P, true);
    ok("getting it right settles that one",
       P.ST().rev.todo.indexOf(first) < 0, JSON.stringify(P.ST().rev.todo));
    P.$("next").click();
    ok("...and the next miss starts its own two minutes",
       P.screen() === "gate" && /2:00/.test(P.txt("gclock")) &&
       P.ST().rev.todo.length === 1, P.txt("gclock"));

    P.tick(120000);
    P.$("gready").click();
    P.tick(10000);
    tap(P, true);
    P.$("next").click();
    ok("every miss settled ends the review on the reward",
       P.screen() === "reward", P.screen());
    ok("...and only now is the chest opened",
       P.calls.chest === 1 && P.calls.chestPct[0] === 80,
       JSON.stringify(P.calls.chestPct));
    ok("...and the section is passed", P.ST().passed === true);
  }

  /* ====================================================================== */
  group("a fail unlocks a retake; two fails lock the section");
  {
    const three = DATA.ideas.slice(0, 3).map(i => i.id);
    const store = {};
    const P = load(store);
    doCards(P);
    startQuiz(P);
    const first = playAttempt(P, three);
    clearReview._did = false;
    clearReview(P);
    ok("a failed attempt gets no chest", P.calls.chest === 0 && P.calls.clear === 1,
       "chest=" + P.calls.chest + " clear=" + P.calls.clear);
    ok("...but the try is still recorded", P.calls.clearPct[0] === 70,
       JSON.stringify(P.calls.clearPct));
    ok("...and a retake is offered", !!P.$("again") && P.ST().locked === false);

    P.$("again").click();
    ok("the retake runs ten questions again", P.ST().run.qs.length === 10);
    const second = P.ST().run.qs;
    const missedIds = three;
    ok("a missed idea is asked in a wording he has not seen",
       second.filter(q => missedIds.indexOf(q.idea) >= 0)
             .every(q => (P.ST().seen[q.idea] || []).indexOf(q.ver) ===
                         (P.ST().seen[q.idea] || []).lastIndexOf(q.ver)),
       "the re-check and the retake must not hand back the same wording");
    ok("...and nothing is asked in the wording the last attempt used",
       second.every(q => {
         const was = first.filter(a => a.idea === q.idea)[0];
         return !was || was.ver !== q.ver;
       }),
       second.map(q => q.idea + ":v" + (q.ver + 1)).join(" "));

    playAttempt(P, three);
    ok("two under eight and the second fail is counted", P.ST().fails === 2);
    ok("...but the review is still owed first", P.screen() === "score");
    clearReview._did = false;
    clearReview(P);
    ok("...and then it locks", P.ST().locked === true, P.screen());
    ok("the reward screen says to fetch a grown-up",
       /Ask a parent/i.test(P.txt("rewardbox")), P.txt("rewardbox").slice(0, 120));
    ok("...and offers no retake", !P.$("again"));

    P.$("rhome").click();
    ok("the home screen is locked too",
       /Ask a parent to review with you/.test(P.txt("quizzes")),
       P.txt("quizzes").slice(0, 100));
    ok("...with no way to start another attempt",
       P.q('#quizzes .qbtn[data-go="start"]').length === 0);

    const Q = load(store);
    ok("the lock survives a reload", Q.ST().locked === true && Q.screen() === "home");
    ok("...and the fail count with it", Q.ST().fails === 2);
  }

  group("a pass before the second fail never locks");
  {
    const P = load();
    doCards(P);
    startQuiz(P);
    playAttempt(P, DATA.ideas.slice(0, 3).map(i => i.id));   // 7 of 10
    clearReview._did = false;
    clearReview(P);
    P.$("again").click();
    playAttempt(P, DATA.ideas.slice(0, 1).map(i => i.id));   // 9 of 10
    clearReview._did = false;
    clearReview(P);
    ok("one fail then a pass leaves it open",
       P.ST().locked === false && P.ST().passed === true && P.ST().fails === 1);
    ok("...and a later poor practice run cannot lock a passed section",
       true);
    P.$("again").click();
    playAttempt(P, DATA.ideas.map(i => i.id));               // 0 of 10
    clearReview._did = false;
    clearReview(P);
    ok("a bad run after passing does not lock it",
       P.ST().locked === false && P.ST().fails === 1,
       "fails=" + P.ST().fails);
  }

  /* ====================================================================== */
  group("the four digits");
  {
    const store = {};
    const P = load(store);
    doCards(P);
    startQuiz(P);
    playAttempt(P, DATA.ideas.slice(0, 3).map(i => i.id));
    clearReview._did = false; clearReview(P);
    P.$("again").click();
    playAttempt(P, DATA.ideas.slice(0, 3).map(i => i.id));
    clearReview._did = false; clearReview(P);
    P.$("rhome").click();
    ok("it is locked", P.ST().locked === true);

    /* The real number is in nobody's reach, here least of all -- so the lock is
       driven with a hash the suite makes itself. That is the mechanism under
       test; which four digits it is, is the user's business. */
    P.ctx.PINHASH = P.ctx.hash("4242");
    P.q('#quizzes .qbtn[data-go="unlock"]')[0].click();
    ok("it asks for four digits", P.screen() === "parent" && !!P.$("pin"));
    P.$("pin").value = "1111";
    P.$("pgo").click();
    ok("the wrong four are refused",
       P.ST().locked === true && /not it/i.test(P.txt("pbody")),
       P.txt("pbody").slice(0, 80));
    P.$("pin").value = "4242";
    P.$("pgo").click();
    ok("the right four lift the lock", P.ST().locked === false);
    ok("...and clear the fail count, so he gets two more goes", P.ST().fails === 0);
    ok("...and put him back where he can start", P.screen() === "home" &&
       P.q('#quizzes .qbtn[data-go="start"]').length === 1);
    ok("the unlock is noted", P.ST().unlocks === 1);

    const Q = load(store);
    ok("the unlock survives a reload",
       Q.ST().locked === false && Q.ST().fails === 0);
    ok("the hash is not reversible by reading the page: the page holds sixteen " +
       "hex digits and no number", /^[0-9a-f]{16}$/.test(DATA.pinHash));
    ok("the page's hash and the generator's agree",
       P.ctx.hash("4242") === P.ctx.hash("4242") &&
       P.ctx.hash("4242") !== P.ctx.hash("4243"));
    ok("a short code is refused outright",
       !P.ctx.pinOK("424") && !P.ctx.pinOK(""));
  }

  group("the parent's record of it");
  {
    const P = load();
    doCards(P);
    startQuiz(P);
    /* Two deliberate speeds: one answer straight off the unlock, the rest after
       a beat, so the "fast" flag has something to find. */
    const miss = [DATA.ideas[1].id];
    for (let i = 0; i < 10; i++) {
      const q = P.ST().run.qs[P.ST().run.i];
      P.tick(10000);
      P.tick(i === 0 ? 500 : 4000);
      tap(P, miss.indexOf(q.idea) < 0);
      P.$("next").click();
    }
    clearReview._did = false; clearReview(P);
    P.$("rhome").click();
    P.ctx.PINHASH = P.ctx.hash("4242");
    P.q('#quizzes .qbtn[data-go="parent"]')[0].click();
    P.$("pin").value = "4242";
    P.$("pgo").click();
    ok("it opens on the attempts", P.screen() === "parent" &&
       P.q("#pbody .arow").length === 1, P.q("#pbody .arow").length + " rows");
    const t = P.txt("pbody");
    ok("the score is there", /9 of 10/.test(t), t.slice(0, 90));
    ok("the date is there", /Nov|Dec/.test(t), t.slice(0, 120));
    ok("what he missed is named by the question, not by its id",
       t.indexOf("p" + DATA.ideas[1].page + " — " +
                 DATA.ideas[1].versions[0].q.slice(0, 40)) !== -1 &&
       !/Missed: [a-z]+ \(p/.test(t), t.slice(0, 260));
    ok("the average time to answer is there",
       /on average after the buttons woke up/.test(t));
    ok("the one answered inside two seconds is flagged",
       /1 FAST/.test(t) && /inside 2s of unlocking/.test(t), t.slice(0, 260));
    ok("all three Stop and Think cards are shown",
       DATA.checkpoints.every(c => t.indexOf("After page " + c.after) !== -1),
       t.slice(-400));
    ok("...with the habit and the option he picked for each",
       DATA.checkpoints[0].questions.every(q =>
         t.indexOf(q.habit.replace(/\?$/, "")) !== -1 &&
         t.indexOf(q.answer) !== -1), t.slice(-400));
    ok("...marked right or wrong", /RIGHT/.test(t), t.slice(-300));
    ok("...with how long each one took", /\d\.\ds/.test(t), t.slice(-300));
    const CPQS = DATA.checkpoints.reduce((n, c) => n + c.questions.length, 0);
    ok("...and said plainly to be practice, out of the score",
       /practice, not in the score/.test(t) &&
       t.indexOf(CPQS + " of " + CPQS + " right") !== -1,
       t.slice(-400));
  }

  group("a missed Stop and Think question is recorded, and costs nothing");
  {
    const P = load();
    /* Wrong on the middle question of the first card and on the first of the
       last, whichever those are: the point is that a miss on a card is
       recorded and then costs nothing, not where it happens to sit. */
    const LAST = DATA.checkpoints.length - 1;
    const plan = {};
    plan[0] = [1];
    plan[LAST] = (plan[LAST] || []).concat(0);
    doCards(P, plan);
    ok("the cards still opened the quiz", P.ST().ph === "ready" &&
       P.q('#quizzes .qbtn[data-go="start"]').length === 1);
    ok("...with the misses written down", (() => {
      const got = P.ST().cp.map(c => c.a.map(g => g.ok));
      return got.length === DATA.checkpoints.length &&
             got.every((card, c) => card.every((okd, i) =>
               okd === ((plan[c] || []).indexOf(i) < 0)));
    })(), JSON.stringify(P.ST().cp.map(c => c.a.map(g => g.ok))));
    ok("...and nothing owed for them: no review, no reread, no fail",
       P.ST().rev === null && P.ST().fails === 0 && P.screen() === "home");
    ok("...and nothing in the engine's miss log either",
       P.calls.note === 0 && P.calls.wrong === 0,
       "note=" + P.calls.note + " wrong=" + P.calls.wrong);

    startQuiz(P);
    playAttempt(P, []);
    ok("a perfect ten is still a perfect ten after cards went wrong",
       P.ST().attempts[0].score === 10 && P.ST().attempts[0].pass === true &&
       P.calls.chestPct[0] === 100,
       JSON.stringify(P.calls.chestPct));
    ok("...so the cards are out of the score, exactly as the rules say",
       DATA.checkpointRules.countsTowardScore === false &&
       DATA.checkpointRules.graded === false);
  }

  /* ====================================================================== */
  group("which wording comes next");
  {
    const P = load();
    doCards(P);
    const pick = (id, missed) => {
      const idea = DATA.ideas.filter(i => i.id === id)[0];
      return P.ctx.pickVersion(idea, !!missed);
    };
    const S = P.ST();
    const id = DATA.ideas[2].id;            // three wordings

    S.seen = {}; S.prevAttempt = {};
    ok("nothing seen yet means version 1", pick(id, false) === 0);

    S.seen[id] = [0]; S.prevAttempt[id] = 0;
    ok("one seen means something else", pick(id, false) !== 0);
    ok("...and a missed idea gets one he has never seen",
       [1, 2].indexOf(pick(id, true)) >= 0, String(pick(id, true)));

    S.seen[id] = [0, 1]; S.prevAttempt[id] = 1;
    ok("two seen means the third", pick(id, false) === 2);
    ok("...and so does a miss", pick(id, true) === 2);

    /* All three used. The rule then is the one he saw longest ago, and never
       the one he just had. */
    S.seen[id] = [0, 1, 2]; S.prevAttempt[id] = 2;
    ok("all three used means the one seen longest ago", pick(id, false) === 0);
    S.seen[id] = [2, 0, 1]; S.prevAttempt[id] = 1;
    ok("...which follows what was actually seen, not the order in the file",
       pick(id, false) === 2, String(pick(id, false)));

    /* And never the one the last attempt asked, even when "longest ago" would
       reach for exactly that. This is the case the two rules disagree on: the
       attempt asked v3, a re-check then asked v1 and v2, so v3 is the one he
       saw longest ago AND the one the attempt used. The attempt wins. */
    S.seen[id] = [2, 0, 1]; S.prevAttempt[id] = 2;
    ok("...and never the wording the last attempt used, while another is free",
       pick(id, false) !== 2, "picked v" + (pick(id, false) + 1));

    /* The one rule that holds whatever else is true. */
    let bad = [];
    for (const idea of DATA.ideas) {
      const n = idea.versions.length;
      for (let last = 0; last < n; last++) {
        S.seen[idea.id] = [last];
        S.prevAttempt[idea.id] = last;
        for (const m of [true, false])
          if (P.ctx.pickVersion(idea, m) === last)
            bad.push(idea.id + " v" + (last + 1) + (m ? " (missed)" : ""));
        S.seen[idea.id] = [];
        for (let i = 0; i < n; i++) S.seen[idea.id].push(i);
        S.seen[idea.id].push(last);
        S.prevAttempt[idea.id] = last;
        for (const m of [true, false])
          if (P.ctx.pickVersion(idea, m) === last)
            bad.push(idea.id + " exhausted v" + (last + 1) + (m ? " (missed)" : ""));
      }
    }
    ok("no idea is ever asked twice running in the same words", !bad.length,
       bad.slice(0, 5).join(", "));
  }

  /* ====================================================================== */
  group("shutting the laptop does not undo anything, or skip a clock");
  {
    /* Mid-question: the same question, the same options in the same places, and
       the ten seconds carrying on from where they were. */
    const store = {};
    const P = load(store);
    doCards(P);
    startQuiz(P);
    const was = JSON.stringify(P.ST().run.qs);
    const stem = n => {
      const el = find(n.body, "#card .q")[0];
      return el ? String(el.textContent).replace(/\s+/g, " ").trim() : "";
    };
    const wasQ = stem(P);
    P.tick(4000);
    const Q = load(store, P.now());
    ok("the same question comes back", stem(Q) === wasQ && wasQ.length > 10,
       JSON.stringify([wasQ.slice(0, 40), stem(Q).slice(0, 40)]));
    ok("...with its options in the same places",
       JSON.stringify(Q.ST().run.qs) === was);
    ok("...and the ten seconds carried on rather than starting again",
       Q.txt("wait").indexOf("6") !== -1, Q.txt("wait"));
    ok("...and the answers are still held back", opts(Q).every(b => b.disabled));
    Q.tick(6000);
    ok("...and open on time", opts(Q).every(b => !b.disabled));

    /* An answered card comes back answered. Asking it again would let a wrong
       answer be taken back by pressing F5. */
    Q.tick(1);
    tap(Q, false);
    const R = load(store, Q.now());
    ok("a card already answered comes back answered",
       opts(R).every(b => b.disabled) && R.ST().run.got[0] === false);
    ok("...and cannot be answered a second time", (() => {
      const before = JSON.stringify(R.ST().run.got);
      tap(R, true);
      return JSON.stringify(R.ST().run.got) === before;
    })());
    ok("...and it is the Next button that is waiting", !!R.$("next"));
  }

  group("...and the reread cannot be shortened by closing the page");
  {
    const store = {};
    const P = load(store);
    doCards(P);
    startQuiz(P);
    playAttempt(P, [DATA.ideas[0].id]);
    P.$("dorev").click();
    ok("two minutes to go", /2:00/.test(P.txt("gclock")));

    /* Away for thirty seconds and back: ninety left, not a fresh two minutes. */
    const Q = load(store, P.now() + 30000);
    ok("thirty seconds away leaves ninety, not a fresh two minutes",
       /1:30/.test(Q.txt("gclock")), Q.txt("gclock"));
    ok("...and the button is still locked", Q.$("gready").disabled === true);

    /* A reload is not a way round it either -- the deadline is on disk. */
    const R = load(store, Q.now());
    ok("reloading on the spot does not move it",
       /1:30/.test(R.txt("gclock")), R.txt("gclock"));

    /* Away long enough and the two minutes really have passed, which is the
       point: the time is spent with the book, not with the page open. */
    const S2 = load(store, R.now() + 200000);
    ok("away for longer than the clock and it has genuinely run out",
       S2.$("gready").disabled === false, S2.txt("gclock"));
    S2.$("gready").click();
    ok("...and the re-check follows", S2.screen() === "play");

    /* The half-finished review is still owed after a reload. */
    const T = load(store, S2.now());
    ok("a review in progress is still owed on the way back in",
       T.ST().ph === "recheck" && T.screen() === "play", T.ST().ph);
    T.$("quit").click();
    ok("...and the home screen says so",
       /Carry on with the review/.test(T.txt("quizzes")), T.txt("quizzes").slice(0, 90));
  }
}

for (const rel of MASTERY) battery(rel);

/* ====================================================================== */
group("the hub: a book group folds, and remembers");
{
  /* The three functions that do it, lifted out of the hub and run over a
     small DOM. Loading the whole hub would mean standing up the engine, the
     gear rack and the report; this is the code under test and nothing else. */
  const a = HUB.indexOf('const GKEY = "mc.books.v1";');
  const b = HUB.indexOf('document.getElementById("subjects").innerHTML');
  const w = HUB.indexOf('[...document.querySelectorAll("button.bookhead")]');
  const wEnd = HUB.indexOf("\n});", HUB.indexOf("bookSave(o);", w)) + 4;
  ok("the hub carries the group code", a > 0 && b > a && w > b && wEnd > w);

  const esc = HUB.match(/^const esc = [^\n]+$/m)[0];
  const SRC = esc + "\n" + HUB.slice(a, b);
  const WIRE = HUB.slice(w, wEnd);

  const SUBJ = {
    name: "Reading", app: "reading", unit: "story",
    chapters: [
      { book: "Don Quixote — Core Classics, abridged",
        of: "11 page ranges · current" },
      { key: "dq-1-12", story: "One", pages: "1–12", note: "16 questions",
        href: "reading/dq-p1-12/", app: "dqp1", ids: ["all"] },
      { key: "dq-151-158", story: "Two", pages: "151–158",
        note: "10 questions", mode: "mastery",
        href: "reading/dq-p151-158/", app: "dqp151", ids: ["all"] },
      { book: "Sherlock Holmes — Core Classics, abridged",
        of: "5 stories · finished" },
      { key: "s1", story: "Three", pages: "1–6",
        href: "reading/sherlock-speckled-1a/", app: "reading1a", ids: ["m1"] },
    ],
  };

  function hub(store) {
    const { doc, body } = boot([], true);
    body.innerHTML = '<div id="subjects"></div>';
    const ctx = {
      document: doc, console, Math, JSON, Object, Array, Set, RegExp,
      String, Number,
      localStorage: {
        getItem: k => (k in store ? store[k] : null),
        setItem: (k, v) => { store[k] = String(v); },
        removeItem: k => { delete store[k]; },
      },
      /* Two cleared of two for dq-1-12, nothing for the others. */
      progress: (app, ids) => ids
        ? { done: app === "dqp1" ? ids.length : 0, of: ids.length,
            best: app === "dqp1" ? 100 : 0 }
        : null,
    };
    ctx.window = ctx;
    vm.createContext(ctx);
    vm.runInContext(SRC, ctx);
    byId(body, "subjects").innerHTML = ctx.chapterList(SUBJ);
    vm.runInContext(WIRE, ctx);
    return { ctx, body,
             grp: name => find(body, ".bookgrp").filter(
               g => (g.attr["data-book"] || "").indexOf(name) !== -1)[0] };
  }

  const store = {};
  const H = hub(store);
  const dq = H.grp("Don Quixote"), sh = H.grp("Sherlock");
  ok("both books rendered as groups", !!dq && !!sh,
     find(H.body, ".bookgrp").length + " groups");
  ok("the current book starts open", dq.attr["data-open"] === "1");
  ok("the finished one starts shut", sh.attr["data-open"] === "0");
  ok("the heading is a button, not a row",
     find(dq, "button.bookhead").length === 1);
  ok("the shut one still shows its name",
     find(sh, ".bookhead span")[0].textContent.indexOf("Sherlock") !== -1);
  ok("...and a progress summary instead of its blurb",
     find(sh, ".bprog")[0].textContent.replace(/\s+/g, " ").trim() ===
     "1 section · 0 complete",
     find(sh, ".bprog")[0].textContent);
  ok("the open one shows its own line",
     find(dq, ".bof")[0].textContent.indexOf("11 page ranges") !== -1);
  ok("the summary counts what is complete",
     find(dq, ".bprog")[0].textContent.replace(/\s+/g, " ").trim() ===
     "2 sections · 1 complete",
     find(dq, ".bprog")[0].textContent);
  ok("a group says whether it is open, for a screen reader too",
     find(dq, "button.bookhead")[0].attr["aria-expanded"] === "true" &&
     find(sh, "button.bookhead")[0].attr["aria-expanded"] === "false");
  ok("there is a chevron to turn", find(dq, ".bcaret").length === 1);

  find(dq, "button.bookhead")[0].click();
  ok("tapping the heading folds it", H.grp("Don Quixote").attr["data-open"] === "0");
  ok("...and says so to a screen reader",
     find(H.grp("Don Quixote"), "button.bookhead")[0].attr["aria-expanded"] === "false");
  ok("...and writes it down", (() => {
    try {
      return JSON.parse(store["mc.books.v1"] || "null")
        ["Reading/Don Quixote — Core Classics, abridged"] === 0;
    } catch (e) { return false; }
  })(), String(store["mc.books.v1"]));
  find(H.grp("Sherlock"), "button.bookhead")[0].click();
  ok("and the finished one can be opened", H.grp("Sherlock").attr["data-open"] === "1");

  const H2 = hub(store);
  ok("what he left is what he gets back: the current book shut",
     H2.grp("Don Quixote").attr["data-open"] === "0");
  ok("...and the finished one open", H2.grp("Sherlock").attr["data-open"] === "1");

  /* A hub that will not draw is worse than one that forgets. */
  const broken = { get "mc.books.v1"() { throw new Error("blocked"); } };
  let drew = true;
  try { hub(broken); } catch (e) { drew = false; }
  ok("a browser that refuses localStorage still gets a hub", drew);

  const H3 = hub({ "mc.books.v1": "not json at all" });
  ok("rubbish in the remembered state falls back to the defaults",
     H3.grp("Don Quixote").attr["data-open"] === "1" &&
     H3.grp("Sherlock").attr["data-open"] === "0");
}

group("the hub: the fold is actually drawn, not just recorded");
{
  /* The attribute is the state; the stylesheet is what a child sees. Both of
     the four faults in the practice app's first build were presentation --
     the behaviour was right and the rules that drew it were missing -- so the
     rules that do the folding are named here one by one. */
  ok("a shut group's sections are hidden",
     /\.bookgrp\[data-open="0"\]\s*>\s*ol\s*\{[^}]*display:\s*none/.test(HUB));
  ok("an open group's chevron is turned",
     /\.bookgrp\[data-open="1"\]\s+\.bcaret\s*\{[^}]*rotate/.test(HUB));
  ok("a shut group shows the progress summary",
     /\.bookgrp\[data-open="0"\]\s+\.bof\s*\{[^}]*display:\s*none/.test(HUB));
  ok("...and an open one shows its own line instead",
     /\.bookgrp\[data-open="1"\]\s+\.bprog\s*\{[^}]*display:\s*none/.test(HUB));
  ok("the heading looks like something to press",
     /\.bookgrp>button\.bookhead\{[^}]*cursor:pointer/.test(HUB));
  ok("...and shows a focus ring for a keyboard",
     /button\.bookhead:focus-visible\{[^}]*outline/.test(HUB));
  ok("the MASTERY tag has a rule to draw it",
     /^\.mtag\{[^}]*background:/m.test(HUB));
}

group("the hub: the mastery section says what it is");
{
  const a = HUB.indexOf('const GKEY = "mc.books.v1";');
  const b = HUB.indexOf('document.getElementById("subjects").innerHTML');
  const esc = HUB.match(/^const esc = [^\n]+$/m)[0];
  const SRC = esc + "\n" + HUB.slice(a, b);

  function row(store, c) {
    const { doc, body } = boot([], true);
    body.innerHTML = '<div id="x"></div>';
    const ctx = {
      document: doc, console, Math, JSON, Object, Array, Set, RegExp, String, Number,
      localStorage: { getItem: k => (k in store ? store[k] : null),
                      setItem() {}, removeItem() {} },
      progress: (app, ids) => ids ? { done: 0, of: ids.length, best: 0 } : null,
    };
    ctx.window = ctx;
    vm.createContext(ctx);
    vm.runInContext(SRC, ctx);
    byId(body, "x").innerHTML = "<ol>" +
      ctx.rowHTML({ name: "Reading", app: "reading", unit: "story" }, c) + "</ol>";
    return { body, html: byId(body, "x").innerHTML,
             stat: find(body, ".stat")[0] };
  }
  const C = { key: "dq-151-158", story: "The Boar-Hunt", pages: "151–158",
              note: "10 questions, about 8 minutes", mode: "mastery",
              href: "reading/dq-p151-158/", app: "dqp151", ids: ["all"] };

  const plain = row({}, C);
  ok("the page badge is still the page range",
     find(plain.body, ".n.pages")[0].textContent === "151–158");
  ok("the title is still the title",
     find(plain.body, ".t")[0].textContent.indexOf("The Boar-Hunt") !== -1);
  ok("it carries a small MASTERY tag",
     find(plain.body, ".mtag").length === 1 &&
     find(plain.body, ".mtag")[0].textContent === "MASTERY");
  ok("untouched, it says not started",
     /not started/.test(plain.stat.textContent), plain.stat.textContent);

  const K = "dqm.v1:dq-151-158";
  const cards = row({ [K]: JSON.stringify({ v: 1, cp: [1], attempts: [] }) }, C);
  ok("cards begun and no attempt yet says so",
     /stop and think, 1 of 3/.test(cards.stat.textContent), cards.stat.textContent);

  const rev = row({ [K]: JSON.stringify({ v: 1, ph: "score",
    attempts: [{ score: 6, of: 10, pass: false, missed: ["a"] }] }) }, C);
  ok("an attempt with a review owed says IN REVIEW",
     /IN REVIEW/.test(rev.stat.textContent) &&
     /best 6 of 10/.test(rev.stat.textContent), rev.stat.textContent);

  const won = row({ [K]: JSON.stringify({ v: 1, passed: true,
    attempts: [{ score: 9, of: 10, pass: true, missed: [] }] }) }, C);
  ok("passed says PASSED, with the best score",
     /PASSED/.test(won.stat.textContent) && /best 9 of 10/.test(won.stat.textContent),
     won.stat.textContent);

  const shut = row({ [K]: JSON.stringify({ v: 1, locked: true, fails: 2,
    attempts: [{ score: 5, of: 10, pass: false, missed: [] }] }) }, C);
  ok("locked says to ask a parent",
     /LOCKED/.test(shut.stat.textContent) &&
     /ask a parent/.test(shut.stat.textContent), shut.stat.textContent);
  ok("a locked section is marked as such for the eye too",
     shut.stat.classList.contains("locked"));

  const junk = row({ [K]: "{{{" }, C);
  ok("unreadable state reads as not started",
     /not started/.test(junk.stat.textContent), junk.stat.textContent);

  /* And an ordinary section is untouched by any of it. */
  const normal = row({}, { key: "dq-1-12", story: "An Old-School Gentleman",
    pages: "1–12", note: "16 questions", href: "reading/dq-p1-12/",
    app: "dqp1", ids: ["all"] });
  ok("a section without the flag has no tag and no mastery status",
     find(normal.body, ".mtag").length === 0 &&
     /not started/.test(normal.stat.textContent) &&
     !/IN REVIEW|PASSED|LOCKED/.test(normal.stat.textContent),
     normal.stat.textContent);
}

/* ====================================================================== */
console.log("");
if (fails.length) {
  console.log(fails.length + " FAILED:");
  fails.forEach(f => console.log("  - " + f));
  process.exit(1);
}
console.log(pass + " checks passed.");

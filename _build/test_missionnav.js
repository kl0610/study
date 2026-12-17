/* The mission shell — science and reading — actually clicked.
 *
 * These two subjects judged a multiple choice the instant a button was touched,
 * so a mis-tap was a wrong answer, and there was no way backwards or past a
 * question at all. History and math have asked for the answer to be confirmed
 * for months. This drives the real page through a small DOM and asserts on what
 * it renders: that choosing an option does not yet cost anything, that the
 * Check button is what judges, that Back and Skip are under every question, and
 * that a skipped question is a zero the results stop to mention.
 *
 *   node test_missionnav.js
 */
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const { boot, find, byId } = require("./domshim.js");

let pass = 0;
const fails = [];
function ok(what, cond, extra) {
  if (cond) { pass++; console.log("  ok   " + what); }
  else { fails.push(what); console.log("  FAIL " + what + (extra ? " — " + extra : "")); }
}
function group(n) { console.log("\n" + n); }

/* Load one app and hand back the live page. The engine is stubbed — it has its
   own suite — and everything else on the page runs for real. */
function load(rel) {
  const html = fs.readFileSync(path.join(__dirname, "..", rel, "index.html"), "utf8");
  /* Exactly what the mission shell's own markup carries, and nothing else. The
     card's insides — #body, #act, #fb, #go, #next — are the page's to create,
     and a placeholder for any of them would be found and written into instead. */
  const { doc, body } = boot(["home", "play", "done", "missions", "vids", "foot",
    "mname", "mtag", "dots", "card", "quit", "quit2", "dtag", "scorebox",
    "drawer", "scrim", "dtitle", "dcite", "dbody", "dfoot", "dclose"], true);
  const store = {};
  const ticks = [];
  const calls = { begin: 0, right: 0, wrong: 0 };
  const MC = {
    config() {}, begin() { calls.begin++; }, right() { calls.right++; },
    wrong() { calls.wrong++; }, credit() {}, note() {}, clear() { return {}; },
    chest() {}, bests() { return {}; }, ask(it) { return it.q; },
    state() { return { coins: 0, earned: 0, dragons: 0, beacon: { lit: false } }; },
    owns() { return false; }, equipped() { return null; },
  };
  const ctx = {
    document: doc, console, MC,
    addEventListener() {}, scrollTo() {},
    localStorage: { getItem: k => (k in store ? store[k] : null),
                    setItem: (k, v) => { store[k] = String(v); } },
    setTimeout: () => 0, clearTimeout() {},
    /* A miss starts a minute's clock. The interval is held rather than run, so
       a test can tick it by hand — nothing here waits sixty real seconds. */
    setInterval: (fn) => ticks.push(fn),
    clearInterval: (h) => { if (h) ticks[h - 1] = null; },
    Math, JSON, Date, Number, String, Object, Array, Set, isFinite, RegExp,
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  const blocks = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)]
                   .map(m => m[1]).filter(b => !/Minecraft theme layer/.test(b));
  for (const b of blocks) vm.runInContext(b, ctx, { timeout: 20000 });
  const DATA = JSON.parse(html.match(/const DATA = (\{[\s\S]*?\});\r?\n/)[1]);
  return { ctx, doc, body, calls, DATA,
           $: id => byId(body, id), q: s => find(body, s),
           tick: n => { for (let i = 0; i < n; i++)
                          ticks.slice().forEach(f => { if (f) f(); }); },
           text: () => JSON.stringify(body.innerHTML) };
}

/* The app escapes its option text before putting it on a button, so matching
   the answer against the rendered markup has to escape it the same way. */
function escHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
/* Which option is the right one, read from the data rather than guessed by
   clicking: the app shuffles the order, and two tries is now all a question
   gets, so a suite that hunted for the answer by trying them would run out. */
function answerText(P, i) {
  const it = P.DATA.missions[0].items[i];
  const v = it.vs && it.vs.length ? Object.assign({}, it, it.vs[0]) : it;
  return v.opts[v.a];
}
function rightIndex(P, i) {
  const want = escHtml(answerText(P, i));
  return P.q(".opt").findIndex(o => (o.innerHTML || "").indexOf(want) !== -1);
}

/* Start the first mission. The home screen builds the mission buttons and wires
   them, so this is the same route a child takes. */
function startFirst(P) {
  const m = P.q(".mission")[0];
  if (!m) throw new Error("no mission button on the home screen");
  m.click();
}

/* Skip forward to the first multiple choice, which is what the change is about.
   Not every app opens on one, and a select-all also renders .opt buttons and
   also offers a Check — so the type has to come from the data, not the markup.
   Reading the first .opt it found was how this suite first went wrong. */
function pickQuestion(P) {
  const items = P.DATA.missions[0].items;
  const want = items.findIndex(i => i.type === "pick");
  if (want < 0) throw new Error("no multiple choice in this app at all");
  for (let i = 0; i < want; i++) P.$("navnext").click();
  return want;
}

for (const rel of ["science/g5-matter-ch5", "science/g5-matter-ch6",
                   "science/g5-matter-ch1", "reading/sherlock-speckled-1"]) {
  const P = load(rel);
  const N = P.DATA.missions[0].items.length;

  group(rel + " — choosing is not answering");
  startFirst(P);
  const qi = pickQuestion(P);
  const opts = P.q(".opt");
  ok("the question renders its options", opts.length >= 2, opts.length + " options");
  const go = P.$("go");
  ok("there is a Check button", !!go && /Check my answer/.test(go.innerHTML || go.textContent || ""));
  ok("it starts disabled — nothing is chosen yet", !!go && go.disabled === true);

  opts[0].click();
  ok("choosing an option marks it chosen", opts[0].classList.contains("sel"));
  ok("...and costs nothing yet", P.calls.right === 0 && P.calls.wrong === 0);
  ok("...and arms the Check button", P.$("go").disabled === false);

  opts[1].click();
  ok("choosing a second option moves the choice", !opts[0].classList.contains("sel") &&
     opts[1].classList.contains("sel"));
  ok("...and still costs nothing", P.calls.right === 0 && P.calls.wrong === 0);

  group(rel + " — checking is answering");
  /* The answer is read out of the data, not hunted for by clicking. Two tries
     is all a question gets now, so a suite that went through the options until
     one landed would be asserting on a question that had been set aside. */
  const r1 = rightIndex(P, qi);
  ok("the right answer is on one of the buttons", r1 >= 0,
     escHtml(answerText(P, qi)).slice(0, 60));
  P.q(".opt")[r1].click();
  P.$("go").click();
  ok("checking the right one scores it", P.calls.right === 1);
  ok("...and nothing counted as a miss", P.calls.wrong === 0);
  ok("the right one is marked right", P.q(".opt").some(o => o.classList.contains("good")));
  ok("and the way onward appears", !!P.$("next"));

  group(rel + " — Back and Skip are on every question");
  ok("there is a nav row", !!P.$("nav"));
  ok("Back is there", !!P.$("navback"));
  ok("Skip or Next is there", !!P.$("navnext"));
  ok("the position is shown", /\bof " + "" + N + "\b|of " + N/.test(P.q(".navpos")[0].innerHTML) ||
     P.q(".navpos")[0].innerHTML.indexOf("of " + N) !== -1,
     P.q(".navpos")[0].innerHTML);

  group(rel + " — a question can be left and come back to");
  P.$("next").click();                       /* on to question 2 */
  ok("Back is now offered", P.$("navback").disabled !== true);
  P.$("navback").click();                    /* and back to question 1 */
  ok("the answered question is replayed, not asked again",
     P.q(".opt").some(o => o.classList.contains("good")));
  ok("...with its buttons dead", P.q(".opt").every(o => o.disabled === true));
  ok("...and the way onward still live", !!P.$("next") && P.$("next").disabled === false);
  ok("...and it did not score twice", P.calls.right === 1);

  /* MC-MISS — a fresh page for each of these. A question that went by after
     two tries cannot be put back, and the minute cannot be hurried from
     outside: the interval is held by the shim and ticked by hand. */
  group(rel + " — a first miss shuts the question for a minute");
  const A = load(rel);
  startFirst(A);
  const ai = pickQuestion(A);
  const ar = rightIndex(A, ai);
  const awrong = A.q(".opt").map((_, i) => i).filter(i => i !== ar);
  A.q(".opt")[awrong[0]].click(); A.$("go").click();
  ok("a wrong check counts as a miss", A.calls.wrong === 1);
  ok("the option he ruled out is struck off", A.q(".opt")[awrong[0]].classList.contains("out"));
  ok("the book does not open itself any more",
     A.$("drawer").classList.contains("on") === false);
  ok("nothing on the card is marked as the answer",
     A.q(".opt").every(o => !o.classList.contains("good")));
  ok("the page it is on is named instead", /class="pagehint"/.test(A.$("fb").innerHTML),
     A.$("fb").innerHTML.slice(0, 160));
  ok("...and the page named is the one the passage came off",
     A.$("fb").innerHTML.indexOf(
       escHtml(A.DATA.passages[A.DATA.missions[0].items[ai].p].cite)) !== -1);
  ok("a clock is running", !!A.$("clock"));
  ok("...and it says what it is counting to",
     /until you can answer again/.test(A.$("clock").innerHTML || ""),
     A.$("clock").innerHTML);

  /* The whole point of the minute: it is shut while it runs. */
  ok("the card is marked shut", A.$("body").classList.contains("locked"));
  ok("every option is dead", A.q(".opt").every(o => o.disabled === true));
  ok("...and so is the Check button", A.$("go").disabled === true);
  A.q(".opt")[ar].click();
  ok("tapping the right answer does nothing", !A.q(".opt")[ar].classList.contains("sel"));
  A.$("go").click();
  ok("...and checking does nothing either", A.calls.wrong === 1 && A.calls.right === 0);
  ok("the book can still be opened by hand", !!A.$("read"));

  group(rel + " — and opens again when it runs down");
  A.tick(60);
  ok("the clock says he can go again",
     /another go/.test(A.$("clock").innerHTML || ""), A.$("clock").innerHTML);
  ok("the card is no longer marked shut", !A.$("body").classList.contains("locked"));
  ok("the options he has not ruled out are live",
     A.q(".opt").filter(o => !o.classList.contains("out")).every(o => o.disabled !== true));
  ok("...and the one he ruled out stays ruled out",
     A.q(".opt")[awrong[0]].disabled === true);
  A.q(".opt")[ar].click();
  ok("the right answer can be chosen now", A.q(".opt")[ar].classList.contains("sel"));
  A.$("go").click();
  ok("...and it is taken on the second go", A.calls.right === 1);

  group(rel + " — a second miss goes straight to the next question");
  const B = load(rel);
  B.ctx.__SECONDS = 0;          /* no lock, so both tries can be driven at once */
  startFirst(B);
  const bi = pickQuestion(B);
  const br = rightIndex(B, bi);
  const bwrong = B.q(".opt").map((_, i) => i).filter(i => i !== br);
  const wasAt = B.q(".navpos")[0].innerHTML;
  B.q(".opt")[bwrong[0]].click(); B.$("go").click();
  ok("the first miss leaves the question open", !!B.$("go"));
  ok("...and with the clock off there is none", !B.$("clock"));
  B.q(".opt")[bwrong[1]].click(); B.$("go").click();
  ok("the second miss counts", B.calls.wrong === 2);
  ok("...and the next question is already up",
     B.q(".navpos")[0].innerHTML !== wasAt,
     wasAt + " -> " + B.q(".navpos")[0].innerHTML);
  ok("...with no card left to sit on", !B.$("next"));
  ok("...and the book was never opened on it",
     B.$("drawer").classList.contains("on") === false);

  group(rel + " — and it is not handed back if he walks into it");
  B.$("navback").click();
  ok("going back does not ask it again", !B.q(".opt").length,
     B.$("body").innerHTML.slice(0, 120));
  ok("...and offers no book on that page", !B.$("read"));
  ok("...and says where it has gone", /end/.test(B.$("body").innerHTML),
     B.$("body").innerHTML.slice(0, 160));
  ok("...and it did not score", B.calls.right === 0);

  /* One more question answered cleanly before finishing, so the run at the end
     is genuinely just the missed one and not the whole paper over again. */
  const bitems = B.DATA.missions[0].items;
  const bj = bitems.findIndex((it, i) => i > bi && it.type === "pick");
  if (bj >= 0) {
    for (let i = bi; i < bj; i++) B.$("navnext").click();
    const bjr = rightIndex(B, bj);
    B.q(".opt")[bjr].click(); B.$("go").click();
  }
  ok("a second question goes in cleanly, to have something to compare against",
     bj < 0 || B.calls.right === 1, "right=" + B.calls.right);

  group(rel + " — the misses are waiting at the end");
  let bguard = 0;
  while (bguard++ < N + 4) {
    const n = B.$("next") || B.$("navnext");
    if (!n) break;
    n.click();
    if (B.$("anyway")) { B.$("anyway").click(); break; }
    if (B.$("scorebox").innerHTML) break;
  }
  const bscore = B.$("scorebox").innerHTML;
  ok("the results appear", bscore.length > 0);
  ok("the question that went by is counted, not called unanswered",
     /went by after two tries/.test(bscore), bscore.slice(0, 200));
  ok("...and a run of just the missed ones is offered", !!B.$("justmiss"));
  B.$("justmiss").click();
  const bof = +(B.q(".navpos")[0].innerHTML.match(/of (\d+)/) || [0, 0])[1];
  ok("...which is shorter than the whole thing", bof > 0 && bof < N,
     B.q(".navpos")[0].innerHTML + " of " + N);
  ok("...and says it is a second look", /second look/.test(B.$("card").innerHTML));

  group(rel + " — nothing unanswered slips past");
  /* Skip everything that is left and try to finish. */
  let guard = 0;
  while (guard++ < N + 4) {
    const n = P.$("next") || P.$("navnext");
    if (!n) break;
    n.click();
    if (P.$("goback")) break;
  }
  ok("finishing stops on the skipped questions", !!P.$("goback"),
     "no notice appeared after skipping to the end");
  ok("...and offers to go to the first one", /Go to question \d+/.test(P.$("goback").innerHTML));
  ok("...and lets him finish anyway", !!P.$("anyway"));
  P.$("anyway").click();
  const score = P.$("scorebox").innerHTML;
  ok("the results appear", score.length > 0);
  ok("a skipped question is counted as skipped", /Skipped|left unanswered/.test(score), score.slice(0, 120));
  ok("and one right out of " + N + " is not a pass",
     /(\d+)%/.test(score) && +score.match(/(\d+)%/)[1] < 75,
     (score.match(/(\d+)%/) || [])[0]);
}

console.log("\n" + pass + " assertions passed" + (fails.length ? ", " + fails.length + " FAILED" : ""));
process.exit(fails.length ? 1 : 0);

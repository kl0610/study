#!/usr/bin/env python3
"""
Injects the Minecraft theme layer (theme/mc.css + theme/mc.js) into all four
study apps and patches their call sites.

    python3 build_theme.py [--inline]

Default links sprites by relative path (../../assets/) so the 264 KB of art is
downloaded once and browser-cached across all four apps. --inline base64s the
sprites into each file instead, which keeps every app a single offline file at
a cost of roughly +360 KB each.

Idempotent: re-running on already-themed files is a no-op for the injection and
the patches are all exact-match, so a second run reports "already themed".
"""

import base64, io, json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import review

# Runs either from a folder holding study/ + theme/, or from inside study/_build/.
HERE   = pathlib.Path(__file__).resolve().parent
if (HERE / "study").is_dir():
    STUDY, THEME = HERE / "study", HERE / "theme"
elif HERE.name == "_build":
    STUDY, THEME = HERE.parent, HERE
else:
    sys.exit("run me from the folder holding study/, or from study/_build/")
ASSETS = STUDY / "assets"

INLINE  = "--inline" in sys.argv
RETHEME = "--retheme" in sys.argv

# ---------------------------------------------------------------- call sites

def mission_app(s, name):
    """Science Ch1, Science Ch2 and the Sherlock passage are one program with
    three data files, so they take one set of hooks: persisted best badges on
    the picker, a heart refill entering a mission, a right/wrong beat per item,
    and the chest above the score ring.

    Only Ch1 was ever wired. Ch2 and the reading app were handed the engine and
    a config but no call sites at all, so nothing they did reached MC — no ore,
    no chest, no dragon, whatever the dragon target said. Routing all three
    through here is what fixes that, and stops them drifting apart again."""
    p = Patcher(s, name)
    # the picker's "best X%" badges were in-memory only and forgot everything
    # on reload; MC has been persisting the same numbers all along
    p.at('const best = {};', after__raw='const best = MC.bests();')
    p.at('<button class="mission" style="--c:${COLORS[i]}" data-m="${i}"',
         after__raw='<button class="mission ${best[m.id]==null?\'\':'
                    '(best[m.id]>=75?\'mc-cleared\':\'mc-tried\')}"'
                    ' style="--c:${COLORS[i]}" data-m="${i}"')
    p.at('${best[m.id]!=null?`<span class="badge">best ${best[m.id]}%</span>`:""}',
         after__raw='${best[m.id]!=null?`<span class="badge mc-best'
                    '${best[m.id]>=75?" mc-done":""}">${best[m.id]>=75?"CLEARED &middot; ":""}'
                    'best ${best[m.id]}%</span>`:""}')
    p.at('function start(i){\n  M = DATA.missions[i]; idx=0; log=[];',
         after='\n  MC.begin();')
    p.at('function miss(it,msg){\n',
         after='  MC.wrong(M.id+"-"+idx);\n')
    p.at('function win(it){\n',
         after='  MC.right(M.id+"-"+idx);\n')
    # results: chest goes in above the score ring
    p.at('  $("pick").onclick=home;\n  show("done");',
         before='  MC.chest($("scorebox"), pct, {id:M.id,\n'
                '    boss: DATA.missions.indexOf(M)===DATA.missions.length-1});\n')
    return p


def sci(s):
    return mission_app(s, "science")


def spell(s):
    p = Patcher(s, "spelling")
    p.at('const best={};', after__raw='const best = MC.bests();')
    # ring the card itself, so status survives a glance mid-scroll
    p.at('<button class="lv" style="--c:${COLORS[i]}" data-l="${i}">',
         after__raw='<button class="lv ${best[l.id]==null?\'\':'
                    '(best[l.id]>=75?\'mc-cleared\':\'mc-tried\')}"'
                    ' style="--c:${COLORS[i]}" data-l="${i}">')
    # the badge only ever said "best X%" — say plainly whether it is cleared
    p.at('${best[l.id]!=null?`<span class="badge">best ${best[l.id]}%</span>`:""}',
         after__raw='${best[l.id]!=null?`<span class="badge mc-best'
                    '${best[l.id]>=75?" mc-done":""}">${best[l.id]>=75?"CLEARED &middot; ":""}'
                    'best ${best[l.id]}%</span>`:""}')
    p.at('function start(l,subset){\n  LV=l;',
         after='\n  MC.begin({partial: !!(subset && subset.length)});')
    p.at('function good(revealed){\n  const w=DATA.words[order[idx]];\n'
         '  log[idx] = revealed ? false : (tries===1);',
         after='\n  if(revealed) MC.note(w.w); else MC.right(w.w);')
    # the three wrong-answer branches inside checkNow
    p.at('    if(problem){\n      $("typed").classList.add("bad");',
         after='\n      MC.wrong(w.w);')
    p.at('  if(free){\n    /* say nothing about length',
         after__raw='  if(free){\n    MC.wrong(w.w);\n'
                    '    /* say nothing about length')
    p.at('  } else {\n    const wrong=[...typed].filter((c,i)=>c!==w.w[i]).length;',
         after='\n    MC.wrong(w.w);')
    p.at('  $("chart2").onclick=()=>{ lastScreen="done"; chart(); };',
         before='  MC.chest($("scorebox"), pct, {id:LVL().id, boss: !!LVL().boss});\n')
    return p


def vocab(s):
    p = Patcher(s, "vocabulary")
    p.at('function build(){\n  tries=0; hinted=false;',
         after__raw='function build(){\n  MC.begin();\n  tries=0; hinted=false;')
    p.at('  if(!w.length && done===all){ win(); return; }',
         after__raw='  if(!w.length && done===all){'
                    ' slots.forEach(s=>MC.credit(s.word)); MC.right(); win(); return; }')
    p.at('  if(!w.length){                       /* everything finished so far is right */',
         after='\n    MC.right();')
    # one wrong check = one miss, however many lines it covers
    p.at('  tries++;\n  $("fb").innerHTML=`<div class="fb no">',
         after__raw='  tries++;\n'
                    '  w.forEach(n=>{const s=slots.find(x=>x.n===n); if(s) MC.note(s.word);});\n'
                    '  MC.wrong();\n'
                    '  $("fb").innerHTML=`<div class="fb no">')
    # BUG FIX: tries only increments on a *wrong* check, so a flawless sheet
    # ends on tries===0 and falls through the chain to 25%. Floor it at 1.
    p.at('  const pts = hinted?25:(tries===1?100:tries===2?75:tries===3?50:25);',
         after__raw='  const _t = Math.max(1, tries);\n'
                    '  const pts = hinted?25:(_t===1?100:_t===2?75:_t===3?50:25);')
    p.at('  $("again").onclick=build;\n  $("list2").onclick=openList;',
         before='  MC.chest($("scorebox"), pts, {id:"sheet", boss:true});\n')
    return p


def sci2(s):
    """CKSci Chapter 2 — the same program as Ch1, so the same hooks."""
    return mission_app(s, "science2")


def sci3(s):
    """CKSci Chapter 3 — same program again. It had never been built at all:
    no engine, no config, no call sites, so it was the one chapter with no HUD
    of any kind rather than a HUD nothing drove."""
    return mission_app(s, "science3")


def sci4(s):
    """CKSci Chapter 4 — generated from Ch3's shell, so its call sites came
    across already patched. Config only, like hist2/hist3."""
    return Patcher(s, "science4")


def sci5(s):
    """CKSci Chapter 5 — generated from Ch4's shell, so its call sites came
    across already patched. Config only."""
    return Patcher(s, "science5")


def sci6(s):
    """CKSci Chapter 6 — config only, same as Ch5."""
    return Patcher(s, "science6")


# Book 2 of the grade's science, Energy and Matter in Ecosystems: eight chapters
# with one quiz each. Generated from Chapter 4 of the matter unit's shell, so
# their call sites came across already patched. Config only, all eight.
def eco(n):
    def go(s):
        return Patcher(s, "eco%d" % n)
    go.__name__ = "eco%d" % n
    return go


# Book 3, Modeling Earth's Systems. Chapter 1 is split by page range rather
# than by chapter, because he was set pages 6-8 for one night and had already
# read 1-5: hence 1a and 1b rather than a single chapter 1. Config only.
def earth(tag):
    def go(s):
        return Patcher(s, "earth%s" % tag)
    go.__name__ = "earth%s" % tag
    return go


def recite2(s):
    """The Eagle — the second poem, built from the first one's shell with its own
    pictures. Config only, like every generated app."""
    return Patcher(s, "recite2")


def recite3(s):
    """The Arrow and the Song. Twelve lines, the longest so far. Config only."""
    return Patcher(s, "recite3")


def recite1(s):
    """A poem learnt a piece at a time. Written already calling the engine, so
    like every generated chapter this is config only."""
    return Patcher(s, "recite1")


def vtest(s):
    """Wordly Wise List 1 unit test — theme-aware; config only. It runs with
    hud:false, because a test should not have hearts draining while it is being
    taken: nothing is marked until Finish. Misses go in through MC.note(), so
    they still land in the shared miss log, and a clean sheet still leaves
    halves at 20 — which is exactly the condition the dragon wants."""
    return Patcher(s, "vocabtest")


def inca5(s):
    """CKHG Chapter 5 — generated from Chapter 3's shell, so its call sites came
    across already patched. Config only."""
    return Patcher(s, "inca5")


def inca6(s):
    """CKHG Chapter 6 — config only, same as the rest."""
    return Patcher(s, "inca6")


def inca7(s):
    """CKHG Chapter 7 — config only, same as the rest."""
    return Patcher(s, "inca7")


def vocab3(s):
    """Word List 3's sheet — generated from List 2's, so its call sites came
    across already patched. Config only."""
    return Patcher(s, "vocabulary3")


def vtest3(s):
    """Word List 3's tests. Config only, same as List 2's."""
    return Patcher(s, "vocabtest3")


# Lists 4, 5 and 6 arrived together. Each is the same pair as every week before
# it -- the sheet to study from and the five forms to practise on -- generated
# from List 3's shells, so their call sites came across already patched.
def vocab4(s):
    return Patcher(s, "vocabulary4")


def vtest4(s):
    return Patcher(s, "vocabtest4")


def vocab5(s):
    return Patcher(s, "vocabulary5")


def vtest5(s):
    return Patcher(s, "vocabtest5")


def vocab6(s):
    return Patcher(s, "vocabulary6")


def vtest6(s):
    return Patcher(s, "vocabtest6")


def hist4(s):
    """CKHG Chapter 4 — generated from Ch3's shell, so its call sites came
    across already patched. Config only, like hist2/hist3."""
    return Patcher(s, "history4")


def mathp(s):
    """Saxon practice — config only. It builds its own questions, so there are no
    call sites to patch; what it needs from the build is the stylesheet and an
    app name."""
    return Patcher(s, "math")


def math7(s):
    """Saxon Course 2 Lesson 7 — built on the history shell by gen_math.py, so
    its call sites came across already patched. Config only."""
    return Patcher(s, "math7")


def math1115(s):
    """Lessons 11-15, built for the test on all five. Same shell, config only."""
    return Patcher(s, "math1115")


def spell3(s):
    """Spelling List 3 — generated from List 2's shell, so its call sites came
    across already patched. Config only."""
    return Patcher(s, "spelling3")


def spell4(s):
    """Spelling List 4 — same shell, same seven levels. Config only."""
    return Patcher(s, "spelling4")


def spell5(s):
    """Spelling List 5 — same again. Config only."""
    return Patcher(s, "spelling5")


def spell6(s):
    """Spelling List 6 — same again. Config only."""
    return Patcher(s, "spelling6")


def ae1(s):
    """The Age of Exploration chapter 1 — built on the ecosystems shell, so it
    arrives with the retake, the excerpt on a miss and the papers. Config only."""
    return Patcher(s, "ae1")


def ae2(s):
    """The Age of Exploration chapter 2. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae2")


def ae3(s):
    """The Age of Exploration chapter 3. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae3")


def ae4(s):
    """The Age of Exploration chapter 4. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae4")


def ae5(s):
    """The Age of Exploration chapter 5. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae5")


def ae6(s):
    """The Age of Exploration chapter 6. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae6")


def ae7(s):
    """The Age of Exploration chapter 7. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae7")


def ae8(s):
    """The Age of Exploration chapter 8. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae8")


def ae9(s):
    """The Age of Exploration chapter 9. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae9")


def ae10(s):
    """The Age of Exploration chapter 10. Config only — the shell it is
    built from already carries the retake, the excerpt and the papers."""
    return Patcher(s, "ae10")


def recite4(s):
    """Fireflies in the Garden — generated from the owl's shell. Config only."""
    return Patcher(s, "recite4")


def recite5(s):
    """A word is dead — Dickinson, six lines, generated from the owl's shell
    with its own six drawings. Config only."""
    return Patcher(s, "recite5")


def spell8(s):
    """Spelling List 8 — same again. Config only. There is no List 7: that
    week's sheet never came, and the hub still shows it unbuilt."""
    return Patcher(s, "spelling8")


def roadnot(s):
    """The Road Not Taken — twenty lines over four evenings, grown from the
    Fireflies shell with a day layer added. Config only."""
    return Patcher(s, "roadnot")


def dqp1(s):
    """Don Quixote pages 1-12. The Core Classics reader is a scan with no text
    layer, so its pages were rendered and read by eye; the transcription lives
    in dq_pages_1_12.json and the generator checks every question against it.
    Config only."""
    return Patcher(s, "dqp1")


def dqp49(s):
    """Don Quixote pages 49-53 — the funeral procession in the dark, and the
    noise in the haunted glen. Same route as pages 1-12: the scan rendered and
    read by eye into dq_pages_49_53.json, which every question is checked
    against. Config only."""
    return Patcher(s, "dqp49")


def dqp63(s):
    """Don Quixote pages 63-70 — the chain gang bound for the galleys, the six
    men who gave their reasons, and the lance thrust at the end of the
    argument. Same route as the other two: the scan rendered and read by eye
    into dq_pages_63_70.json, which every question is checked against. Page 65
    of that stretch is a full-page plate with no story on it, so it is
    transcribed and marked rather than asked about. Config only."""
    return Patcher(s, "dqp63")


def dqp151(s):
    """Don Quixote pages 151-158 - the boar-hunt that leaves Sancho hanging
    by his clothes from a stump, the woods lit up after sunset, a demon who
    says he is the Devil, a procession of enchanters in torchlit wagons,
    and Merlin setting the price of Dulcinea's freedom at three thousand
    three hundred lashes on a squire who will not have them.

    The one section on this site in MASTERY MODE, rebuilt on 30 November 2026
    from its own bank of ten ideas: three Stop and Think cards before the quiz
    opens, ten seconds before the answers can be tapped, one tap each with no
    reveal, eight of ten to pass, and every miss owing two minutes with the
    real book and an unseen wording until it is right. Two attempts under
    eight and it locks behind a parent's four digits -- the only place on this
    site where anything blocks. Built by dq_mastery.py from
    dqm_quiz_p151_158.json; the old dq_quiz_p151_158.json is retired in place
    as the record of what these pages asked before. Config only."""
    return Patcher(s, "dqp151")


def dqp159(s):
    """Don Quixote pages 159-162 - Sancho finally agreeing to the three
    thousand three hundred, on three conditions of his own; the man who
    played Merlin turning out to be the Duke's steward, who had a flair for
    such things; five lashes given with the palm of a hand, which the Duchess
    says is slapping and not lashing; and Don Quixote sitting his squire down
    to teach him how to govern, writing every word on paper for a man who
    cannot read. MASTERY MODE, built by dq_mastery.py from
    dqm_quiz_p159_162.json and checked against dq_pages_159_162.json. Two
    Stop and Think cards rather than three: it is a four-page reading, and
    three stops in four pages is more stopping than reading. Config only."""
    return Patcher(s, "dqp159")


def dqp163(s):
    """Don Quixote pages 163-166 - the end of the long lecture, down to
    trimmed fingernails and not belching in front of people; a master who
    says out loud that he fears his squire is not fit for the job; a squire
    who would rather go to heaven as Sancho than to hell as governor; and the
    island of Barrataria, which is a walled village of a thousand people on
    the Duke's own land. Chapter 13 opens on page 165. MASTERY MODE, built by
    dq_mastery.py from dqm_quiz_p163_166.json and checked against
    dq_pages_163_166.json. Config only."""
    return Patcher(s, "dqp163")


def dqp202(s):
    """Don Quixote pages 202-206 - a knight who blocks the Saragossa highway to
    make a herd of cattle admit how beautiful the shepherdesses are, and is
    walked over for it; a chase on foot that catches nobody; and a squire
    talking his master into supper and out of three hundred lashes. Pages 203
    and 204 are full-page Dore plates, so the ideas on them ask about the
    picture and its caption. MASTERY MODE, built by dq_mastery.py from
    dqm_quiz_p202_206.json and checked against dq_pages_202_206.json. Config
    only."""
    return Patcher(s, "dqp202")


def dqp207(s):
    """Don Quixote pages 207-211 - Chapter 17 opens, and the road turns from
    Saragossa to Barcelona; a master who decides to deliver his squire's
    lashes himself and is pinned flat on his back for trying; and a wood with
    legs hanging in it, which turn out to be hanged highway robbers rather
    than anything supernatural. MASTERY MODE, built by dq_mastery.py from
    dqm_quiz_p207_211.json and checked against dq_pages_207_211.json. Config
    only."""
    return Patcher(s, "dqp207")


def dqp212(s):
    """Don Quixote pages 212-221 - forty robbers in the dark; Captain Roque,
    who is well educated, gentle-mannered and a gentleman by birth, driven to
    the woods by political persecution; the first sight either of them has
    ever had of the sea; and the Knight of the White Moon, who puts Don
    Quixote on the ground in a single charge and takes a year of his life as
    the price. Ten pages, so this one has three Stop and Think cards rather
    than two. MASTERY MODE, built by dq_mastery.py from dqm_quiz_p212_221.json
    and checked against dq_pages_212_221.json. Config only."""
    return Patcher(s, "dqp212")


def dqp222(s):
    """Don Quixote pages 222-227 - the White Moon Knight turns out to be
    Sampson Carrasco, a neighbour who has twice dressed up as a knight to
    beat Don Quixote home to bed; Chapter 18 opens; and the road back to La
    Mancha begins with the same argument about the lashes and Sancho's long
    speech in praise of sleep. MASTERY MODE, built by dq_mastery.py from
    dqm_quiz_p222_227.json and checked against dq_pages_222_227.json. Config
    only."""
    return Patcher(s, "dqp222")


def dqp228(s):
    """Don Quixote pages 228-232 - a terrible noise in the night that turns
    out to be pigs; a squire who prices his own back at a penny a stroke and
    gets the rate doubled before he has taken a dozen; and a flogging in the
    dark that lands on the bark of the trees. MASTERY MODE, built by
    dq_mastery.py from dqm_quiz_p228_232.json and checked against
    dq_pages_228_232.json. Config only."""
    return Patcher(s, "dqp228")


def dqp143(s):
    """Don Quixote pages 143-150 - the tangled stirrup that puts both men on
    the ground, the Prince of Knights welcomed into the Duke's castle, an
    island promised at the dinner table, the chaplain walking out, and
    Sancho telling the Duchess in private what really happened outside
    Toboso. Scan rendered and read by eye into dq_pages_143_150.json, which
    every question is checked against. Eight pages, two of them full-page
    plates with no story on them: 145 and 147. The stretch ends Chapter 11,
    so page 150 stops a third of the way down. Config only."""
    return Patcher(s, "dqp143")


def dqp116(s):
    """Don Quixote pages 116-124 — daylight on the nose-monster, the horse
    that stood still and lost Sampson Carrasco the duel, the cardboard mask,
    and the gentleman in green overtaking them as Chapter 10 opens. Scan
    rendered and read by eye into dq_pages_116_124.json, which every question
    is checked against. Nine pages, two of them carrying no story: 116 is a
    full-page plate and 123 is the Part 2 half-title. Config only."""
    return Patcher(s, "dqp116")


def dqp112(s):
    """Don Quixote pages 112-115 — the strange knight's boast that he beat Don
    Quixote, the description that fits him down to the horse and the squire,
    and two squires working out how to fight without swords. Scan rendered and
    read by eye into dq_pages_112_115.json, which every question is checked
    against. Four pages, all story, no plate. Config only."""
    return Patcher(s, "dqp112")


def dqp80(s):
    """Don Quixote pages 80-85 — the letter to Dulcinea, the discovery that she
    is Aldonza who can out-lift any man in the parish, and the mad tricks
    Sancho was made to stay and watch. Scan rendered and read by eye into
    dq_pages_80_85.json, which every question is checked against. Page 84 is a
    full-page plate: transcribed, marked, not asked about. Config only."""
    return Patcher(s, "dqp80")


def dqp86(s):
    """Don Quixote pages 86-97, the whole of Chapter 7 — the priest and barber
    lay their trap, Sancho invents an errand he never ran, a giant turns out to
    be the innkeeper's wine-bags, and both men reach home. Scan rendered and
    read by eye into dq_pages_86_97.json. No full-page plates in this one, so
    all twelve pages carry a question. Config only."""
    return Patcher(s, "dqp86")


def dqp98(s):
    """Don Quixote pages 98-111 — Toboso hushed and asleep, the three girls on
    donkeys Sancho passes off as Dulcinea, and the strange knight singing badly
    in the dark. Chapter 8 entire plus the opening of Chapter 9, read by eye
    into dq_pages_98_111.json. Config only."""
    return Patcher(s, "dqp98")


def dqp71(s):
    """Don Quixote pages 71-79 — the rescue going wrong, the donkey stolen out
    from under a sleeping Sancho, and the knight deciding to go mad on
    purpose. Scan rendered and read by eye into dq_pages_71_79.json, which
    every question is checked against. Two full-page plates in this stretch,
    at 76 and 78: transcribed, marked, not asked about. Config only."""
    return Patcher(s, "dqp71")


def aeexp(s):
    """The Age of Exploration explorer review — ten explorers, two rounds,
    every question carrying the page it came from. Config only."""
    return Patcher(s, "aeexp")


def wwsent8(s):
    """Word List 8 practice sentences — the week's writing set, built on the
    rehearsal's shell with one part and nothing to tap. Config only."""
    return Patcher(s, "wwsent8")


def vocab11(s):
    """Word List 11 sheet — thirty-one meanings over twenty-two word forms.
    Three of the book's definitions are reworded here because the book writes
    them as a pointer back to the entry above ("The result of abbreviating",
    "Having such a feeling"), which on a sheet that asks for the word is the
    answer printed beside the question. Config only."""
    return Patcher(s, "vocabulary11")


def vtest11(s):
    """Word List 11 practice forms — config only. The sheet and the forms
    again, as for List 10: no rehearsal of the teacher's paper and no writing
    set, because those were not asked for this week."""
    return Patcher(s, "vocabtest11")


def vocab10(s):
    """Word List 10 sheet — thirty-five meanings over twenty-two word forms,
    the longest list of the year. Config only."""
    return Patcher(s, "vocabulary10")


def vtest10(s):
    """Word List 10 practice forms — config only. This week is the sheet and
    the forms and nothing else: no rehearsal of the teacher's paper and no
    writing set, because that is what was asked for."""
    return Patcher(s, "vocabtest10")


def wwsent9(s):
    """Word List 9 practice sentences. Ten prompts rather than eight, because
    the list is fifteen words rather than twelve and every word has to be
    asked for somewhere: five prompts take two words each, five take one.
    Config only."""
    return Patcher(s, "wwsent9")


def vocab9(s):
    """Word List 9 sheet — thirty-one meanings over twenty-two word forms, the
    longest list of the year so far. Config only."""
    return Patcher(s, "vocabulary9")


def vtest9(s):
    """Word List 9 practice forms — config only."""
    return Patcher(s, "vocabtest9")


def wwtest9(s):
    """Word List 9 test rehearsal, the five-part paper — config only."""
    return Patcher(s, "wwtest9")


def vocab8(s):
    """Word List 8 sheet — config only."""
    return Patcher(s, "vocabulary8")


def vocab8extra(s):
    """The three words page 85 held and the rest of List 8 never saw —
    skirmish, supplement and territory, on a sheet of their own. Same sheet
    program as every other week, six meanings instead of twenty-two. Config
    only."""
    return Patcher(s, "vocab8extra")


def wwtest8extra(s):
    """The catch-up section for those same three words: five parts in the
    shape of the paper, 28 points rather than 50, because it is a section and
    not the paper. Config only."""
    return Patcher(s, "wwtest8extra")


def vtest8(s):
    """Word List 8 practice forms — config only."""
    return Patcher(s, "vocabtest8")


def wwtest8(s):
    """Word List 8 test rehearsal, the five-part paper — config only."""
    return Patcher(s, "wwtest8")


def vocab7(s):
    """Word List 7 sheet — config only."""
    return Patcher(s, "vocabulary7")


def vtest7(s):
    """Word List 7 practice forms — config only."""
    return Patcher(s, "vocabtest7")


def wwtest7(s):
    """Word List 7 test rehearsal, the five-part paper — config only."""
    return Patcher(s, "wwtest7")


def wwtest5(s):
    """Word List 5 test rehearsal — written fresh rather than grown from
    another app's shell, because no app here had a lettered matching bank, a
    type-the-word line or a written answer. Config only."""
    return Patcher(s, "wwtest5")


def spell10(s):
    """Spelling List 10 — in-/ir- meaning not, and the first list where a
    missed word costs three copies and a hidden retest before it lets go.
    Config only. Lists 7 and 9 stay unbuilt: those sheets never came home, and
    the hub shows both as gaps rather than quietly renumbering the weeks."""
    return Patcher(s, "spelling10")


def vocab2(s):
    """Word List 2 sheet — generated from the List 1 sheet's shell, so its call
    sites came across already patched. Config only."""
    return Patcher(s, "vocabulary2")


def vtest2(s):
    """Wordly Wise List 2 unit test — generated from the List 1 test's shell, so
    its call sites came across already patched. Config only, and hud:false for
    the same reason as List 1."""
    return Patcher(s, "vocabtest2")


def reads(name):
    """The Speckled Band is one story cut into sections, each its own app
    generated from the shell of the section that came before it. The generator
    copies that app *after* its call sites were patched, so every hook is
    already in the source — these need the config and nothing else, exactly
    like hist2/hist3. Running mission_app over them would hunt for anchors the
    first pass has already rewritten."""
    return lambda s: Patcher(s, name)


def read(s):
    """Sherlock, The Speckled Band — the same program as the science chapters,
    so the same hooks. Its one mission is also its last, so the chest asks for
    the boss there, which is exactly what dragon=["m1"] waits on."""
    return mission_app(s, "reading")


def hist2(s):
    """CKHG Chapter 2 — written already knowing about the theme, so it needs
    only the config; every hook is in the source."""
    return Patcher(s, "history2")


def hist3(s):
    """CKHG Chapter 3 — theme-aware like Ch2: MC.begin, MC.right/wrong and
    MC.chest are all already in the source, so this is config only."""
    return Patcher(s, "history3")


def hist(s):
    p = Patcher(s, "history")
    # without viewport-fit=cover, env(safe-area-inset-*) resolves to 0, so the
    # HUD's bottom padding does nothing on a notched iPhone
    p.at('content="width=device-width, initial-scale=1"',
         after__raw='content="width=device-width, initial-scale=1, viewport-fit=cover"')
    p.at('S.set = Math.random()*DATA.sets.length|0;\nrender();',
         after__raw='S.set = Math.random()*DATA.sets.length|0;\nMC.begin();\nrender();')
    p.at('  next.onclick = ()=>{ S.set=(S.set+1)%DATA.sets.length; S.idx=0; S.results=[]; render(); };',
         after__raw='  next.onclick = ()=>{ S.set=(S.set+1)%DATA.sets.length; S.idx=0; S.results=[];'
                    ' MC.begin(); render(); };')
    p.at('  again.onclick = ()=>{ S.idx=0; S.results=[]; render(); };',
         after__raw='  again.onclick = ()=>{ S.idx=0; S.results=[]; MC.begin();'
                    ' paintPicker(); render(); };')
    p.at('function solved(text, extra){\n',
         after='  MC.right(DATA.sets[S.set].label+"-"+S.idx);\n')
    p.at('function sendToReader(it, note){\n',
         after='  MC.wrong(DATA.sets[S.set].label+"-"+S.idx);\n')
    # a strip of the five practice sets, above the stairway — history dealt one
    # at random and never showed the other four or which were cleared
    p.at('    <div class="stairs" id="stairs" role="img"',
         before='    <div id="setpick"></div>\n')
    p.at('S.set = Math.random()*DATA.sets.length|0;\nMC.begin();\nrender();',
         after__raw='S.set = Math.random()*DATA.sets.length|0;\n'
                    'function paintPicker(){\n'
                    '  MC.picker(document.getElementById("setpick"),\n'
                    '    DATA.sets.map((s,i)=>({id:"set"+i, label:String(i+1)})),\n'
                    '    "set"+S.set,\n'
                    '    id=>{ const n=+id.slice(3); if(n===S.set) return;\n'
                    '          S.set=n; S.idx=0; S.results=[]; MC.begin();\n'
                    '          paintPicker(); render();\n'
                    '          window.scrollTo({top:0,behavior:"smooth"}); });\n'
                    '}\nMC.begin();\npaintPicker();\nrender();')
    p.at('  st.appendChild(el("p","hint", advice));',
         after='\n  MC.chest(st, pct, {id:"set"+S.set, boss: S.set===DATA.sets.length-1});'
               '\n  paintPicker();')
    return p


# `dragon` lists the activities whose perfect run can summon the ender dragon.
# One per subject: its toughest run. History is the exception — its five sets
# are parallel forms of the same seven-item test, not a difficulty ramp, so any
# of them being perfect is the full challenge.
APPS = {
    # The chapter has a single mission, m1 — the old "m4" target never matched
    # the id MC.chest() reports, so the dragon could not fire here.
    "science/g5-matter-ch1":  (sci,   dict(app="science",    shake=None,      lift=None,
                                           dragon=["m1"])),
    "spelling/list2":         (spell, dict(app="spelling",   shake="#card",   lift=None,
                                                   dragon=["l7"])),
    # A new list each week, same seven-level ladder. l7 is where he writes his
    # own sentence, so that is where the dragon sits.
    "spelling/list3":         (spell3, dict(app="spelling3",  shake="#card",   lift=None,
                                           dragon=["l7"])),
    "spelling/list4":         (spell4, dict(app="spelling4",  shake="#card",   lift=None,
                                           dragon=["l7"])),
    "spelling/list5":         (spell5, dict(app="spelling5",  shake="#card",   lift=None,
                                           dragon=["l7"])),
    "spelling/list6":         (spell6, dict(app="spelling6",  shake="#card",   lift=None,
                                           dragon=["l7"])),
    "spelling/list8":         (spell8, dict(app="spelling8",  shake="#card",   lift=None,
                                           dragon=["l7"])),
    "spelling/list10":        (spell10, dict(app="spelling10", shake="#card",  lift=None,
                                           dragon=["l7"])),
    "vocabulary/ww6-lesson1": (vocab, dict(app="vocabulary", shake="#sheet",  lift=".bar",
                                           dragon=["sheet"])),
    "history/g5-maya-ch1":    (hist,  dict(app="history",    shake="#stela",  lift=None,
                                           dragon=None)),
    # Ch2's three sets are distinct sections of the chapter, not parallel forms,
    # so the dragon sits on the last one — the hardest run.
    "history/g5-maya-ch2":    (hist2, dict(app="history2",   shake="#card",   lift=None,
                                           dragon=["s3"])),
    # The forms are a, b, c and final; "p2" matched none of them. The final is
    # the capstone, so the dragon belongs there.
    "vocabulary/ww6-lesson1-test": (vtest, dict(app="vocabtest", shake=None, lift=None,
                                           hud=False, dragon=["final"])),
    # The List 2 sheet: every word matched to every meaning it carries. The
    # study tool, so the dragon sits on it the same way it does for List 1.
    "vocabulary/ww6-lesson2":      (vocab2, dict(app="vocabulary2", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    # List 2 runs across the week: a Sunday warm-up, forms A-C, then Thursday's
    # final before the Friday test. The dragon sits on the final, as in List 1.
    "vocabulary/ww6-lesson2-test": (vtest2, dict(app="vocabtest2", shake=None, lift=None,
                                           hud=False, dragon=["final"])),
    # The passage is one mission, m1 — the old "s3" target predates that shape.
    "reading/sherlock-speckled-1": (read, dict(app="reading", shake="#card", lift=None,
                                           dragon=["m1"])),
    # Ch2 also has a single mission, m1; "m4" never matched.
    "science/g5-matter-ch2":  (sci2,  dict(app="science2",   shake="#card",   lift=None,
                                           dragon=["m1"])),
    "history/g5-maya-ch3":    (hist3, dict(app="history3",   shake="#card",   lift=None,
                                           dragon=["s3"])),
    "history/g5-maya-ch4":    (hist4, dict(app="history4",   shake="#card",   lift=None,
                                           dragon=["s3"])),
    # Ch3's single mission is m1, the same shape as Ch1 and Ch2.
    "science/g5-matter-ch3":  (sci3,  dict(app="science3",   shake="#card",   lift=None,
                                           dragon=["m1"])),
    "science/g5-matter-ch4":  (sci4,  dict(app="science4",   shake="#card",   lift=None,
                                           dragon=["m1"])),
    # A new list every week or two, same two apps each time: the sheet to study
    # from, and the five forms to test with. The dragon sits on the final.
    "vocabulary/ww6-lesson3":      (vocab3, dict(app="vocabulary3", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson3-test": (vtest3, dict(app="vocabtest3", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson4":      (vocab4, dict(app="vocabulary4", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson4-test": (vtest4, dict(app="vocabtest4", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson5":      (vocab5, dict(app="vocabulary5", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson5-test": (vtest5, dict(app="vocabtest5", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    # The paper his teacher hands out, rehearsed in the shape it comes in:
    # five parts, fifty points, and two of them asking him to write rather
    # than tap. The dragon sits on Part V because that is the one no amount
    # of multiple choice prepares you for.
    # Two from each country, which is what the test asks for. The dragon
    # sits on the "who said it" round: naming the man from the deed is the
    # thing the multiple choice cannot prove he can do.
    # Read before the quiz rather than after: he sees what to look for, then
    # reads. The dragon is the full run through all twelve pages.
    "reading/dq-p1-12":            (dqp1,  dict(app="dqp1", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p49-53":           (dqp49, dict(app="dqp49", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p63-70":           (dqp63, dict(app="dqp63", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p151-158":         (dqp151, dict(app="dqp151", shake="#card", lift=None,
                                           dragon=["all"])),
    # Mastery mode, one section a night: the cards, the hold, one tap, the
    # reread and the parent's four digits. Same engine config as the rest --
    # everything that is different about them is in their own shell.
    "reading/dq-p159-162":         (dqp159, dict(app="dqp159", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p163-166":         (dqp163, dict(app="dqp163", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p143-150":         (dqp143, dict(app="dqp143", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p202-206":         (dqp202, dict(app="dqp202", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p207-211":         (dqp207, dict(app="dqp207", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p212-221":         (dqp212, dict(app="dqp212", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p222-227":         (dqp222, dict(app="dqp222", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p228-232":         (dqp228, dict(app="dqp228", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p116-124":         (dqp116, dict(app="dqp116", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p112-115":         (dqp112, dict(app="dqp112", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p80-85":           (dqp80, dict(app="dqp80", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p86-97":           (dqp86, dict(app="dqp86", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p98-111":          (dqp98, dict(app="dqp98", shake="#card", lift=None,
                                           dragon=["all"])),
    "reading/dq-p71-79":           (dqp71, dict(app="dqp71", shake="#card", lift=None,
                                           dragon=["all"])),
    "history/ae-explorers":        (aeexp, dict(app="aeexp", shake="#card", lift=None,
                                           dragon=["match"])),
    # Two apps a week rather than four, for List 10 and List 11 alike. The
    # rehearsal and the writing set were not wanted, so they are absent rather
    # than built and left unlinked.
    "vocabulary/ww6-lesson11":     (vocab11, dict(app="vocabulary11", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson11-test": (vtest11, dict(app="vocabtest11", shake=None,
                                           lift=None, dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson10":     (vocab10, dict(app="vocabulary10", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson10-test": (vtest10, dict(app="vocabtest10", shake=None,
                                           lift=None, dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson9":      (vocab9, dict(app="vocabulary9", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson9-test": (vtest9, dict(app="vocabtest9", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson9-exam": (wwtest9, dict(app="wwtest9", shake="#card", lift=None,
                                           dragon=["p5"])),
    # One part, so the dragon sits on it — there is no easier section to clear
    # it on, which is the point of the thing.
    "vocabulary/ww6-lesson9-sentences": (wwsent9, dict(app="wwsent9", shake="#card",
                                           lift=None, dragon=["s1"])),
    "vocabulary/ww6-lesson8":      (vocab8, dict(app="vocabulary8", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson8-test": (vtest8, dict(app="vocabtest8", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson8-exam": (wwtest8, dict(app="wwtest8", shake="#card", lift=None,
                                           dragon=["p5"])),
    # The week's writing set. One part, so the dragon sits on it: there is no
    # easier section to clear it on, which is the point of the thing.
    "vocabulary/ww6-lesson8-sentences": (wwsent8, dict(app="wwsent8", shake="#card",
                                           lift=None, dragon=["s1"])),
    # Page 85 of the word list arrived after Lesson 8 had been built, so
    # skirmish, supplement and territory were missing from all four of its
    # apps. They are caught up here rather than folded in: the rehearsal next
    # door has to stay out of fifty points and the sentences set already asks
    # for every word in its own list, so widening that list would break both.
    # The sheet carries the dragon, as every other sheet does; on the section
    # it sits on Part V, which is the part no amount of tapping prepares for.
    "vocabulary/ww6-lesson8-extra": (vocab8extra, dict(app="vocab8extra",
                                           shake="#sheet", lift=".bar",
                                           dragon=["sheet"])),
    "vocabulary/ww6-lesson8-extra-exam": (wwtest8extra, dict(app="wwtest8extra",
                                           shake="#card", lift=None,
                                           dragon=["p5"])),
    "vocabulary/ww6-lesson7":      (vocab7, dict(app="vocabulary7", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson7-test": (vtest7, dict(app="vocabtest7", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    "vocabulary/ww6-lesson7-exam": (wwtest7, dict(app="wwtest7", shake="#card", lift=None,
                                           dragon=["p5"])),
    "vocabulary/ww6-lesson5-exam": (wwtest5, dict(app="wwtest5", shake="#card", lift=None,
                                           dragon=["p5"])),
    "vocabulary/ww6-lesson6":      (vocab6, dict(app="vocabulary6", shake="#sheet",
                                           lift=".bar", dragon=["sheet"])),
    "vocabulary/ww6-lesson6-test": (vtest6, dict(app="vocabtest6", shake=None, lift=None,
                                           dragon=["final"], hud=False)),
    "recitation/the-eagle":   (recite2, dict(app="recite2",     shake="#card",   lift=None,
                                           dragon=["l5"], subject="Recitation")),
    "recitation/the-arrow-and-the-song": (recite3,
                                     dict(app="recite3", shake="#card", lift=None,
                                          dragon=["l5"], subject="Recitation")),
    "recitation/fireflies-in-the-garden": (recite4,
                                     dict(app="recite4", shake="#card", lift=None,
                                          dragon=["l5"], subject="Recitation")),
    "recitation/a-word-is-dead": (recite5,
                                     dict(app="recite5", shake="#card", lift=None,
                                          dragon=["l5"], subject="Recitation")),
    # Twenty lines learnt over four evenings, so the levels are named per
    # group rather than l1..l5. The dragon is the last one on the list: the
    # whole poem, by heart, with nothing on the screen — which is Thursday.
    "recitation/the-road-not-taken": (roadnot,
                                     dict(app="roadnot", shake="#card", lift=None,
                                          dragon=["d4a-l3"], subject="Recitation")),
    # Recitation. Five levels over one poem, each giving a little less away;
    # l5 is saying it with nothing on the screen, so that is where the dragon
    # sits — the same place it sits on spelling's ladder.
    "recitation/wise-old-owl": (recite1, dict(app="recite1",    shake="#card",   lift=None,
                                           dragon=["l5"], subject="Recitation")),
    # Chapters 5 and 6 close the Matter unit. One mission each, m1, the same
    # shape as every chapter before them.
    "science/g5-matter-ch5":  (sci5,  dict(app="science5",   shake="#card",   lift=None,
                                           dragon=["m1"])),
    "science/g5-matter-ch6":  (sci6,  dict(app="science6",   shake="#card",   lift=None,
                                           dragon=["m1"])),
    # The study guide for the end-of-book test on 17 Dec 2026, in three
    # sittings rather than one. It draws on all nine chapters, so it is not a
    # chapter app and is not numbered as one.
    "science/g5-earth-review1": (earth("rev1"), dict(app="earthrev1",
                                           shake="#card", lift=None, dragon=["m1"])),
    "science/g5-earth-review2": (earth("rev2"), dict(app="earthrev2",
                                           shake="#card", lift=None, dragon=["m1"])),
    "science/g5-earth-review3": (earth("rev3"), dict(app="earthrev3",
                                           shake="#card", lift=None, dragon=["m1"])),
    # Chapter 4, The Biosphere, printed pages 23-28. Chapters 2 and 3 were
    # never set at home, so the hub shows them as gaps rather than quietly
    # renumbering what was built.
    "science/g5-earth-ch4":   (earth("4"), dict(app="earth4", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-earth-ch1a":  (earth("1a"), dict(app="earth1a", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-earth-ch1b":  (earth("1b"), dict(app="earth1b", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch1":     (eco(1), dict(app="eco1", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch2":     (eco(2), dict(app="eco2", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch3":     (eco(3), dict(app="eco3", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch4":     (eco(4), dict(app="eco4", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch5":     (eco(5), dict(app="eco5", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch6":     (eco(6), dict(app="eco6", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch7":     (eco(7), dict(app="eco7", shake="#card", lift=None,
                                           dragon=["m1"])),
    "science/g5-eco-ch8":     (eco(8), dict(app="eco8", shake="#card", lift=None,
                                           dragon=["m1"])),
    # The Inca half of the unit. Same shell as the Maya and Aztec chapters, and
    # the dragon sits on the last set of each, where it does for those too.
    "history/g5-inca-ch5":    (inca5, dict(app="inca5",      shake="#card",   lift=None,
                                           dragon=["s3"])),
    "history/g5-inca-ch6":    (inca6, dict(app="inca6",      shake="#card",   lift=None,
                                           dragon=["s3"])),
    "history/g5-inca-ch7":    (inca7, dict(app="inca7",      shake="#card",   lift=None,
                                           dragon=["s3"])),
    # The Age of Exploration, the second history book. Built on the science
    # chapter shell rather than the history one, so it has the retake round and
    # the two papers; two sections per chapter, the content and the words.
    "history/g5-ae-ch1":      (ae1,   dict(app="ae1",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch2":     (ae2,    dict(app="ae2",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch3":     (ae3,    dict(app="ae3",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch4":     (ae4,    dict(app="ae4",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch5":     (ae5,    dict(app="ae5",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch6":     (ae6,    dict(app="ae6",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch7":     (ae7,    dict(app="ae7",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch8":     (ae8,    dict(app="ae8",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch9":     (ae9,    dict(app="ae9",        shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    "history/g5-ae-ch10":    (ae10,   dict(app="ae10",       shake="#card",   lift=None,
                                           dragon=["m1"], subject="History")),
    # Practice is generated, and the child chooses how long a set is — so a
    # perfect run on a set of four would be trivial to arrange. Math therefore
    # earns coins, hearts and ore but is not a boss level: `dragon: []` means no
    # id qualifies, which also keeps the "portal will not open" note off a page
    # where it could never open anyway.
    "math/practice":          (mathp, dict(app="math",       shake="#card",   lift=None,
                                           dragon=[])),
    # Math is not a chapter to cover but the misses from one night's homework.
    # The dragon sits on s2, "Which Move?", because that is the set built from
    # the two misses that were the right idea with the wrong operation.
    "math/saxon-c2-l7":       (math7, dict(app="math7",      shake="#card",   lift=None,
                                           dragon=["s2"])),
    # Four sets rather than three, because the Property of Zero is a thing to
    # remember rather than a move to practise and does not belong in with the
    # undoing. The dragon sits on s2 again: naming the move is the easy half,
    # and s2 is the four ways it still goes wrong afterwards.
    "math/saxon-c2-l11-15":   (math1115, dict(app="math1115", shake="#card",   lift=None,
                                           dragon=["s2"])),
    # The Speckled Band, pages 1-44, cut into sections. Each is one mission, m1,
    # which is also its last — so every section can summon the dragon on a
    # flawless first run, the same as the section that came before it.
    "reading/sherlock-speckled-1a": (reads("reading1a"),
                                     dict(app="reading1a", shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-speckled-1b": (reads("reading1b"),
                                     dict(app="reading1b", shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-speckled-2":  (reads("reading2"),
                                     dict(app="reading2",  shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-speckled-3":  (reads("reading3"),
                                     dict(app="reading3",  shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-speckled-4":  (reads("reading4"),
                                     dict(app="reading4",  shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-speckled-5":  (reads("reading5"),
                                     dict(app="reading5",  shake="#card", lift=None,
                                          dragon=["m1"])),
    # The Red-Headed League, pages 45-86, cut into six. Same arrangement as
    # the Speckled Band sections: one mission each, m1, which is also its
    # last, so a flawless first run can summon the dragon in any of them.
    "reading/sherlock-redheaded-1": (reads("redheaded1"),
                                     dict(app="redheaded1", shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-redheaded-2": (reads("redheaded2"),
                                     dict(app="redheaded2", shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-redheaded-3": (reads("redheaded3"),
                                     dict(app="redheaded3", shake="#card", lift=None,
                                          dragon=["m1"])),
    "reading/sherlock-redheaded-4": (reads("redheaded4"),
                                     dict(app="redheaded4", shake="#card", lift=None,
                                          dragon=["m1"])),
    # The Engineer's Thumb, the next story, a block at a time: pages 87 to 94,
    # then 95 to 103. More will follow as they are set.
    "reading/sherlock-engineer-1": (reads("engineer1"),
                                    dict(app="engineer1", shake="#card", lift=None,
                                         dragon=["m1"])),
    "reading/sherlock-engineer-2": (reads("engineer2"),
                                    dict(app="engineer2", shake="#card", lift=None,
                                         dragon=["m1"])),
    # Eighteen pages, so four chapters in one app rather than one long run.
    "reading/sherlock-engineer-3": (reads("engineer3"),
                                    dict(app="engineer3", shake="#card", lift=None,
                                         dragon=["m1", "m2", "m3", "m4"])),
    # The Blue Carbuncle, the next story. Four chapters over pages 126 to 136,
    # which is the whole of the hat and none of what is in the goose.
    "reading/sherlock-carbuncle-1": (reads("carbuncle1"),
                                     dict(app="carbuncle1", shake="#card", lift=None,
                                          dragon=["m1", "m2", "m3", "m4"])),
    # Pages 137 to 146: the stone comes out of the goose and the case turns
    # into a real one. Four sections, stopping partway through the Alpha Inn.
    "reading/sherlock-carbuncle-2": (reads("carbuncle2"),
                                     dict(app="carbuncle2", shake="#card", lift=None,
                                          dragon=["m1", "m2", "m3", "m4"])),
    # Pages 147 to 156: Covent Garden, the wager, and "The game's up, Ryder."
    # Stops on the brandy, before the confession.
    "reading/sherlock-carbuncle-3": (reads("carbuncle3"),
                                     dict(app="carbuncle3", shake="#card", lift=None,
                                          dragon=["m1", "m2", "m3", "m4"])),
    # The Copper Beeches, a new story and a long reading: pages 165 to 183 in
    # six sections. Stops mid-sentence on 183, before Mrs. Rucastle's sorrow.
    "reading/sherlock-beeches-1": (reads("beeches1"),
                                   dict(app="beeches1", shake="#card", lift=None,
                                        dragon=["m1", "m2", "m3", "m4", "m5", "m6"])),
    # Pages 185 to 198: the dress, the mirror, the hair in the drawer and the
    # barred door. Stops mid-sentence on 198, before Holmes answers her.
    "reading/sherlock-beeches-2": (reads("beeches2"),
                                   dict(app="beeches2", shake="#card", lift=None,
                                        dragon=["m1", "m2", "m3", "m4"])),
    # Pages 198 to 209: the empty room, the ladder, the hound, and Mrs. Toller
    # explaining the rest. This one finishes the story and the book.
    "reading/sherlock-beeches-3": (reads("beeches3"),
                                   dict(app="beeches3", shake="#card", lift=None,
                                        dragon=["m1", "m2", "m3", "m4"])),
}

# ---------------------------------------------------------------- machinery

class Patcher:
    """Exact-match string patching that shouts instead of silently missing."""
    def __init__(self, text, name):
        self.out, self.name, self.misses = text, name, []

    def at(self, anchor, after=None, before=None, after__raw=None):
        if anchor not in self.out:
            self.misses.append(anchor.split("\n")[0][:60])
            return
        if self.out.count(anchor) != 1:
            self.misses.append("AMBIGUOUS: " + anchor.split("\n")[0][:60])
            return
        if after__raw is not None:
            rep = after__raw
        elif after is not None:
            rep = anchor + after
        else:
            rep = before + anchor
        self.out = self.out.replace(anchor, rep, 1)


def sounds_map():
    """The three effects, base64 as data URIs.

    Sprites are inlined only under --inline, because there are forty of them and
    they are large. These three come to about 18 KB of base64 together, so they
    go in on every build: an app that has to fetch a sound is not one file any
    more.

    Every answer makes a noise, right or wrong. The wrong note is the quietest
    and softest of the three on purpose — it should mark the moment, not scold.
    """
    out = {}
    for stem, name in (("tool", "sfx-tool"), ("correct", "sfx-correct"),
                       ("wrong", "sfx-wrong")):
        p = ASSETS / (name + ".mp3")
        if p.exists():
            out[stem] = "data:audio/mpeg;base64," + base64.b64encode(p.read_bytes()).decode()
    return out


MUTE_OPEN = "/* MC-MUTE-CSS: generated by build_theme.py, do not hand-edit */"
MUTE_SHUT = "/* /MC-MUTE-CSS */"


def mute_css(src):
    """Give the hub just the sound-toggle rules from mc.css.

    Apps get the whole stylesheet injected; the hub has its own and needs only
    this one control. The block is delimited in mc.css rather than matched by
    selector, because the switch is built from several classes and a
    selector-based grab silently dropped the ones it did not know about.
    Bounded by markers here too, so a re-theme replaces rather than appends.
    """
    css = (THEME / "mc.css").read_text(encoding="utf-8")
    m = re.search(r"/\* MC-TOGGLE-CSS-START.*?\*/(.*?)/\* MC-TOGGLE-CSS-END \*/", css, re.S)
    if not m:
        return src
    block = "%s\n%s\n%s\n" % (MUTE_OPEN, m.group(1).strip(), MUTE_SHUT)
    old = re.search(re.escape(MUTE_OPEN) + r".*?" + re.escape(MUTE_SHUT) + r"\n?", src, re.S)
    if old:
        return src[:old.start()] + block + src[old.end():]
    return src.replace("</style>", block + "</style>", 1)


SKIN_OPEN = "/* MC-SKIN-CSS: generated by build_theme.py, do not hand-edit */"
SKIN_SHUT = "/* /MC-SKIN-CSS */"


def skin_css(src):
    """Give a site page the wardrobe rules from mc.css.

    Themes, purses and the rank chip have to reach the hub, the trophy room and
    the store, none of which get the whole stylesheet. Same shape as mute_css:
    delimited at the source, bounded here, so a re-theme replaces rather than
    appends.
    """
    css = (THEME / "mc.css").read_text(encoding="utf-8")
    m = re.search(r"/\* MC-SKIN-CSS-START \*/(.*?)/\* MC-SKIN-CSS-END \*/", css, re.S)
    if not m:
        return src
    block = "%s\n%s\n%s\n" % (SKIN_OPEN, m.group(1).strip(), SKIN_SHUT)
    old = re.search(re.escape(SKIN_OPEN) + r".*?" + re.escape(SKIN_SHUT) + r"\n?", src, re.S)
    if old:
        return src[:old.start()] + block + src[old.end():]
    return src.replace("</style>", block + "</style>", 1)


def sfx_line(src):
    """Put window.__MC_SFX__ into a page that already carries the engine.

    Idempotent: rewrites the line if it is there, otherwise inserts it after the
    boss flag, so a re-theme refreshes the clips instead of stacking copies.
    """
    line = "window.__MC_SFX__=" + json.dumps(sounds_map()) + ";"
    m = re.search(r"window\.__MC_SFX__=\{.*?\};", src, re.S)
    if m:
        return src[:m.start()] + line + src[m.end():]
    m = re.search(r"window\.__MC_HAS_BOSS__=(?:true|false);", src)
    if not m:
        return src
    return src[:m.end()] + "\n" + line + src[m.end():]


def assets_map():
    out = {}
    for f in sorted(ASSETS.glob("*.png")):
        out[f.stem] = "data:image/png;base64," + base64.b64encode(f.read_bytes()).decode()
    return out


# Markers, so the engine can be swapped without regenerating an app from a
# source we may no longer have. Everything between a pair is generated.
JS_OPEN  = "<!-- MC-THEME-JS: generated by build_theme.py, do not hand-edit -->"
JS_SHUT  = "<!-- /MC-THEME-JS -->"
CSS_OPEN = "<!-- MC-THEME-CSS: generated by build_theme.py, do not hand-edit -->"
CSS_SHUT = "<!-- /MC-THEME-CSS -->"


LEGACY_JS = "<!-- Minecraft theme layer"


def strip_theme(html):
    """Remove a previously injected theme, whether it carries the markers or
    predates them. The pre-marker form is bounded by its own comment and by the
    MC.config() call that always closes the block, and its stylesheet is the
    one <style> that defines .mc-hud."""
    if JS_OPEN in html and JS_SHUT in html:
        i, j = html.index(JS_OPEN), html.index(JS_SHUT) + len(JS_SHUT)
        html = html[:i].rstrip("\n") + "\n" + html[j:].lstrip("\n")
    elif LEGACY_JS in html:
        i = html.index(LEGACY_JS)
        m = re.compile(r"<script>MC\.config\(.*?\);</script>\n?", re.S).search(html, i)
        if not m:
            return None
        html = html[:i].rstrip("\n") + "\n" + html[m.end():].lstrip("\n")
    else:
        return None

    if CSS_OPEN in html and CSS_SHUT in html:
        i, j = html.index(CSS_OPEN), html.index(CSS_SHUT) + len(CSS_SHUT)
        return html[:i].rstrip("\n") + "\n" + html[j:].lstrip("\n")
    for m in re.finditer(r"<style>\n?(.*?)</style>\n?", html, re.S):
        if ".mc-hud" in m.group(1):
            return html[:m.start()].rstrip("\n") + "\n" + html[m.end():].lstrip("\n")
    return None


SUBJECT_NAMES = {"history": "History", "science": "Science", "reading": "Reading",
                 "spelling": "Spelling", "vocabulary": "Vocabulary", "math": "Math"}


def with_subject(rel, cfg):
    """Tell an app which subject it belongs to.

    Taken from the folder it lives in rather than declared per app: everything
    is already filed under history/, science/ and so on, so a new chapter gets
    its way back by being put in the right place. A folder with no name here
    simply gets no subject link, rather than a wrong one.
    """
    top = rel.split("/")[0]
    if top not in SUBJECT_NAMES:
        return cfg
    out = dict(cfg)
    out["subject"] = SUBJECT_NAMES[top]
    return out


def inject(html, cfg):
    css = (THEME / "mc.css").read_text(encoding="utf-8")
    js  = (THEME / "mc.js").read_text(encoding="utf-8")
    has_boss = (ASSETS / "boss-defeated.png").exists()

    if INLINE:
        head = "window.__MC_INLINE__=" + json.dumps(assets_map()) + ";"
    else:
        head = 'window.__MC_PREFIX__="../../assets/";'
    head += "\nwindow.__MC_HAS_BOSS__=%s;" % ("true" if has_boss else "false")
    head += "\nwindow.__MC_SFX__=" + json.dumps(sounds_map()) + ";"

    block = (
        "\n" + JS_OPEN + "\n"
        "<script>%s</script>\n<script>%s</script>\n"
        "<script>MC.config(%s);</script>\n" % (head, js, json.dumps(cfg))
        + JS_SHUT + "\n"
    )
    style = "%s\n<style>\n%s</style>\n%s\n" % (CSS_OPEN, css, CSS_SHUT)

    if "mc-hud" in html:
        if not RETHEME:
            return None                                # already themed
        stripped = strip_theme(html)
        if stripped is None:
            return "UNMARKED"                          # cannot find it to remove
        html = stripped

    # "All subjects" pointed at the directory, which a web server quietly
    # resolves to index.html but a file:// browser renders as a directory
    # listing — so the link looked broken every time the app was opened by
    # double-clicking it. Naming the file works in both.
    html = html.replace('href="../../"', 'href="../../index.html"')

    # Review marks, a reveal after three misses, and back/skip navigation. It
    # lives in review.py because these are large blocks of JS, and threading
    # them through this file made it unreadable.
    html = review.patch(html)

    # Route the question stem through MC.ask(), so an item carrying `qv` is
    # re-worded on a fresh attempt instead of reading back word for word. Items
    # without `qv` are unaffected. Done here rather than in a patcher because
    # every app is already themed, and this has to reach all of them.
    html = html.replace("${esc(it.q)}", "${esc(MC.ask(it))}")
    html = html.replace('<div class="q">${r.it.q}</div>',
                        '<div class="q">${MC.ask(r.it)}</div>')
    html = html.replace('<div class="qq">${r.it.q}</div>',
                        '<div class="qq">${MC.ask(r.it)}</div>')

    html = html.replace("</head>", style + "</head>", 1)
    return re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + block, html, count=1)


def trophy():
    """The trophy room is a site page like the hub: engine inlined, state read
    only, no HUD. Same handling, one directory down."""
    return page(STUDY / "trophy" / "index.html",
                '<script src="../_build/mc.js"></script>', "trophy")


def inline_module(src, name, path):
    """Put a _build module into a page, replacing whatever is there from last time.

    Idempotent by marker: the first build swaps out the <script src=...> tag,
    every build after that replaces the block between the markers. Matching the
    tag alone would work exactly once.
    """
    code = path.read_text(encoding="utf-8")
    open_m = "/* MATH-%s: inlined by build_theme.py, do not hand-edit */" % name
    shut_m = "/* /MATH-%s */" % name
    block = "<script>%s\n%s\n%s</script>" % (open_m, code.rstrip(), shut_m)
    old = re.search(r"<script>" + re.escape(open_m) + r".*?" + re.escape(shut_m) + r"</script>",
                    src, re.S)
    if old:
        return src[:old.start()] + block + src[old.end():]
    tag = '<script src="../../_build/%s"></script>' % path.name
    if tag not in src:
        return None
    return src.replace(tag, block, 1)


def math_modules():
    """Inline the book's problem index, the generators and the worked examples.

    Runs before the app loop, because the theme injection that follows expects a
    finished page. Idempotent by marker, so a rebuild replaces the blocks it
    wrote last time rather than stacking new ones.
    """
    p = STUDY / "math" / "practice" / "index.html"
    if not p.exists():
        return "math/practice missing"
    src = read_src(p)
    for name in ("MAP", "SKILLS", "EX"):
        f = THEME / ("math" + name.lower() + ".js")
        out = inline_module(src, name, f)
        if out is None:
            return "math/practice: nowhere to put %s" % f.name
        src = out
    write_src(p, src)
    return None


def store():
    """The Trading Post. Same handling as the trophy room — engine inlined, no
    HUD of its own, one directory down. It is the only page that spends coins,
    so it is also the only page where MC.buy is called."""
    return page(STUDY / "store" / "index.html",
                '<script src="../_build/mc.js"></script>', "store")


def hub():
    return page(STUDY / "index.html", '<script src="_build/mc.js"></script>', "hub")


def sprite_prefix(path, src):
    """Make sure a site page says where assets/ is.

    The engine defaults to "../../assets/", which is right for an app two
    directories down and wrong for everything else. The hub and the trophy room
    carry the line by hand; the shop did not, so every sprite on it resolved
    outside the repo — no coin, and no tool in the character's hand. Working it
    out from the page's own depth means the next site page cannot repeat it.
    """
    # The engine's own fallback line reads `window.__MC_PREFIX__ || "..."`, so a
    # plain search for the name matches every themed page and this did nothing
    # at all the first time. Look for the assignment.
    if 'window.__MC_PREFIX__="' in src:
        return src
    depth = len(path.relative_to(STUDY).parts) - 1        # index.html is depth 0
    rel = "assets/" if depth == 0 else ("../" * depth) + "assets/"
    line = '<script>window.__MC_PREFIX__="%s";</script>\n' % rel
    return src.replace("<body>\n", "<body>\n" + line, 1)


def read_src(path):
    """Read a file we are going to write back, without touching its newlines.

    Path.read_text() translates every ending to \\n, and Path.write_text()
    then writes the platform default, which on Windows is \\r\\n. So any
    read-modify-write through those two silently converts an LF file to CRLF —
    every line, every run. index.html is an LF file, and a --retheme put 2,842
    carriage returns through it. That was diagnosed once as a slip in a helper
    script and patched by stripping them out again; it was this, and it came
    back the next time the hub was rebuilt. Read and write both preserve now,
    so a file goes back the way it was authored.
    """
    return io.open(path, encoding="utf-8", newline="").read()


def write_src(path, text):
    path.write_text(text, encoding="utf-8", newline="")


def page(path, tag, label):
    """The hub gets the engine inlined too, so it doesn't fetch from _build/
    at runtime — and it reads state only, with no HUD of its own."""
    if not path.exists():
        return "%-24s missing" % label
    src = sprite_prefix(path, read_src(path))
    js = (THEME / "mc.js").read_text(encoding="utf-8")
    if tag not in src:
        # No script tag can mean two very different things: the engine is already
        # inlined (fine), or this hub was never themed at all (not fine, and it
        # used to be reported as a skip). The inlined engine carries a marker, so
        # its absence is a real failure rather than a no-op.
        inlined = "<script>/* ===== Minecraft theme layer" in src
        if not inlined:
            return "%-24s FAILED — never themed" % label
        if not RETHEME:
            return "%-24s already inlined — skipped" % label
        # swap the inlined engine for the current one: it is the single <script>
        # block that opens the IIFE, bounded by the marker the engine starts with
        i = src.find("<script>/* ===== Minecraft theme layer")
        j = src.find("</script>", i)
        if i < 0 or j < 0:
            return "hub                      FAILED \u2014 inlined engine not found"
        before = len(src)
        src = src[:i] + "<script>%s</script>" % js + src[j + len("</script>"):]
        src = sfx_line(src)
        src = mute_css(src)
        src = skin_css(src)
        write_src(path, src)
        return "%-24s re-themed  %6.1f KB -> %6.1f KB" % (label, before/1024, len(src)/1024)
    if INLINE:
        head = "window.__MC_INLINE__=" + json.dumps(assets_map()) + ";"
        src = re.sub(r'window\.__MC_PREFIX__="[^"]*";', head, src, count=1)
    src = src.replace(tag, "<script>%s</script>" % js)
    src = src.replace('window.__MC_HAS_BOSS__=true;',
                      'window.__MC_HAS_BOSS__=%s;'
                      % ("true" if (ASSETS / "boss-defeated.png").exists() else "false"))
    # The hub plays nothing, but it carries the sound toggle like every other
    # page, and the engine only mounts that when it has clips to mute.
    src = sfx_line(src)
    src = mute_css(src)
    src = skin_css(src)
    write_src(path, src)
    return "%-24s %6.1f KB -> %6.1f KB" % (label, len(read_src(path))/1024, len(src)/1024)


def main():
    if not (THEME / "mc.js").exists():
        sys.exit("theme/mc.js missing")
    print("sprites: %s\n" % ("base64-inlined" if INLINE else "linked ../../assets/"))
    bad = 0
    trouble = math_modules()
    if trouble:
        sys.exit(trouble)
    for rel, (patch, cfg) in APPS.items():
        path = STUDY / rel / "index.html"
        src  = read_src(path)

        # An app that is already themed has had its call sites patched once and
        # for all; those edits live in the file. A retheme swaps the engine and
        # the stylesheet underneath them and must NOT try to patch again, or it
        # will hunt for anchors that its own first pass already rewrote.
        was_themed = "mc-hud" in src

        staged = inject(src, with_subject(rel, cfg))
        if staged is None:
            print("  %-24s already themed \u2014 skipped" % rel)
            continue
        if staged == "UNMARKED":
            bad += 1
            print("  %-24s FAILED \u2014 could not find the old theme to replace" % rel)
            continue

        if was_themed:
            write_src(path, staged)
            print("  %-24s re-themed  %6.1f KB -> %6.1f KB"
                  % (rel, len(src) / 1024, len(staged) / 1024))
            continue

        p = patch(staged)
        if p.misses:
            bad += len(p.misses)
            print("  %-24s FAILED" % rel)
            for m in p.misses:
                print("        no anchor: %s" % m)
            continue

        write_src(path, p.out)
        print("  %-24s %6.1f KB -> %6.1f KB" % (rel, len(src)/1024, len(p.out)/1024))

    print("  " + hub())
    print("  " + trophy())
    print("  " + store())

    if bad:
        sys.exit("\n%d anchor(s) missed \u2014 nothing written for those apps." % bad)
    want = ["block-gold", "block-diamond", "block-emerald", "block-locked",
            "dragon-egg", "portal",
            "ore-coal", "ore-copper", "ore-iron", "ore-gold",
            "ore-redstone", "ore-lapis", "ore-diamond", "ore-emerald",
            "block-iron"]
    gone = [w for w in want if not (ASSETS / (w + ".png")).exists()]
    if gone:
        print("\n  optional art not present (a CSS block stands in): %s" % ", ".join(gone))
    if not (ASSETS / "boss-defeated.png").exists():
        print("\n  note: boss-defeated.png absent \u2014 a CSS banner stands in for now.")


if __name__ == "__main__":
    main()

"""Local review records. Only this module writes the human label sheet."""
import csv
from datetime import datetime,timezone
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

REPO=Path(__file__).resolve().parents[2]
REVIEW=REPO/'phone/datasets/review'
SANDBOX_ENV='TOS_EVAL_SANDBOX'   # work order 66 (backlog C2): set by eval runners and by run-tests.js
FAKE_ENV='TOS_FAKE_SESSION'     # work order 69: the fake phone is on; it switches the same protection on by itself
FIELDS=('id','label','source','evidence','who','time','base','state','handling','remarks','answer','extra')
RUNE_PROMPT='What are the rune type, state, and handling?'
CARD_PROMPT='What is the name on this card?'
BASES=('water','fire','wood','light','dark','heart','unknown')
# CSV identifiers. Keep existing spellings and the custom-name option last.
STATES=('normal','enhanced','frozen','fogged','shocked','locked','weathered','bubble','shattered',
        'briar','thorn','shield','curse','iced','hurricane','burning','edge_no_clear','no_solvable',
        'hidden','monochrome','disguised','elf_mark','race_mark','disaster_mark','go','end','puzzle_outline',
        'sticky','blessed','shot','position','new')   # sticky, blessed, shot: work order 62; position: work order 77
# Optional details stored with an answer (column 'extra', JSON). They never change the label: training keeps ONE class
# (frozen, race_mark) until examples of each level or race exist. elf_mark is the old spelling of race_mark with race 妖精類.
FROZEN_LEVELS=('level 1','level 2','level 3','not sure')
RACES=('神族','魔族','人類','獸類','龍類','妖精類','機械族','not sure')
# Work order 74 (user, 2026-12-12, shown the two example pictures): "the 2 shield are the same". `shield` (the old state) and `blessed` (work order 62)
# are ONE state, a glass shield (加護), stored under the name `blessed`. `shield` stays a valid stored state and is never rewritten; it reads as `blessed`.
LEGACY_STATES={'elf_mark':('race_mark',{'race':'妖精類'}),'shield':('blessed',{})}
MERGED_STATES={'shield':'blessed'}   # old name -> the name of the one state (rules and exemplars treat both names alike: known_states.py)


def canonical_states(names):
    """The state names with the merged old names read as the one state, in order, no repeats ('shield;briar' -> ['blessed', 'briar'])."""
    out=[]
    for name in names:
        name=MERGED_STATES.get(name,name)
        if name not in out: out.append(name)
    return out


def clean_extra(states,extra):
    """JSON text of the optional details, or ''. frozen_level needs the state frozen, race needs race_mark (or the old elf_mark)."""
    if not extra: return ''
    if not isinstance(extra,dict) or set(extra)-{'frozen_level','race'}: raise ValueError('Unknown extra detail.')
    out={}
    names=set(states)
    if 'frozen_level' in extra:
        if extra['frozen_level'] not in FROZEN_LEVELS: raise ValueError('Choose level 1, 2, 3 or not sure.')
        if 'frozen' not in names: raise ValueError('A frozen level needs the state frozen.')
        out['frozen_level']=extra['frozen_level']
    if 'race' in extra:
        if extra['race'] not in RACES: raise ValueError('Choose one of the listed races or not sure.')
        if not names&{'race_mark','elf_mark'}: raise ValueError('A race needs the state race_mark.')
        out['race']=extra['race']
    return json.dumps(out,ensure_ascii=False,sort_keys=True) if out else ''


def read_extra(text):
    """The details of a saved answer as a dict (an old sheet has none)."""
    try: value=json.loads(text) if text else {}
    except ValueError: return {}
    return value if isinstance(value,dict) else {}


def legacy_view(states,extra):
    """(states, extra) with the old state names read as today's: elf_mark -> race_mark with race 妖精類. Stored labels are not rewritten."""
    out=[]; extra=dict(extra)
    for name in states:
        new,add=LEGACY_STATES.get(name,(name,{}))
        if new not in out: out.append(new)
        for k,v in add.items(): extra.setdefault(k,v)
    return out,extra
ORDINARY='normal (no special rule)'
# Work order 73: MOVABLE is for the state frozen (user, 2026-12-12: a frozen rune can be moved, it does not dissolve and it blocks a line). Last, so the older digits keep their place.
MOVABLE='may be moved, does not dissolve'
HANDLING=(ORDINARY,'clear only if useful','must clear','must not clear','do not touch','unknown',MOVABLE)


# Work order 86 (review 84, Medium): which answers may become a TRAINING CLASS, a state example or a rule of the gate. A state that is in STATES is known. A NEW state name
# (the user typed it under `new`) is trainable only when it is a plain identifier (letters, digits, underscore) AND its handling is one of the known handlings (not
# `unknown`). Every other new name ("can you check yourself?", "sticky. when drag touched...", a name with a known state's handling unknown) is HELD: the answer is stored
# (the user's words stay in the review sheet), but it is not trained, not offered as a state example and opens no rule of the gate. learn.py lists it with the reason.
TRAINABLE_HANDLING = tuple(h for h in HANDLING if h != 'unknown')
STATE_NAME = re.compile(r'[A-Za-z0-9_]+', re.ASCII)


def state_hold(state, handling):
    """None when an answer with these rune states and this handling may train / be shown as a state example / open a rule; else the reason text, which starts with
    `held:` (the pane form shows the same text before it stores)."""
    if not state:
        return None
    try:
        names = state_names(state)
    except ValueError:
        return None   # a malformed state list (empty or repeated name, blanks, over 80 characters) is REFUSED by the old checks (labelled.validate, persist), not held
    for name in names:
        if name in STATES or name == 'fog_unknown':
            continue
        if not STATE_NAME.fullmatch(name):
            return f'held: needs a state name (letters, digits and underscore only, not {name[:60]!r})'
        if handling not in TRAINABLE_HANDLING:
            return f"held: the new state '{name}' needs a known handling (not unknown)"
    return None


def state_names(value):
    """Read one legacy state or a semicolon-separated list from either CSV."""
    names=value.split(';')
    if (len(names)>len(STATES) or len(set(names))!=len(names) or
            any(not n or len(n)>80 or not n.isprintable() or n.strip()!=n for n in names)):
        raise ValueError('Use one or more distinct rune states.')
    return names


def rune_label(base,state):
    variants=('fog_unknown' if n=='fogged' else n for n in state_names(state))
    return base+':'+';'.join(variants)


def drop_normal(names):
    """'normal' means no state: with any other state it is dropped (work order 50)."""
    names=list(names)
    return [n for n in names if n!='normal'] if len(names)>1 else names


def selected_states(choices,new_state):
    # The HTTP form sends a repeated field. Existing callers can still pass one choice.
    if isinstance(choices,str): choices=[choices]
    if (not choices or any(c not in STATES for c in choices) or len(set(choices))!=len(choices)):
        raise ValueError('Select at least one rune state. Select each state only once.')
    if 'new' in choices:
        new_state=new_state.strip()
        if not new_state or ';' in new_state or new_state in STATES:
            raise ValueError('Give the new state a distinct name without a semicolon.')
    state=';'.join(new_state if c=='new' else c for c in STATES if c in choices and not (c=='normal' and len(choices)>1))
    state_names(state)
    return state


class SandboxRefused(ValueError):
    """An eval or test run tried to write into the user's real review store."""


def sandbox_on():
    """True when the eval marker is set (not empty, not 0), or when the fake phone is on (TOS_FAKE_SESSION: work order 69 sets the marker by itself)."""
    return any(os.environ.get(name,'').strip() not in ('','0') for name in (SANDBOX_ENV,FAKE_ENV))


@lru_cache(maxsize=None)
def git_main(folder):
    """The main checkout of the Git repository that FOLDER lies in, as git names it; None in no repository, or without git."""
    try: done=subprocess.run(['git','-C',str(folder),'rev-parse','--path-format=absolute','--git-common-dir'],capture_output=True,text=True)
    except OSError: return None
    return Path(done.stdout.strip()).parent if done.returncode==0 and done.stdout.strip() else None


def real_stores(repo=None):
    """The review folders that hold the user's real answers: this checkout's and, in a worktree, the main checkout's. A copy of the source tree without its `.git` (a scratch copy inside the
    repository or a worktree) asks git, which knows the folders above it (issue #139; review 165, L3). A copy outside of the repository finds only its own: nobody can name the real one there."""
    repo=Path(repo or REPO)
    found={(repo/'phone/datasets/review').resolve()}
    git=repo/'.git'
    if git.is_file():   # a worktree: '.git' names <main>/.git/worktrees/<name>
        m=re.match(r'gitdir:\s*(.+?)[/\x5c]\.git[/\x5c]worktrees[/\x5c]',git.read_text(encoding='utf-8',errors='replace').strip())
        if m: found.add((Path(m.group(1))/'phone/datasets/review').resolve())
    elif not git.exists():
        main=git_main(repo)
        if main: found.add((main/'phone/datasets/review').resolve())
    return found


def store(review=None,repo=None):
    """THE function that resolves a review folder for writing (every writer calls it). With TOS_EVAL_SANDBOX set (not empty, not 0)
    the real store is refused, so an eval agent or a test can never add questions or answers to it. Give such a run its own folder."""
    path=Path(review) if review is not None else REVIEW
    if sandbox_on():
        here=path.resolve()
        for real in real_stores(repo):
            if here==real or real in here.parents:
                raise SandboxRefused(f'{SANDBOX_ENV} is set (eval or test run): the real review store {real} is not written. Use a folder of your own (--review PATH).')
    return path


def real_data(repo=None):
    """The datasets folders that hold the tracked labelled data and the model store: this checkout's, the main folder's, and the
    one that TOS_CELLS_DATA names (a worktree reads and would write the main folder's)."""
    repo=Path(repo or REPO)
    found={(repo/'phone/datasets').resolve()}
    for review in real_stores(repo): found.add(review.parent)
    if os.environ.get('TOS_CELLS_DATA'): found.add(Path(os.environ['TOS_CELLS_DATA']).resolve().parent)
    return found


def guard_data(path,repo=None):
    """Like store(), for the labelled data and the model store (any path inside a real datasets folder): refused while
    TOS_EVAL_SANDBOX is set. Called by every writer of those two (labelled.put, learn.withdraw_rows, retrain.publish, set_active,
    extra_save, learn.learn), so an own --review with the default --datasets is refused too."""
    path=Path(path)
    if sandbox_on():
        here=path.resolve()
        for real in real_data(repo):
            if here==real or real in here.parents:
                raise SandboxRefused(f'{SANDBOX_ENV} is set (eval or test run): the real data folder {real} (labelled data, models, review) is not written. Use folders of your own (--datasets PATH).')
    return path


def item(review,key):
    if not re.fullmatch('[0-9a-f]{64}',key): raise ValueError('Invalid item ID.')
    raw=(review/'items'/key/'item.json').read_bytes()
    if sha256(raw).hexdigest()!=key: raise ValueError('Item evidence changed.')
    return json.loads(raw)


def sheet(review):
    path=review/'labels.csv'
    if not path.exists(): return {}
    with path.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f)
        if not rd.fieldnames or not set(FIELDS[:4])<=set(rd.fieldnames) or set(rd.fieldnames)-set(FIELDS): raise ValueError('Unexpected label sheet columns.')
        rows={}
        for r in rd:
            if not re.fullmatch('[0-9a-f]{64}',r['id']) or r['id'] in rows or None in r: raise ValueError('Invalid or duplicate label row.')
            rows[r['id']]=r
        return rows


def change(review, update):
    review=store(review)
    review.mkdir(parents=True,exist_ok=True); lock=review/'labels.lock'
    with lock.open('x'): pass
    try:
        rows=sheet(review); result=update(rows)
        with tempfile.NamedTemporaryFile(mode='w',dir=review,encoding='utf-8',newline='',delete=False) as tmp:
            w=csv.DictWriter(tmp,fieldnames=FIELDS); w.writeheader(); w.writerows(rows.values())
        # Windows refuses the replace while a reader (the page, ask_user --wait polling) has the sheet open: retry briefly.
        for attempt in range(100):
            try: os.replace(tmp.name,review/'labels.csv'); break
            except PermissionError:
                if attempt==99: raise
                time.sleep(0.02)
        return result
    finally: lock.unlink()


def register(review,ids):
    def add(rows):
        fresh=sorted(set(ids)-rows.keys()); rows.update({k:{'id':k} for k in fresh}); return len(fresh)
    return change(review,add)


class QuestionIndex:
    """One classification for forms, saves, inventory answers and both importers."""
    marker=re.compile(r'^- [0-5],[0-6]: \[crop\]\(\.\./items/([0-9a-f]{64})/crop\.png\) \| '
                      r'\[highlighted screen\]\(http://127\.0\.0\.1:8765/\?id=\1\)\. ',re.M)

    def __init__(self,review):
        self.prompts={}; self.errors=set(); self.blocked=set()
        for path in sorted((review/'questions').glob('question-*.md')):
            if not re.fullmatch(r'question-[0-9a-f]{24}\.md',path.name): continue
            raw=b''
            try:
                if path.is_symlink(): raise ValueError('Linked summary.')
                raw=path.read_bytes(); doc=normalize_lines(raw.decode('utf-8-sig')); matches=list(self.marker.finditer(doc))
                keys=[m[1] for m in matches]
                if not keys or path.stem!='question-'+prompt_version(' '.join(keys))[:24]: raise ValueError('Wrong summary ID.')
                for i,m in enumerate(matches):
                    text=doc[m.end():matches[i+1].start() if i+1<len(matches) else len(doc)].strip()
                    if not text: raise ValueError('Missing prompt.')
                    prompt=None if text in (RUNE_PROMPT,CARD_PROMPT) else text
                    if m[1] in self.prompts and self.prompts[m[1]]!=prompt: self.blocked.add(m[1])
                    self.prompts[m[1]]=prompt
            except (ValueError,OSError):
                self.errors.add(path.name)
                # Recover IDs only, never labels, from a damaged summary. A single-item
                # filename also identifies its item when none of its text is readable.
                ids=set(re.findall(rb'items/([0-9a-f]{64})/crop',raw.replace(b'\0',b'')))
                bound={k.decode() for k in ids} | {k for k in sheet(review) if path.stem=='question-'+prompt_version(k)[:24]}
                self.blocked.update(bound)

    def prompt(self,key,meta):
        # A legacy ask-user item has no question type in its immutable metadata.
        missing='ask-user' in meta.get('flags',[]) and not meta.get('question') and key not in self.prompts
        if key in self.blocked or missing:
            raise ValueError('Repair the question summary before use.')
        return meta.get('question') or self.prompts.get(key)

    def recognition(self,key,meta):
        try: return not self.prompt(key,meta)
        except ValueError: return False

    def open_question(self,key,meta,row):
        """Work order 89: True when KEY is a free-text question that nobody answered (its sheet row is empty). Such an item has no answer to protect, so it must not
        block the sample: a user's rune answer for the same cell (stored as its own item, e.g. by record_answers_20261212.py) was blocked for good by the open question
        of the same pixels, and the state `position` never reached the gate (2026-12-15). An ANSWERED free-text item, a damaged summary and a blocked ID still block."""
        try: text=self.prompt(key,meta)
        except ValueError: return False
        return bool(text) and not any((row or {}).get(name) for name in ('label','answer','who','time','source','base','state','handling','evidence'))


def normalize_lines(text): return text.replace('\r\n','\n').replace('\r','\n')


def prompt_version(prompt): return sha256(normalize_lines(prompt).encode('utf-8')).hexdigest()


def matches_prompt(version,prompt):
    # Old sheets can contain a hash from before line endings were normalized.
    lines=normalize_lines(prompt)
    return any(version==sha256(lines.replace('\n',end).encode('utf-8')).hexdigest() for end in ('\n','\r\n','\r'))


def answered(entry,prompt):
    if entry.get('who')!='user' or not entry.get('time'): return False
    if prompt:
        return bool(entry.get('source')=='page-answer' and entry.get('answer') and matches_prompt(entry.get('evidence'),prompt))
    return bool(entry.get('source')=='user' and entry.get('label'))


def human_label(review,key,form,source='user'):   # form may carry 'extra': {'frozen_level','race'}
    r=item(review,key); base=state=handling=extra=''; remarks=form.get('remarks','').strip()
    if len(remarks)>1500: raise ValueError('Keep remarks under 1,500 characters.')
    if source!='user' or 'source' in form: raise ValueError('Answer on the review page.')
    prompt=QuestionIndex(review).prompt(key,r); answer_text=''
    if prompt:
        if not matches_prompt(form.get('question_version'),prompt): raise ValueError('Question changed. Reload the form.')
        answer_text=form.get('answer','').strip()
        if not answer_text or len(answer_text)>3000: raise ValueError('Enter an answer of 1 to 3,000 characters.')
        label=''; source='page-answer'
    elif 'answer' in form or 'question_version' in form: raise ValueError('Question changed. Reload the form.')
    elif r['kind']=='portraits':
        label=form.get('name','').strip()
        if not label or len(label)>160: raise ValueError('Enter a card name or unknown.')
    else:
        base=form.get('base',''); handling=form.get('handling','')
        if base not in BASES or handling not in HANDLING: raise ValueError('Choose a rune type and a handling rule.')
        state=selected_states(form.get('state'),form.get('new_state',''))
        if 'hidden' in state_names(state): base='unknown'   # a question-mark rune hides its type: every path agrees
        label=rune_label(base,state); extra=clean_extra(state_names(state),form.get('extra'))
    image=r['files']['grid' if r['kind']=='portraits' else 'pre']
    answer=dict(id=key,label=label,answer=answer_text,source=source,evidence=prompt_version(prompt) if prompt else image,
                who='user',time=datetime.now(timezone.utc).isoformat(),
                base=base,state=state,handling=handling,remarks=remarks,extra=extra if not prompt and r['kind']!='portraits' else '')
    def replace(rows):
        if key not in rows: raise ValueError('This item is not in the queue.')
        rows[key]=answer
    change(review,replace)
    if not prompt and r['kind']!='portraits':   # work order 76: a judge answer for this rune is settled by the user's answer (confirmed, or wrong: the moves that used it are listed)
        try:
            import judge_store; judge_store.reconcile(review,key,answer)
        except Exception as e: print(f'warning: the provisional judge answer for {key[:12]} was not reconciled: {e}',file=sys.stderr)
    return answer


WITHDRAWN='withdrawn'   # who= of a decision answer that does not count (work order 117): every reader counts who='user' only


def withdraw(review,key,when,reason):
    """Withdraw the saved free-text decision KEY that the user did not give (issue #25). WHEN is the time of the saved answer, so that a newer answer is never withdrawn.
    The row keeps its words and its time; only who= changes and the reason is added to the remarks. The sheet is copied first (labels.csv.bak.STAMP). A rune or card
    answer is refused: it can be trained and imported, and learn-hold.json is its way. A new answer on the page or in the pane replaces a withdrawn row."""
    reason=reason.strip()
    if not reason or len(reason)>500: raise ValueError('Give a reason of 1 to 500 characters.')
    if not QuestionIndex(review).prompt(key,item(review,key)): raise ValueError('Only a free-text decision can be withdrawn; use learn-hold.json for a rune or card answer.')
    now=datetime.now(timezone.utc)
    def update(rows):
        row=rows.get(key)
        if not row or row.get('who')!='user' or not row.get('answer'): raise ValueError('This item has no user decision to withdraw.')
        if row.get('time')!=when: raise ValueError('The saved answer has another time. Read it again.')
        with (review/f'labels.csv.bak.{now:%Y%m%d-%H%M%S}').open('xb') as backup: backup.write((review/'labels.csv').read_bytes())
        note=f'WITHDRAWN {now.isoformat()}: {reason}'
        rows[key]=dict(row,who=WITHDRAWN,remarks=f"{row['remarks']} | {note}" if row.get('remarks') else note)
        return rows[key]
    return change(review,update)


def ordered(review,rows=None):
    # Keep the order stable across Save and Back. Questions come first.
    pairs=[(k,item(review,k)) for k in (sheet(review) if rows is None else rows)]
    return sorted(pairs,key=lambda p:('ask-user' not in p[1]['flags'],p[1]['run'],p[1].get('row',0),p[1].get('col',0),p[0]))

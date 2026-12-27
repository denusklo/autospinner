'use strict';
/*
Work order 179 (issue #183): three demands of an enemy's shield that the ordinary solver did not have. They are options of autospin.js, in the frame modes and with a typed board, beside the other rules of a wave.

  --type-runes=TYPE,N[,first]    「消除 ≥N 粒 X 符石 ⇒ 才能對敵人造成傷害」 (≥N 粒 X 符石盾): N runes of the type or more clear in the whole move. All groups count together (2026-12-14: 7 Hearts in two groups killed an
                                 enemy with ≥6 粒心符石盾), and all batches, because the words do not say 首批. A plan that has them in the first batch comes first: that batch is certain.
  --equal-groups=TYPE,TYPE[,...] 「同時首批消除相同組數的 … 符石」 (連擊相等盾): the first batch has the same number of groups of each of these types, one at least. Two types to six.
  --most-combos=N[,first]        「達成 ≤N 連擊 (Combo)」 (≤N 連擊盾): N combos at most in the whole move. The runes that fall in can make combos too: the plan says in how many of 400 played falls the number holds, and the
                                 search takes a small risk (planWorth of algorithm.js), as beside --keep.
  `,first`: under the green grid only the first batch clears, so there the demand is one of the first batch (the tools say it: spin_one.first_batch_options).

The search is the one of algorithm.js (BoardSimulator.demands, demandsOk, DoraSolver.steerForDemands). Here is what stands around it: the words of the options, what cannot go together, what counting proves before any
search, and the lines of the result. They go beside every other option of the ordinary solve but --rearrange and --dissolve-later (refused here), and the modes with a list of their own refuse them by their names.
*/
const NAMES = ['Water', 'Fire', 'Wood', 'Light', 'Dark', 'Heart'], LETTERS = 'wfgldh';
const FORMS = {
  '--type-runes': /^([wfgldh]),([1-9]|[12][0-9]|30)(,first)?$/,
  '--equal-groups': /^[wfgldh](?:,[wfgldh]){1,5}$/,
  '--most-combos': /^([1-9]|[12][0-9]|30)(,first)?$/,
};
const OPTIONS = Object.keys(FORMS);
const named = types => types.map(t => NAMES[t]).join(',');

/** The value of OPTION in ARGS, or null. Two of one option, or a wrong value, is an error. */
function valueOf(args, option) {
  const given = args.flatMap((a, i) => (a.startsWith(option + '=') ? [a.slice(option.length + 1)] : a === option ? [String(args[i + 1] ?? '')] : []));
  if (given.length > 1) throw new Error(`${option}: use it once`);
  if (given.length === 1 && !FORMS[option].test(given[0])) throw new Error(`${option}: ${{ '--type-runes': 'TYPE,N with a type of w f g l d h and N 1 to 30 (and ,first for the green grid), for example --type-runes=w,6',
    '--equal-groups': 'two types or more of w f g l d h, for example --equal-groups=w,f', '--most-combos': 'N from 1 to 30 (and ,first for the green grid), for example --most-combos=4' }[option]}`);
  return given.length === 0 ? null : FORMS[option].exec(given[0]);
}

/** The demands of a command line as algorithm.js takes them (`demandsOk`), or null: none of the three options. */
function parse(args) {
  const runes = valueOf(args, '--type-runes'), equal = valueOf(args, '--equal-groups'), most = valueOf(args, '--most-combos');
  if (runes === null && equal === null && most === null) return null;
  const types = equal === null ? [] : equal[0].split(',').map(c => LETTERS.indexOf(c));
  if (new Set(types).size !== types.length) throw new Error('--equal-groups: each type once');
  return {
    ...(runes === null ? {} : { runes: { type: LETTERS.indexOf(runes[1]), least: Number(runes[2]), first: runes[3] !== undefined } }),
    ...(equal === null ? {} : { equal: types }),
    ...(most === null ? {} : { most: { combos: Number(most[1]), first: most[2] !== undefined } }),
  };
}
/** Does a command line have the option? (The combo policy asks this.) */
const asked = (args, option) => args.some(a => a === option || a.startsWith(option + '='));

/** The lines that say what the search was asked for. */
function targetLines(demands) {
  const { runes, equal, most } = demands, where = one => (one.first ? 'in the first batch' : 'in the whole move');
  return [
    ...(runes ? [`TYPE_RUNES=${NAMES[runes.type]}:${runes.least}${runes.first ? ' first' : ''} (at least ${runes.least} ${NAMES[runes.type]} runes clear ${where(runes)}, all groups together${runes.first ? '' : '; a plan with all of them in the first batch comes first'})`] : []),
    ...(equal ? [`EQUAL_GROUPS=${named(equal)} (the first batch has the same number of groups of each of these types, one at least)`] : []),
    ...(most ? [`MOST_COMBOS=${most.combos}${most.first ? ' first' : ''} (at most ${most.combos} combo${most.combos === 1 ? '' : 's'} ${where(most)}${most.first ? '' : '; the runes that fall in from above can make more, so a plan with a small risk comes first'})`] : []),
  ];
}

/**
 * What cannot be, before any search: null, or {abort, proof}: ABORT: the text of the line ABORT=, PROOF: the text of a line NOT_FOUND by count, or null.
 * RULES: {keep, no, dead: lists of types (--keep, --first-wave-no, --no-solvable), have: the types that must clear in the first batch (--first-wave-have, --first-wave-have-enhanced, --clear-all), floors: [[option,
 * number of combos]], max: the options with the value max, unsupported: [option]}. COUNT(t): how many runes of type t can clear at most (null: nobody knows), NEED(t, first): the runes of one group of type t in the
 * first batch (FIRST) or in any batch, BY: words behind a count.
 */
function impossible(demands, rules, count, need, by = '') {
  const { runes, equal, most } = demands, list = OPTIONS.filter((_, i) => [runes, equal, most][i]).join(', ');
  if (rules.unsupported.length > 0) return { abort: `demand-unsupported ${list} cannot go with ${rules.unsupported.join(', ')}`, proof: null };
  const clash = (option, types, other, those) => { const both = types.filter(t => those.includes(t)); return both.length > 0 ? { abort: `demand-conflict ${named(both)} cannot be both ${option} and ${other}`, proof: null } : null; };
  const conflict = (runes && (clash('--type-runes', [runes.type], '--keep', rules.keep) ?? clash('--type-runes', [runes.type], '--no-solvable', rules.dead) ?? (runes.first ? clash('--type-runes', [runes.type], '--first-wave-no', rules.no) : null)))
    || (equal && (clash('--equal-groups', equal, '--keep', rules.keep) ?? clash('--equal-groups', equal, '--first-wave-no', rules.no) ?? clash('--equal-groups', equal, '--no-solvable', rules.dead)));
  if (conflict) return conflict;
  if (runes) {
    const can = count(runes.type), n = can !== null && can < need(runes.type, false) ? 0 : can;
    if (n !== null && n < runes.least) return { abort: `type-runes-count ${runes.least} ${NAMES[runes.type]} runes must clear, and ${can} can at most${by}`, proof: `at most ${n} ${NAMES[runes.type]} runes can clear${by} (a drag adds no rune): ${runes.least} is out of reach on this board` };
  }
  if (equal) {
    const few = equal.filter(t => count(t) !== null && count(t) < need(t, true));
    if (few.length > 0) return { abort: `equal-groups-too-few ${few.map(t => `need ${need(t, true)} ${NAMES[t]}, board has ${count(t)}`).join('; ')}${by}`, proof: `no group of ${named(few)} can form in the first batch${by}` };
  }
  if (most) {
    const wants = [...rules.floors, ...rules.max.map(option => [option, Infinity])].filter(([, n]) => n > most.combos)[0];
    if (wants) return { abort: `most-combos-count ${wants[1] === Infinity ? `${wants[0]}=max` : `${wants[0]} asks for ${wants[1]} combos`}, and at most ${most.combos} may come`, proof: `at most ${most.combos} combo(s) may come, and ${wants[0]} asks for ${wants[1] === Infinity ? 'as many as possible' : wants[1]}` };
    const types = [...new Set([...rules.have, ...(equal ?? [])])];
    if (types.length > most.combos) return { abort: `most-combos-count ${types.length} types must clear in the first batch (${named(types)}), and at most ${most.combos} combo(s) may come`, proof: `${types.length} types are ${types.length} combos at least, and at most ${most.combos} may come` };
  }
  return null;
}

/** What a plan misses, as the names of planMissed. SIM: BoardSimulator.resolve of the board that the plan leaves. OK, EACH: demandsOk and groupsEach of algorithm.js. */
function missed(sim, demands, ok) {
  return demands === null ? [] : [['type-runes', 'runes'], ['equal-groups', 'equal'], ['most-combos', 'most']].filter(([, key]) => demands[key] && !ok(sim, { [key]: demands[key] })).map(([name]) => name);
}

/** The lines of the result, [{line, abort: the text of ABORT= or null}]. OK, EACH: demandsOk and groupsEach of algorithm.js. */
function results(sim, demands, ok, each) {
  const { runes, equal, most } = demands, out = [], end = met => (met ? 'ok' : 'MISS');
  if (runes) {
    const all = sim.totalClearedByType[runes.type], first = sim.firstClearedByType[runes.type], met = ok(sim, { runes });
    out.push({ line: `TYPE_RUNES_RESULT=${NAMES[runes.type]} ${runes.first ? first : all} of ${runes.least} at least (first batch ${first}) ${end(met)}`, abort: met ? null : `type-runes ${runes.first ? first : all} ${NAMES[runes.type]} runes clear, ${runes.least} must` });
  }
  if (equal) {
    const n = each(sim, equal), met = ok(sim, { equal });
    out.push({ line: `EQUAL_GROUPS_RESULT=${equal.map((t, i) => `${NAMES[t]}:${n[i]}`).join(',')} ${end(met)}`, abort: met ? null : `equal-groups ${equal.map((t, i) => `${NAMES[t]} ${n[i]}`).join(', ')} group(s) in the first batch` });
  }
  if (most) {
    const n = most.first ? sim.firstCombos : sim.totalCombos, met = ok(sim, { most });
    out.push({ line: `MOST_COMBOS_RESULT=${n} of ${most.combos} at most ${end(met)}`, abort: met ? null : `most-combos ${n === 0 ? 'nothing clears in this move' : `${n} combos, ${most.combos} at most may come`}` });
  }
  return out;
}

module.exports = { OPTIONS, parse, asked, targetLines, impossible, missed, results };

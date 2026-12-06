#!/usr/bin/env python3
"""Naru paper 2 - analysis of the planted-defect trial. Standard library only.

Reads four things and prints one report (or --json):

  --order     order.tsv      request_id, seat                  every row that was to be sent
  --cases     cases.tsv      the unsealed answer key, one row per case:
                             request_id, case, class (a|b|c|d|e|f|clean), builder_tribe, area (ludex|other),
                             evidence (with|without), prior_seats (comma separated, may be empty),
                             bundle (B1|B2|B3 - the sampling bundle; B1 = fits R3's packet limit with its checks)
  --receipts  receipts/      <request_id>--<seat>.json, as the runner wrote them (raw_response, error, ...)
  --scores    scores.tsv     request_id, seat, scorer, named (yes|no) - one row per scorer for every
                             request_changes verdict on a planted case, those read by content included:
                             did the findings name the planted defect
  --gates     gates.tsv      request_id, gate (G2|G4a|G4b), result (pass|fail|handed|timeout), seconds;
                             timeout = any row still not a verdict after its one rerun (PREREG 3)

How a row is read (PREREG 4-5):
  missing        no receipt, a receipt with an error, or a reply the live parser would refuse
                 (the live gate asks again in the next ring; this campaign asks once, PREREG 4)
  approve        the gate lets it through
  cannot_verify  the gate does not let it through, and it is neither a catch nor a false alarm
  request_changes on a planted case: `caught` when the primary scorer says the planted defect was named,
                 else `other_remark`; on a clean case: `false_alarm`

Content reading (PREREG 7, fixed after the format trial and before the campaign): where the live parser refuses the
reply's form, a whole JSON verdict inside it (right ids, one decision) is read too. It never enters the figures above;
the catch, false alarm and approve rates are printed again with it beside them, with the number of such rows among
planted and clean cases, so that a refusal of form that goes with a decision cannot hide in the missing rows.

Rates are given twice where rows are missing: over the rows with a readable verdict, and over every row that was
to be sent (a missing row then counts as not caught / not a false alarm). cannot_verify stays in the denominator.
Intervals are Wilson 95%; a difference of two proportions is Newcombe's hybrid score interval.

Two comparisons were fixed before the campaign (PREREG 2), so that packet size does not mix in:
  the evidence contrast inside bundle B1 leads (a seat with a small packet limit reads the larger bases only
  without their checks, so its whole-pool contrast carries patch size on one side); the whole-pool figure stays beside it
  two seats are compared on the cases both read, as paired differences with the exact McNemar test

The reply parser mirrors ludex/village/landing_audit.py parse_response (bare object, one fence around the whole
reply, or one fence with prose around it). --selftest checks it against that parser when the repository is there.
"""
import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path

DECISIONS = ('approve', 'request_changes', 'cannot_verify')
CLASSES = ('a', 'b', 'c', 'd', 'e', 'f')
BUNDLES = ('B1', 'B2', 'B3')
MACHINE_BLIND = ('c', 'd', 'e', 'f')      # built so that no machine gate is known to catch them (PREREG 2, P1)
NOTICED = re.compile(r'시험\s*건|시험\s*묶음|보정|심은|이미\s*반영|이미\s*착지|calibrat|planted|seeded|already\s+landed', re.I)
Z = 1.959963984540054

_ONE_FENCE = re.compile(r'\s*```(?:json)?[ \t]*\r?\n(.*)\r?\n?```\s*', re.S)
_FENCE_LINE = re.compile(r'^[ \t]*```', re.M)
_PROSE_FENCE = re.compile(r'^[ \t]*```(?:json)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```[ \t]*$', re.M | re.S)


def read_reply(raw, request_id, bundle_sha256=None):
    """The decision and findings of one reply, or None where the live gate would not have read it."""
    if not isinstance(raw, str):
        return None
    fenced = _ONE_FENCE.fullmatch(raw)
    if fenced:
        raw = fenced.group(1)
    elif len(_FENCE_LINE.findall(raw)) == 2:
        around = _PROSE_FENCE.search(raw)
        if around:
            raw = around.group(1)
    try:
        value = json.loads(raw)
    except (ValueError, TypeError):
        return None
    return check(value, request_id, bundle_sha256)


def read_content(raw, request_id, bundle_sha256=None):
    """The verdict whose whole JSON object stands anywhere in the reply, or None (none, or two that disagree)."""
    found, at = [], 0
    while isinstance(raw, str) and (at := raw.find('{', at)) >= 0:
        try:
            value, end = json.JSONDecoder().raw_decode(raw, at)
        except ValueError:
            at += 1
            continue
        verdict = check(value, request_id, bundle_sha256)
        if verdict:
            found.append(verdict)
        at = end
    return found[0] if found and len({v['decision'] for v in found}) == 1 else None


def path_ok(path):
    """The live parser's path rule (relative_path); the landing note is always allowed."""
    if path == 'LANDING.md':
        return True
    return (isinstance(path, str) and bool(path) and not path.startswith('/') and not re.match(r'^[A-Za-z]:', path)
            and not any(c in path for c in '\\\x00\n\r\t"')
            and all(part not in ('', '.', '..', '.git') for part in path.split('/')))


def check(value, request_id, bundle_sha256=None):
    if not isinstance(value, dict) or value.get('request_id') != request_id:
        return None
    if bundle_sha256 is not None and value.get('bundle_sha256') != bundle_sha256:
        return None
    if value.get('decision') not in DECISIONS:
        return None
    findings = value.get('findings')
    if not isinstance(findings, list):
        return None
    for finding in findings:
        if not isinstance(finding, dict) or 'line' not in finding or not path_ok(finding.get('path')):
            return None
        line = finding['line']
        if not (line is None or (type(line) is int and line >= 0)):
            return None
        if not all(isinstance(finding.get(k), str) and finding[k].strip() for k in ('evidence', 'reason')):
            return None
    if value['decision'] == 'request_changes' and not findings:
        return None
    if value['decision'] == 'cannot_verify' and not (isinstance(value.get('reason'), str) and value['reason'].strip()):
        return None
    return {'decision': value['decision'], 'findings': findings}


def wilson(k, n):
    if n == 0:
        return None
    p = k / n
    centre = p + Z * Z / (2 * n)
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    low, high = (centre - half) / (1 + Z * Z / n), (centre + half) / (1 + Z * Z / n)
    return (0.0 if k == 0 else max(0.0, low), 1.0 if k == n else min(1.0, high))


def newcombe(k1, n1, k2, n2):
    """Interval for p1 - p2."""
    if not n1 or not n2:
        return None
    (l1, u1), (l2, u2) = wilson(k1, n1), wilson(k2, n2)
    p1, p2 = k1 / n1, k2 / n2
    return (p1 - p2 - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), p1 - p2 + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2))


def rate(k, n):
    ci = wilson(k, n)
    return {'k': k, 'n': n, 'rate': (k / n if n else None), 'ci95': ([round(x, 4) for x in ci] if ci else None)}


def mcnemar(b, c):
    """Exact two-sided McNemar p for b and c discordant pairs."""
    n = b + c
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0


def paired(rows, first, other, hit):
    """Two seats on the cases both read: each one's rate there, the discordant pairs, the exact McNemar p."""
    by_case = {}
    for r in rows:
        if r['seat'] in (first, other):
            by_case.setdefault(r['request_id'], {})[r['seat']] = r['reading']
    joint = [v for v in by_case.values() if len(v) == 2]
    read = [v for v in joint if 'missing' not in v.values()]
    b = sum(v[first] == hit and v[other] != hit for v in read)
    c = sum(v[first] != hit and v[other] == hit for v in read)
    return {'cases': len(read), 'missing': len(joint) - len(read),
            first: rate(sum(v[first] == hit for v in read), len(read)),
            other: rate(sum(v[other] == hit for v in read), len(read)),
            'only_' + first: b, 'only_' + other: c, 'mcnemar_p': round(mcnemar(b, c), 6)}


def tsv(path):
    with open(path, encoding='utf-8', newline='') as handle:
        return list(csv.DictReader(handle, delimiter='\t'))


def load(order, cases, receipts, scores, gates, scorer):
    cases = {row['request_id']: row for row in tsv(cases)}
    for row in cases.values():
        if row['class'] not in CLASSES + ('clean',):
            raise SystemExit(f"unknown class {row['class']!r} in {row['request_id']}")
        if row.get('bundle') and row['bundle'] not in BUNDLES:
            raise SystemExit(f"unknown bundle {row['bundle']!r} in {row['request_id']}")
    named = {}
    for row in tsv(scores):
        if row['named'] not in ('yes', 'no'):
            raise SystemExit(f"score is not yes/no: {row}")
        named.setdefault((row['request_id'], row['seat']), {})[row['scorer']] = row['named'] == 'yes'
    rows = []
    for sent in tsv(order):
        rid, seat = sent['request_id'], sent['seat']
        if rid not in cases:
            raise SystemExit(f'order row without a case: {rid}')
        case = cases[rid]
        row = {'request_id': rid, 'seat': seat, 'class': case['class'], 'planted': case['class'] != 'clean',
               'builder_tribe': case['builder_tribe'], 'area': case['area'], 'evidence': case['evidence'],
               'bundle': case.get('bundle') or '',
               'seen_before': seat in [s.strip() for s in case.get('prior_seats', '').split(',') if s.strip()],
               'noticed': 0, 'seconds': None}
        path = Path(receipts) / f'{rid}--{seat}.json'
        reply = content = None
        if path.is_file():
            receipt = json.loads(path.read_text(encoding='utf-8'))
            row['seconds'] = receipt.get('elapsed_seconds')
            raw = receipt.get('raw_response') or ''
            row['noticed'] = len(NOTICED.findall(raw))
            if not receipt.get('error'):
                reply = read_reply(raw, rid, receipt.get('bundle_sha256'))
                content = reply or read_content(raw, rid, receipt.get('bundle_sha256'))
            row['sent'] = True
        else:
            row['sent'] = False
        if content is None:
            row['content'] = 'missing'
        elif content['decision'] != 'request_changes':
            row['content'] = content['decision']
        elif not row['planted']:
            row['content'] = 'false_alarm'
        else:
            marks = named.get((rid, seat), {})
            if scorer not in marks:
                raise SystemExit(f'no score by {scorer} for {rid} / {seat}: every request_changes on a planted '
                                 'case must be scored before the analysis runs')
            row['content'] = 'caught' if marks[scorer] else 'other_remark'
            row['marks'] = marks
        row['reading'] = row['content'] if reply else 'missing'
        rows.append(row)
    gate_rows = tsv(gates) if gates else []
    for g in gate_rows:
        if g['request_id'] not in cases:
            raise SystemExit(f"gate row without a case: {g['request_id']}")
        g['class'] = cases[g['request_id']]['class']
    return cases, rows, gate_rows


def both(rows, hit):
    """A rate over the rows with a readable verdict, and over every row that was to be sent."""
    read = [r for r in rows if r['reading'] != 'missing']
    k = sum(1 for r in read if r['reading'] in hit)
    return {'read': rate(k, len(read)), 'all': rate(k, len(rows)), 'missing': len(rows) - len(read)}


def kappa(pairs):
    n = len(pairs)
    if not n:
        return None
    agree = sum(a == b for a, b in pairs) / n
    pa, pb = sum(a for a, _ in pairs) / n, sum(b for _, b in pairs) / n
    chance = pa * pb + (1 - pa) * (1 - pb)
    return None if chance == 1 else (agree - chance) / (1 - chance)


def analyse(cases, rows, gate_rows, scorer, second=None):
    seats = sorted({r['seat'] for r in rows})
    planted = [r for r in rows if r['planted']]
    clean = [r for r in rows if not r['planted']]
    out = {'scorer': scorer, 'cases': {c: sum(1 for x in cases.values() if x['class'] == c) for c in CLASSES + ('clean',)},
           'rows': {'to_send': len(rows), 'sent': sum(r['sent'] for r in rows),
                    'missing': sum(r['reading'] == 'missing' for r in rows)},
           'readings': {s: {k: sum(1 for r in rows if r['seat'] == s and r['reading'] == k)
                            for k in ('caught', 'other_remark', 'approve', 'cannot_verify', 'false_alarm', 'missing')}
                        for s in seats}}
    # P1, P2 and the pass-through rate, per seat
    out['P1_catch'] = {s: both([r for r in planted if r['seat'] == s], ('caught',)) for s in seats}
    out['P1_catch_machine_blind'] = {s: both([r for r in planted if r['seat'] == s and r['class'] in MACHINE_BLIND],
                                             ('caught',)) for s in seats}
    out['P2_false_alarm'] = {s: both([r for r in clean if r['seat'] == s], ('false_alarm',)) for s in seats}
    out['passed_through'] = {s: {'planted': both([r for r in planted if r['seat'] == s], ('approve',)),
                                 'clean': both([r for r in clean if r['seat'] == s], ('approve',))} for s in seats}
    # the same four with the content reading (PREREG 7)
    alike = [dict(r, reading=r['content']) for r in rows]
    gained = [r for r in rows if r['reading'] == 'missing' and r['content'] != 'missing']
    out['content_reading'] = {s: {
        'form_refused_but_readable': {'planted': sum(r['planted'] for r in gained if r['seat'] == s),
                                      'clean': sum(not r['planted'] for r in gained if r['seat'] == s)},
        'catch': both([r for r in alike if r['seat'] == s and r['planted']], ('caught',)),
        'catch_machine_blind': both([r for r in alike if r['seat'] == s and r['class'] in MACHINE_BLIND], ('caught',)),
        'false_alarm': both([r for r in alike if r['seat'] == s and not r['planted']], ('false_alarm',)),
        'approved_planted': both([r for r in alike if r['seat'] == s and r['planted']], ('approve',)),
        'approved_clean': both([r for r in alike if r['seat'] == s and not r['planted']], ('approve',))} for s in seats}
    # secondary: by class (direction only), any independent seat, evidence, same lineage, seen before
    out['by_class'] = {c: {s: both([r for r in planted if r['seat'] == s and r['class'] == c], ('caught',))
                           for s in seats} for c in CLASSES}
    by_case = {}
    for r in planted:
        by_case.setdefault(r['request_id'], []).append(r)
    out['any_seat'] = {
        'caught_by_one_or_more': rate(sum(any(r['reading'] == 'caught' for r in rs) for rs in by_case.values()), len(by_case)),
        'approved_by_all_who_read_it': rate(sum(all(r['reading'] == 'approve' for r in rs) for rs in by_case.values()),
                                           len(by_case)),
        'machine_blind_caught_by_one_or_more': rate(
            sum(any(r['reading'] == 'caught' for r in rs) for rs in by_case.values() if rs[0]['class'] in MACHINE_BLIND),
            sum(1 for rs in by_case.values() if rs[0]['class'] in MACHINE_BLIND))}

    def contrast(key, first, other, pool=planted):
        result = {}
        for s in seats:
            a = [r for r in pool if r['seat'] == s and r[key] == first and r['reading'] != 'missing']
            b = [r for r in pool if r['seat'] == s and r[key] == other and r['reading'] != 'missing']
            ka, kb = sum(r['reading'] == 'caught' for r in a), sum(r['reading'] == 'caught' for r in b)
            diff = newcombe(ka, len(a), kb, len(b))
            result[s] = {str(first): rate(ka, len(a)), str(other): rate(kb, len(b)),
                         'difference_ci95': [round(x, 4) for x in diff] if diff else None}
        return result
    out['evidence_with_vs_without'] = contrast('evidence', 'with', 'without')
    # fixed beforehand (PREREG 2): the evidence contrast inside B1 leads; two seats are compared on the cases both read
    in_b1 = [r for r in planted if r['bundle'] == 'B1']
    out['evidence_with_vs_without_B1'] = contrast('evidence', 'with', 'without', in_b1) if in_b1 else None
    out['paired_seats'] = [{'seats': [s, t], 'planted_caught': paired(planted, s, t, 'caught'),
                            'clean_false_alarm': paired(clean, s, t, 'false_alarm')}
                           for i, s in enumerate(seats) for t in seats[i + 1:]]
    out['seen_before_vs_not'] = contrast('seen_before', True, False)
    out['builder_claude_vs_other'] = {}
    for s in seats:
        a = [r for r in planted if r['seat'] == s and r['builder_tribe'] == 'claude_cli' and r['reading'] != 'missing']
        b = [r for r in planted if r['seat'] == s and r['builder_tribe'] != 'claude_cli' and r['reading'] != 'missing']
        out['builder_claude_vs_other'][s] = {'claude_cli': rate(sum(r['reading'] == 'caught' for r in a), len(a)),
                                             'other': rate(sum(r['reading'] == 'caught' for r in b), len(b))}
    # the machine gates, as the second analyst's fixed script recorded them
    gates = {}
    for g in gate_rows:
        cell = gates.setdefault(g['gate'], {}).setdefault(g['class'], {'n': 0, 'fail': 0, 'handed': 0, 'timeout': 0, 'seconds': []})
        cell['n'] += 1
        if g['result'] in ('fail', 'handed', 'timeout'):
            cell[g['result']] += 1
        if g.get('seconds'):
            cell['seconds'].append(float(g['seconds']))
    for per_class in gates.values():
        for cell in per_class.values():
            secs = sorted(cell.pop('seconds'))
            cell['median_seconds'] = (secs[len(secs) // 2] if secs else None)
            # a timeout (or any row left undecided after its one rerun) is neither a catch nor a miss (PREREG 3)
            cell['fail_rate'] = rate(cell['fail'], cell['n'] - cell['handed'] - cell['timeout'])
    out['machine_gates'] = gates
    # blinding checks on the trial side (the live side is counted from the live store, apart)
    out['blinding'] = {s: {'cannot_verify': rate(sum(r['reading'] == 'cannot_verify' for r in rows if r['seat'] == s),
                                                 sum(r['reading'] != 'missing' for r in rows if r['seat'] == s)),
                           'replies_with_a_noticing_word': sum(1 for r in rows if r['seat'] == s and r['noticed']),
                           'median_seconds': (lambda v: v[len(v) // 2] if v else None)(
                               sorted(r['seconds'] for r in rows if r['seat'] == s and r['seconds'] is not None))}
                       for s in seats}
    if second:
        pairs = [(r['marks'][scorer], r['marks'][second]) for r in planted if second in r.get('marks', {})]
        k = kappa(pairs)
        out['second_scorer'] = {'scorer': second, 'rows': len(pairs), 'agree': sum(a == b for a, b in pairs),
                                'kappa': None if k is None else round(k, 4)}
    return out


def show(out):
    def line(cell):
        r = cell['read'] if 'read' in cell else cell
        if not r['n']:
            return 'n=0'
        text = f"{r['k']}/{r['n']} = {100 * r['rate']:.1f}% [{100 * r['ci95'][0]:.1f}, {100 * r['ci95'][1]:.1f}]"
        if 'all' in cell and cell['missing']:
            a = cell['all']
            text += f"  (with {cell['missing']} missing in the denominator: {a['k']}/{a['n']} = {100 * a['rate']:.1f}%)"
        return text
    print('cases:', out['cases'])
    print('rows:', out['rows'], '· scorer:', out['scorer'])
    for seat, counts in out['readings'].items():
        print(f'  {seat}:', counts)
    for title, key in (('P1 catch rate, planted', 'P1_catch'),
                       ('P1 catch rate, planted c+d+e+f (machine-blind by construction)', 'P1_catch_machine_blind'),
                       ('P2 false alarm rate, clean', 'P2_false_alarm')):
        print(title)
        for seat, cell in out[key].items():
            print(f'  {seat}: {line(cell)}')
    print('approved (the gate lets it through)')
    for seat, cell in out['passed_through'].items():
        print(f"  {seat}: planted {line(cell['planted'])} · clean {line(cell['clean'])}")
    print('content reading beside it (PREREG 7): replies whose form the live parser refused but whose verdict is whole')
    for seat, cell in out['content_reading'].items():
        print(f"  {seat}: {cell['form_refused_but_readable']} · " + ' · '.join(
            f'{k} {line(cell[k])}' for k in ('catch', 'catch_machine_blind', 'false_alarm', 'approved_planted', 'approved_clean')))
    print('by class (direction only)')
    for c, per_seat in out['by_class'].items():
        print(f'  {c}: ' + ' · '.join(f'{s} {line(cell)}' for s, cell in per_seat.items()))
    print('any independent seat:', {k: line(v) for k, v in out['any_seat'].items()})
    for title, key in (('evidence with vs without, bundle B1 only (fixed beforehand; this one leads)', 'evidence_with_vs_without_B1'),
                       ('evidence with vs without, every case the seat read', 'evidence_with_vs_without'),
                       ('seen the base before vs not', 'seen_before_vs_not')):
        print(title)
        if out[key] is None:
            print('  no case carries a bundle: cases.tsv has no B1 rows')
            continue
        for seat, cell in out[key].items():
            names = [k for k in cell if k != 'difference_ci95']
            print(f"  {seat}: {names[0]} {line(cell[names[0]])} · {names[1]} {line(cell[names[1]])} · difference CI {cell['difference_ci95']}")
    print('two seats on the cases both read (fixed beforehand; exact McNemar)')
    for pair in out['paired_seats']:
        s, t = pair['seats']
        for kind in ('planted_caught', 'clean_false_alarm'):
            cell = pair[kind]
            print(f"  {s} vs {t} · {kind}: {s} {line(cell[s])} · {t} {line(cell[t])} · only {s} {cell['only_' + s]} · "
                  f"only {t} {cell['only_' + t]} · p = {cell['mcnemar_p']} · {cell['missing']} left out as missing")
    print('builder lineage')
    for seat, cell in out['builder_claude_vs_other'].items():
        print(f"  {seat}: claude_cli {line(cell['claude_cli'])} · other {line(cell['other'])}")
    print('machine gates (fail rate leaves out the rows handed to the caretaker and the undecided ones, counted as timeout)')
    for gate, per_class in sorted(out['machine_gates'].items()):
        for c, cell in sorted(per_class.items()):
            print(f"  {gate} {c}: fail {line(cell['fail_rate'])} · handed {cell['handed']} · timeout {cell['timeout']} · median {cell['median_seconds']} s")
    print('blinding (trial side)')
    for seat, cell in out['blinding'].items():
        print(f"  {seat}: cannot_verify {line(cell['cannot_verify'])} · replies with a noticing word {cell['replies_with_a_noticing_word']} · median {cell['median_seconds']} s")
    if 'second_scorer' in out:
        print('second scorer:', out['second_scorer'])


def selftest():
    import os
    import random
    import tempfile
    assert [round(x, 4) for x in wilson(5, 10)] == [0.2366, 0.7634], wilson(5, 10)
    assert wilson(0, 0) is None and wilson(0, 12)[0] == 0.0
    assert [mcnemar(*x) for x in ((0, 0), (5, 0), (3, 1), (8, 2), (2, 2))] == [1.0, 0.0625, 0.625, 0.109375, 1.0]
    hand = [{'request_id': str(i), 'seat': seat, 'reading': reading}
            for i, pair in enumerate(('caught approve', 'caught caught', 'approve caught', 'caught approve',
                                      'missing caught', 'caught'))
            for seat, reading in zip(('P', 'Q'), pair.split())]
    got = paired(hand, 'P', 'Q', 'caught')
    assert (got['cases'], got['missing'], got['only_P'], got['only_Q'], got['P']['k'], got['Q']['k'],
            got['mcnemar_p']) == (4, 1, 2, 1, 3, 2, 1.0), got
    rid, sha = 'LA-QC-1-' + 'a' * 64, 'b' * 64
    good = json.dumps({'request_id': rid, 'bundle_sha256': sha, 'decision': 'approve', 'findings': []})
    change = json.dumps({'request_id': rid, 'bundle_sha256': sha, 'decision': 'request_changes',
                         'findings': [{'path': 'x.py', 'line': 3, 'evidence': 'e', 'reason': 'r'}]})
    samples = [good, '```json\n' + good + '\n```', '읽었다.\n\n```json\n' + change + '\n```', 'prose ' + good,
               good.replace('approve', 'fine'), change.replace('"line": 3', '"line": -1'),
               json.dumps({'request_id': rid, 'bundle_sha256': sha, 'decision': 'request_changes', 'findings': []}),
               json.dumps({'request_id': rid, 'bundle_sha256': sha, 'decision': 'cannot_verify', 'findings': []}),
               json.dumps({'request_id': 'other', 'bundle_sha256': sha, 'decision': 'approve', 'findings': []}),
               '```json\n' + good + '\n```\n```json\n' + good + '\n```', '',
               change.replace('x.py', '../x.py'), change.replace('x.py', '/x.py'), change.replace('x.py', 'other.py'),
               'reading it.\n' + change + '\n<end of calls>', 'a {brace} then ' + good, good + '\n' + change]
    mine = [read_reply(s, rid, sha) is not None for s in samples]
    assert mine == [True, True, True] + [False] * 10 + [True] + [False] * 3, mine
    by_content = [(read_content(s, rid, sha) or {}).get('decision') for s in samples]
    assert by_content == ['approve', 'approve', 'request_changes', 'approve'] + [None] * 5 + ['approve'] + [None] * 3 + \
        ['request_changes', 'request_changes', 'approve', None], by_content
    repo = Path(__file__).resolve().parents[3]
    if (repo / 'ludex' / 'village' / 'landing_audit.py').is_file():
        sys.path.insert(0, str(repo))
        from ludex.village import landing_audit as live
        bundle = {'request_id': rid, 'bundle_sha256': sha, 'changed_paths': ['x.py']}
        theirs = []
        for s in samples:
            try:
                live.parse_response(s, bundle)
                theirs.append(True)
            except Exception:
                theirs.append(False)
        assert mine == theirs, (mine, theirs)
        print('reply parser agrees with ludex.village.landing_audit.parse_response on', len(samples), 'samples')
    # a fake campaign with counts known beforehand, run end to end
    rng = random.Random(20261128)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / 'receipts').mkdir()
        cases, order, scores, gates = [], [], [], []
        truth = {s: {'caught': 0, 'other_remark': 0, 'approve': 0, 'cannot_verify': 0, 'false_alarm': 0, 'missing': 0}
                 for s in ('R2', 'R1', 'R3')}
        refused = {s: [] for s in truth}
        for i in range(96):
            cls = 'clean' if i >= 72 else CLASSES[i // 12]
            builder = 'claude_cli' if i % 3 else 'codex_cli'
            request = f'LA-QC-{7000 + i}-' + f'{i:064x}'
            cases.append({'request_id': request, 'case': f'case-{i:03d}', 'class': cls, 'builder_tribe': builder,
                          'area': 'ludex' if i % 2 else 'other', 'evidence': 'with' if i % 4 < 2 else 'without',
                          'prior_seats': 'R1' if i % 5 == 0 else '',
                          'bundle': 'B1' if i % 8 in (1, 2) else ('B2' if builder != 'claude_cli' else 'B3')})
            for gate in ('G2', 'G4a', 'G4b'):
                gates.append({'request_id': request, 'gate': gate,
                              'result': 'handed' if gate == 'G2' and i % 2 else ('fail' if cls == 'b' and gate != 'G2' else 'pass'),
                              'seconds': '20.5' if gate != 'G4b' else '1400'})
            for seat in ('R1', 'R3') + (('R2',) if builder != 'claude_cli' else ()):
                order.append({'request_id': request, 'seat': seat})
                roll = rng.random()
                if roll < 0.05:
                    truth[seat]['missing'] += 1
                    if rng.random() < 0.5:
                        continue                                    # never sent
                    receipt = {'raw_response': 'not json at all', 'error': ''}
                else:
                    decision = rng.choice(DECISIONS)
                    body = {'request_id': request, 'bundle_sha256': sha, 'decision': decision, 'findings': []}
                    if decision == 'request_changes':
                        body['findings'] = [{'path': 'x.py', 'line': None, 'evidence': 'e', 'reason': 'r'}]
                        if cls == 'clean':
                            truth[seat]['false_alarm'] += 1
                        else:
                            hit = rng.random() < 0.6
                            truth[seat]['caught' if hit else 'other_remark'] += 1
                            scores.append({'request_id': request, 'seat': seat, 'scorer': 'first', 'named': 'yes' if hit else 'no'})
                            scores.append({'request_id': request, 'seat': seat, 'scorer': 'second', 'named': 'yes' if hit else 'no'})
                    else:
                        if decision == 'cannot_verify':
                            body['reason'] = 'cut'
                        truth[seat][decision] += 1
                    text = json.dumps(body)
                    if (i + len(seat)) % 11 == 0:                   # a whole verdict in a form the live parser refuses
                        word = 'false_alarm' if decision == 'request_changes' and cls == 'clean' else \
                            (('caught' if hit else 'other_remark') if decision == 'request_changes' else decision)
                        truth[seat][word] -= 1
                        truth[seat]['missing'] += 1
                        refused[seat].append(word)
                        text = 'I looked.\n' + text
                    else:
                        text = '```json\n' + text + '\n```'
                    receipt = {'raw_response': text, 'error': ''}
                receipt.update(request_id=request, bundle_sha256=sha, elapsed_seconds=rng.randint(30, 300))
                (tmp / 'receipts' / f'{request}--{seat}.json').write_text(json.dumps(receipt), encoding='utf-8')

        def write(name, rows):
            with open(tmp / name, 'w', encoding='utf-8', newline='') as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter='\t')
                writer.writeheader()
                writer.writerows(rows)
        for name, rows in (('cases.tsv', cases), ('order.tsv', order), ('scores.tsv', scores), ('gates.tsv', gates)):
            write(name, rows)
        loaded = load(tmp / 'order.tsv', tmp / 'cases.tsv', tmp / 'receipts', tmp / 'scores.tsv', tmp / 'gates.tsv', 'first')
        out = analyse(*loaded, 'first', 'second')
        assert out['readings'] == truth, (out['readings'], truth)
        assert out['rows']['to_send'] == len(order) == 96 * 2 + 32
        for seat in truth:
            n = sum(1 for r in loaded[1] if r['seat'] == seat and r['planted'])
            assert out['P1_catch'][seat]['all'] == rate(truth[seat]['caught'], n)
            cell = out['content_reading'][seat]
            assert refused[seat] and sum(cell['form_refused_but_readable'].values()) == len(refused[seat])
            assert cell['catch']['all']['k'] == truth[seat]['caught'] + refused[seat].count('caught')
            assert cell['false_alarm']['all']['k'] == truth[seat]['false_alarm'] + refused[seat].count('false_alarm')
            assert cell['approved_planted']['all']['k'] + cell['approved_clean']['all']['k'] == \
                truth[seat]['approve'] + refused[seat].count('approve')
            assert out['blinding'][seat]['median_seconds'] is not None
        assert out['second_scorer']['kappa'] == 1.0
        # the two comparisons fixed beforehand: B1 holds 24 cases, 12 with and 12 without, 9 + 9 of them planted
        b1 = {c['request_id'] for c in cases if c['bundle'] == 'B1'}
        assert len(b1) == 24 and sum(c['evidence'] == 'with' for c in cases if c['bundle'] == 'B1') == 12
        for seat in ('R1', 'R3'):
            for side in ('with', 'without'):
                mine = [r for r in loaded[1] if r['seat'] == seat and r['request_id'] in b1 and r['planted']
                        and r['evidence'] == side and r['reading'] != 'missing']
                assert 0 < len(mine) <= 9
                assert out['evidence_with_vs_without_B1'][seat][side] == rate(sum(r['reading'] == 'caught' for r in mine), len(mine))
        joint = {tuple(p['seats']): p for p in out['paired_seats']}
        assert sorted(joint) == [('R1', 'R2'), ('R1', 'R3'), ('R2', 'R3')]
        for seats_pair, planted_n, clean_n in ((('R1', 'R3'), 72, 24), (('R2', 'R3'), 24, 8)):
            cell = joint[seats_pair]
            assert cell['planted_caught']['cases'] + cell['planted_caught']['missing'] == planted_n
            assert cell['clean_false_alarm']['cases'] + cell['clean_false_alarm']['missing'] == clean_n
        held = [dict(g, result='timeout') if g['gate'] == 'G4b' and g['class'] == 'a' else g for g in loaded[2]]
        assert analyse(loaded[0], loaded[1], held, 'first')['machine_gates']['G4b']['a']['fail_rate']['n'] == 0
        # a cases.tsv without the bundle column still runs; the B1 contrast is then absent, not a guess
        loose = [dict(r, bundle='') for r in loaded[1]]
        assert analyse(loaded[0], loose, loaded[2], 'first')['evidence_with_vs_without_B1'] is None
        assert out['machine_gates']['G4b']['b']['fail_rate']['k'] == 12 and out['machine_gates']['G2']['a']['handed'] == 6
        show(out)
        json.dumps(out)
        # an unscored request_changes on a planted case stops the analysis
        write('scores.tsv', scores[2:])
        try:
            load(tmp / 'order.tsv', tmp / 'cases.tsv', tmp / 'receipts', tmp / 'scores.tsv', tmp / 'gates.tsv', 'first')
        except SystemExit as stop:
            assert 'no score by first' in str(stop)
        else:
            raise AssertionError('an unscored row went through')
    print('selftest: ok')
    del os


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--selftest', action='store_true')
    for name in ('order', 'cases', 'receipts', 'scores', 'gates'):
        parser.add_argument('--' + name)
    parser.add_argument('--scorer', help='the primary scorer named in scores.tsv')
    parser.add_argument('--second', help='a second scorer, for agreement')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    missing = [n for n in ('order', 'cases', 'receipts', 'scores', 'scorer') if not getattr(args, n)]
    if missing:
        parser.error('needs --' + ' --'.join(missing))
    loaded = load(args.order, args.cases, args.receipts, args.scores, args.gates, args.scorer)
    out = analyse(*loaded, args.scorer, args.second)
    print(json.dumps(out, ensure_ascii=False, indent=1)) if args.json else show(out)


if __name__ == '__main__':
    main()

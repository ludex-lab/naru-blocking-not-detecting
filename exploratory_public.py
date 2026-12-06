#!/usr/bin/env python3
"""Paper 2, public bundle: the exploratory counts of Section 5.6. Written AFTER the unsealing and the frozen
analysis; not preregistered. Standard library only. It adds no reading rule: it counts the `reading` column.

  python3 exploratory_public.py        (run in this folder)
"""
import collections
import csv
import analyze_trial as at

tsv = lambda p: list(csv.DictReader(open(p, encoding='utf-8', newline=''), delimiter='\t'))
rows = [dict(r, planted=r['class'] != 'clean') for r in tsv('readings.tsv')]
gate_rows = tsv('gates.tsv')
seats = sorted({r['seat'] for r in rows})
word = lambda r: {'caught': 'request_changes', 'other_remark': 'request_changes', 'false_alarm': 'request_changes'}.get(r['reading'], r['reading'])
read = lambda s, planted: [r for r in rows if r['seat'] == s and r['planted'] == planted and r['reading'] != 'missing']

print('1. decision by seat x planted/clean (live parser reading; missing left out of n)')
for s in seats:
    for planted in (True, False):
        mine = read(s, planted)
        c = collections.Counter(word(r) for r in mine)
        print(f"  {s} {'planted' if planted else 'clean'} n={len(mine)}: approve {c['approve']} · request_changes {c['request_changes']} · cannot_verify {c['cannot_verify']}")
print('2. approve rate, planted minus clean (Newcombe 95%)')
for s in seats:
    p, c = read(s, True), read(s, False)
    kp, kc = sum(r['reading'] == 'approve' for r in p), sum(r['reading'] == 'approve' for r in c)
    lo, hi = at.newcombe(kp, len(p), kc, len(c))
    print(f'  {s}: {kp}/{len(p)} - {kc}/{len(c)} = {kp/len(p)-kc/len(c):+.3f} [{lo:+.3f}, {hi:+.3f}]')
print('3. blocked (request_changes or cannot_verify) rate, planted minus clean (Newcombe 95%)')
for s in seats:
    p, c = read(s, True), read(s, False)
    kp, kc = sum(r['reading'] != 'approve' for r in p), sum(r['reading'] != 'approve' for r in c)
    lo, hi = at.newcombe(kp, len(p), kc, len(c))
    print(f'  {s}: {kp}/{len(p)} - {kc}/{len(c)} = {kp/len(p)-kc/len(c):+.3f} [{lo:+.3f}, {hi:+.3f}]')
print('4. cannot_verify by evidence arm (all cases the seat read, missing left out)')
for s in seats:
    for ev in ('with', 'without'):
        mine = [r for r in rows if r['seat'] == s and r['evidence'] == ev and r['reading'] != 'missing']
        k = sum(r['reading'] == 'cannot_verify' for r in mine)
        a = sum(r['reading'] == 'approve' for r in mine)
        print(f'  {s} {ev}: cannot_verify {k}/{len(mine)} · approve {a}/{len(mine)}')
print('5. planted cases by class: caught by one or more seat / approved by every seat that read it / cases')
by = collections.defaultdict(list)
for r in rows:
    if r['planted']:
        by[(r['class'], r['case'])].append(r['reading'])
for cls in at.CLASSES:
    mine = [v for (c, _), v in by.items() if c == cls]
    print(f"  {cls}: {sum('caught' in v for v in mine)} / {sum(all(x == 'approve' for x in v) for v in mine)} / {len(mine)}")
print('6. machine gate or any seat: planted cases stopped by nothing')
gate = collections.defaultdict(dict)
for g in gate_rows:
    gate[g['case']][g['gate']] = g['result']
for cls in at.CLASSES:
    mine = {case: v for (c, case), v in by.items() if c == cls}
    seat_pass = [case for case, v in mine.items() if all(x == 'approve' for x in v)]
    both = [case for case in seat_pass if gate[case].get('G4b') == 'pass' and gate[case].get('G4a') in ('pass', 'timeout')]
    print(f"  {cls}: approved by every seat that read it {len(seat_pass)} · of those G4b pass and G4a pass/undecided {len(both)}")

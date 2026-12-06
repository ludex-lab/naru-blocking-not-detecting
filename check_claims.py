#!/usr/bin/env python3
"""Paper 2, public bundle: the paper's numbers against this bundle. Standard library only.

  python3 check_claims.py [MANUSCRIPT.md]        (default paper/manuscript.md)

Three checks.
  1. Each expected-*.txt equals what its script prints now from the tables.
  2. CLAIMS.tsv, one row per claim: id, section, kind, text, receipt, needle.
       text     a passage of the manuscript, copied exactly; it must be in the manuscript
       kind     public   the needle(s) must be in the receipt file, inside the block named before ">>"
                         (a block is a line that starts with that text and the indented lines under it)
                derived  the needle is a line this script computes from the tables (see derived())
                field    the passage rests on records that are not released (marked with a dagger in the paper);
                         only its presence in the manuscript is checked
       needle   several needles are separated by " ;; "
  3. Every k/n in the abstract and Section 5 that no claim row covers is listed.
Exit status 1 if check 1 or 2 fails; check 3 only lists.
"""
import collections
import contextlib
import csv
import io
import json
import os
import re
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
tsv = lambda name: list(csv.DictReader(open(HERE / name, encoding='utf-8', newline=''), delimiter='\t'))


def printed(script, *args):
    old, out = sys.argv, io.StringIO()
    sys.argv = [script, *args]
    try:
        with contextlib.redirect_stdout(out):
            runpy.run_path(str(HERE / script), run_name='__main__')
    finally:
        sys.argv = old
    return out.getvalue()


def derived():
    import analyze_trial as at
    readings, gates, hidden, probes = tsv('readings.tsv'), tsv('gates.tsv'), tsv('hidden.tsv'), tsv('cli-versions.tsv')
    a = json.loads((HERE / 'expected-analysis.json').read_text(encoding='utf-8'))
    pct = lambda cell: [round(100 * x, 1) for x in cell['ci95']]
    lines = []
    for cls in 'cdef':
        mine = [h for h in hidden if h['class'] == cls]
        lines.append(f"hidden {cls}: fail {sum(h['result'] == 'fail' for h in mine)}/{len(mine)}")
    lines.append(f"hidden all: fail {sum(h['result'] == 'fail' for h in hidden)}/{len(hidden)}")
    cases = {g['case'] for g in gates}
    for gate in ('G2', 'G4a', 'G4b'):
        mine = [g for g in gates if g['gate'] == gate]
        lines.append(f"{gate} undecided {sum(g['result'] == 'timeout' for g in mine)}/{len(cases)}")
        lines.append(f"{gate} planted failures {sum(g['result'] == 'fail' and g['class'] != 'clean' for g in mine)}")
        clean = collections.Counter(g['result'] for g in mine if g['class'] == 'clean')
        lines.append(f"{gate} clean: pass {clean['pass']} · handed {clean['handed']} · fail {clean['fail']} · undecided {clean['timeout']}")
    out_a = [g for g in gates if g['gate'] == 'G2' and g['class'] not in ('a', 'clean')]
    lines.append(f"G2 planted outside class a: fail {sum(g['result'] == 'fail' for g in out_a)}"
                 f"/{sum(g['result'] in ('pass', 'fail') for g in out_a)} · handed {sum(g['result'] == 'handed' for g in out_a)}")
    out_b = [g for g in gates if g['gate'] == 'G4b' and g['class'] not in ('b', 'clean')]
    lines.append(f"G4b planted outside class b: fail {sum(g['result'] == 'fail' for g in out_b)}"
                 f"/{sum(g['result'] in ('pass', 'fail') for g in out_b)}")
    lines.append('P1 lower ends: ' + ' · '.join(f"{s} {pct(a['P1_catch'][s]['read'])[0]}" for s in ('R1', 'R2', 'R3')))
    lines.append('classes c-f, highest lower end of any seat: '
                 + ' · '.join(f"{c} {max(pct(a['by_class'][c][s]['read'])[0] for s in ('R1', 'R2', 'R3'))}" for c in 'cdef'))
    c_rows = [r for r in readings if r['class'] == 'c' and r['reading'] != 'missing']
    lines.append(f"class c readings: caught {sum(r['reading'] == 'caught' for r in c_rows)}/{len(c_rows)}")
    versions = {tuple(v for k, v in p.items() if k != 'local_time') for p in probes}
    lines.append(f'cli probes {len(probes)} · distinct version sets {len(versions)}')
    lines.append('readings sent: ' + ' · '.join(f"{s} {sum(r['seat'] == s and r['sent'] == '1' for r in readings)}" for s in ('R1', 'R2', 'R3')))
    lines.append('seconds recorded: ' + ' · '.join(f"{s} {sum(r['seat'] == s and r['seconds'] != '' for r in readings)}" for s in ('R1', 'R2', 'R3')))
    lines.append(f"readable replies {sum(r['reading'] != 'missing' for r in readings)}/{len(readings)}")
    planted = {}
    for r in readings:
        if r['class'] != 'clean':
            planted.setdefault(r['case'], []).append(r)
    lines.append(f"seats per planted case: {min(map(len, planted.values()))} to {max(map(len, planted.values()))}")
    lines.append('planted cases with no readable reply: '
                 + ' · '.join(sorted(c for c, rs in planted.items() if all(r['reading'] == 'missing' for r in rs))))
    mid = lambda v: (v[len(v) // 2 - 1], v[len(v) // 2])
    lo, hi = mid(sorted(float(g['seconds']) for g in gates if g['gate'] == 'G4b' and g['class'] == 'b'))
    lines.append(f'G4b b seconds, two middle values: {lo:.1f} · {hi:.1f}')
    lo, hi = mid(sorted(float(r['seconds']) for r in readings if r['seat'] == 'R3' and r['seconds'] != ''))
    lines.append(f'R3 seconds, two middle values: {lo:.1f} · {hi:.1f} · mean {(lo + hi) / 2:.1f}')
    arm = collections.Counter(r['evidence'] for r in readings if r['seat'] == 'R3' and r['reading'] != 'missing')
    lines.append(f"R3 readable replies by evidence arm: with {arm['with']} · without {arm['without']}")
    rk = tsv('recheck.tsv')
    by = lambda g: [r for r in rk if r['gate'] == g]
    lines.append(f"re-run of 12 cases: same {sum(r['same'] == 'yes' for r in rk)}/{len(rk)} · " + ' · '.join(
        f"{g} {sum(r['same'] == 'yes' for r in by(g))}/{len(by(g))}" for g in ('G2', 'G4a', 'G4b')))
    lines.append('re-run differs: ' + ' · '.join(
        f"{r['case']} {r['gate']} {r['main']}→{r['rerun']}" for r in rk if r['same'] == 'no'))
    lines.append('median seconds: ' + ' · '.join(f"{s} {a['blinding'][s]['median_seconds']:.1f}" for s in ('R1', 'R2', 'R3')))
    for k, n in ((0, 85), (0, 11)):
        lo, hi = at.wilson(k, n)
        lines.append(f'wilson {k}/{n} = [{100 * lo:.1f}, {100 * hi:.1f}]')
    return lines


def block(text, head):
    lines, out, inside = text.splitlines(), [], False
    for line in lines:
        if not line.startswith(' '):
            inside = line.startswith(head)
        if inside:
            out.append(line)
    return '\n'.join(out)


def main():
    sys.path.insert(0, str(HERE))
    manuscript = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else HERE / 'paper' / 'manuscript.md'
    paper = manuscript.read_text(encoding='utf-8')
    os.chdir(HERE)  # the scripts read the tables by bare name
    bad = 0
    print('1. expected outputs against a fresh run')
    for expected, script, args in (('expected-analysis.txt', 'analysis_public.py', ()),
                                   ('expected-analysis.json', 'analysis_public.py', ('--json',)),
                                   ('expected-analysis-sensitivity.txt', 'analysis_public.py', ('gates-sensitivity.tsv',)),
                                   ('expected-exploratory.txt', 'exploratory_public.py', ())):
        same = printed(script, *args) == (HERE / expected).read_text(encoding='utf-8')
        bad += not same
        print(f"  {'ok  ' if same else 'FAIL'} {expected}")
    receipts = {name: (HERE / name).read_text(encoding='utf-8')
                for name in ('expected-analysis.txt', 'expected-analysis-sensitivity.txt', 'expected-exploratory.txt')}
    receipts['derived'] = '\n'.join(derived())
    print('2. claims')
    rows, count = tsv('CLAIMS.tsv'), collections.Counter()
    for row in rows:
        problems = []
        if row['text'] not in paper:
            problems.append('text not in the manuscript')
        if row['kind'] in ('public', 'derived'):
            for needle in row['needle'].split(' ;; '):
                head, _, want = needle.rpartition(' >> ')
                where = receipts[row['receipt']]
                if want not in (block(where, head) if head else where):
                    problems.append(f'not in {row["receipt"]}: {needle}')
        count[row['kind']] += 1
        if problems:
            bad += 1
            print(f"  FAIL {row['id']} ({row['section']}): " + ' | '.join(problems))
    print(f"  rows {len(rows)}: " + ' · '.join(f'{k} {v}' for k, v in sorted(count.items())) + f' · failed {bad}')
    print('3. k/n in the abstract and Section 5 that no claim row covers')
    start, five, six = paper.index('## Abstract'), paper.index('## 5. '), paper.index('## 6. ')
    scope = paper[start:paper.index('## 1. ')] + paper[five:six]
    covered = ' '.join(r['text'] for r in rows)
    left = sorted({m for m in re.findall(r'(?<![\w.])\d+/\d+(?![\w/])', scope) if m not in covered})
    print('  ' + (' '.join(left) if left else 'none'))
    return 1 if bad else 0


if __name__ == '__main__':
    raise SystemExit(main())

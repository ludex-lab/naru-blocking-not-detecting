#!/usr/bin/env python3
"""Paper 2, public bundle: every number of Section 5 from readings.tsv and gates.tsv. Standard library only.

  python3 analysis_public.py [--json] [gates-sensitivity.tsv]
      run in this folder. analyze_trial.py is the frozen analysis; only names in its docstring, one comment and
      its self-test were replaced (README). With gates-sensitivity.tsv the sensitivity run (specified after the freeze, before the unsealing) is printed instead:
      one G4b row (a test with a hard-coded date) is set aside.
"""
import csv
import json
import sys
import analyze_trial as at

tsv = lambda p: list(csv.DictReader(open(p, encoding='utf-8', newline=''), delimiter='\t'))
rows, cases = [], {}
for r in tsv('readings.tsv'):
    marks = {k: r[k] == 'yes' for k in ('primary', 'second') if r[k]}
    row = {'request_id': r['case'], 'seat': r['seat'], 'class': r['class'], 'planted': r['class'] != 'clean', 'builder_tribe': r['builder_lineage'],
           'area': r['area'], 'evidence': r['evidence'], 'bundle': r['bundle'], 'seen_before': r['seen_before'] == '1', 'sent': r['sent'] == '1',
           'reading': r['reading'], 'content': r['content'], 'seconds': float(r['seconds']) if r['seconds'] else None, 'noticed': int(r['noticed'])}
    if marks:
        row['marks'] = marks
    rows.append(row)
gate_rows = [dict(g, request_id=g['case']) for g in tsv(next((x for x in sys.argv[1:] if x.endswith('.tsv')), 'gates.tsv'))]
for g in gate_rows:
    cases[g['case']] = {'class': g['class']}
out = at.analyse(cases, rows, gate_rows, 'primary', 'second')
print(json.dumps(out, ensure_ascii=False, indent=1)) if '--json' in sys.argv else at.show(out)

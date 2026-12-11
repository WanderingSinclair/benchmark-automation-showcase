"""Run only local tests, saved-trace replay, and offline SDK evaluations."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true',required=True)
    p.parse_args()
    if sys.version_info<(3,12):
        raise SystemExit('Python 3.12 or later is required; use the documented virtual environment.')
    logs=ROOT/'verification_logs'; logs.mkdir(exist_ok=True)
    commands=[
      ('tool_unit_tests',['-m','unittest','discover','-s','tool_simulation','-p','test_*.py','-v']),
      ('feedback_unit_tests',['-m','unittest','discover','-s','feedback_pipeline','-p','test_*.py','-v']),
      ('recorded_trace_replay',['tool_simulation/audit_live_tool_run.py','evidence/tool_live']),
      ('offline_tools',['tool_simulation/run_tool_simulation.py','offline']),
      ('offline_feedback',['feedback_pipeline/run_feedback_pipeline.py','offline'])]
    results=[]
    for name,args in commands:
        proc=subprocess.run([sys.executable,*args],cwd=ROOT,text=True,capture_output=True,timeout=300)
        (logs/f'{name}.log').write_text(proc.stdout+'\n'+proc.stderr)
        results.append({'check':name,'passed':proc.returncode==0})
        print(f'{name}: '+('PASS' if proc.returncode==0 else 'FAIL'),flush=True)
        if proc.returncode:
            print(proc.stdout[-3000:]+proc.stderr[-3000:])
            break
    report={'new_model_requests':0,'checks':results,'all_passed':len(results)==len(commands) and all(r['passed'] for r in results)}
    (logs/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    raise SystemExit(0 if report['all_passed'] else 1)

if __name__=='__main__': main()

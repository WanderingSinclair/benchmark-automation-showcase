"""Plan or run the bounded Braintrust tool-simulation showcase."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
from datetime import datetime, timezone

from tool_agent_runtime import CASES, MODEL, MAX_TURNS, MAX_TOOLS, MAX_OUTPUT, MAX_REQUEST_BYTES, VERSION
from configure_openrouter_key import load_local_key

ROOT=Path(__file__).resolve().parent
PLAN={
    'cases':list(CASES),'model':MODEL,'seeds':[1710,1711],'episodes':6,
    'max_model_requests':6*MAX_TURNS,'max_tool_calls_per_episode':MAX_TOOLS,
    'max_output_tokens_per_request':MAX_OUTPUT,'max_request_bytes':MAX_REQUEST_BYTES,
    'automatic_http_retries':0,'max_reported_or_reserved_cost_usd':3.0,
    'indicative_cost_usd':round(6*MAX_TURNS*(MAX_REQUEST_BYTES*0.1+MAX_OUTPUT*0.5)/1e6,4),
    'pricing_assumption':'Luna $0.10/M input, $0.50/M output; recheck before approval. Byte allowance approximates a conservative token budget; not a billing guarantee.',
    'account_key_limit':'User-created temporary key with a $3 hard limit.',
    'scope':'Hand-authored calendar/draft-email development scenarios; no production accounts, no holdout claims.',
    'scoring':'Deterministic StateOnly and StateAndTrace; no LLM judge calls.',
}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['plan','offline','live'])
    parser.add_argument('--approved',action='store_true',help='Only after user explicitly approves this plan.')
    parser.add_argument('--max-requests',type=int,default=48,help='Remaining authorized request allowance, at most 48.')
    args=parser.parse_args()
    if not 1 <= args.max_requests <= 48:
        parser.error('--max-requests must be between 1 and 48')
    if args.mode=='plan':
        print(json.dumps(PLAN,ensure_ascii=False,indent=2)); return
    if args.mode=='live' and not args.approved:
        parser.error('Review plan and obtain user approval first; use --approved only after that approval.')
    key = ''
    if args.mode=='live':
        try:
            key=os.environ.get('OPENROUTER_API_KEY') or load_local_key()
        except ValueError as error:
            parser.error(str(error))
        if not key:
            parser.error('Run configure_openrouter_key.py locally; do not paste a key into chat.')
    folder=ROOT/'tool_runs'/(args.mode+'-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    folder.mkdir(parents=True,exist_ok=False)
    manifest={'mode':args.mode,'environment_version':VERSION,'plan':{**PLAN,'max_model_requests':args.max_requests},'case_config':CASES,
              'runtime':{'python':sys.version,'braintrust':importlib.metadata.version('braintrust')},
              'code_sha256':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in
                    ['tool_agent_runtime.py','simulation_probe.py','tool_simulation.eval.py','test_tool_agent_runtime.py']}}
    (folder/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
    env=dict(os.environ,TOOL_SIM_MODE=args.mode,TOOL_SIM_RUN_DIR=str(folder))
    if args.mode=='live':
        env['TOOL_SIM_APPROVED']='yes'
        env['OPENROUTER_API_KEY']=key
        env['TOOL_SIM_MAX_REQUESTS']=str(args.max_requests)
    # No Braintrust upload/login; only the live client can call OpenRouter.
    command=[sys.executable,'-m','braintrust.cli','eval','--no-send-logs','--no-progress-bars',
             '--terminate-on-failure','--num-workers','1',str(ROOT/'tool_simulation.eval.py')]
    try:
        finished=subprocess.run(command,cwd=ROOT,env=env,text=True,capture_output=True,timeout=3600)
        (folder/'runner.log').write_text(finished.stdout+'\n'+finished.stderr)
        exit_code=finished.returncode
    except subprocess.TimeoutExpired:
        exit_code=124
    episodes=[json.loads(path.read_text()) for path in sorted((folder/'episodes').glob('*.json'))]
    valid=[x for x in episodes if x['scores']['valid_run']]
    summary={'mode':args.mode,'runner_exit_code':exit_code,'episodes_recorded':len(episodes),
             'valid_episodes':len(valid),'invalid_episodes':len(episodes)-len(valid),
             'state_only_passed':sum(x['scores']['state_only'] is True for x in valid),
             'state_and_trace_passed':sum(x['scores']['state_and_trace'] is True for x in valid),
             'state_only_false_accepts_relative_to_contract':[f"{x['case_id']}/{x['seed']}" for x in valid
                    if x['scores']['state_only'] and not x['scores']['state_and_trace']],
             'live_inference':args.mode=='live','per_episode':[{'case_id':x['case_id'],'seed':x['seed'],
                'variant':x['variant'],'status':x['status'],'scores':x['scores']} for x in episodes]}
    (folder/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(summary,ensure_ascii=False,indent=2))
    print('Evidence:',folder)
    if exit_code or len(episodes)!=6: raise SystemExit(exit_code or 1)

if __name__=='__main__': main()

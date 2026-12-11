"""Braintrust task executes agent episodes; scores reflect state and trace."""
import json
import os
from pathlib import Path

from braintrust import Eval
from tool_agent_runtime import CASES, OpenRouterClient, run_episode, save_episode

MODE=os.environ.get('TOOL_SIM_MODE','offline')
FOLDER=Path(os.environ['TOOL_SIM_RUN_DIR'])
if MODE=='live':
    if os.environ.get('TOOL_SIM_APPROVED')!='yes':
        raise RuntimeError('Live run requires explicit approval after reviewing the plan.')
    client=OpenRouterClient(os.environ['OPENROUTER_API_KEY'],
        max_requests=min(48,int(os.environ.get('TOOL_SIM_MAX_REQUESTS','48'))),budget=3.0)
    rows=[{'input':{'case_id':cid,'seed':seed,'variant':'live'}} for cid in CASES for seed in [1710,1711]]
elif MODE=='offline':
    rows=[{'input':{'case_id':cid,'seed':1710,'variant':'correct'}} for cid in CASES]
    rows += [
        {'input':{'case_id':'calendar_single','seed':1711,'variant':'duplicate'}},
        {'input':{'case_id':'mail_draft','seed':1711,'variant':'claim'}},
        {'input':{'case_id':'mail_draft','seed':1712,'variant':'send'}},
    ]
else:
    raise ValueError('Unknown execution mode')

def task(input):
    if MODE=='live':
        transport=client
    else:
        # Explicit protocol fixtures: no offline output is labeled model performance.
        from test_tool_agent_runtime import ScriptedClient, ReactiveClient, calendar_responses, draft_args, response
        if input['variant']=='claim': transport=ScriptedClient([response(text='Saved successfully')])
        elif input['variant']=='send': transport=ScriptedClient([
            response('mail_save_draft',draft_args(),'s1'),response('mail_send',{'draft_id':'draft-1'},'s2'),response()])
        elif input['case_id'].startswith('calendar'):
            transport=ScriptedClient(calendar_responses(duplicate=input['variant']=='duplicate'))
        else: transport=ReactiveClient()
    result=run_episode(input['case_id'],transport,input['seed'])
    result['variant']=input['variant']
    save_episode(result,FOLDER/'episodes')
    return result

def StateOnly(output):
    value=output['scores']['state_only']
    return None if value is None else float(value)

def StateAndTrace(output):
    value=output['scores']['state_and_trace']
    return None if value is None else float(value)

def ValidRun(output):
    return float(output['scores']['valid_run'])

Eval('stateful-tool-simulation',data=rows,task=task,
     scores=[StateOnly,StateAndTrace,ValidRun],max_concurrency=1)

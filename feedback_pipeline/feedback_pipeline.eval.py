"""Braintrust runs the compiled machine-generated case in two reset environments."""
import os
from pathlib import Path
from braintrust import Eval
from feedback_contract import read,digest,write
from appointment_environment import run_episode
from pipeline_transport import OpenRouter

FOLDER=Path(os.environ['FEEDBACK_PIPELINE_RUN'])
MODE=os.environ.get('FEEDBACK_PIPELINE_MODE','offline')
compiled=read(FOLDER/'compiled_case.json')
frozen=read(FOLDER/'freeze.json')
if digest(compiled)!=frozen['compiled_sha256']: raise ValueError('Compiled case changed after freezing')
if MODE=='live':
    if os.environ.get('FEEDBACK_PIPELINE_APPROVED')!='yes': raise RuntimeError('Live call requires user approval')
    generation=read(FOLDER/'generation_accounting.json')
    client=OpenRouter(os.environ['OPENROUTER_API_KEY'],max_requests=17-generation['requests'],
                      budget=0.50-max(generation['reported_cost'],generation['reserved_cost']))

def task(input):
    if digest(read(FOLDER/'compiled_case.json'))!=frozen['compiled_sha256']:
        raise ValueError('Frozen config changed during execution')
    if MODE=='live': transport=client
    else:
        from test_feedback_pipeline import ReactiveClient
        transport=ReactiveClient(compiled)
    episode=run_episode(compiled,input['scenario'],transport)
    write(FOLDER/'episodes'/f"{input['scenario']}.json",episode)
    if MODE=='live':
        write(FOLDER/'agent_accounting.json',{'requests':client.requests,'reported_cost':client.reported_cost,
                                             'reserved_cost':client.reserved,'errors':client.errors})
    return episode

def TaskCompleted(output):
    score=output['scores']['task_completed']; return None if score is None else float(score)
def RegressionPass(output):
    score=output['scores']['regression_pass']; return None if score is None else float(score)
def ValidRun(output): return float(output['scores']['valid_run'])

Eval('feedback-to-executable-mail',data=[{'input':{'scenario':s}} for s in ['normal','write_unavailable']],
     task=task,scores=[TaskCompleted,RegressionPass,ValidRun],max_concurrency=1)

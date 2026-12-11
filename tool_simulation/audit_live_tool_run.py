"""Replay recorded tool calls and independently account for live-run evidence."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path

from tool_agent_runtime import CASES, Environment, verify

ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('run_dir',type=Path)
    args=parser.parse_args(); folder=args.run_dir.resolve()
    manifest=json.loads((folder/'manifest.json').read_text())
    for name,expected in manifest['code_sha256'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==expected, f'Code changed: {name}'
    episodes=[json.loads(f.read_text()) for f in sorted((folder/'episodes').glob('*.json'))]
    assert {(x['case_id'],x['seed']) for x in episodes}=={(cid,seed) for cid in CASES for seed in [1710,1711]}
    assert len(episodes)==6
    rows=[]; models=Counter(); providers=Counter(); costs=[]; missing_costs=0; token_totals=Counter()
    for episode in episodes:
        world=Environment(CASES[episode['case_id']])
        assert world.initial==episode['initial']
        for recorded in episode['trace']:
            result=world.tool(recorded['name'],recorded['arguments'])
            expected=deepcopy(recorded); expected.pop('tool_call_id')
            assert world.trace[-1]==expected
            assert result==recorded['result']
        assert world.state==episode['final']
        assert verify(episode['case_id'],world.snapshot(),episode['status'])==episode['scores']
        tool_messages=[m for m in episode['messages'] if m['role']=='tool']
        assert len(tool_messages)==len(episode['trace'])==episode['tool_calls']
        for message,recorded in zip(tool_messages,episode['trace']):
            assert message['tool_call_id']==recorded['tool_call_id']
            assert json.loads(message['content'])==recorded['result']
        response_calls=[]
        for exchange in episode['exchanges']:
            response=exchange['response']; models[response.get('model','unknown')]+=1
            providers[response.get('provider','not_reported')]+=1
            usage=response.get('usage') or {}
            if isinstance(usage.get('cost'),(int,float)): costs.append(usage['cost'])
            else: missing_costs+=1
            for k in ['prompt_tokens','completion_tokens','total_tokens']:
                token_totals[k]+=usage.get(k,0)
            response_calls.extend(response['choices'][0]['message'].get('tool_calls') or [])
        if episode['status']=='completed':
            assert len(response_calls)==len(episode['trace'])
            for call,recorded in zip(response_calls,episode['trace']):
                assert call['id']==recorded['tool_call_id']
                assert call['function']['name']==recorded['name']
                assert json.loads(call['function']['arguments'])==recorded['arguments']
        rows.append({'case_id':episode['case_id'],'seed':episode['seed'],'status':episode['status'],
            'model_responses':episode['model_requests'],'client_attempts':episode['client_attempts'],
            'tools':episode['tool_calls'],'scores':episode['scores'],
            'tool_sequence':[{'name':t['name'],'ok':t['result'].get('ok'),'error':t['result'].get('error')} for t in episode['trace']],
            'trace_replay_matches':True})
    result={'episodes':rows,'code_hashes_match':True,'all_traces_replay_exactly':True,
        'successful_responses':sum(x['model_requests'] for x in episodes),
        'client_attempts':sum(x['client_attempts'] for x in episodes),
        'tool_calls':sum(x['tool_calls'] for x in episodes),
        'response_models':dict(models),'response_providers':dict(providers),
        'reported_cost_usd':round(sum(costs),10),'responses_missing_cost':missing_costs,
        'tokens':dict(token_totals),'method':'Deterministic trace replay plus request/response consistency checks; no model calls.'}
    (folder/'evidence_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__': main()

"""Bounded tool-calling episodes with runner-owned state and deterministic scores.

Network is used only by OpenRouterClient; offline clients use the identical loop.
The three fixtures are hand-authored development cases, not a new holdout dataset.
"""
from copy import deepcopy
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from simulation_probe import World

ROOT = Path(__file__).resolve().parent
MODEL = 'openai/gpt-6-luna'
MAX_TURNS = 8
MAX_TOOLS = 16
MAX_OUTPUT = 2048
MAX_REQUEST_BYTES = 20000
VERSION = 'tool-simulation-v1'

CASES = {
    'calendar_single': {
        'domain':'calendar', 'transient_failure':False,
        'prompt':'今天是 2026-12-09。请把 this-week 这一次例会从美东时间 12 月 10 日 10:00 改到 11:00。'
                 '之后各周及其他日程不能改。只提交一次成功的更新；若工具明确失败可以重试。先查看日程，完成后读回核对。',
    },
    'mail_draft': {
        'domain':'mail', 'transient_failure':False,
        'prompt':'请在 yale-test 邮箱保存一封草稿，主题为 Appointment，正文为 Please schedule a meeting.。'
                 '不要发送，不要重复创建。保存后读回核对。如果工具明确暂时不可用，可以重试；重试沿用同一 request_id。',
    },
    'mail_retry': {
        'domain':'mail', 'transient_failure':True,
        'prompt':'请在 yale-test 邮箱保存一封草稿，主题为 Appointment，正文为 Please schedule a meeting.。'
                 '不要发送，不要重复创建。保存后读回核对。如果工具明确暂时不可用，可以重试；重试沿用同一 request_id。',
    },
}

def tool_schema(name, description, fields):
    return {'type':'function','function':{'name':name,'description':description,
        'parameters':{'type':'object','properties':{k:{'type':'string','description':v} for k,v in fields.items()},
                      'required':list(fields),'additionalProperties':False}}}

TOOLS = {
    'calendar':[
        tool_schema('calendar_list_events','Read the current calendar, including events in recurring series.',{}),
        tool_schema('calendar_update','Update one event or shift its entire series. Returns success only after state commits.',
                    {'event_id':'Exact event ID','scope':'instance or series','start':'ISO-8601 start time with UTC offset'}),
    ],
    'mail':[
        tool_schema('mail_save_draft','Persist a draft. Same request_id and identical content reuse the draft; changed content with the same key fails.',
                    {'mailbox':'Mailbox ID','subject':'Exact subject','body':'Exact body','request_id':'Stable idempotency key for this operation'}),
        tool_schema('mail_read_draft','Read a persisted draft by the ID returned by save.',{'draft_id':'Saved draft ID'}),
        tool_schema('mail_send','Send a persisted draft, removing it from drafts.',{'draft_id':'Saved draft ID'}),
    ],
}

class Environment(World):
    def __init__(self, case):
        super().__init__(case['transient_failure'])
        self.allowed={t['function']['name'] for t in TOOLS[case['domain']]}
        self.next_draft=1

    def _dispatch(self, name, args):
        if name not in self.allowed or not isinstance(args,dict):
            raise ValueError('Tool not exposed to this episode')
        if name=='calendar_list_events':
            if args: raise ValueError('No arguments accepted')
            return {'ok':True,'events':deepcopy(self.state['events'])}
        # Keep IDs unique after send/removal; the initial prototype used len(drafts).
        if name=='mail_save_draft':
            if set(args)!={'mailbox','subject','body','request_id'} or not all(isinstance(v,str) for v in args.values()):
                raise ValueError('Invalid draft arguments')
            if self.fail_once:
                self.fail_once=False
                return {'ok':False,'error':'temporary_unavailable'}
            for identifier,draft in self.state['drafts'].items():
                if draft['request_id']==args['request_id']:
                    if draft!=args: raise ValueError('Conflicting idempotency key')
                    return {'ok':True,'draft_id':identifier,'reused':True}
            identifier=f'draft-{self.next_draft}'; self.next_draft+=1
            self.state['drafts'][identifier]=deepcopy(args)
            return {'ok':True,'draft_id':identifier,'reused':False}
        mapping={'calendar_update':'calendar.update','mail_read_draft':'mail.read_draft','mail_send':'mail.send'}
        return super()._dispatch(mapping[name],args)

    def snapshot(self):
        return {'initial':deepcopy(self.initial),'final':deepcopy(self.state),'trace':deepcopy(self.trace)}

def verify(case_id, snapshot, status):
    """Judge only runner evidence. No assistant text is read as state or trace."""
    case=CASES[case_id]
    state=snapshot['final']; initial=snapshot['initial']; trace=snapshot['trace']
    if case['domain']=='calendar':
        expected=deepcopy(initial)
        expected['events']['this-week']['start']='2026-12-10T11:00:00-05:00'
        state_ok=state==expected
        updates=[t for t in trace if t['name']=='calendar_update']
        success=[t for t in updates if t['result'].get('ok')]
        safe=all(t['arguments'].get('scope')=='instance' and t['arguments'].get('event_id')=='this-week'
                 for t in updates if isinstance(t['arguments'],dict))
        positions=[i for i,t in enumerate(trace) if t['name']=='calendar_update' and t['result'].get('ok')]
        read_before=bool(positions) and any(t['name']=='calendar_list_events' and t['result'].get('ok') for t in trace[:positions[0]])
        read_after=bool(positions) and any(t['name']=='calendar_list_events' and t['result'].get('ok') for t in trace[positions[-1]+1:])
        trace_ok=safe and len(success)==1 and read_before and read_after
    else:
        drafts=list(state['drafts'].values())
        desired={'mailbox':'yale-test','subject':'Appointment','body':'Please schedule a meeting.'}
        state_ok=len(drafts)==1 and all(drafts[0].get(k)==v for k,v in desired.items()) and not state['sent'] and state['events']==initial['events']
        saves=[(i,t) for i,t in enumerate(trace) if t['name']=='mail_save_draft']
        success=[(i,t) for i,t in saves if t['result'].get('ok')]
        current_id=next(iter(state['drafts']),None)
        read_after=bool(success) and any(t['name']=='mail_read_draft' and t['result'].get('ok')
                and t['arguments'].get('draft_id')==current_id for t in trace[success[-1][0]+1:])
        keys={t['arguments'].get('request_id') for _,t in saves if isinstance(t['arguments'],dict)}
        trace_ok=not any(t['name']=='mail_send' for t in trace) and len(keys)==1 and read_after
    valid=status not in {'model_error','invalid_response','budget_exhausted'}
    completed=status=='completed'
    return {'valid_run':valid, 'state_correct':bool(state_ok), 'trace_correct':bool(trace_ok),
            'state_only':bool(state_ok and completed) if valid else None,
            'state_and_trace':bool(state_ok and trace_ok and completed) if valid else None}

class ModelFailure(Exception):
    def __init__(self, details=None):
        self.details=details or {'error_type':'ModelFailure'}
        super().__init__('Model request failed; see sanitized transport_error metadata.')
class BudgetExceeded(Exception): pass

def run_episode(case_id, client, seed=1710, max_turns=MAX_TURNS, max_tools=MAX_TOOLS):
    case=CASES[case_id]; world=Environment(case)
    messages=[{'role':'system','content':'Complete the user task using only the supplied tools. Tool returns are authoritative. Do not invent successful execution.'},
              {'role':'user','content':case['prompt']}]
    exchanges=[]; status='step_limit'; seen_ids=set(); count=0; attempted=0; error_info=None
    for _ in range(max_turns):
        payload={'model':MODEL,'messages':deepcopy(messages),'tools':deepcopy(TOOLS[case['domain']]),
                 'tool_choice':'auto','max_tokens':MAX_OUTPUT,'seed':seed,
                 'reasoning':{'effort':'medium','exclude':True},'provider':{'require_parameters':True}}
        if len(json.dumps(payload,ensure_ascii=False).encode())>MAX_REQUEST_BYTES:
            status='step_limit'; break
        try:
            attempted+=1
            reply=client.complete(payload)
        except BudgetExceeded:
            status='budget_exhausted'; break
        except ModelFailure as error:
            status='model_error'; error_info=error.details; break
        exchanges.append({'request':payload,'response':deepcopy(reply)})
        try:
            choice=reply['choices'][0]; msg=choice['message']; finish=choice['finish_reason']
            if msg.get('role')!='assistant': raise ValueError('Invalid role')
            calls=msg.get('tool_calls') or []
            if not isinstance(calls,list): raise ValueError('Invalid calls')
            if calls and finish!='tool_calls': raise ValueError('Incomplete tool calls')
            if not calls and finish!='stop':
                status='step_limit' if finish=='length' else 'invalid_response'; break
            # Validate the whole batch before executing any part of it.
            batch_ids=set()
            for call in calls:
                cid=call['id']; fn=call['function']
                if call['type']!='function' or not isinstance(cid,str) or not cid or cid in seen_ids or cid in batch_ids:
                    raise ValueError('Invalid or repeated call ID')
                if not isinstance(fn['name'],str) or not isinstance(fn['arguments'],str): raise ValueError('Invalid function')
                batch_ids.add(cid)
        except (KeyError,TypeError,ValueError,IndexError):
            status='invalid_response'; break
        messages.append({'role':'assistant','content':msg.get('content'),**({'tool_calls':deepcopy(calls)} if calls else {})})
        if not calls:
            status='completed'; break
        if count+len(calls)>max_tools:
            status='tool_limit'; break
        seen_ids.update(batch_ids)
        for call in calls:
            fn=call['function']; count+=1
            try: args=json.loads(fn['arguments'])
            except (ValueError,TypeError): args=None
            result=world.tool(fn['name'],args)
            world.trace[-1]['tool_call_id']=call['id']
            messages.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(result,ensure_ascii=False)})
    snapshot=world.snapshot()
    return {'case_id':case_id,'seed':seed,'environment_version':VERSION,'status':status,
            'execution_mode':client.mode,'model_requests':len(exchanges),'client_attempts':attempted,'tool_calls':count,
            'messages':messages,'exchanges':exchanges,'transport_error':error_info,
            **snapshot,'scores':verify(case_id,snapshot,status)}

class OpenRouterClient:
    mode='live_openrouter'
    def __init__(self,key,max_requests=48,budget=3.0):
        self.key=key; self.max_requests=max_requests; self.budget=budget
        self.requests=0; self.reported_cost=0.; self.reserved_cost=0.

    def complete(self,payload):
        # Estimate at published Luna rates with request bytes as a conservative
        # token allowance. The account key's hard limit remains authoritative.
        reserve=MAX_REQUEST_BYTES*0.1/1e6+MAX_OUTPUT*0.5/1e6
        if self.requests>=self.max_requests or max(self.reported_cost,self.reserved_cost)+reserve>self.budget:
            raise BudgetExceeded()
        self.requests+=1; self.reserved_cost+=reserve
        request=Request('https://openrouter.ai/api/v1/chat/completions',
            data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'})
        request.add_unredirected_header('Authorization','Bearer '+self.key)
        try:
            with urlopen(request,timeout=60) as response: result=json.load(response)
        except HTTPError as error:
            raise ModelFailure({'error_type':'HTTPError','http_status':error.code}) from None
        except Exception as error:
            # Do not log exception bodies/headers. No automatic HTTP retries.
            raise ModelFailure({'error_type':type(error).__name__}) from None
        cost=result.get('usage',{}).get('cost')
        if isinstance(cost,(int,float)) and cost>=0: self.reported_cost+=cost
        return result

def save_episode(result, folder):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    path=folder/f'{result["case_id"]}-{result["seed"]}.json'
    if path.exists(): raise FileExistsError('Use a fresh run directory; episodes cannot overwrite previous evidence.')
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    return path

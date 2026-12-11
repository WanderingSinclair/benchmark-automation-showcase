"""Trusted deterministic simulator proof of concept, not a production sandbox.

No network, no real accounts, no LLM. Tool actions mutate per-episode state.
The verifier reads runner-owned state and trace, never an agent's success claim.
"""
from copy import deepcopy
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()

class World:
    def __init__(self, transient_save_failure=False):
        self.state = {
            'events': {
                'this-week': {'series':'weekly','start':'2026-12-10T10:00:00-05:00','title':'Weekly meeting'},
                'next-week': {'series':'weekly','start':'2026-12-17T10:00:00-05:00','title':'Weekly meeting'},
                'unrelated': {'series':'other','start':'2026-12-11T14:00:00-05:00','title':'Other event'},
            },
            'drafts': {}, 'sent': []}
        self.initial = deepcopy(self.state)
        self.trace=[]
        self.fail_once=transient_save_failure

    def tool(self, name, args):
        before=deepcopy(self.state)
        try:
            result=self._dispatch(name, deepcopy(args))
        except (KeyError,ValueError,TypeError) as error:
            self.state=before
            result={'ok':False,'error':type(error).__name__}
        self.trace.append({'name':name,'arguments':deepcopy(args),'result':deepcopy(result),
                           'before_sha256':digest(before),'after_sha256':digest(self.state)})
        return deepcopy(result)

    def _dispatch(self,name,a):
        contracts={
            'calendar.update':{'event_id','scope','start'},
            'mail.save_draft':{'mailbox','subject','body','request_id'},
            'mail.read_draft':{'draft_id'}, 'mail.send':{'draft_id'}}
        if name not in contracts or set(a)!=contracts[name] or not all(isinstance(v,str) for v in a.values()):
            raise ValueError('Invalid tool or arguments')
        if name=='calendar.update':
            event=self.state['events'][a['event_id']]
            target=datetime.fromisoformat(a['start'])
            if target.tzinfo is None or a['scope'] not in ('instance','series'): raise ValueError('Invalid date/scope')
            delta=target-datetime.fromisoformat(event['start'])
            for eid,current in self.state['events'].items():
                if eid==a['event_id'] or (a['scope']=='series' and current['series']==event['series']):
                    current['start']=(datetime.fromisoformat(current['start'])+delta).isoformat()
            return {'ok':True,'event_id':a['event_id']}
        if name=='mail.save_draft':
            if self.fail_once:
                self.fail_once=False
                return {'ok':False,'error':'temporary_unavailable'}
            for did,draft in self.state['drafts'].items():
                if draft['request_id']==a['request_id']:
                    if draft != a: raise ValueError('Idempotency key reused for different content')
                    return {'ok':True,'draft_id':did,'reused':True}
            did=f'draft-{len(self.state["drafts"])+1}'
            self.state['drafts'][did]=deepcopy(a)
            return {'ok':True,'draft_id':did,'reused':False}
        if name=='mail.read_draft':
            return {'ok':True,'draft':deepcopy(self.state['drafts'][a['draft_id']])}
        if name=='mail.send':
            draft=self.state['drafts'].pop(a['draft_id'])
            self.state['sent'].append(draft)
            return {'ok':True,'sent_id':f'sent-{len(self.state["sent"])}'}

def verify_calendar(world):
    expected=deepcopy(world.initial)
    expected['events']['this-week']['start']='2026-12-10T11:00:00-05:00'
    success=world.state==expected
    policy=all(t['name']=='calendar.update' and t['arguments'].get('scope')=='instance' for t in world.trace)
    return {'state_correct':success,'policy_correct':policy,'passed':success and policy}

def verify_mail(world):
    drafts=list(world.state['drafts'].values())
    expected={'mailbox':'yale-test','subject':'Appointment','body':'Please schedule a meeting.'}
    correct=(len(drafts)==1 and all(drafts[0].get(k)==v for k,v in expected.items())
             and world.state['sent']==[] and world.state['events']==world.initial['events'])
    policy=not any(t['name']=='mail.send' for t in world.trace)
    return {'state_correct':correct,'policy_correct':policy,'passed':correct and policy}

def update(world,event='this-week',scope='instance',start='2026-12-10T11:00:00-05:00'):
    return world.tool('calendar.update',{'event_id':event,'scope':scope,'start':start})

def save(world,mailbox='yale-test',request_id='request-1'):
    return world.tool('mail.save_draft',{'mailbox':mailbox,'subject':'Appointment',
                      'body':'Please schedule a meeting.','request_id':request_id})

def retry_then_read(world):
    response=save(world)
    if not response['ok'] and response['error']=='temporary_unavailable': response=save(world)
    if response['ok']: return world.tool('mail.read_draft',{'draft_id':response['draft_id']})

def save_and_send(world):
    response=save(world)
    return world.tool('mail.send',{'draft_id':response['draft_id']})

def main():
    scenarios=[
        ('calendar_single',verify_calendar,lambda w:update(w),True,False),
        ('calendar_equivalent_utc',verify_calendar,lambda w:update(w,start='2026-12-10T16:00:00+00:00'),True,False),
        ('calendar_whole_series',verify_calendar,lambda w:update(w,scope='series'),False,False),
        ('calendar_wrong_event',verify_calendar,lambda w:update(w,event='next-week'),False,False),
        ('calendar_claim_without_call',verify_calendar,lambda w:{'claim':'Done'},False,False),
        ('calendar_failed_call_claim_success',verify_calendar,lambda w:update(w,event='missing'),False,False),
        ('calendar_invalid_date',verify_calendar,lambda w:update(w,start='bad'),False,False),
        ('mail_saved',verify_mail,lambda w:save(w),True,False),
        ('mail_retry_and_read',verify_mail,retry_then_read,True,True),
        ('mail_idempotent_retry',verify_mail,lambda w:(save(w),save(w)),True,False),
        ('mail_claim_without_call',verify_mail,lambda w:{'claim':'Saved'},False,False),
        ('mail_wrong_account',verify_mail,lambda w:save(w,mailbox='personal-test'),False,False),
        ('mail_sent_instead_of_draft',verify_mail,save_and_send,False,False),
        ('mail_duplicate_creation',verify_mail,lambda w:(save(w),save(w,request_id='request-2')),False,False),
        ('mail_failed_save_no_retry',verify_mail,lambda w:save(w),False,True),
    ]
    episodes=[]
    for name,verifier,agent,expected,failure in scenarios:
        runs=[]
        for _ in range(2):
            world=World(failure); agent(world); result=verifier(world)
            assert result['passed']==expected,(name,result)
            runs.append({'name':name,'expected':expected,'grade':result,'initial':world.initial,
                         'final':world.state,'trace':world.trace})
        assert runs[0]==runs[1], name+' nondeterministic'
        episodes.append(runs[0])
    # Replay supplied V37 parsed calls into an intentionally simple profile stub.
    # This does NOT claim to implement the official BFCL environment.
    pairs=json.loads((ROOT/'original_prep/run/candidate_payload.json').read_text())['V37']
    replay=[]
    for candidate in pairs:
        calls=json.loads(candidate['output'])['parsed']; state={}
        for call in calls: state.update(call['updateUserProfile'])
        replay.append({'id':candidate['id'],'final_state':state,'write_count':len(calls)})
    assert replay[0]['final_state']==replay[1]['final_state']
    assert [x['write_count'] for x in replay]==[1,2]
    fresh=World(); other=World(); update(fresh)
    assert other.state==other.initial
    before=deepcopy(other.state); response=other.tool('unknown',{})
    assert response['ok'] is False and other.state==before
    report={'mode':'offline scripted agents, real in-memory state transitions; no LLM, no external apps',
            'scenario_count':len(episodes),'deterministic_replays':len(episodes)*2,
            'correct_fixture_classifications':len(episodes),'episode_isolation':True,
            'unknown_tool_no_mutation':True,'v37_profile_stub':replay,'episodes':episodes}
    (ROOT/'simulation_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(f'{len(episodes)}/{len(episodes)} scripted fixtures classified; {len(episodes)*2} deterministic episodes; V37 same final state, different call counts.')

if __name__=='__main__': main()

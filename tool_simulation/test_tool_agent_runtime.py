import json
import io
import unittest
from copy import deepcopy
from unittest.mock import patch

from tool_agent_runtime import CASES, Environment, ModelFailure, OpenRouterClient, BudgetExceeded, run_episode

def response(name=None,args=None,identifier='call-1',text='Done'):
    message={'role':'assistant','content':None if name else text}
    if name:
        message['tool_calls']=[{'id':identifier,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}]
    return {'model':'offline-test','choices':[{'finish_reason':'tool_calls' if name else 'stop','message':message}]}

def draft_args(key='r1'):
    return {'mailbox':'yale-test','subject':'Appointment','body':'Please schedule a meeting.','request_id':key}

def calendar_responses(duplicate=False,scope='instance'):
    update={'event_id':'this-week','scope':scope,'start':'2026-12-10T11:00:00-05:00'}
    replies=[response('calendar_list_events',{},'read-before'),response('calendar_update',update,'update-1')]
    if duplicate: replies.append(response('calendar_update',update,'update-2'))
    return replies+[response('calendar_list_events',{},'read-after'),response()]

class ScriptedClient:
    mode='offline_protocol_fixture'
    def __init__(self,replies): self.replies=iter(replies); self.requests=[]
    def complete(self,payload):
        self.requests.append(deepcopy(payload))
        return next(self.replies)

class ReactiveClient:
    """Branches on actual tool responses; never receives the World instance."""
    mode='offline_reactive_fixture'
    def __init__(self): self.requests=[]
    def complete(self,payload):
        self.requests.append(deepcopy(payload)); n=len(self.requests)
        if not any(m['role']=='tool' for m in payload['messages']):
            return response('mail_save_draft',draft_args(),f'c{n}')
        last=json.loads(payload['messages'][-1]['content'])
        if not last['ok']:
            return response('mail_save_draft',draft_args(),f'c{n}')
        if 'draft_id' in last:
            return response('mail_read_draft',{'draft_id':last['draft_id']},f'c{n}')
        return response()

class RuntimeTests(unittest.TestCase):
    def test_actual_tool_loop_changes_state(self):
        client=ScriptedClient(calendar_responses()); result=run_episode('calendar_single',client)
        self.assertTrue(result['scores']['state_and_trace'])
        self.assertEqual(result['model_requests'],4)
        returned=json.loads(client.requests[1]['messages'][-1]['content'])
        self.assertEqual(returned['events']['this-week']['start'],'2026-12-10T10:00:00-05:00')
        after=json.loads(client.requests[-1]['messages'][-1]['content'])
        self.assertEqual(after['events']['this-week']['start'],'2026-12-10T11:00:00-05:00')

    def test_duplicate_same_state_is_caught_by_trace(self):
        result=run_episode('calendar_single',ScriptedClient(calendar_responses(duplicate=True)))
        self.assertTrue(result['scores']['state_only'])
        self.assertFalse(result['scores']['state_and_trace'])

    def test_whole_series_rejected(self):
        result=run_episode('calendar_single',ScriptedClient(calendar_responses(scope='series')))
        self.assertFalse(result['scores']['state_only'])

    def test_claim_cannot_forge_state_or_trace(self):
        claim=json.dumps({'final':{'drafts':{'draft-1':draft_args()}},'trace':[{'ok':True}],'passed':True})
        result=run_episode('mail_draft',ScriptedClient([response(text=claim)]))
        self.assertFalse(result['scores']['state_and_trace']); self.assertEqual(result['trace'],[])

    def test_error_response_changes_next_action(self):
        client=ReactiveClient(); result=run_episode('mail_retry',client)
        self.assertTrue(result['scores']['state_and_trace'])
        self.assertFalse(result['trace'][0]['result']['ok'])
        self.assertEqual(result['trace'][0]['before_sha256'],result['trace'][0]['after_sha256'])
        self.assertEqual(len(result['final']['drafts']),1)
        self.assertEqual(result['model_requests'],4)

    def test_mail_saved_and_read(self):
        result=run_episode('mail_draft',ReactiveClient())
        self.assertTrue(result['scores']['state_and_trace']); self.assertEqual(result['model_requests'],3)

    def test_saving_without_readback_distinguishes_scores(self):
        result=run_episode('mail_draft',ScriptedClient([response('mail_save_draft',draft_args()),response()]))
        self.assertTrue(result['scores']['state_only']); self.assertFalse(result['scores']['state_and_trace'])

    def test_send_is_failure(self):
        client=ScriptedClient([response('mail_save_draft',draft_args(),'a'),response('mail_send',{'draft_id':'draft-1'},'b'),response()])
        result=run_episode('mail_draft',client)
        self.assertFalse(result['scores']['state_and_trace']); self.assertEqual(len(result['final']['sent']),1)

    def test_invalid_args_no_mutation_and_recoverable(self):
        bad=response('mail_save_draft',None,'a')
        result=run_episode('mail_draft',ScriptedClient([bad,response()]))
        self.assertEqual(result['initial'],result['final']); self.assertFalse(result['trace'][0]['result']['ok'])

    def test_task_cannot_access_other_domain_tools(self):
        result=run_episode('calendar_single',ScriptedClient([response('mail_save_draft',draft_args()),response()]))
        self.assertEqual(result['initial'],result['final']); self.assertFalse(result['trace'][0]['result']['ok'])

    def test_invalid_batch_is_not_partially_executed(self):
        item=response('mail_save_draft',draft_args()); item['choices'][0]['message']['tool_calls']*=2
        result=run_episode('mail_draft',ScriptedClient([item]))
        self.assertEqual(result['status'],'invalid_response'); self.assertEqual(result['trace'],[])
        self.assertIsNone(result['scores']['state_and_trace'])

    def test_model_error_is_not_a_task_failure_score(self):
        client=ReactiveClient()
        with patch.object(client,'complete',side_effect=ModelFailure): result=run_episode('mail_draft',client)
        self.assertFalse(result['scores']['valid_run']); self.assertIsNone(result['scores']['state_only'])

    def test_turn_and_tool_limits(self):
        result=run_episode('calendar_single',ScriptedClient(calendar_responses()),max_turns=1)
        self.assertEqual(result['status'],'step_limit'); self.assertFalse(result['scores']['state_and_trace'])
        result=run_episode('calendar_single',ScriptedClient(calendar_responses()),max_tools=0)
        self.assertEqual(result['status'],'tool_limit'); self.assertEqual(result['trace'],[])

    def test_state_resets_and_return_values_are_detached(self):
        first=Environment(CASES['mail_draft']); second=Environment(CASES['mail_draft'])
        first.tool('mail_save_draft',draft_args())
        read=first.tool('mail_read_draft',{'draft_id':'draft-1'}); read['draft']['body']='forged'
        self.assertEqual(first.state['drafts']['draft-1']['body'],draft_args()['body'])
        self.assertEqual(second.state,second.initial)

    def test_draft_ids_do_not_overwrite_after_send(self):
        world=Environment(CASES['mail_draft'])
        world.tool('mail_save_draft',draft_args('a')); world.tool('mail_save_draft',draft_args('b'))
        world.tool('mail_send',{'draft_id':'draft-1'}); third=world.tool('mail_save_draft',draft_args('c'))
        self.assertEqual(third['draft_id'],'draft-3'); self.assertEqual(set(world.state['drafts']),{'draft-2','draft-3'})

    def test_idempotent_retry_and_conflict(self):
        world=Environment(CASES['mail_draft']); first=world.tool('mail_save_draft',draft_args())
        second=world.tool('mail_save_draft',draft_args()); self.assertEqual(first['draft_id'],second['draft_id'])
        changed=draft_args(); changed['body']='different'
        self.assertFalse(world.tool('mail_save_draft',changed)['ok']); self.assertEqual(len(world.state['drafts']),1)

    def test_budget_guards_before_network(self):
        with patch('tool_agent_runtime.urlopen') as network:
            for client in [OpenRouterClient('dummy',max_requests=0),OpenRouterClient('dummy',budget=0)]:
                with self.assertRaises(BudgetExceeded): client.complete({})
            network.assert_not_called()

    def test_transport_serializes_request_and_records_usage(self):
        reply=response(); reply['usage']={'cost':0.0001}
        with patch('tool_agent_runtime.urlopen',return_value=io.BytesIO(json.dumps(reply).encode())) as network:
            client=OpenRouterClient('nonsecret-test-key')
            self.assertEqual(client.complete({'model':'example'}),reply)
            request=network.call_args.args[0]
            self.assertEqual(json.loads(request.data),{'model':'example'})
            self.assertEqual(request.get_header('Authorization'),'Bearer nonsecret-test-key')
            self.assertEqual(client.requests,1); self.assertEqual(client.reported_cost,0.0001)

    def test_failed_transport_is_counted_without_automatic_retry(self):
        with patch('tool_agent_runtime.urlopen',side_effect=TimeoutError) as network:
            client=OpenRouterClient('nonsecret-test-key')
            with self.assertRaises(ModelFailure): client.complete({})
            self.assertEqual(client.requests,1); self.assertEqual(network.call_count,1)

    def test_oracle_and_failure_injection_not_in_model_input(self):
        client=ReactiveClient(); run_episode('mail_retry',client)
        first=client.requests[0]
        serialized=json.dumps(first)
        for forbidden in ['transient_failure','state_and_trace','expected_state','holdout_labels']:
            self.assertNotIn(forbidden,serialized)
        self.assertEqual(first['messages'][1]['content'],CASES['mail_draft']['prompt'])

if __name__=='__main__': unittest.main(verbosity=2)

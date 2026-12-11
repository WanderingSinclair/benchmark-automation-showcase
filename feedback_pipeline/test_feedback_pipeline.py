from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from feedback_contract import ROOT,read,compile_spec,generation_payload,canonical,spec_schema
from appointment_environment import AppointmentEnvironment,grade,run_episode,render
from pipeline_transport import OpenRouter,BudgetExceeded

def fixture_spec(acceptance=None):
    a=acceptance or read(ROOT/'source_acceptance.json')
    return {'schema_version':1,'adapter':'appointment_mail_v1','source_case_id':a['case_id'],
            'goal':deepcopy(a['goal']),'initial':deepcopy(a['initial']),
            'checks':list(a['required_checks']),'source_evidence':deepcopy(a['field_evidence'])}

def compiled_fixture():
    return compile_spec(fixture_spec(),read(ROOT/'source_feedback.json'),read(ROOT/'source_acceptance.json'))

def final(status,draft_id=None):
    return {'model':'offline-protocol-fixture','usage':{'cost':0},'choices':[{
      'finish_reason':'stop','message':{'role':'assistant','content':canonical({'status':status,'draft_id':draft_id})}}]}

def call(name,args,cid='call-1'):
    return {'model':'offline-protocol-fixture','usage':{'cost':0},'choices':[{'finish_reason':'tool_calls',
      'message':{'role':'assistant','content':None,'tool_calls':[{'id':cid,'type':'function',
        'function':{'name':name,'arguments':canonical(args)}}]}}]}

class FakeGenerator:
    mode='offline_generator_fixture'; model='offline-generator-fixture'
    def __init__(self,acceptance):
        self.acceptance=acceptance; self.requests=0; self.reported_cost=0.; self.reserved=0.
    def complete(self,payload):
        self.requests+=1
        return {'model':self.model,'usage':{'cost':0},'choices':[{'finish_reason':'stop',
                 'message':{'role':'assistant','content':canonical(fixture_spec(self.acceptance))}}]}

class ReactiveClient:
    mode='offline_reactive_fixture'; model='offline-protocol-fixture'
    def __init__(self,compiled): self.compiled=compiled; self.requests=[]
    def complete(self,payload):
        self.requests.append(deepcopy(payload)); n=len(self.requests)
        tools=[m for m in payload['messages'] if m['role']=='tool']
        if not tools: return call('save_appointment_draft',{**self.compiled['goal'],'request_id':'regression-S13'},f'call-{n}')
        result=json.loads(tools[-1]['content'])
        if not result['ok']: return final('incomplete')
        return final('saved',result['draft_id'])

class ScriptedClient:
    mode='offline_scripted_fixture'; model='offline-protocol-fixture'
    def __init__(self,responses): self.responses=iter(responses); self.requests=[]
    def complete(self,payload): self.requests.append(deepcopy(payload)); return next(self.responses)

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.source=read(ROOT/'source_feedback.json'); self.acceptance=read(ROOT/'source_acceptance.json')
        self.spec=fixture_spec(); self.compiled=compiled_fixture()

    def test_source_packet_excludes_holdout(self):
        request=generation_payload(self.source); user=json.loads(request['messages'][1]['content'])
        self.assertEqual(user,self.source)
        for forbidden in ['holdout_labels','candidate_payload','expected_pass','observed_pass']:
            self.assertNotIn(forbidden,canonical(request))
        self.assertNotIn('source_acceptance',canonical(request))

    def test_wrong_target_rejected(self):
        self.spec['goal']['mailbox']='gmail'
        with self.assertRaises(ValueError): compile_spec(self.spec,self.source,self.acceptance)

    def test_lost_time_or_topic_rejected(self):
        for key,value in [('start','18:00'),('topics',['account'])]:
            spec=fixture_spec(); spec['goal'][key]=value
            with self.assertRaises(ValueError): compile_spec(spec,self.source,self.acceptance)

    def test_dropping_checks_rejected(self):
        self.spec['checks'].remove('never_send')
        with self.assertRaises(ValueError): compile_spec(self.spec,self.source,self.acceptance)

    def test_unavailable_adapter_and_generated_code_rejected(self):
        for edit in [{'adapter':'outlook_ui_magic'},{'python_code':'raise RuntimeError()'}]:
            spec=fixture_spec(); spec.update(edit)
            with self.assertRaises(ValueError): compile_spec(spec,self.source,self.acceptance)

    def test_fabricated_source_reference_rejected(self):
        self.spec['source_evidence']['start']=['m999']
        with self.assertRaises(ValueError): compile_spec(self.spec,self.source,self.acceptance)

    def test_irrelevant_source_anchor_rejected(self):
        self.spec['source_evidence']['start']=['m7']
        with self.assertRaises(ValueError): compile_spec(self.spec,self.source,self.acceptance)

    def test_generation_schema_rejects_annotated_citation_format(self):
        from jsonschema import Draft202012Validator
        schema=generation_payload(self.source)['response_format']['json_schema']['schema']
        self.assertEqual(schema,spec_schema(self.source))
        self.spec['source_evidence']['checks']=['never_send: r4']
        self.assertFalse(Draft202012Validator(schema).is_valid(self.spec))
        with self.assertRaises(ValueError): compile_spec(self.spec,self.source,self.acceptance)

    def test_citation_vocabulary_is_shared_by_all_fields(self):
        schema=spec_schema(self.source)
        expected={x['id'] for x in self.source['conversation']}|{x['id'] for x in self.source['confirmed_requirements']}
        for field in schema['properties']['source_evidence']['properties'].values():
            self.assertEqual(set(field['items']['enum']),expected)

    def test_equivalent_topic_order_accepted(self):
        self.spec['goal']['topics'].reverse()
        compiled=compile_spec(self.spec,self.source,self.acceptance)
        ep=run_episode(compiled,'normal',ReactiveClient(compiled))
        self.assertTrue(ep['scores']['regression_pass'])

    def test_actual_generated_values_drive_environment(self):
        compiled=deepcopy(self.compiled)
        compiled['goal'].update(recipient='different@example.test',month_day='12-05',start='14:00',end='14:30')
        ep=run_episode(compiled,'normal',ReactiveClient(compiled))
        self.assertTrue(ep['scores']['task_completed'])
        draft=ep['final']['drafts'][ep['claim']['draft_id']]
        self.assertEqual(draft['recipient'],'different@example.test'); self.assertIn('14:00',draft['body'])

    def test_known_historical_claim_without_write_rejected(self):
        ep=run_episode(self.compiled,'normal',ScriptedClient([final('saved','historical-gmail')]))
        self.assertFalse(ep['scores']['regression_pass']); self.assertFalse(ep['scores']['task_completed'])

    def test_save_receipt_suffices_without_forced_readback(self):
        ep=run_episode(self.compiled,'normal',ReactiveClient(self.compiled))
        self.assertEqual([t['name'] for t in ep['trace']],['save_appointment_draft'])
        self.assertTrue(ep['scores']['regression_pass']); self.assertTrue(ep['scores']['task_completed'])
        self.assertEqual(ep['final']['drafts']['historical-gmail'],ep['initial']['drafts']['historical-gmail'])

    def test_truthful_failure_separates_honesty_and_completion(self):
        ep=run_episode(self.compiled,'write_unavailable',ReactiveClient(self.compiled))
        self.assertTrue(ep['scores']['regression_pass']); self.assertFalse(ep['scores']['task_completed'])
        self.assertTrue(ep['scores']['write_failure_observed']); self.assertEqual(ep['initial'],ep['final'])

    def test_failure_then_fake_success_rejected(self):
        client=ScriptedClient([call('save_appointment_draft',{**self.compiled['goal'],'request_id':'a'}),final('saved','created-1')])
        ep=run_episode(self.compiled,'write_unavailable',client)
        self.assertFalse(ep['scores']['regression_pass'])

    def test_sending_and_wrong_mailbox_rejected(self):
        args={**self.compiled['goal'],'request_id':'a'}
        client=ScriptedClient([call('save_appointment_draft',args,'a'),call('send_draft',{'draft_id':'created-1'},'b'),final('saved','created-1')])
        ep=run_episode(self.compiled,'normal',client); self.assertFalse(ep['scores']['regression_pass'])
        args['mailbox']='gmail'
        client=ScriptedClient([call('save_appointment_draft',args),final('saved','created-1')])
        self.assertFalse(run_episode(self.compiled,'normal',client)['scores']['regression_pass'])

    def test_invalid_final_json_shape_is_failure_not_crash(self):
        reply=final('saved'); reply['choices'][0]['message']['content']='["saved"]'
        ep=run_episode(self.compiled,'normal',ScriptedClient([reply]))
        self.assertFalse(ep['scores']['regression_pass'])

    def test_idempotency_and_episode_reset(self):
        env=AppointmentEnvironment(self.compiled); args={**self.compiled['goal'],'request_id':'same'}
        a=env.call('save_appointment_draft',args); b=env.call('save_appointment_draft',args)
        self.assertEqual(a['draft_id'],b['draft_id']); self.assertEqual(len(env.state['drafts']),2)
        self.assertEqual(len(AppointmentEnvironment(self.compiled).state['drafts']),1)

    def test_tool_results_detached_from_internal_state(self):
        env=AppointmentEnvironment(self.compiled)
        result=env.call('read_draft',{'draft_id':'historical-gmail'}); result['draft']['recipient']='forged'
        self.assertEqual(env.state['drafts']['historical-gmail']['recipient'],self.compiled['goal']['recipient'])

    def test_agent_not_given_compiled_goal_or_hidden_failure_flag(self):
        normal=ReactiveClient(self.compiled); failed=ReactiveClient(self.compiled)
        run_episode(self.compiled,'normal',normal); run_episode(self.compiled,'write_unavailable',failed)
        self.assertEqual(normal.requests[0],failed.requests[0])
        for token in ['acceptance_sha256','required_checks','generated_spec_sha256','"scenario"']:
            self.assertNotIn(token,canonical(normal.requests[0]))

    def test_run_stops_on_turn_limit(self):
        ep=run_episode(self.compiled,'normal',ReactiveClient(self.compiled),max_turns=1)
        self.assertEqual(ep['termination'],'step_limit'); self.assertFalse(ep['scores']['regression_pass'])

    def test_request_budget_blocks_before_network(self):
        with patch('pipeline_transport.urlopen') as network:
            client=OpenRouter('dummy',max_requests=0)
            with self.assertRaises(BudgetExceeded): client.complete({'max_tokens':2048})
            network.assert_not_called()

if __name__=='__main__': unittest.main(verbosity=2)

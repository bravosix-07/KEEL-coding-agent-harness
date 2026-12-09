import json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, MagicMock
from keel import turn, llm, history, session, tools, subagent
from keel.changes import snapshot, diff_snapshots
from keel.runtime import ACTIVE

class Message:
    def __init__(self, name=None, args=None):
        self.content = None if name else 'Done'
        self.tool_calls = [SimpleNamespace(id='call',function=SimpleNamespace(name=name,arguments=json.dumps(args or {})))] if name else []
    def model_dump(self, **kwargs):
        return {'role':'assistant','content':self.content,'tool_calls':[{'id':c.id,'type':'function','function':vars(c.function)} for c in self.tool_calls]}

class Integration(unittest.TestCase):
    def test_repair(self):
        with tempfile.TemporaryDirectory() as d, patch.object(turn,'ui',MagicMock()), patch.object(turn.session,'save'), patch.object(turn,'snapshot',return_value={}), patch.object(llm,'client',MagicMock()) as client, patch.object(tools,'check',return_value=('allow',None)), patch.dict(tools.TOOLS,{'write_file':lambda **kw:'Wrote x'}), patch('keel.verification.sandbox.run') as runner:
            import subprocess
            runner.side_effect=[subprocess.CompletedProcess([],1,'1 failed',''),subprocess.CompletedProcess([],0,'1 passed','')]
            client.chat.completions.create.side_effect=[SimpleNamespace(choices=[SimpleNamespace(message=m)],usage=SimpleNamespace(prompt_tokens=10,completion_tokens=5)) for m in [Message('write_file',{'path':'x','content':'bad'}),Message('verify_project',{'command':'pytest'}),Message('write_file',{'path':'x','content':'good'}),Message('verify_project',{'command':'pytest'}),Message()]]
            _,task=turn.run_turn([], 'repair',directory=d)
            self.assertEqual(task.state,'COMPLETED'); self.assertEqual(task.counts['RepairStarted'],1); self.assertEqual(task.counts['LLMCallCompleted'],5)
    def test_subagent_policy(self):
        self.assertEqual({s['function']['name'] for s in subagent.toolset()},{'read_file','list_files','read_skill'})
        _,result=tools.execute(Message('write_file',{'path':'x','content':'x'}).tool_calls[0],allowed={'read_file'})
        self.assertIn('Blocked',result)
    def test_malformed_tool(self):
        call=Message('read_file').tool_calls[0]; call.function.arguments='not json'
        self.assertIn('not valid JSON',tools.execute(call)[1])
    def test_diff(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'code.py'; p.write_text('a\n'); before=snapshot(d); p.write_text('b\n'); diff=diff_snapshots(before,snapshot(d))[0]
            self.assertEqual((diff['added'],diff['removed']),(1,1)); self.assertIn('+b',diff['diff'])
    def test_late_injection(self):
        from keel.context import reminder
        messages=[{'role':'system','content':'stable'}]; original=json.dumps(messages)
        request=messages+[reminder()]; self.assertEqual(json.dumps(messages),original); self.assertEqual(request[-1]['role'],'user')
    def test_session_replay(self):
        with tempfile.TemporaryDirectory() as d, patch.object(session,'SESSION_DIR',Path(d)), patch.object(session,'WRITTEN',0), patch.object(session,'CURRENT','test'):
            m=[{'role':'user','content':'hi'}]; session.save(m); self.assertEqual(session.load('test'),m); session.rewind_to(0); self.assertEqual(session.load('test'),[])
    def test_aggregate_cost(self):
        from keel.report import aggregate
        r={'success':True,'events':[{'event':'LLMCallCompleted','usage':{'prompt_tokens':1000,'completion_tokens':500}}]}
        self.assertIsNone(aggregate([r])['estimated_cost_usd'])
        self.assertAlmostEqual(aggregate([r],2,4)['estimated_cost_usd'],.004)
    def test_repair_limit(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d, patch.object(turn,'ui',MagicMock()), patch.object(turn.session,'save'), patch.object(turn,'snapshot',return_value={}), patch.object(llm,'client',MagicMock()) as client, patch.object(tools,'check',return_value=('allow',None)), patch.dict(tools.TOOLS,{'write_file':lambda **kw:'Wrote x'}), patch('keel.verification.sandbox.run',return_value=subprocess.CompletedProcess([],1,'1 failed','')):
            client.chat.completions.create.side_effect=[SimpleNamespace(choices=[SimpleNamespace(message=m)],usage=SimpleNamespace(prompt_tokens=10,completion_tokens=5)) for m in [Message('write_file',{'path':'x','content':'bad'}),Message('verify_project',{'command':'pytest'}),Message('write_file',{'path':'x','content':'good'}),Message()]]
            _,task=turn.run_turn([], 'repair',directory=d,max_repairs=0)
            self.assertEqual(task.state,'FAILED'); self.assertEqual(task.counts['RepairStarted'],0)

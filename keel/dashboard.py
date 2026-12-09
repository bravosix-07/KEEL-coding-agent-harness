"""Read-only localhost telemetry dashboard."""
import argparse, json, re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HTML = r'''
<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Keel | Runtime</title><style>
body{font:15px system-ui;background:#10151e;color:#e5eaf3;margin:32px auto;max-width:1200px;padding:0 20px}h1{font-size:32px}small,p{color:#9aaac0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;max-height:280px;overflow:auto}section{background:#192231;border:1px solid #314059;border-radius:12px;padding:20px;margin:16px 0;overflow:auto}select{background:#26344a;color:white;padding:10px;max-width:100%}table{border-collapse:collapse;width:100%;font-size:13px}th,td{border-bottom:1px solid #314059;padding:7px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{color:#9aaac0}.bar{display:flex;width:150px;height:12px;background:#26344a}.bar div{height:100%}h2{font-size:18px}.flow{color:#8cc9ff}
</style></head><body><h1>Keel / Runtime</h1><p>Local read-only observability · refreshes every 2 seconds</p><p class="flow">User → context → model → permission → tool → observation → verification</p><label>Task run <select id="runs"></select></label><section><h2>Task summary</h2><div id="task-summary"></div></section><section><h2>Verification and repair</h2><div id="verification"></div></section><section><h2>Workspace diff and file activity</h2><div id="diff"></div><div id="files"></div></section><section><h2>Runtime metrics</h2><div id="metrics2"></div></section><section><h2>Context engineering</h2><p>Estimated composition and local prefix stability are distinct from provider-reported cache tokens.</p><div id="context"></div></section><section><h2>Compaction</h2><div id="compaction"></div></section><section><h2>Tool execution</h2><div id="trace"></div></section><section><h2>Permissions, interventions and MCP</h2><div id="security"></div></section><section><h2>Task lifecycle and verification</h2><div id="events"></div></section><section><h2>Independent benchmarks</h2><p>Inherited results are marked pre-finalization; blocked runs are not scored.</p><div id="bench"></div></section><script>
(function(){
const $=id=>document.getElementById(id);
const mk=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);if(cls)e.className=cls;return e};
const fmt=v=>v===null||v===undefined?'\u2014':String(v);
const COLORS={system:'#8cc9ff',tool_schemas:'#a78bfa',history:'#7ee787',tool_observations:'#ffb86b',dynamic:'#ff7b72',overhead:'#9aaac0'};
function table(headers,rows){const t=mk('table'),h=mk('tr');headers.forEach(x=>h.append(mk('th',x)));t.append(h);
 rows.forEach(r=>{const tr=mk('tr');r.forEach(c=>tr.append(c&&c.nodeType?c:mk('td',fmt(c))));t.append(tr)});return t}
function cell(child){const td=mk('td');td.append(child);return td}
function bar(components,total){const b=mk('div',undefined,'bar');if(!total)return cell(b);
 Object.entries(components||{}).forEach(([k,v])=>{const d=mk('div');d.style.width=(100*v/total)+'%';d.style.background=COLORS[k]||'#666';d.title=k+': '+v+' tokens';b.append(d)});return cell(b)}
function put(id,node){const e=$(id);if(e)e.replaceChildren(node)}
const sum=a=>a.reduce((x,y)=>x+y,0);
function render(events,session,bench){
 const by=n=>events.filter(e=>e.event===n);
 const started=by('LLMCallStarted'),done=Object.fromEntries(by('LLMCallCompleted').map(e=>[e.call_id,e]));
 const usages=by('LLMCallCompleted').map(e=>e.usage||{}),known=k=>usages.map(u=>u[k]).filter(v=>typeof v==='number');
 const lat=by('LLMCallCompleted').map(e=>e.latency).filter(v=>typeof v==='number');
 const perm=by('PermissionDecision'),tools=by('ToolCompleted');
 const final=by('TaskCompleted').concat(by('TaskFailed')).slice(-1)[0]||{};
 const begin=by('TaskStarted')[0]||{};
 put('task-summary',table(['Field','Value'],[['Goal',begin.description],['State',(events[events.length-1]||{}).state],['Outcome',final.outcome],['Reason',final.reason],['Elapsed seconds',final.elapsed]]));
 put('verification',table(['Status','Category','Command','Duration s','Repair attempt','Output'],by('VerificationCompleted').map(e=>{const r=e.result||{};return [r.status,r.category,r.command,r.duration,r.repair_attempt,r.output]})));
 put('diff',table(['File','Added','Removed','Diff'],by('WorkspaceDiff').flatMap(e=>(e.files||[]).map(f=>{const pre=mk('pre',f.diff);return [f.path,f.added,f.removed,cell(pre)]}))));
 put('files',table(['Tool','Path','Status'],tools.filter(e=>e.path).map(e=>[e.tool,e.path,e.status])));
 const m=[['Model calls',started.length],['Retries',by('LLMCallRetry').length],['Failed calls',by('LLMCallFailed').length],['Interrupted calls',by('LLMCallInterrupted').length],['Repairs',by('RepairStarted').length],['Tool calls',by('ToolStarted').length],
  ['Input tokens',usages.length&&known('prompt_tokens').length===usages.length?sum(known('prompt_tokens')):null],['Output tokens',usages.length&&known('completion_tokens').length===usages.length?sum(known('completion_tokens')):null],
  ['Cached tokens (provider)',usages.length&&known('cached_tokens').length===usages.length?sum(known('cached_tokens')):null],['Mean model latency (s)',lat.length?(sum(lat)/lat.length).toFixed(2):null],
  ['Permission prompts',perm.filter(e=>e.action==='ask').length],['Permission denials',perm.filter(e=>e.action==='deny').length+tools.filter(e=>e.status==='denied').length],
  ['Estimated cost','\u2014 (needs prices: keel.report)'],['Outcome',(by('TaskCompleted').concat(by('TaskFailed')).slice(-1)[0]||{}).outcome]];
 put('metrics2',table(['Metric','Value'],m));
 put('context',table(['Call','Est. tokens','Provider input','Composition','Dynamic','Local prefix %','Cached (provider)','Latency s'],started.map(e=>{
  const d=done[e.call_id]||{},u=d.usage||{},c=e.components||{},p=e.prefix||{};
  return [e.call_id,e.est_tokens,u.prompt_tokens,bar(c,e.est_tokens),c.dynamic,(p.first_in_stream||p.prefix_fraction===undefined)?null:Math.round(100*p.prefix_fraction)+'%',u.cached_tokens,d.latency]})));
 put('compaction',table(['Time','Messages','Est. tokens before \u2192 after','Compression','Path retention','Goal kept'],(session||[]).concat(events.filter(e=>e.event==='CompactionCompleted')).filter(e=>e.event==='CompactionCompleted').map(e=>[
  e.elapsed!==undefined&&e.ts?new Date(e.ts*1000).toLocaleTimeString():null,e.messages_before+' \u2192 '+e.messages_after,e.est_tokens_before+' \u2192 '+e.est_tokens_after,
  e.compression_ratio,e.path_retention===null||e.path_retention===undefined?null:Math.round(100*e.path_retention)+'%',e.goal_retained])));
 put('trace',table(['Tool','Permission','Status','Category','Duration s','Observation'],tools.map(e=>[e.tool,e.permission,e.status,e.category,e.duration,String(e.result||'').slice(0,120)])));
 const sec=[];
 perm.filter(e=>e.action!=='allow').forEach(e=>sec.push(['permission '+e.action,e.caller,e.tool,String(e.reason||'').slice(0,100)]));
 tools.filter(e=>e.status==='blocked'||e.status==='denied').forEach(e=>sec.push(['tool '+e.status,'agent',e.tool,e.category]));
 by('UserInterrupted').forEach(e=>sec.push(['interrupt','user','task',e.reason]));
 by('HumanApproval').forEach(e=>sec.push(['human decision','user',e.tool,e.approved?'approved':'denied']));
 by('MCPCallCompleted').forEach(e=>sec.push(['MCP',e.server,e.external_tool,e.status]));
 by('SubagentToolCall').forEach(e=>sec.push(['subagent tool','subagent',e.tool,'']));
 put('security',table(['Kind','Actor','Subject','Detail'],sec));
 put('events',table(['Elapsed s','State','Event','Detail'],events.map(e=>[e.elapsed,e.state,e.event,e.reason||e.outcome||e.category||e.tool])));
 put('bench',table(['Revision','Label','Category','Status','Success','Tokens','Cached','LLM calls','Reason'],(bench||[]).map(r=>[r.source_revision||'pre-finalization',r.label,r.category,r.status,r.success,r.tokens,r.cached_tokens,r.llm_calls,r.reason])));
}
async function tick(){try{const sel=$('runs');if(!sel)return;
 const j=async u=>{try{const r=await fetch(u);return r.ok?await r.json():[]}catch(e){return[]}};
 const [ev,ss,bn]=await Promise.all([sel.value?j('/run/'+sel.value):Promise.resolve([]),j('/run/session-events'),j('/benchmarks')]);render(ev,ss,bn)}catch(e){}}
async function refresh(){try{const sel=$('runs');const r=await fetch('/runs');const ids=await r.json();if(JSON.stringify(ids)!==sel.dataset.ids){const current=sel.value;sel.replaceChildren(...ids.map(id=>{const o=mk('option',id);o.value=id;return o}));sel.dataset.ids=JSON.stringify(ids);if(ids.includes(current))sel.value=current;}await tick()}catch(e){}}
if(typeof document!=='undefined' && $('runs').dataset){setInterval(refresh,2000);refresh();$('runs').onchange=tick;}
if(typeof window!=='undefined')window.__render=render;
})();
</script></body></html>
'''

def read_events(path):
    events=[]
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            event=json.loads(line)
            if isinstance(event,dict): events.append(event)
        except ValueError: pass
    return events

def benchmark_rows(root):
    fields=('source_revision','task','label','category','status','success','tokens','cached_tokens','llm_calls','reason','duration','agent_outcome')
    rows=[]
    for path in sorted(root.glob('*.json')):
        if path.is_symlink(): continue
        try:
            value=json.loads(path.read_text())
            if isinstance(value,dict) and 'status' in value and 'success' in value:
                rows.append({k:value.get(k) for k in fields})
        except (OSError,ValueError): pass
    return rows

def main():
    p=argparse.ArgumentParser(); p.add_argument('--port',type=int,default=8765); p.add_argument('--directory',type=Path,default=Path.home()/'.agents'/'runs'); p.add_argument('--results',type=Path,default=Path('results')); args=p.parse_args()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('Host','').split(':')[0] not in ('localhost','127.0.0.1'):
                self.send_error(403); return
            ids=[x.stem for x in sorted(args.directory.glob('*.jsonl'),key=lambda x:x.stat().st_mtime,reverse=True) if x.stem != 'session-events' and not x.is_symlink() and re.fullmatch(r'[A-Za-z0-9_-]+',x.stem)]
            route=self.path.split('?',1)[0]
            if route=='/': data=HTML.encode(); kind='text/html; charset=utf-8'
            else:
                kind='application/json'
                if route=='/runs': value=ids
                elif route=='/benchmarks': value=benchmark_rows(args.results)
                elif route=='/run/session-events': value=read_events(args.directory/'session-events.jsonl') if (args.directory/'session-events.jsonl').is_file() and not (args.directory/'session-events.jsonl').is_symlink() else []
                elif route.startswith('/run/') and route[5:] in ids: value=read_events(args.directory/(route[5:]+'.jsonl'))
                else: self.send_error(404); return
                data=json.dumps(value).encode()
            self.send_response(200); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(data)))
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
            self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(data)
    with ThreadingHTTPServer(('127.0.0.1',args.port),Handler) as server:
        print(f'Keel dashboard at http://127.0.0.1:{server.server_port}',flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass

if __name__=='__main__': main()

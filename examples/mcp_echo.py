"""Tiny local MCP test server; no network, credentials, database or Git required."""
import json, sys
for line in sys.stdin:
    request=json.loads(line)
    if 'id' not in request: continue
    method=request['method']; params=request.get('params',{})
    if method=='initialize':
        result={'protocolVersion':'2024-11-05','capabilities':{'tools':{}},'serverInfo':{'name':'echo','version':'1'}}
    elif method=='tools/list':
        result={'tools':[{'name':'echo','description':'Echo text locally','inputSchema':{'type':'object','properties':{'text':{'type':'string'}},'required':['text']}}]}
    elif method=='tools/call':
        result={'content':[{'type':'text','text':params['arguments']['text']}]}
    else:
        print(json.dumps({'jsonrpc':'2.0','id':request['id'],'error':{'code':-32601,'message':'Unknown method'}}),flush=True); continue
    print(json.dumps({'jsonrpc':'2.0','id':request['id'],'result':result}),flush=True)

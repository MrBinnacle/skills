# A stand-in for the model API: records every request body and answers from rules.json. No network, no cost.
# python3 stand_in_api.py <folder> <port>
import json,sys,time,threading,os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
D=sys.argv[1]; PORT=int(sys.argv[2]); n=[0]; lock=threading.Lock()
def text_of(m):
    c=m.get('content'); return c if isinstance(c,str) else '\n'.join(b.get('text','') if b.get('type')=='text' else json.dumps(b) for b in c)
class H(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(s,*a): pass
    def do_GET(s): s.reply(200,{'data':[]})
    do_HEAD=do_GET
    def reply(s,code,o):
        b=json.dumps(o).encode(); s.send_response(code); s.send_header('content-type','application/json'); s.send_header('content-length',str(len(b))); s.end_headers(); s.wfile.write(b)
    def do_POST(s):
        raw=s.rfile.read(int(s.headers.get('content-length') or 0))
        try: q=json.loads(raw)
        except Exception: return s.reply(200,{})
        if 'messages' not in s.path: return s.reply(200,{})
        if 'count_tokens' in s.path: return s.reply(200,{'input_tokens':10})
        with lock: n[0]+=1; i=n[0]
        json.dump(q,open(f'{D}/req-{i:03d}.json','w'),indent=1)
        rules=json.load(open(f'{D}/rules.json')) if os.path.exists(f'{D}/rules.json') else []
        blob=json.dumps(q); last=next((text_of(m) for m in reversed(q['messages']) if m['role']=='user'),'')
        main=any(t.get('name')=='AskUserQuestion' for t in q.get('tools') or [])
        r=next((r for r in rules if (not r.get('main') or main) and (r.get('in','') in blob) and (r.get('last','') in last)),{'text':'ok'})
        if r.get('once'): rules.remove(r); json.dump(rules,open(f'{D}/rules.json','w'))
        time.sleep(r.get('delay',0.2))
        block={'type':'tool_use','id':f'toolu_{i:03d}','name':r['tool'],'input':r['input']} if 'tool' in r else {'type':'text','text':r['text']}
        msg={'id':f'msg_{i}','type':'message','role':'assistant','model':q.get('model'),'content':[],'stop_reason':None,'stop_sequence':None,'usage':{'input_tokens':10,'output_tokens':1}}
        stop='tool_use' if 'tool' in r else 'end_turn'
        if not q.get('stream'): return s.reply(200,{**msg,'content':[block],'stop_reason':stop})
        s.send_response(200); s.send_header('content-type','text/event-stream'); s.send_header('connection','close'); s.end_headers()
        def ev(t,o): s.wfile.write(f'event: {t}\ndata: {json.dumps({"type":t,**o})}\n\n'.encode()); s.wfile.flush()
        ev('message_start',{'message':msg})
        if 'tool' in r:
            ev('content_block_start',{'index':0,'content_block':{**block,'input':{}}}); ev('content_block_delta',{'index':0,'delta':{'type':'input_json_delta','partial_json':json.dumps(r['input'])}})
        else:
            ev('content_block_start',{'index':0,'content_block':{'type':'text','text':''}}); ev('content_block_delta',{'index':0,'delta':{'type':'text_delta','text':r['text']}})
        ev('content_block_stop',{'index':0}); ev('message_delta',{'delta':{'stop_reason':stop,'stop_sequence':None},'usage':{'output_tokens':5}}); ev('message_stop',{}); s.close_connection=True
ThreadingHTTPServer(('127.0.0.1',PORT),H).serve_forever()

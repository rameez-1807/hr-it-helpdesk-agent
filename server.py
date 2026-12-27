"""Web UI + chat API using only the Python standard library.

Run:  python3 server.py   ->  http://localhost:8000
POST /api/chat {"message": "...", "source": "text"|"voice"}
Voice transcripts hit the exact same endpoint, so guardrails apply equally.
"""
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent import HelpdeskAgent

BASE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("PORT", "8000"))

agent = HelpdeskAgent()
lock = threading.Lock()  # one MCP subprocess -> serialise requests

# Single-page chat UI. Voice uses the browser Web Speech API:
# SpeechRecognition = speech-to-text, speechSynthesis = text-to-speech.
# The voice transcript is POSTed to the same /api/chat endpoint as typed
# text, so the server-side guardrails apply to spoken input too.
INDEX_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>HR/IT Helpdesk Agent</title>
<style>
 body{font-family:system-ui,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem}
 #chat{border:1px solid #ccc;border-radius:8px;padding:1rem;height:380px;overflow-y:auto}
 .msg{margin:.5rem 0}.user{text-align:right;color:#1450a0}
 .meta{font-size:.75rem;color:#888}
 #row{display:flex;gap:.5rem;margin-top:.75rem}
 #input{flex:1;padding:.6rem}button{padding:.6rem 1rem;cursor:pointer}
</style></head><body>
<h2>HR/IT Helpdesk Agent</h2>
<p>Ask about leave, WFH, expenses, passwords - or try
<i>"How many leave days does employee E102 have left?"</i>
Use the mic button to ask by voice.</p>
<div id="chat"></div>
<div id="row">
 <input id="input" placeholder="Type your HR/IT question..." autofocus>
 <button id="mic" title="Ask by voice">&#127908; Speak</button>
 <button id="send">Send</button>
</div>
<script>
const chat=document.getElementById('chat'),input=document.getElementById('input');
function addMsg(text,cls,meta){
  const d=document.createElement('div');d.className='msg '+cls;d.textContent=text;
  if(meta){const m=document.createElement('div');m.className='meta';
    m.textContent=meta;d.appendChild(m);}
  chat.appendChild(d);chat.scrollTop=chat.scrollHeight;
}
async function ask(message,source){
  addMsg(message,'user');
  const res=await fetch('/api/chat',{method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({message,source})});
  const data=await res.json();
  addMsg(data.answer,'bot','via '+data.route+
    (data.sources.length?' | Sources: '+data.sources.join(', '):''));
  return data.answer;
}
document.getElementById('send').onclick=()=>{
  if(input.value.trim()){ask(input.value.trim(),'text');input.value='';}};
input.addEventListener('keydown',e=>{
  if(e.key==='Enter')document.getElementById('send').click();});
document.getElementById('mic').onclick=()=>{
  const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!SR){alert('Voice input needs Chrome/Edge (Web Speech API).');return;}
  const rec=new SR();rec.lang='en-IN';
  rec.onresult=async(ev)=>{
    const transcript=ev.results[0][0].transcript;
    const answer=await ask(transcript,'voice');
    const u=new SpeechSynthesisUtterance(answer);u.lang='en-IN';
    speechSynthesis.speak(u);
  };
  rec.start();
};
addMsg('Hi! I am the HR/IT helpdesk agent. How can I help?','bot');
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = INDEX_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/chat":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        with lock:
            result = agent.ask(payload.get("message", ""),
                               payload.get("source", "text"))
        body = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass  # keep console clean for the demo


if __name__ == "__main__":
    print(f"HR/IT Helpdesk Agent running at http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()

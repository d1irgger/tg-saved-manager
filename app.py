
#!/usr/bin/env python3
"""TG Saved Manager - Web UI (local only, 127.0.0.1)."""
import json, os, subprocess, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8769
VERSION = "2.0.4"
proc = None
log_lines = []
lock = threading.Lock()

def add_log(text):
    with lock:
        log_lines.append(text)
        del log_lines[:-2000]

def reader(pipe):
    for line in pipe:
        add_log(line.rstrip("\r\n"))

def start_tool(folder, script, first=None):
    global proc
    if proc and proc.poll() is None:
        add_log("已有任务在运行，先停止或等它结束。"); return False
    py = ROOT / folder / "runtime" / "python.exe"
    if not py.exists():
        py = ROOT / "2-screen-compare" / "runtime" / "python.exe"
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.Popen(
        [str(py), "-u", script], cwd=ROOT / folder, env=env,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    threading.Thread(target=reader, args=(proc.stdout,), daemon=True).start()
    if first:
        threading.Timer(0.7, lambda: send_line(first)).start()
    return True

def send_line(v):
    if proc and proc.poll() is None:
        proc.stdin.write(v + "\n"); proc.stdin.flush()
        add_log("> " + v)
    else:
        add_log("没有正在运行的任务。先点功能按钮。")

HTML = r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<title>Telegram Saved Manager v2.0.4</title>
<style>
*{box-sizing:border-box;margin:0;font-family:"Segoe UI Variable Text","Segoe UI","Microsoft YaHei UI",system-ui,sans-serif}
::-webkit-scrollbar{width:10px;height:10px}::-webkit-scrollbar-thumb{background:#c3d5e2;border-radius:5px;border:2px solid transparent;background-clip:content-box}
body{background:#edf2f6;color:#17212b;display:flex;height:100vh;overflow:hidden}
aside{width:236px;flex:none;background:#17212b;color:#dbe7ef;padding:26px 14px 16px;display:flex;flex-direction:column}
.logo{display:flex;gap:12px;align-items:center;padding:0 10px 22px}
.logo .dot{width:44px;height:44px;border-radius:50%;background:linear-gradient(160deg,#37b6f2,#1b8ac2);color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;box-shadow:0 8px 20px rgba(42,171,238,.4)}
.logo b{color:#fff;font-size:16px}.logo span{display:block;color:#8fa6b5;font-size:12px;margin-top:1px}
nav{display:flex;flex-direction:column;gap:4px}
nav button{border:0;background:transparent;color:#c4d6e2;text-align:left;padding:14px 16px;border-radius:11px;font-size:15px;cursor:pointer;transition:.15s}
nav button:hover{background:#21303d;color:#fff}
nav button.on{background:#2aabee;color:#fff;font-weight:600;box-shadow:0 8px 20px rgba(42,171,238,.35)}
.foot{margin-top:auto;color:#7e97a8;font-size:12px;padding:12px 16px;background:#1e2c38;border-radius:11px;line-height:1.65}
main{flex:1;display:flex;flex-direction:column;min-width:0}
header{display:flex;align-items:center;gap:16px;padding:18px 30px;background:rgba(255,255,255,.85);backdrop-filter:blur(16px);border-bottom:1px solid #dde7ee}
header h1{font-size:21px;font-weight:600;white-space:nowrap}
.proxybar{margin-left:auto;display:flex;align-items:center;gap:9px;background:#fff;border:1px solid #d7e4ec;border-radius:999px;padding:5px 6px 5px 16px}
.proxybar label{color:#5d6b76;font-size:13px;white-space:nowrap}
.proxybar input{border:0;outline:none;width:210px;font-size:13.5px;background:transparent}
.proxybar button{background:#2aabee;color:#fff;border:0;border-radius:999px;padding:8px 18px;cursor:pointer;font-size:13.5px}
.proxybar button:hover{background:#229ed9}
.content{flex:1;overflow:auto;padding:24px 30px}
.pipe{display:flex;align-items:center;gap:0;background:#fff;border:1px solid #e1eaf0;border-radius:18px;padding:20px 24px;box-shadow:0 10px 28px rgba(20,60,90,.06)}
.node{text-align:center;min-width:120px}
.node .ic{width:54px;height:54px;margin:0 auto 8px;border-radius:50%;background:#eaf6fd;color:#229ed9;display:flex;align-items:center;justify-content:center;font-size:24px}
.node b{display:block;font-size:14.5px}.node span{color:#7d8b95;font-size:12px}
.arrow{flex:1;text-align:center;color:#b9cdd9;font-size:20px}
.segbar{height:8px;background:#e8eff4;border-radius:4px;margin-top:8px;overflow:hidden}
.segbar i{display:block;height:100%;background:linear-gradient(90deg,#2aabee,#37b6f2);border-radius:4px;transition:width .5s}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:16px}
.sec{grid-column:1/-1;color:#5d6b76;font-size:13px;font-weight:600;letter-spacing:.6px;margin-top:8px}
button.act{background:#fff;border:1px solid #dbe5ec;border-radius:14px;height:52px;font-size:14.5px;cursor:pointer;transition:.15s;color:#17212b;box-shadow:0 2px 6px rgba(20,60,90,.04)}
button.act:hover{border-color:#2aabee;color:#0f6fa8;transform:translateY(-1px);box-shadow:0 10px 22px rgba(42,171,238,.16)}
button.pri{background:linear-gradient(90deg,#2aabee,#37b6f2);color:#fff;border-color:transparent;font-weight:600}
button.pri:hover{color:#fff;background:linear-gradient(90deg,#229ed9,#2aabee)}
.card{background:#fff;border:1px solid #e1eaf0;border-radius:18px;padding:20px;box-shadow:0 10px 28px rgba(20,60,90,.06);margin-top:16px}
.cfg{display:grid;grid-template-columns:86px 1fr 86px 1fr;gap:12px;align-items:center}
.cfg input,.cfg select{height:42px;border:1px solid #cfdde7;border-bottom:2px solid #b9cdd9;border-radius:9px;padding:0 12px;font-size:14px;width:100%;outline:none;background:#fbfdff}
.cfg input:focus,.cfg select:focus{border-bottom-color:#2aabee}
.cfg .row{grid-column:1/-1;display:grid;grid-template-columns:repeat(3,1fr);gap:11px}
.bigcards{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:16px}
.big{background:#fff;border:1px solid #e1eaf0;border-radius:18px;padding:24px;cursor:pointer;transition:.16s;box-shadow:0 10px 28px rgba(20,60,90,.06)}
.big:hover{border-color:#2aabee;transform:translateY(-2px);box-shadow:0 16px 34px rgba(42,171,238,.18)}
.big .ic{width:50px;height:50px;border-radius:15px;background:#eaf6fd;color:#229ed9;display:flex;align-items:center;justify-content:center;font-size:24px;margin-bottom:14px}
.big b{font-size:18px}.big p{color:#707579;margin-top:7px;line-height:1.65;font-size:13.5px}
.dock{margin:0 30px 20px;background:#17212b;color:#dbe7ef;border-radius:18px;padding:16px 20px;box-shadow:0 16px 36px rgba(15,35,50,.25)}
.dock .row{display:flex;align-items:center;gap:11px}
#statusDot{width:11px;height:11px;border-radius:50%;background:#31c453;flex:none}
#statusText{color:#fff;font-weight:600}#statusSub{color:#8fa6b5;font-size:13px}
.dock button{margin-left:auto;background:#21303d;color:#dbe7ef;border:1px solid #2e4254;border-radius:999px;padding:8px 18px;cursor:pointer}
.dock button:hover{border-color:#2aabee;color:#fff}
#events{margin-top:12px;display:flex;flex-direction:column;gap:7px;max-height:132px;overflow:auto}
#events div{background:#1e2c38;border-radius:10px;padding:8px 12px;font-size:13px;display:flex;gap:10px}
#log{display:none;margin-top:12px;max-height:220px;overflow:auto;white-space:pre-wrap;word-break:break-all;font-family:"Cascadia Mono",Consolas,monospace;font-size:12.5px;line-height:1.55;color:#b9cdd9}
dialog{border:1px solid #dbe5ec;border-radius:18px;padding:28px;width:440px;box-shadow:0 24px 64px rgba(10,40,60,.24)}
dialog::backdrop{background:rgba(20,40,55,.4)}
dialog h3{margin-bottom:15px;font-size:16px;line-height:1.55}
dialog input{width:100%;height:44px;border:1px solid #cfdde7;border-bottom:2px solid #2aabee;border-radius:9px;padding:0 12px;font-size:15px;outline:none}
dialog .row{display:flex;gap:10px;margin-top:20px;justify-content:flex-end}
dialog button{height:44px;padding:0 26px}
@media(max-width:1000px){.grid{grid-template-columns:repeat(3,1fr)}aside{width:200px}.proxybar input{width:140px}}
@media(max-width:780px){.grid{grid-template-columns:repeat(2,1fr)}.bigcards{grid-template-columns:1fr}.cfg{grid-template-columns:76px 1fr}}
</style></head><body>
<aside>
 <div class="logo"><div class="dot">&#9992;</div><div><b>Telegram</b><span>Saved Manager</span></div></div>
 <nav><button id="nav1" class="on" onclick="page(0)">收藏转移</button>
 <button id="nav2" onclick="page(1)">快筛 + 对比</button></nav>
 <div class="foot">本地运行 · 数据不出本机<br>版本 v2.0.4</div>
</aside>
<main>
 <header><h1 id="title">收藏转移</h1>
  <div class="proxybar"><label>共用代理</label><input id="proxy" placeholder="socks5://127.0.0.1:7897">
  <button onclick="saveProxy()">保存</button></div>
 </header>
 <div class="content">
  <section id="pageTdl">
   <div class="pipe">
    <div class="node"><div class="ic">&#128100;</div><b>账号 A</b><span>收藏</span></div>
    <div class="arrow">&#10132;<div class="segbar"><i id="barA" style="width:0"></i></div><span id="progA" style="font-size:12px;color:#7d8b95">未开始</span></div>
    <div class="node"><div class="ic">&#128101;</div><b>共有群组</b><span id="groupName">未选择</span></div>
    <div class="arrow">&#10132;<div class="segbar"><i id="barB" style="width:0"></i></div><span id="progB" style="font-size:12px;color:#7d8b95">未开始</span></div>
    <div class="node"><div class="ic">&#128100;</div><b>账号 B</b><span>收藏</span></div>
   </div>
   <div class="grid">
    <div class="sec">登录</div>
    <button class="act" onclick="tdlAction('loginA')">登录账号 A</button>
    <button class="act" onclick="tdlAction('loginB')">登录账号 B</button>
    <button class="act" onclick="loadGroups()">读取群组列表</button>
    <select id="tGroup" style="height:52px;border:1px solid #dbe5ec;border-radius:14px;padding:0 12px;background:#fff"></select>
    <div class="sec">转发</div>
    <button class="act" onclick="tdlAction('testA')">试转第一段</button>
    <button class="act pri" onclick="tdlAction('runA')">转发第一段</button>
    <button class="act" onclick="tdlAction('testB')">试转第二段</button>
    <button class="act pri" onclick="tdlAction('runB')">转发第二段</button>
    <div class="sec">设置</div>
    <input id="tDelay" type="number" min="200" max="3000" placeholder="每条间隔 ms" style="height:52px;border:1px solid #dbe5ec;border-radius:14px;padding:0 14px">
    <select id="tText" style="height:52px;border:1px solid #dbe5ec;border-radius:14px;padding:0 12px;background:#fff">
     <option value="0">只转媒体</option><option value="1">包含纯文字</option></select>
    <button class="act" onclick="saveTdl()">保存转移设置</button>
    <button class="act" onclick="selectGroup()">选定上方群组</button>
    <div class="sec">维护</div>
    <button class="act" onclick="tdlAction('reset')">重置进度</button>
    <button class="act" onclick="tdlAction('reexportA')">重新导出第一段清单</button>
    <button class="act" onclick="tdlAction('reexportB')">重新导出第二段清单</button>
    <button class="act" onclick="refreshStatus()">刷新进度</button>
   </div>
  </section>
  <section id="pageCfg" style="display:none">
   <div class="card"><div class="cfg">
    <label>api_id</label><input id="api_id">
    <label>api_hash</label><input id="api_hash" type="password">
    <label>手机号</label><input id="phone">
    <label>说明</label><div style="color:#707579;font-size:13px">代理在顶部共用栏设置；配置与登录两功能共用</div>
    <div class="row"><button class="act pri" onclick="saveCfg()">保存配置</button>
    <button class="act" onclick="run('screen')">元数据快筛</button>
    <button class="act" onclick="run('compare')">内容对比</button></div>
   </div></div>
   <div class="bigcards">
    <div class="big" onclick="run('screen')"><div class="ic">&#128269;</div><b>元数据快筛</b>
     <p>固定参考码率 / 借用群组基准，筛出疑似后半段缺失的视频，不下载文件。</p></div>
    <div class="big" onclick="run('compare')"><div class="ic">&#9878;</div><b>内容对比</b>
     <p>对比收藏与分享群组是否一致，在线 / 离线导出两种模式，报告可直达消息。</p></div>
   </div>
  </section>
 </div>
 <div class="dock">
  <div class="row"><span id="statusDot"></span><span id="statusText">就绪</span><span id="statusSub"></span>
   <button onclick="ask()">回答提示</button>
   <button onclick="send('y')" style="margin-left:0">是</button>
   <button onclick="send('n')" style="margin-left:0">否</button>
   <button onclick="stop()" style="margin-left:0">停止</button>
   <button onclick="log.style.display=log.style.display==='block'?'none':'block'" style="margin-left:0">原始日志</button>
  </div>
  <div id="events"></div><div id="log"></div>
 </div>
</main>
<dialog id="dlg"><h3 id="dlgTitle">回答提示</h3>
 <input id="dlgInput" placeholder="验证码 / 序号 / 数值">
 <div class="row"><button class="act" onclick="dlg.close()">取消</button>
 <button class="act pri" onclick="post('/api/answer',{v:dlgInput.value});dlg.close()">发送</button></div>
</dialog>
<script>
async function post(u,b){await fetch(u,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b||{})})}
function page(i){title.textContent=i?"快筛 + 对比":"收藏转移";
 pageTdl.style.display=i?"none":"block";pageCfg.style.display=i?"block":"none";
 nav1.className=i?"":"on";nav2.className=i?"on":"";if(i)loadCfg();else refreshStatus();}
function tdlAction(a){post("/api/tdl/action",{action:a})}
function run(k){post("/api/run",{k})}
function send(v){post("/api/answer",{v});post("/api/send",{v})}
function stop(){post("/api/stop")}
function ask(){dlgTitle.textContent="回答提示";dlgInput.value="";dlg.showModal();dlgInput.focus()}
dlgInput.addEventListener("keydown",e=>{if(e.key==="Enter"){post("/api/answer",{v:dlgInput.value});dlg.close()}});
function saveProxy(){post("/api/proxy",{proxy:proxy.value.trim()})}
async function loadCfg(){const c=await(await fetch("/api/config")).json();
 api_id.value=c.api_id||"";api_hash.value=c.api_hash||"";phone.value=c.phone||"";
 if(c.proxy&&!proxy.value)proxy.value=c.proxy;}
function saveCfg(){post("/api/config",{api_id:api_id.value,api_hash:api_hash.value,phone:phone.value,proxy:proxy.value.trim()})}
async function refreshStatus(){try{const r=await(await fetch("/api/tdl/status")).json();
 if(r.cfg.proxy&&document.activeElement!==proxy)proxy.value=r.cfg.proxy;
 tDelay.value=r.cfg.delay_ms||500;tText.value=r.cfg.include_text?"1":"0";
 groupName.textContent=r.cfg.group_name_a||"未选择";
 for(const seg of["A","B"]){const d=r[seg].done||0,t=r[seg].total||0;
  document.getElementById("prog"+seg).textContent=t?`${d} / ${t} · ${Math.floor(d*100/t)}%`:"未开始";
  document.getElementById("bar"+seg).style.width=(t?d*100/t:0)+"%";}}catch(e){}}
function saveTdl(){post("/api/tdl/settings",{proxy:proxy.value.trim(),delay_ms:+tDelay.value||500,include_text:tText.value==="1"})}
let groupList=[];
async function loadGroups(){const seg=prompt("用哪个账号读取群组？输入 A 或 B","A");if(!seg)return;
 const r=await(await fetch("/api/tdl/groups",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({segment:seg.toUpperCase()})})).json();
 if(r.error){alert("读取失败："+r.error);return}
 groupList=r.groups;tGroup.innerHTML=groupList.map((g,i)=>`<option value="${i}">[${g.type}] ${g.name}</option>`).join("");}
function selectGroup(){const g=groupList[+tGroup.value];if(!g){alert("先点读取群组列表");return}
 post("/api/tdl/select-group",{segment:"A",id:g.id,name:g.name});
 post("/api/tdl/select-group",{segment:"B",id:g.id,name:g.name});groupName.textContent=g.name;}
function setStatus(t,sub,color){statusText.textContent=t;statusSub.textContent=sub||"";statusDot.style.background=color||"#31c453";}
function addEvent(icon,text,color){const d=document.createElement("div");
 d.innerHTML=`<span style="color:${color||"#37b6f2"}">${icon}</span><span></span>`;
 d.lastChild.textContent=text;events.prepend(d);while(events.children.length>30)events.lastChild.remove();}
function parseEvent(line){const t=line.trim();if(!t)return;let m;
 if(m=t.match(/进度 (\d+)\/(\d+)（(\d+)%）(.*)/)){setStatus("转发中",`${m[1]} / ${m[2]} · ${m[3]}%${m[4]}`,"#37b6f2");refreshStatus();}
 else if(m=t.match(/第 (\d+) 批：(\d+)-(\d+) \/ (\d+)/)){setStatus("转发中",`第 ${m[1]} 批 · ${m[2]}-${m[3]} / ${m[4]}`,"#37b6f2");}
 else if(t.includes("登录完成")){setStatus("登录完成","","#31c453");addEvent("✓",t,"#31c453");}
 else if(t.includes("试转完成")||t.includes("本段处理完")){setStatus("已完成",t,"#31c453");addEvent("✓",t,"#31c453");refreshStatus();}
 else if(t.includes("跳过受保护")){addEvent("⤼",t,"#e8a13a");}
 else if(t.includes("失败")||t.includes("出错")||t.includes("未完成")){setStatus("需要注意",t,"#e5484d");addEvent("!",t,"#e5484d");}
 else if(t.includes("导出完成")||t.includes("已选群组")||t.includes("已保存")){addEvent("✓",t,"#31c453");}
 else if(t.includes("正在")||t.includes("开始")){setStatus("运行中",t,"#37b6f2");}
 else if(t==="—— 完成 ——"){setStatus("就绪","","#31c453");}}
let seen=0;
setInterval(async()=>{const r=await(await fetch("/api/log?from="+seen)).json();
 if(r.lines.length){log.textContent+=r.lines.join("\n")+"\n";seen=r.total;log.scrollTop=log.scrollHeight;r.lines.forEach(parseEvent);}},600);
let promptShown=false;
setInterval(async()=>{const r=await(await fetch("/api/prompt")).json();
 if(r.prompt&&!promptShown){promptShown=true;dlgTitle.textContent=r.prompt;dlgInput.value="";dlg.showModal();dlgInput.focus();}
 if(!r.prompt)promptShown=false;},800);
try{window.resizeTo(1280,800)}catch(e){}
setInterval(refreshStatus,5000);refreshStatus();
</script></body></html>
"""

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(200); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.path.startswith("/api/log"):
            frm = int(self.path.split("from=")[-1] or 0) if "from=" in self.path else 0
            with lock:
                self.reply(json.dumps({"lines": log_lines[frm:], "total": len(log_lines)}))
        elif self.path == "/api/tdl/status":
            self.reply(json.dumps(tdl_status(), ensure_ascii=False))
        elif self.path == "/api/prompt":
            self.reply(json.dumps({"prompt": _pending["prompt"]}, ensure_ascii=False))
        elif self.path == "/api/config":
            p = ROOT / "2-screen-compare" / "config.json"
            self.reply(p.read_text(encoding="utf-8") if p.exists() else "{}")
        else:
            self.reply(HTML, "text/html; charset=utf-8")
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/api/proxy":
            tf.ensure_dirs(); cfg = tf.load_config(); cfg["proxy"] = body.get("proxy", ""); tf.save_config(cfg)
            cp = ROOT / "2-screen-compare" / "config.json"
            c2 = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
            c2["proxy"] = body.get("proxy", "")
            cp.write_text(json.dumps(c2, ensure_ascii=False, indent=2), encoding="utf-8")
            add_log("共用代理已保存（转移 + 快筛/对比同步）。")
        elif self.path == "/api/tdl/action":
            tdl_action(body["action"])
        elif self.path == "/api/tdl/settings":
            tf.ensure_dirs(); cfg = tf.load_config(); cfg.update(body); tf.save_config(cfg)
            add_log("转移设置已保存。")
        elif self.path == "/api/tdl/groups":
            self.reply(json.dumps(tdl_groups(body["segment"]), ensure_ascii=False)); return
        elif self.path == "/api/tdl/select-group":
            tf.ensure_dirs(); cfg = tf.load_config(); seg = tf.SEGMENTS[body["segment"]]
            cfg[seg["group_key"]] = body["id"]; cfg[seg["group_name_key"]] = body["name"]
            tf.save_config(cfg); add_log(f"已选群组：{body['name']}")
        elif self.path == "/api/answer":
            _answer_q.put(body.get("v", ""))
        elif self.path == "/api/tdl":
            if proc and proc.poll() is None: send_line(str(body["n"]))
            else: start_tool("1-tdl-forward", "tdl_forward.py", str(body["n"]))
        elif self.path == "/api/run":
            start_tool("2-screen-compare", "metadata_screen.py" if body["k"] == "screen" else "tg_compare.py")
        elif self.path == "/api/send":
            send_line(body.get("v", ""))
        elif self.path == "/api/stop":
            if proc and proc.poll() is None:
                try: send_line("0")
                except Exception: pass
                threading.Timer(0.8, lambda: proc.poll() is None and proc.kill()).start()
                add_log("已停止。进度已按批保存，可断点续跑。")
        elif self.path == "/api/tdl/status":
            self.reply(json.dumps(tdl_status(), ensure_ascii=False))
        elif self.path == "/api/prompt":
            self.reply(json.dumps({"prompt": _pending["prompt"]}, ensure_ascii=False))
        elif self.path == "/api/config":
            p = ROOT / "2-screen-compare" / "config.json"
            p.write_text(json.dumps(body, ensure_ascii=False, indent=2), encoding="utf-8")
            add_log("配置已保存（只在本机）。")
        self.reply("{}")



# ---- tdl perfect-UI backend: drive tdl_forward functions, prompts via web dialog ----
import importlib.util, queue as _queue
_spec = importlib.util.spec_from_file_location("tdl_forward", ROOT / "1-tdl-forward" / "tdl_forward.py")
tf = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(tf)
_prompt_q = _queue.Queue(); _answer_q = _queue.Queue(); _pending = {"prompt": None}
def _ask(prompt, default=""):
    _pending["prompt"] = prompt; add_log(prompt)
    try: v = _answer_q.get(timeout=3600)
    except Exception: v = default
    _pending["prompt"] = None
    return v.strip() if v and v.strip() else default
def _confirm(prompt, default_no=True):
    v = _ask(prompt + (" [y/N]" if default_no else " [Y/n]")).lower()
    return v in ("y", "yes") if v else not default_no
tf.ask = _ask; tf.confirm = _confirm
tf.__dict__["print"] = lambda *a, **k: add_log(" ".join(str(x) for x in a))
_tdl_busy = {"on": False}
def tdl_action(action):
    if _tdl_busy["on"]:
        add_log("已有转移任务在运行。"); return
    def work():
        _tdl_busy["on"] = True
        try:
            tf.ensure_dirs(); cfg = tf.load_config()
            if action == "loginA": tf.do_login(cfg, "A")
            elif action == "loginB": tf.do_login(cfg, "B")
            elif action == "testA": tf.run_segment(cfg, "A", test=True)
            elif action == "runA": tf.run_segment(cfg, "A")
            elif action == "testB": tf.run_segment(cfg, "B", test=True)
            elif action == "runB": tf.run_segment(cfg, "B")
            elif action == "reset": tf.reset_progress()
            elif action in ("reexportA", "reexportB"):
                seg = "A" if action == "reexportA" else "B"
                gid = tf.ensure_group(cfg, seg)
                if gid and _confirm("重新导出会重置该段进度，已转的可能重复，确认？"):
                    tf.do_export(cfg, seg, gid, force=True)
            add_log("—— 完成 ——")
        except Exception as e:
            add_log(f"出错：{type(e).__name__}: {e}")
        finally:
            _tdl_busy["on"] = False; _pending["prompt"] = None
    threading.Thread(target=work, daemon=True).start()

def tdl_groups(segment):
    tf.ensure_dirs(); cfg = tf.load_config()
    code, out = tf.run_tdl(cfg, tf.SEGMENTS[segment]["ns"], ["chat", "ls", "-o", "json"], capture=True)
    if code != 0: return {"error": out[-500:]}
    s, e = out.find("["), out.rfind("]")
    try: chats = json.loads(out[s:e+1])
    except Exception as ex: return {"error": str(ex)}
    return {"groups": [{"id": str(c.get("id")), "name": c.get("visible_name") or "-",
                         "type": c.get("type")} for c in chats if c.get("type") in ("group", "channel")]}

def tdl_status():
    tf.ensure_dirs(); cfg = tf.load_config(); out = {"cfg": cfg, "busy": _tdl_busy["on"]}
    for seg in ("A", "B"):
        out[seg] = tf.load_json(tf.SEGMENTS[seg]["state"], {"done": 0, "total": 0})
    return out

if __name__ == "__main__":
    add_log(f"Telegram Saved Manager v{VERSION} 就绪。")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://127.0.0.1:{PORT}"
    # Edge app mode = independent window without browser chrome
    edge = Path(os.environ.get("ProgramFiles(x86)", "")) / "Microsoft/Edge/Application/msedge.exe"
    if edge.exists():
        subprocess.Popen([str(edge), f"--app={url}", "--window-size=1280,800", "--start-maximized"])
    else:
        webbrowser.open(url)
    srv.serve_forever()

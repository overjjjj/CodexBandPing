import hashlib, hmac, ipaddress, json, os, queue, re, secrets, socket, threading, time
from pathlib import Path
import tkinter as tk
from tkinter import ttk

ROOT = Path(os.getenv("CODEX_HOME") or Path.home()/".codex").expanduser().resolve() / "sessions"
LAN = [ipaddress.ip_network(x) for x in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]

def settings(address, key):
    addr = ipaddress.IPv4Address(address.strip()) if address.strip() else None
    key = key.replace(" ", "").upper()
    if (addr and not any(addr in net for net in LAN)) or not re.fullmatch("[0-9A-F]{16}", key):
        raise ValueError
    return str(addr) if addr else "", key.encode("ascii")

import ctypes as ct
import logging, sys, subprocess
from logging.handlers import RotatingFileHandler

HOME = Path(os.environ["LOCALAPPDATA"]) / "CodexBandPing"
PAIR = HOME / "pair.dat"

import sqlite3,contextlib,base64
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

OPTIONS=HOME/"selection.json"
SOURCES=("user","agent_created_thread","agent_forked_thread")
def project(path):
    p=Path((path or "").removeprefix("\\\\?\\"))
    if re.search(r"/work/\d{4}-\d{2}-\d{2}/",p.as_posix(),re.I):
        return "独立对话"
    return p.name or "独立对话"

def catalog():
    db=ROOT.parent/"state_5.sqlite"
    with contextlib.closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True,timeout=0.5)) as con:
        rows=con.execute("""select id,cwd,name from threads where archived=0
            and thread_source in (?,?,?) order by recency_at_ms desc""",SOURCES)
        return {i:(project(cwd)," ".join((name or "").split())[:128] or "对话 "+i[-6:]) for i,cwd,name in rows}

class Rules:
    def __init__(self):
        self.default=True
        self.groups={}
        self.chats={}
        if OPTIONS.exists():
            data=json.loads(OPTIONS.read_text(encoding="utf8"))
            self.default=data["default"]
            self.groups=data["groups"]
            self.chats=data["chats"]
    def save(self):
        tmp=OPTIONS.with_suffix(".tmp")
        tmp.write_text(json.dumps(vars(self),ensure_ascii=False),encoding="utf8")
        tmp.replace(OPTIONS)
    def group(self,p):
        return self.groups.get(p,self.default)
    def on(self,p,i):
        return self.chats.get(i,self.group(p))
    def set_group(self,p,enabled,items):
        self.groups[p]=enabled
        for i,(group,_) in items.items():
            if group==p:self.chats.pop(i,None)

def caption(p,t,i):
    def clip(s,n):
        return s if len(s)<=n else s[:n-1]+"…"
    return f"{clip(p,18)} · {clip(t,34)}  #{i[-5:]} 完成"

def note_body(key,nonce,text):
    head=f"note:{int(time.time())}:{nonce}".encode()
    iv=secrets.token_bytes(12)
    cipher=AESGCM(hashlib.sha256(b"band14:"+key).digest())
    return head+b":"+base64.urlsafe_b64encode(iv+cipher.encrypt(iv,text.encode(),head))

class Blob(ct.Structure):
    _fields_ = [('size',ct.c_uint32),('ptr',ct.c_void_p)]

def protect(data, decrypt=False):
    buf = ct.create_string_buffer(data)
    src = Blob(len(data),ct.addressof(buf))
    out = Blob()
    crypt = ct.windll.crypt32
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    if not fn(ct.byref(src),None,None,None,None,1,ct.byref(out)):
        raise ct.WinError()
    try:
        return ct.string_at(out.ptr,out.size)
    finally:
        ct.windll.kernel32.LocalFree(ct.c_void_p(out.ptr))

def save(addr,key):
    tmp = PAIR.with_suffix('.tmp')
    tmp.write_bytes(protect(addr.encode()+b' '+key))
    tmp.replace(PAIR)

def load():
    address, key = protect(PAIR.read_bytes(),True).decode().split()
    return settings(address,key)

def discovery_addresses():
    script = """
    foreach($n in [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()){
        if($n.OperationalStatus -ne 'Up' -or $n.NetworkInterfaceType -notin 'Wireless80211','Ethernet'){continue}
        $info=$n.GetIPProperties()
        if(!$info.GatewayAddresses.Count){continue}
        foreach($a in $info.UnicastAddresses){
            if($a.Address.AddressFamily -eq 'InterNetwork'){"$($a.Address)/$($a.IPv4Mask)"}
        }
    }"""
    try:
        exe = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        result = subprocess.check_output([exe,"-NoProfile","-NonInteractive","-Command",script],
            creationflags=subprocess.CREATE_NO_WINDOW,timeout=4,stderr=subprocess.DEVNULL)
        for line in result.decode("ascii").splitlines():
            nic = ipaddress.ip_interface(line)
            if nic.network.prefixlen<=30 and any(nic.network.subnet_of(net) for net in LAN):
                yield str(nic.network.broadcast_address),str(nic.ip)
    except (OSError,ValueError,subprocess.SubprocessError):
        logging.warning("无法获取局域网广播地址")

def exchange(addr,key,kind,nonce,broadcast=False):
    if broadcast and kind != 'ping':
        raise ValueError
    body = note_body(key,nonce,kind[1]) if isinstance(kind,tuple) else f"{kind}:{int(time.time())}:{nonce}".encode()
    def sign(data):
        return hmac.new(key,data,hashlib.sha256).hexdigest().encode()
    packet = body+b':'+sign(body)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        if broadcast:
            s.bind((broadcast,0))
            s.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            s.setsockopt(socket.IPPROTO_IP,socket.IP_MULTICAST_IF,socket.inet_aton(broadcast))
            s.sendto(packet,("239.255.41.86",41862))
        s.sendto(packet,(addr,41862))
        deadline = time.monotonic()+1.3
        while time.monotonic()<deadline:
            s.settimeout(max(0.01,deadline-time.monotonic()))
            data,(host,port) = s.recvfrom(128)
            if port!=41862 or (not broadcast and addr!=host):
                continue
            if hmac.compare_digest(data,sign(b'ack:'+body)):
                return host

def attempt(addr,key,kind,nonce,broadcast=False):
    try:
        return exchange(addr,key,kind,nonce,broadcast)
    except OSError:
        return None

def deliver(addr,key,kind,nonce):
    if addr and attempt(addr,key,kind,nonce):
        return addr
    for target,local in discovery_addresses():
        found = attempt(target,key,"ping",secrets.token_hex(12),local)
        if found and any(ipaddress.ip_address(found) in net for net in LAN):
            if kind=="ping" or attempt(found,key,kind,nonce):
                return found
    return None

class Events:
    def __init__(self, root):
        self.root = root
        self.pos = {}
        self.started = time.time()
        for p in root.rglob("rollout-*.jsonl"):
            try:
                self.pos[p] = p.stat().st_size
            except OSError:
                pass
        self.allowed = {}
        self.seen = set()

    def poll(self):
        completed = []
        for p in self.root.rglob("rollout-*.jsonl"):
            if self.allowed.get(p) is False:
                continue
            try:
                size = p.stat().st_size
                offset = self.pos.get(p,0)
                if size == offset:
                    continue
                with p.open("rb") as f:
                    if p not in self.allowed or size < offset:
                        line = f.readline()
                        if not line.endswith(b"\n"):
                            continue
                        try:
                            m = json.loads(line)["payload"]
                        except (ValueError,KeyError):
                            continue
                        self.allowed[p] = ((m.get("id",p.stem),project(m.get("cwd"))) if
                            m.get("originator")=="Codex Desktop" and m.get("thread_source") in SOURCES else False)
                        if not self.allowed[p]:
                            continue
                        if size < offset:
                            self.pos[p] = size
                            continue
                    f.seek(offset)
                    while f.tell() < size:
                        line = f.readline()
                        if not line.endswith(b"\n"):
                            break
                        self.pos[p] = f.tell()
                        if b'task_complete' not in line:
                            continue
                        try:
                            obj = json.loads(line)
                        except ValueError:
                            continue
                        data = obj.get("payload") or {}
                        if obj.get("type")!="event_msg" or data.get("type")!="task_complete":
                            continue
                        tid = data.get("turn_id")
                        if tid and tid not in self.seen and float(data.get("completed_at") or 0)>=self.started-1:
                            self.seen.add(tid)
                            completed.append(self.allowed[p])
            except (OSError,ValueError,AttributeError):
                logging.warning("单个会话暂时无法读取，继续监听")
        return completed

def monitor(commands,replies,rules):
    def report(text):
        logging.info(text)
        replies.put(("status",time.strftime("%H:%M:%S  ")+text))
    cfg = None
    if PAIR.exists():
        try:
            cfg = load()
            replies.put(("saved",cfg[0]))
            report("已载入配对，正在连接")
        except (OSError,ValueError):
            report("无法读取配对，请重新输入")
    events = None
    pending = []
    next_try = 0
    last_list = 0
    items = {}
    while True:
        try:
            cmd = commands.get(timeout=1)
        except queue.Empty:
            cmd = None
        if cmd == 'forget':
            try:
                PAIR.unlink(missing_ok=True)
            except OSError:
                report("无法删除配对文件")
                continue
            cfg = None
            pending.clear()
            replies.put(("saved",None))
            report("已取消配对，等待重新连接")
        elif cmd:
            address,raw = cmd
            try:
                if not raw and cfg:
                    raw = cfg[1].decode()
                candidate = settings(address,raw)
            except ValueError:
                report("请核对手机地址及 16 位配对码")
                continue
            report("正在测试手机通知")
            hit = deliver(*candidate,"test",secrets.token_hex(12))
            if not hit:
                report("测试未收到回执，请检查手机接收、地址和配对码")
                continue
            if cfg and candidate[1]!=cfg[1]:
                pending.clear()
            cfg = (hit,candidate[1])
            replies.put(("saved",hit))
            try:
                save(*cfg)
                report("测试已回执，配对已保存")
            except OSError:
                report("测试成功，但保存配对失败")
            next_try = time.monotonic()+60
        if not ROOT.is_dir():
            report("未找到会话目录，请检查 CODEX_HOME")
            continue
        if events is None:
            events = Events(ROOT)
            logging.info("监听启动，会话数量 %d",len(events.pos))
        completed = events.poll()
        if completed or time.monotonic()-last_list>12 or not last_list:
            last_list=time.monotonic()
            try:
                updated=catalog()
                if list(updated.items())!=list(items.items()):
                    items=updated
                    replies.put(("items",items))
            except sqlite3.Error:
                logging.warning("对话目录暂时不可读")
        for i,p in completed:
            if i not in items:
                items={i:(p,"对话 "+i[-6:]),**items}
                replies.put(("items",items))

        if not cfg:
            continue
        now = time.monotonic()
        for i,p in completed:
            p,title=items[i]
            if rules.on(p,i):
                pending.append((now,secrets.token_hex(12),i,p,title))
                report("检测到回复完成，正在发送")
                next_try=0
        pending=[v for v in pending if rules.on(v[3],v[2])]
        while pending and now-pending[0][0]>600:
            pending.pop(0)
            report("一条提醒离线超过 10 分钟，已过期")
        if now < next_try:
            continue
        if pending:
            _,nonce,i,p,title=pending[0]
            text=caption(p,title,i)
            hit=deliver(*cfg,("note",text),nonce)
            if not hit and attempt(*cfg,"done",nonce):
                hit=cfg[0]
                logging.info("兼容旧版，已发送简短提醒")
        else:
            hit=deliver(*cfg,"ping",secrets.token_hex(12))
        if not hit:
            report("未收到手机回执，自动重连中，待发 %d 条"%len(pending))
            next_try = now+10
            continue
        if hit!=cfg[0]:
            cfg = (hit,cfg[1])
            replies.put(("saved",hit))
            try:
                save(*cfg)
            except OSError:
                report("新地址保存失败")
        if pending:
            pending.pop(0)
            report("完成提醒已获手机回执")
            replies.put(("recent",text))
        else:
            report("手机在线，正在监听 Codex")
        next_try = now+(2 if pending else 60)

def main():
    kernel = ct.WinDLL("kernel32",use_last_error=True)
    kernel.CreateMutexW.restype = ct.c_void_p
    mutex = kernel.CreateMutexW(None,False,"Local\\CodexBandPing13")
    if mutex and ct.get_last_error()==183:
        from tkinter import messagebox
        messagebox.showinfo("手环提醒","程序已在运行，请从任务栏打开。")
        return
    HOME.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(message)s",
        handlers=[RotatingFileHandler(HOME/"status.log",maxBytes=131072,backupCount=1,encoding="utf8")])
    win=tk.Tk()
    win.title("Codex · 手环提醒 1.4")
    try:
        rules=Rules()
    except (OSError,ValueError,KeyError):
        from tkinter import messagebox
        messagebox.showerror("提醒范围","选择文件无法读取。为避免误发，程序暂未启动。")
        return
    commands,replies=queue.Queue(),queue.Queue()
    interface(win,rules,commands,replies)
    def run():
        try:
            monitor(commands,replies,rules)
        except Exception as e:
            logging.error("监听停止 %s",type(e).__name__)
            replies.put(("status","监听异常，请关闭后重新启动"))
    threading.Thread(target=run,daemon=True).start()
    if "--startup" in sys.argv and PAIR.exists():
        win.iconify()
    win.mainloop()

def interface(win,rules,commands,replies):
    from tkinter import messagebox
    ink="#153834"; muted="#526962"; teal="#006759"; soft="#e0f2eb"; light="#f2f7f5"
    win.geometry("960x650")
    win.minsize(800,520)
    win.configure(bg="white")
    font="Microsoft YaHei UI"
    win.option_add("*Font",(font,10))
    def area(parent,bg="white",**pack):
        f=tk.Frame(parent,bg=bg)
        f.pack(**pack)
        return f
    def label(parent,text="",size=10,color=ink,bold=False,**kw):
        return tk.Label(parent,text=text,bg=parent["bg"],fg=color,anchor="w",
                        font=(font,size,"bold" if bold else "normal"),**kw)
    def button(parent,text,fn,primary=False):
        return tk.Button(parent,text=text,command=fn,relief="flat",bd=0,padx=13,pady=6,
            bg=teal if primary else light,fg="white" if primary else teal,cursor="hand2",
            activebackground=soft,activeforeground=ink,highlightthickness=1)
    def check(parent,text,var,fn):
        return tk.Checkbutton(parent,text=text,variable=var,command=fn,bg=parent["bg"],
            fg=ink,activebackground=soft,anchor="w",pady=4,cursor="hand2")
    def entry(parent,**kw):
        return tk.Entry(parent,relief="flat",highlightthickness=1,highlightbackground="#acc3ba",
                        highlightcolor=teal,bg="white",fg=ink,**kw)
    status=tk.StringVar(value="正在启动" if PAIR.exists() else "请先连接手机")
    recent=tk.StringVar(value="暂无完成提醒")
    stats=tk.StringVar()
    items={}
    current=""
    search=tk.StringVar()
    active=tk.BooleanVar(value=rules.default)
    top=area(win,"#104c43",fill="x")
    label(top,"手环提醒",16,"white",True).pack(side="left",padx=(22,12),pady=14)
    label(top,"Codex   /   1.4",10,"#cce8e1").pack(side="left")
    button(top,"设备与配对",lambda:device()).pack(side="right",padx=20)
    label(top,color="white",textvariable=status).pack(side="right")
    footer=area(win,light,side="bottom",fill="x")
    button(footer,"查看记录",lambda:os.startfile(HOME/"status.log")).pack(side="right",padx=13,pady=8)
    label(footer,"最近送达手机",10,muted).pack(side="left",padx=(20,12))
    label(footer,textvariable=recent).pack(side="left",fill="x",expand=True)
    left=area(win,light,side="left",fill="y")
    left.configure(width=280);left.pack_propagate(False)
    label(left,"项目",13,ink,True).pack(anchor="w",padx=17,pady=(18,10))
    defaults=area(left,light,side="bottom",fill="x",padx=12,pady=10)
    check(defaults,"新项目默认提醒",active,lambda:change_default()).pack(anchor="w")
    allbar=area(defaults,light,fill="x",pady=(4,0))
    button(allbar,"全部开启",lambda:bulk(True)).pack(side="left")
    button(allbar,"全部关闭",lambda:bulk(False)).pack(side="right")
    right=area(win,fill="both",expand=True,padx=22,pady=16)
    heading=label(right,"全部对话",14,ink,True)
    heading.pack(anchor="w")
    meta=area(right,fill="x",pady=(3,9))
    label(meta,textvariable=stats,color=muted).pack(side="left")
    inherit=tk.BooleanVar()
    def inherit_changed():
        for i,(p,t) in items.items():
            if p==current:rules.chats.setdefault(i,rules.on(p,i))
        rules.groups[current]=inherit.get()
        save()
    new_chat=check(meta,"新对话默认提醒",inherit,inherit_changed)
    bar=area(right,fill="x")
    label(bar,"搜索",color=muted).pack(side="left",padx=(0,10))
    entry(bar,textvariable=search).pack(side="left",fill="x",expand=True,ipady=5)
    button(bar,"清空",lambda:search.set("")).pack(side="right",padx=(8,0))
    note=label(right,"勾选即时保存。左侧控制整个项目，右侧可单独调整。",9,muted)
    note.pack(side="bottom",anchor="w",pady=(8,0))
    def scroll(parent):
        box=area(parent,parent["bg"],fill="both",expand=True,pady=6)
        cv=tk.Canvas(box,bg=box["bg"],bd=0,highlightthickness=0,width=1,height=1)
        sb=ttk.Scrollbar(box,command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");cv.pack(fill="both",expand=True)
        inside=tk.Frame(cv,bg=box["bg"])
        wid=cv.create_window(0,0,anchor="nw",window=inside)
        inside.bind("<Configure>",lambda e:cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>",lambda e:cv.itemconfigure(wid,width=e.width))
        return cv,inside
    pc,projects=scroll(left)
    cc,rows=scroll(right)
    def wheel(e):
        for c in (pc,cc):
            if str(e.widget).startswith(str(c)) and c.bbox("all") and c.bbox("all")[3]>c.winfo_height():
                c.yview_scroll(-int(e.delta/120)*2,"units")
    win.bind("<MouseWheel>",wheel)
    def save():
        try:rules.save()
        except OSError:messagebox.showerror("保存失败","未能保存提醒范围，请检查本机用户目录权限。")
    def bulk(value):
        rules.default=value;active.set(value)
        rules.groups.clear();rules.chats.clear()
        save();render()
    def change_default():
        for p,t in items.values():
            rules.groups.setdefault(p,rules.default)
        rules.default=active.get()
        save()
    def choose(p):
        nonlocal current
        current=p
        search.set("")
    def group(p,enabled):
        rules.set_group(p,enabled,items)
        save();render()
    def toggle(i,p,var):
        rules.chats[i]=var.get()
        save();sidebar()
    def sidebar():
        for w in projects.winfo_children():w.destroy()
        groups=sorted(set(p for p,t in items.values()),key=str.casefold)
        for p in [""]+groups:
            bg=soft if current==p else light
            row=area(projects,bg,fill="x",pady=1)
            sub=[rules.on(g,i) for i,(g,t) in items.items() if not p or p==g]
            if p:
                value=1 if all(sub) else -1 if any(sub) else 0
                var=tk.IntVar(value=value)
                box=check(row,"",var,lambda p=p,v=var:group(p,v.get()==1))
                box.configure(tristatevalue=-1)
                box.var=var
                box.pack(side="left",padx=(10,0))
            label(row,f"{sum(sub)}/{len(sub)}",9,teal).pack(side="right",padx=(2,9))
            btn=tk.Button(row,text=p or "全部对话",anchor="w",command=lambda p=p:choose(p),
                bg=bg,fg=ink,activebackground=soft,relief="flat",bd=0,cursor="hand2",
                font=(font,10,"bold" if p==current else "normal"),padx=3 if p else 16,pady=9,wraplength=183,justify='left')
            btn.pack(side="left",fill="x",expand=True)
        sub=[rules.on(p,i) for i,(p,t) in items.items() if not current or p==current]
        stats.set(f"已开启 {sum(sub)} / {len(sub)} 个对话    ·    按最近活动排序")
    def render(reset=False):
        y=cc.yview()[0]
        sidebar()
        heading.config(text=current or "全部对话")
        if current:
            inherit.set(rules.group(current))
            new_chat.pack(side="right")
        else:
            new_chat.pack_forget()
        for w in rows.winfo_children():w.destroy()
        q=search.get().strip().casefold()
        for i,(p,t) in items.items():
            if (current and p!=current) or q not in f"{p} {t} {i[-5:]}".casefold():continue
            row=area(rows,fill="x")
            label(row,"#"+i[-5:],9,muted).pack(side="right",padx=9)
            var=tk.BooleanVar(value=rules.on(p,i))
            cb=check(row,t if current else p+"   /   "+t,var,lambda i=i,p=p,v=var:toggle(i,p,v))
            cb.configure(justify="left",pady=11,wraplength=max(295,cc.winfo_width()-108))
            cb.var=var
            cb.pack(fill="x",expand=True)
            tk.Frame(rows,bg="#e4ece8",height=1).pack(fill="x")
        if not rows.winfo_children():
            label(rows,"没有匹配的对话" if q else "等待对话索引",11,muted).pack(pady=30)
        rows.update_idletasks()
        cc.yview_moveto(0 if reset else y)
    search.trace_add("write",lambda *_:render(True))
    def resize(e):
        for row in rows.winfo_children():
            for child in row.winfo_children():
                if isinstance(child,tk.Checkbutton):child.config(wraplength=max(295,e.width-108))
    cc.bind("<Configure>",resize,add="+")
    address=tk.StringVar()
    panel=None
    def device():
        nonlocal panel
        if panel and panel.winfo_exists():
            panel.lift();return
        panel=tk.Toplevel(win,bg="white");panel.title("设备与配对")
        panel.transient(win);panel.resizable(False,False)
        f=area(panel,padx=24,pady=20)
        label(f,"连接手机",15,ink,True).pack(anchor="w")
        label(f,"手机 Wi-Fi 地址（留空自动发现）",color=muted).pack(anchor="w",pady=(14,5))
        ip=entry(f,width=42);ip.insert(0,address.get());ip.pack(fill="x",ipady=6)
        label(f,"配对码（已配对时留空）",color=muted).pack(anchor="w",pady=(14,5))
        code=entry(f,show="•");code.pack(fill="x",ipady=6)
        def test():
            commands.put((ip.get(),code.get()))
            code.delete(0,"end")
        def forget():
            if messagebox.askyesno("忘记配对","删除本机保存的配对并停止发送？",parent=panel):
                commands.put("forget");ip.delete(0,"end")
        actions=area(f,fill="x",pady=16)
        button(actions,"测试并保存配对",test,True).pack(side="left")
        button(actions,"忘记配对",forget).pack(side="right")
        label(f,textvariable=status,color=teal,wraplength=350).pack(anchor="w")
        label(f,"请保持同一局域网。配对码仅在当前用户下加密保存。",9,muted).pack(anchor="w",pady=(8,0))
    def refresh():
        nonlocal items,current
        while not replies.empty():
            what,value=replies.get()
            if what=="items":
                items=value
                if current not in [p for p,t in items.values()]:current=""
                render()
            elif what=="status":status.set(value)
            elif what=="recent":recent.set(value)
            elif what=="saved":address.set(value or "")
        win.after(250,refresh)
    refresh()
    if not PAIR.exists():win.after(350,device)

if __name__=="__main__":
    main()

import unittest, tempfile, json, time, runpy, os, secrets, base64, hashlib
from pathlib import Path
from unittest.mock import patch, Mock
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

class BandPingTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        with patch.dict(os.environ, CODEX_HOME=str(self.root), LOCALAPPDATA=str(self.root)):
            self.app = runpy.run_path(str(Path(__file__).resolve().parents[1] / "windows/BandPing.pyw"))
        self.g = self.app["monitor"].__globals__
        self.app["HOME"].mkdir()
        self.app["ROOT"].mkdir()

    def test_skip_history_internal_and_duplicates(self):
        def row(kind, **data):
            return json.dumps(dict(type=kind, payload=data))+"\n"
        main = self.app["ROOT"] / "rollout-1.jsonl"
        meta = row("session_meta", originator="Codex Desktop", thread_source="user", id="sample", cwd="demo")
        done = row("event_msg", type="task_complete", completed_at=time.time(), turn_id="new")
        main.write_text(meta+done.replace("new","old"))
        events = self.app["Events"](self.app["ROOT"])
        (main.parent / "rollout-2.jsonl").write_text(meta.replace("user","subagent")+done)
        with main.open("a") as out:
            out.write(row("event_msg",type="turn_aborted")+done[:-1])
        self.assertEqual(events.poll(),[])
        with main.open("a") as out:
            out.write("\n"+done)
        self.assertEqual(events.poll(),[("sample","demo")])
        self.assertEqual(events.poll(),[])

    def test_saved_exceptions(self):
        r = self.app["Rules"]()
        r.default = False
        r.set_group("A",True,{"a":("A","demo")})
        r.chats["a"] = False
        r.save()
        saved = self.app["Rules"]()
        self.assertTrue(saved.on("A","new"))
        self.assertFalse(saved.on("A","a"))
        self.assertFalse(saved.on("B","new"))

    def test_discovery_only_broadcasts_ping(self):
        self.g["discovery_addresses"] = lambda:[("192.168.1.255","192.168.1.2")]
        self.g["attempt"] = Mock(side_effect=[None,"192.168.1.5","192.168.1.5"])
        result=self.app["deliver"]("192.168.1.3",secrets.token_bytes(16),("note","example"),secrets.token_hex(12))
        self.assertEqual(result,"192.168.1.5")
        calls=self.g["attempt"].call_args_list
        self.assertEqual(calls[1].args[2],"ping")
        self.assertEqual(calls[0].args[3],calls[2].args[3])

    def test_title_roundtrip(self):
        key=secrets.token_hex(8).upper().encode()
        title="星图 · 生成缩略图"
        packet=self.app["note_body"](key,secrets.token_hex(12),title)
        head,data=packet.rsplit(b":",1)
        binary=base64.urlsafe_b64decode(data)
        box=AESGCM(hashlib.sha256(b"band14:"+key).digest())
        self.assertEqual(box.decrypt(binary[:12],binary[12:],head).decode(),title)

if __name__=="__main__":
    unittest.main()

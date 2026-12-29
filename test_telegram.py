"""Offline tests. Fake TDLib output only. No session files or Telegram account needed."""
import io
import os
from pathlib import Path
import queue
import tempfile
import unittest
from unittest.mock import patch
from telegram_client import Client, Telegram, read_commands, publish


def message(chat, mid, at, text="texto"):
    return dict(chat_id=chat, id=mid, date=at, content={"@type": "messageText", "text": {"text": text}}, is_outgoing=False)


class Dialogs(unittest.TestCase):
    def setUp(self):
        self.requests, self.ui = [], {}
        self.app = Telegram(self.requests.append, self.ui.update)
        self.app.ready = True
        self.app.command({"tg_cmd": "0"})
        for cid in (-1000123456789, 9):
            self.event("updateNewChat", chat=dict(id=cid,title=str(cid),positions=[{"list":{"@type":"chatListMain"},"order":"7"}]))

    def event(self, kind, **args):
        self.app.update({"@type":kind, **args})
        self.app.render()

    def cmd(self, action, **args):
        token = str(int(self.app.last_command)+1)
        self.app.command(dict(tg_cmd=token, tg_action=action, **args))
        self.app.render()

    def test_late_message_and_duplicate(self):
        self.cmd("pick",tg_target="9")
        for i in (2, 1, 3, 2):
            self.event("updateNewMessage",message=message(9,i,1700000000+i,str(i)))
        self.assertEqual([self.ui[f"tg_text{i}"] for i in range(1,4)], ["3","2","1"])
        self.assertEqual(self.ui["tg_n"],3)
        self.assertEqual(self.ui["tg_preview1"],"3")
        self.event("updateNewMessage",message=message(-1000123456789,4,1700000008,"outra"))
        self.assertEqual(self.ui["tg_id1"],"-1000123456789")
        self.assertEqual(self.ui["tg_n"],3)

    @patch("telegram_client.choose_file", return_value="chosen.txt")
    def test_file_target(self, picker):
        self.cmd("pick", tg_target="9")
        self.cmd("attach", tg_target="8")
        picker.assert_not_called()
        self.cmd("attach", tg_target="9")
        self.assertEqual(self.requests[-1]["input_message_content"]["document"]["path"], "chosen.txt")
        m = message(9, 53, 100)
        m["content"] = {"@type":"messageDocument", "document":{"file_name":"../x.pdf","document":{"id":87}}}
        self.event("updateNewMessage", message=m)
        self.cmd("save", tg_target="9", tg_file=self.ui["tg_file1"])
        request = self.requests[-1]
        self.assertEqual(request["file_id"], 87)
        self.cmd("back")
        self.event("file", id=87, local={"is_downloading_completed":True}, **{"@extra":request["@extra"]})
        picker.assert_called_once()

    def test_history_after_switch(self):
        self.cmd("pick",tg_target="9")
        earlier = self.requests[-1]["@extra"]
        self.cmd("pick",tg_target="-1000123456789")
        self.event("messages",messages=[message(9,1,10)], **{"@extra":earlier})
        self.assertEqual(self.ui["tg_n"],0)

    def test_edit_and_deletion_during_request(self):
        self.cmd("pick",tg_target="9")
        cursor = self.requests[-1]["@extra"]
        self.event("updateDeleteMessages",chat_id=9,message_ids=[1])
        self.event("updateMessageContent",chat_id=9,message_id=2,new_content=message(9,2,10,"editada")["content"])
        self.event("messages",messages=[message(9,1,10),message(9,2,10)], **{"@extra":cursor})
        self.assertEqual((self.ui["tg_n"],self.ui["tg_text1"]),(1,"editada"))

    def test_page_and_duplicate_send(self):
        self.cmd("pick",tg_target="9")
        self.event("messages",messages=[message(9,i,50,str(i)) for i in range(1,72)], **{"@extra":self.requests[-1]["@extra"]})
        first_focus = self.ui["tg_focus"]
        self.cmd("older")
        self.assertGreater(self.ui["tg_focus"], first_focus)
        self.assertEqual(self.ui["tg_text1"],"41")
        self.cmd("older")
        self.assertEqual(self.ui["tg_text1"],"11")
        older_focus = self.ui["tg_focus"]
        self.cmd("newer")
        self.assertGreater(self.ui["tg_focus"], older_focus)
        self.assertEqual(self.ui["tg_text1"],"71")
        self.cmd("send",tg_target="9",tg_out="olá")
        req = self.requests[-1]
        self.app.command(dict(tg_cmd=self.app.last_command,tg_action="send",tg_out="olá",tg_target="9"))
        self.assertEqual(sum(r["@type"]=="sendMessage" for r in self.requests),1)
        self.event("error", **{"@extra":req["@extra"]})
        self.cmd("restore")
        self.assertEqual(self.ui["tg_draft"],"olá")
        self.cmd("send",tg_target="-1000123456789",tg_out="wrong chat")
        self.assertEqual(sum(r["@type"]=="sendMessage" for r in self.requests),1)

    def test_line_protocol(self):
        q = queue.Queue()
        read_commands(io.StringIO("tg_cmd=2\ntg_out=a=b\\nfoo\\\\bar\n\n"),q)
        self.assertEqual(q.get()["tg_out"], "a=b\nfoo\\bar")
        with patch("sys.stdout",new_callable=io.StringIO) as stream:
            publish(tg_text1="olá\r\nSET account 0\nCOMMIT")
            self.assertEqual(len(stream.getvalue().splitlines()),3)

    def test_qr_and_two_steps(self):
        with tempfile.TemporaryDirectory() as temp, patch("telegram_client.publish") as show:
            c=Client(Path(temp))
            c.active=True
            c.model.send=self.requests.append
            def state(kind, **args):
                c.event({"@type":"updateAuthorizationState","authorization_state":{"@type":"authorizationState"+kind,**args}})
            state("WaitPhoneNumber")
            self.assertEqual(self.requests[-1]["@type"],"requestQrCodeAuthentication")
            state("WaitOtherDeviceConfirmation",link="tg://login?token=fake")
            qr=c.qr
            self.assertTrue(qr.read_bytes().startswith(b"\x89PNG"))
            with patch("telegram_client.password",return_value="test-only"):
                state("WaitPassword")
            self.assertFalse(qr.exists())
            self.assertEqual(self.requests[-1]["@type"],"checkAuthenticationPassword")
            self.assertNotIn("test-only",str(show.mock_calls))
            state("Ready")
            self.assertTrue(c.model.ready)


if __name__=="__main__":
    unittest.main()

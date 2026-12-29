"""Exercise the actual Mikasa storage and ordering code with a disposable offline account."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent

TEST = r'''
func main() {
    dir = account_dir()
    a = text_bytes("111@s.whatsapp.net")
    b = text_bytes("222@s.whatsapp.net")
    c = text_bytes("333@s.whatsapp.net")
    blank = text_bytes("")
    mut window = [10]
    replay_id = text_bytes("replayed")
    ka = delivery_key(&a, &replay_id)
    kb = delivery_key(&b, &replay_id)
    remember_delivery(&mut window, &ka)
    if find_from(&window, &kb, 0, window.len()) >= 0 { return }
    if find_from(&window, &ka, 0, window.len()) < 0 { return }
    mut poll = []
    question = text_bytes("Enquete de teste")
    pb_bytes(&mut poll, 2, &question)
    mut body = []
    pb_bytes(&mut body, 49, &poll)
    title = list_preview(&body)
    if same(&title, &question) == 0 { println("missing poll preview"); return }
    body.truncate(0)
    pb_bytes(&mut body, 12, &poll)
    hidden = list_preview(&body)
    if hidden.len() > 0 { println("control visible"); return }
    mut record = []
    pb_bytes(&mut record, 1, &a)
    pb_var(&mut record, 12, 1710000000)
    mut hs = []
    pb_bytes(&mut hs, 2, &record)
    // b and c are new peers missing from the sync snapshot. The last
    // received event is older than both and should never jump the queue.
    rows = history_rows(&hs, &blank, 30, 0)
    first = row_get(&rows, 1, 2)
    second = row_get(&rows, 2, 2)
    third = row_get(&rows, 3, 2)
    if rows[0] != 3 || same(&first, &c) == 0 || same(&second, &b) == 0 || same(&third, &a) == 0 {
        println("wrong chat order")
        return
    }
    mut lines = chat_lines(&hs, &a, 30, &dir)
    places = msg_places(&lines)
    if places.len() != 3 { println("missing or repeated message"); return }
    display = chat_display_rows(&lines, &places)
    // The oldest entry follows the date, the newest sits at the end.
    if display[1] != 2 || display[2] != 3 || display[3] != 4 { println("wrong screen order"); return }
    lines[places[0] + 1] = 1710100040
    days = chat_display_rows(&lines, &places)
    if days[1] != 2 || days[2] != 3 || days[3] != 5 { println("missing date separator"); return }
    top = msg_field(&lines, places[0], 0)
    middle = msg_field(&lines, places[1], 0)
    bottom = msg_field(&lines, places[2], 0)
    if as_text(&top) != "second" || as_text(&middle) != "first" || as_text(&bottom) != "old" {
        println("wrong message order")
        return
    }
    short = chat_lines(&hs, &a, 2, &dir)
    if short[0] != 2 || short[2] != 1710000040 { println("wrong page"); return }
    // Build 45 actual protocol entries and page in both directions.
    mut slots = text_bytes("")
    mut i = 1
    while i <= 45 {
        mut id = text_bytes("id")
        num(&mut id, i)
        mut msg = []
        pb_bytes(&mut msg, 1, &id)
        live_proto_add(&dir, &b, 1710000000 + i, 0, &id, &blank, &msg)
        i = i + 1
    }
    selection = text_bytes("1 0 222@s.whatsapp.net")
    mark = text_bytes("wa-sel.txt")
    select_path = card_path(&dir, &mark)
    write_vec(&select_path, &selection)
    sf = text_bytes("wa-slots.txt")
    sp = card_path(&dir, &sf)
    i = 45
    while i > 15 {
        append_text(&mut slots, "0\tid")
        num(&mut slots, i)
        append_text(&mut slots, "\t0\t0\t")
        num(&mut slots, 1710000000 + i)
        slots.push(10)
        i = i - 1
    }
    write_vec(&sp, &slots)
    if !history_step(&dir, true, false) { println("older failed"); return }
    older = chat_lines(&hs, &b, 30, &dir)
    if older[0] != 30 || older[2] != 1710000030 { println("wrong older window"); return }
    slots.truncate(0)
    i = 30
    while i > 0 {
        append_text(&mut slots, "0\tid")
        num(&mut slots, i)
        append_text(&mut slots, "\t0\t0\t")
        num(&mut slots, 1710000000 + i)
        slots.push(10)
        i = i - 1
    }
    write_vec(&sp, &slots)
    if !history_step(&dir, false, false) { println("newer failed"); return }
    newer = chat_lines(&hs, &b, 30, &dir)
    if newer[0] != 30 || newer[2] != 1710000045 { println("wrong newer window"); return }
    browse_end()
    if env_text("MUI_JUMP_ID") != "" || env_text("MUI_HOLD") != "" { return }
    focus_chat_row("-1")
    focus_chat_row("-1")
    println("offline order ok")
}
'''


def main():
    original = (ROOT / "wa_qr.mika").read_text(encoding="utf-8-sig")
    code = original[:original.index("func main() {")] + TEST
    with tempfile.TemporaryDirectory() as data, tempfile.NamedTemporaryFile(
            dir=ROOT, prefix="_t_order_", suffix=".mika", delete=False) as tmp:
        source = Path(tmp.name)
        tmp.write(code.encode("utf8"))
        tmp.close()
        try:
            folder = Path(data)
            (folder / "wa-live.txt").write_text(
                "111@s.whatsapp.net\t2000000099\t1\t0\told\t\n"
                "222@s.whatsapp.net\t2000000001\t1\t0\tnew\t\n"
                "333@s.whatsapp.net\t2000000002\t1\t0\tnewer\t\n",encoding="utf8",newline="\n")
            (folder / "wa-times.txt").write_text(
                "T:111@s.whatsapp.net\t1710000040\nT:222@s.whatsapp.net\t1710000050\n"
                "T:333@s.whatsapp.net\t1710000060\n",encoding="utf8",newline="\n")
            (folder / "wa-live-msg.txt").write_text("".join(
                f"111@s.whatsapp.net\t{t}\t0\t{id_}\t{body}\n" for t,id_,body in
                [(1710000040,"X","first"),(1710000000,"A","old"),
                 (1710000040,"Y","second"),(1710000040,"X","first")]),encoding="utf8",newline="\n")
            env = dict(os.environ, MUI_DATA=data, MESSAGEUI_DATA=data, MUI_WA_SLOT="0",
                       MUI_BROWSE="", MUI_JUMP_ID="", MUI_WA_FLT="0")
            result = subprocess.run(["mikasa","run","--services",source.name], cwd=ROOT,
                                    env=env, stdout=subprocess.PIPE, timeout=180, check=True)
            if result.stdout.count(b"SET jp_to -1") != 2 or b"SET jp_go 2" not in result.stdout or b"SET jp_go 4" not in result.stdout:
                raise AssertionError(result.stdout[-400:])
            if b"offline order ok" not in result.stdout:
                raise AssertionError(result.stdout[-400:])
            print("offline order ok")
        finally:
            source.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

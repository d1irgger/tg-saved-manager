#!/usr/bin/env python3
"""TG 两处内容对比（本地只读，不下载文件）。

对比两个位置（如账号 A 收藏 vs 共有群组）的媒体消息是否一致：
两边都有 / 只在左边 / 只在右边 / 疑似同一条但信息不同，并检查顺序。
只读消息元数据，不转发、不删除、不修改任何消息。
运行窗口只显示数量，不显示具体名称；名称只在本地报告里。
"""
import asyncio
import csv
import html
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
SESSION_PATH = APP_DIR / "tg_session"


def fmt_duration(seconds):
    if not seconds:
        return ""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_proxy(text):
    """接受 socks5://127.0.0.1:7897、127.0.0.1:7897、带账号密码等写法。"""
    if not text:
        return None
    t = str(text).strip().replace("：", ":").replace("／", "/")
    if not t:
        return None
    scheme, rest = "socks5", t
    if "://" in t:
        scheme, rest = t.split("://", 1)
        scheme = scheme.lower()
    user = pwd = None
    if "@" in rest:
        auth, rest = rest.rsplit("@", 1)
        if ":" in auth:
            user, pwd = auth.split(":", 1)
        else:
            user = auth
    host, sep, port = rest.rpartition(":")
    if not sep or not port.isdigit() or not host:
        raise ValueError("代理格式不对")
    import socks
    ptype = {"socks5": socks.SOCKS5, "socks4": socks.SOCKS4, "http": socks.HTTP}.get(scheme)
    if ptype is None:
        raise ValueError("代理类型只支持 socks5/socks4/http")
    if user:
        return (ptype, host, int(port), True, user, pwd)
    return (ptype, host, int(port))


def load_or_create_config():
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if cfg.get("api_id") and cfg.get("api_hash") and cfg.get("phone"):
                return cfg
        except Exception:
            pass
    print("首次运行，请填写（只保存在本机 config.json，不会上传）：")
    print("提示：快筛工具文件夹里的 config.json 可以直接复制过来，免得重填。")
    cfg = {
        "api_id": input("api_id: ").strip(),
        "api_hash": input("api_hash: ").strip(),
        "phone": input("手机号（带国家代码，如 +8613800000000）: ").strip(),
        "proxy": input("代理（如 socks5://127.0.0.1:7897，不需要直接回车）: ").strip() or None,
    }
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


def norm_text(s):
    return re.sub(r"\s+", " ", (s or "")).strip().lower()


def extract_item(message):
    """提取一条媒体消息的指纹信息；纯文字消息返回 None。"""
    media = getattr(message, "media", None)
    if media is None:
        return None
    document = getattr(media, "document", None)
    photo = getattr(media, "photo", None)
    caption = (getattr(message, "message", "") or "").replace("\n", " ")[:500]
    date = message.date.astimezone().strftime("%Y-%m-%d %H:%M") if getattr(message, "date", None) else ""
    base = {
        "message_id": message.id, "date": date, "caption": caption,
        "grouped_id": getattr(message, "grouped_id", "") or "",
        "sender_id": getattr(message, "sender_id", "") or "",
    }
    if document is not None:
        filename, duration, width, height = "", None, 0, 0
        for attr in getattr(document, "attributes", []) or []:
            name = type(attr).__name__
            if name == "DocumentAttributeFilename":
                filename = getattr(attr, "file_name", "") or filename
            elif name == "DocumentAttributeVideo":
                duration = float(getattr(attr, "duration", 0) or 0) or None
                width = int(getattr(attr, "w", 0) or 0)
                height = int(getattr(attr, "h", 0) or 0)
            elif name == "DocumentAttributeAudio":
                duration = float(getattr(attr, "duration", 0) or 0) or duration
        base.update({
            "kind": "文件", "document_id": getattr(document, "id", "") or "",
            "size": int(getattr(document, "size", 0) or 0),
            "mime": getattr(document, "mime_type", "") or "",
            "filename": filename, "duration": duration, "width": width, "height": height,
        })
        return base
    if photo is not None:
        sizes = getattr(photo, "sizes", []) or []
        biggest = max((getattr(s, "size", 0) or 0 for s in sizes), default=0)
        base.update({
            "kind": "图片", "document_id": getattr(photo, "id", "") or "",
            "size": int(biggest), "mime": "image/jpeg", "filename": "",
            "duration": None, "width": 0, "height": 0,
        })
        return base
    return None


def display_name(it):
    return it["caption"] or it["filename"] or f"消息{it['message_id']}"


def recover_album_names(items):
    """相册第二条常无说明：用同组第一条说明的后半段还原，标记为推断。"""
    groups = defaultdict(list)
    for it in items:
        if it.get("grouped_id"):
            groups[it["grouped_id"]].append(it)
    for group in groups.values():
        group.sort(key=lambda x: x["message_id"])
        first_caption = group[0]["caption"] if group else ""
        for it in group:
            it["name_inferred"] = ""
            if not it["caption"] and not it["filename"] and first_caption:
                # 第一条说明常拼了两个标题，取后半段
                parts = re.split(r"\s{2,}|\n", first_caption)
                it["name_inferred"] = parts[-1].strip() if len(parts) > 1 else first_caption
    for it in items:
        it.setdefault("name_inferred", "")


def key_exact(it):
    return (it["size"], round(it["duration"] or 0), it["width"], it["height"],
            norm_text(it["filename"]), norm_text(it["caption"]))


def key_loose(it):
    return (it["size"], round(it["duration"] or 0), it["width"], it["height"])


def compare(left, right):
    """多重集匹配。返回 rows: 每行 dict(status, left, right, note)。
    匹配顺序：文档ID -> 完整指纹 -> 大小+时长+分辨率（唯一时）-> 大小+时长+说明。"""
    for rank, it in enumerate(sorted(left, key=lambda x: x["message_id"]), 1):
        it["rank"] = rank
    for rank, it in enumerate(sorted(right, key=lambda x: x["message_id"]), 1):
        it["rank"] = rank
    recover_album_names(left)
    recover_album_names(right)
    unmatched_l = list(left)
    unmatched_r = list(right)
    pairs = []  # (left, right, how)

    def match_by(keyfn, how, require_unique=False):
        nonlocal unmatched_l, unmatched_r
        r_index = defaultdict(list)
        for it in unmatched_r:
            k = keyfn(it)
            if k is not None:
                r_index[k].append(it)
        l_counts = Counter(keyfn(it) for it in unmatched_l if keyfn(it) is not None)
        still_l, used_r = [], set()
        for it in unmatched_l:
            k = keyfn(it)
            cands = [c for c in r_index.get(k, []) if id(c) not in used_r] if k is not None else []
            if cands and not (require_unique and (len(cands) > 1 or l_counts[k] > 1)):
                chosen = cands[0]
                used_r.add(id(chosen))
                pairs.append((it, chosen, how))
            else:
                still_l.append(it)
        unmatched_l = still_l
        unmatched_r = [it for it in unmatched_r if id(it) not in used_r]

    match_by(lambda it: it["document_id"] or None, "文档ID相同")
    match_by(key_exact, "指纹相同")
    match_by(lambda it: (it["size"], round(it["duration"] or 0), norm_text(it["caption"]))
             if it["caption"] else None, "大小+时长+说明相同")
    match_by(key_loose, "大小+时长+分辨率相同（信息有差异）", require_unique=True)

    rows = []
    for l, r, how in pairs:
        diffs = []
        if norm_text(l["caption"]) != norm_text(r["caption"]):
            diffs.append("说明不同")
        if norm_text(l["filename"]) != norm_text(r["filename"]):
            diffs.append("文件名不同")
        if l["size"] != r["size"]:
            diffs.append("大小不同")
        status = "两边都有" if not diffs else "疑似同一条（信息不同）"
        rows.append({"status": status, "left": l, "right": r,
                     "note": how + ("；" + "、".join(diffs) if diffs else "")})
    for it in unmatched_l:
        rows.append({"status": "只在左边", "left": it, "right": None, "note": ""})
    for it in unmatched_r:
        rows.append({"status": "只在右边", "left": None, "right": it, "note": ""})

    # 顺序检查：按左边序号看右边序号是否递增，数逆序对（抽样近似：相邻逆序次数）
    matched = sorted((p for p in pairs), key=lambda p: p[0]["rank"])
    inversions = 0
    max_right_rank = 0
    out_of_order = 0
    for l, r, _ in matched:
        if r["rank"] < max_right_rank:
            out_of_order += 1
        max_right_rank = max(max_right_rank, r["rank"])
    seq = [r["rank"] for _, r, _ in matched]
    for a, b in zip(seq, seq[1:]):
        if b < a:
            inversions += 1
    order = {"matched": len(matched), "adjacent_inversions": inversions,
             "out_of_order": out_of_order}
    return rows, order


def make_link(chat_id, me_id, message_id):
    if chat_id and chat_id < -1000000000000:
        return f"https://t.me/c/{abs(chat_id) - 1000000000000}/{message_id}"
    if chat_id:
        return f"tg://openmessage?chat_id={chat_id}&message_id={message_id}"
    if me_id:
        return f"tg://openmessage?user_id={me_id}&message_id={message_id}"
    return ""


def write_reports(rows, order, left_title, right_title, left_chat, right_chat, me_id):
    counts = Counter(r["status"] for r in rows)
    order_rows = {"只在左边": 0, "只在右边": 1, "疑似同一条（信息不同）": 2, "两边都有": 3}
    rows_sorted = sorted(rows, key=lambda r: (
        order_rows.get(r["status"], 9),
        (r["left"] or r["right"])["rank"]))
    csv_path = APP_DIR / "compare.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["状态", "左序号", "左消息ID", "左日期", "左名称", "左文件名", "左说明文字",
                    "右序号", "右消息ID", "右日期", "右名称", "右文件名", "右说明文字",
                    "大小MB", "时长", "分辨率", "匹配方式", "左链接", "右链接"])
        for r in rows_sorted:
            l, rr = r["left"], r["right"]
            ref = l or rr
            w.writerow([
                r["status"],
                l["rank"] if l else "", l["message_id"] if l else "", l["date"] if l else "",
                (display_name(l) if l else ""), l["filename"] if l else "", l["caption"] if l else "",
                rr["rank"] if rr else "", rr["message_id"] if rr else "", rr["date"] if rr else "",
                (display_name(rr) if rr else ""), rr["filename"] if rr else "", rr["caption"] if rr else "",
                round(ref["size"] / 1048576, 1), fmt_duration(ref["duration"]),
                f"{ref['width']}x{ref['height']}" if ref["width"] else "",
                r["note"],
                make_link(left_chat, me_id, l["message_id"]) if l else "",
                make_link(right_chat, me_id, rr["message_id"]) if rr else "",
            ])
    trs = []
    for r in rows_sorted:
        l, rr = r["left"], r["right"]
        ref = l or rr
        name = display_name(ref)
        inferred = " *" if ref.get("name_inferred") and not ref["caption"] and not ref["filename"] else ""
        if inferred:
            name = ref["name_inferred"]
        _ll = make_link(left_chat, me_id, l["message_id"]) if l else ""
        _rl = make_link(right_chat, me_id, rr["message_id"]) if rr else ""
        left_link = f"<a href='{html.escape(_ll)}'>左打开</a>" if _ll else ""
        right_link = f"<a href='{html.escape(_rl)}'>右打开</a>" if _rl else ""
        trs.append(
            f"<tr><td>{html.escape(r['status'])}</td>"
            f"<td>{l['rank'] if l else ''}</td><td>{rr['rank'] if rr else ''}</td>"
            f"<td class='name'>{html.escape(name)}{inferred}</td>"
            f"<td>{ref['size']/1048576:.0f}MB</td><td>{fmt_duration(ref['duration'])}</td>"
            f"<td>{html.escape(r['note'])}</td><td>{left_link} {right_link}</td></tr>")
    html_path = APP_DIR / "compare-report.html"
    html_path.write_text(
        "<!doctype html><meta charset='utf-8'><title>TG 内容对比报告</title>"
        "<style>body{font-family:sans-serif}table{border-collapse:collapse}"
        "td,th{border:1px solid #ccc;padding:4px 8px;font-size:13px}"
        ".name{user-select:text}</style>"
        f"<h2>「{html.escape(left_title)}」 vs 「{html.escape(right_title)}」</h2>"
        "<p>" + "，".join(f"{k} {v}" for k, v in counts.items())
        + f"。匹配 {order['matched']} 对，顺序异常约 {order['out_of_order']} 条"
          f"（相邻逆序 {order['adjacent_inversions']} 次）。"
          "带 * 的名称是按相册同组说明推断的。名称可自由选中复制，点「打开」直达对应消息。</p>"
          "<p><input id='q' placeholder='搜索名称/序号' style='width:320px;padding:6px'> "
          "<select id='f'><option value=''>全部状态</option><option>只在左边</option>"
          "<option>只在右边</option><option>疑似同一条（信息不同）</option><option>两边都有</option></select></p>"
          "<table id='t'><tr><th>状态</th><th>左序号</th><th>右序号</th><th>名称</th>"
          "<th>大小</th><th>时长</th><th>匹配方式</th><th>定位</th></tr>"
        + "".join(trs) + "</table>"
          "<script>const q=document.getElementById('q'),f=document.getElementById('f');"
          "function upd(){const s=q.value.toLowerCase(),v=f.value;"
          "document.querySelectorAll('#t tr').forEach((tr,i)=>{if(!i)return;"
          "tr.style.display=(!v||tr.cells[0].textContent===v)&&tr.textContent.toLowerCase().includes(s)?'':'none'})}"
          "q.oninput=upd;f.onchange=upd;</script>", encoding="utf-8")
    return counts, html_path, csv_path


async def choose_side(client, label, default):
    print(f"\n{label}选哪里？")
    print("  1. 我的收藏（Saved Messages）")
    print("  2. 群组 / 频道")
    choice = input(f"输入 1 或 2（直接回车 = {default}）: ").strip() or default
    if choice != "2":
        return "me", "收藏", None
    print("正在列出群组/频道……")
    dialogs = []
    async for dialog in client.iter_dialogs():
        if dialog.is_group or dialog.is_channel:
            dialogs.append(dialog)
        if len(dialogs) >= 100:
            break
    if not dialogs:
        print("没找到群组/频道，改用收藏。")
        return "me", "收藏", None
    for i, d in enumerate(dialogs, 1):
        kind = "频道" if d.is_channel and not d.is_group else "群组"
        print(f"  {i}. [{kind}] {d.name}")
    while True:
        text = input(f"输入序号 1-{len(dialogs)}: ").strip()
        if text.isdigit() and 1 <= int(text) <= len(dialogs):
            d = dialogs[int(text) - 1]
            return d.entity, d.name or "群组", d.id
        print("序号不对，再输一次。")


async def inventory(client, entity, title):
    print(f"正在盘点「{title}」媒体元数据（不下载文件）……")
    items, seen = [], set()
    async for message in client.iter_messages(entity):
        if message.id in seen:
            continue
        item = extract_item(message)
        if item is None:
            continue
        seen.add(message.id)
        items.append(item)
        if len(items) % 1000 == 0:
            print(f"  已找到 {len(items)} 条")
    print(f"「{title}」媒体共 {len(items)} 条。")
    return items


def flatten_export_text(text):
    if isinstance(text, str):
        return text
    if isinstance(text, list):
        parts = []
        for seg in text:
            if isinstance(seg, str):
                parts.append(seg)
            elif isinstance(seg, dict):
                parts.append(str(seg.get("text", "")))
        return "".join(parts)
    return ""


def load_export(path):
    """读 Telegram 电脑版导出的 result.json（单个聊天导出）。
    返回 (标题, items, chat_id_or_None)。不需要 api、不登录、不联网。"""
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(data, dict) and "messages" not in data:
        chats = ((data.get("chats") or {}).get("list")) or []
        if len(chats) == 1:
            data = chats[0]
        elif chats:
            print("这是整账号导出，里面有多个聊天：")
            for i, c in enumerate(chats, 1):
                print(f"  {i}. {c.get('name') or c.get('type') or '未命名'}"
                      f"（{len(c.get('messages') or [])} 条消息）")
            while True:
                text = input(f"输入序号 1-{len(chats)}: ").strip()
                if text.isdigit() and 1 <= int(text) <= len(chats):
                    data = chats[int(text) - 1]
                    break
                print("序号不对，再输一次。")
    messages = data.get("messages") if isinstance(data, dict) else None
    if not isinstance(messages, list):
        raise ValueError("没找到 messages，这不像是 Telegram 电脑版导出的 result.json")
    chat_type = str(data.get("type") or "")
    title = str(data.get("name") or ("收藏" if chat_type == "saved_messages" else chat_type)
                or Path(path).stem)
    raw_id = data.get("id")
    chat_id = None
    # 超级群/频道导出 id 可拼 t.me/c 直达链接；普通群（private_group）
    # 用 tg://openmessage?chat_id=-<id> 直达；收藏/私聊拼不了，不放假链接
    if isinstance(raw_id, int) and raw_id != 0:
        if chat_type in ("private_supergroup", "public_supergroup",
                         "private_channel", "public_channel"):
            chat_id = -(1000000000000 + raw_id) if raw_id > 0 else raw_id
        elif chat_type == "private_group":
            chat_id = -raw_id if raw_id > 0 else raw_id
    items = []
    for msg in messages:
        if not isinstance(msg, dict) or msg.get("type") != "message":
            continue
        media_type = str(msg.get("media_type") or "")
        has_photo = bool(msg.get("photo"))
        if not media_type and not has_photo and not msg.get("file_name"):
            continue  # 纯文字不参与
        caption = flatten_export_text(msg.get("text")).replace("\n", " ")[:500]
        items.append({
            "message_id": int(msg.get("id") or 0),
            "date": str(msg.get("date") or "")[:16].replace("T", " "),
            "caption": caption, "grouped_id": "", "sender_id": msg.get("from_id") or "",
            "kind": "图片" if has_photo and not media_type else "文件",
            "document_id": "",
            "size": int(msg.get("file_size") or 0),
            "mime": str(msg.get("mime_type") or ""),
            "filename": str(msg.get("file_name") or ""),
            "duration": float(msg["duration_seconds"]) if msg.get("duration_seconds") else None,
            "width": int(msg.get("width") or 0), "height": int(msg.get("height") or 0),
        })
    return title, items, chat_id


def ask_export_path(label):
    while True:
        raw = input(f"{label}的 result.json 路径（把文件拖进窗口再回车）: ").strip().strip('"').strip("'")
        if raw and Path(raw).is_file():
            return raw
        print("没找到这个文件。把 result.json 拖进这个窗口，或粘贴完整路径再回车。")


def run_offline():
    print("\n离线模式：不用 api、不用登录。")
    print("先在 Telegram 电脑版分别导出两边：打开聊天 -> 右上角 ⋮ -> 导出聊天记录，")
    print("格式选 JSON，视频/文件不要勾（不下载），导出后各有一份 result.json。")
    try:
        left_title, left_items, left_chat = load_export(ask_export_path("左边（如收藏）"))
        print(f"左边「{left_title}」媒体共 {len(left_items)} 条。")
        right_title, right_items, right_chat = load_export(ask_export_path("右边（如分享群组）"))
        print(f"右边「{right_title}」媒体共 {len(right_items)} 条。")
    except (ValueError, json.JSONDecodeError) as e:
        print(f"读导出文件失败：{e}")
        return 2
    rows, order = compare(left_items, right_items)
    counts, html_path, csv_path = write_reports(
        rows, order, left_title, right_title, left_chat, right_chat, None)
    print("\n对比完成：" + "，".join(f"{k} {v}" for k, v in counts.items()))
    print(f"顺序异常约 {order['out_of_order']} 条。")
    print(f"报告：{html_path}")
    print(f"表格：{csv_path}")
    print("报告里名称可自由复制；群组/频道那边点「右打开/左打开」直达，收藏那边靠序号+名称定位。")
    return 0


async def run():
    try:
        from telethon import TelegramClient
    except ImportError:
        print("运行环境不完整。请重新完整解压整个压缩包，再双击 start.bat。")
        return 2
    config = load_or_create_config()
    while True:
        try:
            proxy = parse_proxy(config.get("proxy"))
            break
        except Exception:
            print("代理格式不对。请输入如 socks5://127.0.0.1:7897（端口换成你的），不需要代理直接回车。")
            config["proxy"] = input("代理: ").strip() or None
            CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    client = TelegramClient(
        str(SESSION_PATH), int(config["api_id"]), str(config["api_hash"]),
        proxy=proxy, device_model="Windows PC", system_version="Windows",
        app_version="TG Compare 1.0", flood_sleep_threshold=0,
    )
    print("正在登录 Telegram（验证码只在本机输入）...")
    await client.start(phone=str(config["phone"]))
    me = await client.get_me()
    left_entity, left_title, left_chat = await choose_side(client, "左边", "1")
    right_entity, right_title, right_chat = await choose_side(client, "右边", "2")
    left_items = await inventory(client, left_entity, left_title)
    await asyncio.sleep(1)
    right_items = await inventory(client, right_entity, right_title)
    await client.disconnect()
    rows, order = compare(left_items, right_items)
    counts, html_path, csv_path = write_reports(
        rows, order, left_title, right_title, left_chat, right_chat, getattr(me, "id", None))
    print("\n对比完成：" + "，".join(f"{k} {v}" for k, v in counts.items()))
    print(f"顺序异常约 {order['out_of_order']} 条。")
    print(f"报告：{html_path}")
    print(f"表格：{csv_path}")
    print("报告里名称可自由复制，点「左打开/右打开」直达对应消息。")
    return 0


if __name__ == "__main__":
    has_config = False
    if CONFIG_PATH.exists():
        try:
            _cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            has_config = bool(_cfg.get("api_id") and _cfg.get("api_hash") and _cfg.get("phone"))
        except Exception:
            pass
    default = "1" if has_config else "2"
    print("TG 两处内容对比")
    print("  1. 在线对比（登录账号盘点，需要 api_id/api_hash；已有的那套可跨账号复用）")
    print("  2. 离线对比（不用 api、不用登录：电脑版导出两份 result.json 来比）")
    choice = input(f"输入 1 或 2（直接回车 = {default}）: ").strip() or default
    if choice == "2":
        sys.exit(run_offline())
    sys.exit(asyncio.run(run()))

#!/usr/bin/env python3
"""TG 视频元数据快筛（本地只读，不下载视频片段）。

只用消息元数据（大小、时长、分辨率）算码率，
按同分辨率组的固定参考码率对比，标出明显异常的条目。
不转发、不删除、不修改任何消息。
"""
import asyncio
import csv
import html
import json
import statistics
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
SESSION_PATH = APP_DIR / "tg_screen_session"
BASELINE_PATH = APP_DIR / "baseline.json"
# 默认固定参考码率（kbps）：由分享群组 301 条抽样实测中位校准
DEFAULT_REFERENCE = {"≤480p": 358, "720p": 933, "1080p": 934, ">1080p": 934, "未知分辨率": 933}
VIDEO_EXTS = {".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ts", ".m2ts", ".mts", ".wmv", ".flv"}


def fmt_duration(seconds):
    if not seconds:
        return ""
    seconds = int(round(seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_proxy(text):
    if not text:
        return None
    t = str(text).strip().replace("：", ":").replace("／", "/")
    if not t:
        return None
    scheme = "socks5"
    rest = t
    if "://" in t:
        scheme, rest = t.split("://", 1)
        scheme = scheme.lower()
    if "@" in rest:
        rest = rest.rsplit("@", 1)[1]
    host, sep, port = rest.rpartition(":")
    if not sep or not port.isdigit():
        raise ValueError("代理格式不对")
    import socks
    ptype = {"socks5": socks.SOCKS5, "socks4": socks.SOCKS4, "http": socks.HTTP}.get(scheme)
    if ptype is None:
        raise ValueError("代理类型只支持 socks5/socks4/http")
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
    cfg = {
        "api_id": input("api_id: ").strip(),
        "api_hash": input("api_hash: ").strip(),
        "phone": input("手机号（带国家代码，如 +8613800000000）: ").strip(),
        "proxy": input("代理（如 socks5://127.0.0.1:7897，不需要直接回车）: ").strip() or None,
    }
    CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


def extract_item(message):
    media = getattr(message, "media", None)
    document = getattr(media, "document", None)
    if document is None:
        return None
    mime = getattr(document, "mime_type", "") or ""
    filename, duration, width, height = "", None, 0, 0
    streaming = ""
    is_video = False
    for attr in getattr(document, "attributes", []) or []:
        name = type(attr).__name__
        if name == "DocumentAttributeFilename":
            filename = getattr(attr, "file_name", "") or filename
        elif name == "DocumentAttributeVideo":
            is_video = True
            duration = float(getattr(attr, "duration", 0) or 0) or None
            width = int(getattr(attr, "w", 0) or 0)
            height = int(getattr(attr, "h", 0) or 0)
            streaming = "是" if getattr(attr, "supports_streaming", False) else "否"
    ext = Path(filename).suffix.lower()
    if not (is_video or mime.startswith("video/") or ext in VIDEO_EXTS):
        return None
    if not filename:
        filename = f"video_{message.id}{ext or '.mp4'}"
    date = message.date.astimezone().strftime("%Y-%m-%d %H:%M") if getattr(message, "date", None) else ""
    caption = (getattr(message, "message", "") or "").replace("\n", " ")[:500]
    fwd = getattr(message, "fwd_from", None)
    return {
        "message_id": message.id, "date": date, "filename": filename, "mime": mime,
        "size": int(getattr(document, "size", 0) or 0), "duration": duration,
        "width": width, "height": height, "caption": caption,
        "document_id": getattr(document, "id", ""),
        "dc_id": getattr(document, "dc_id", ""),
        "thumbs": len(getattr(document, "thumbs", []) or []),
        "streaming": streaming,
        "sender_id": getattr(message, "sender_id", "") or "",
        "grouped_id": getattr(message, "grouped_id", "") or "",
        "views": getattr(message, "views", "") or "",
        "forwards": getattr(message, "forwards", "") or "",
        "forwarded": "是" if fwd else "否",
        "edit_date": message.edit_date.astimezone().strftime("%Y-%m-%d %H:%M") if getattr(message, "edit_date", None) else "",
    }


def bucket_of(height):
    h = height or 0
    return ("≤480p" if 0 < h <= 480 else "720p" if 0 < h <= 720
            else "1080p" if 0 < h <= 1080 else ">1080p" if h else "未知分辨率")


def compute_reference(items):
    """由一批视频算各分辨率组中位码率；组内无数据时用默认参考值。"""
    by = {}
    for it in items:
        if it["duration"]:
            by.setdefault(bucket_of(it["height"]), []).append(it["size"] * 8 / it["duration"] / 1000)
    reference, counts = {}, {}
    for b, default in DEFAULT_REFERENCE.items():
        vals = by.get(b, [])
        counts[b] = len(vals)
        reference[b] = round(statistics.median(vals)) if vals else default
    return reference, counts


def screen(items, title, chat_id, me_id, reference=None):
    rows = []
    for it in items:
        bitrate = it["size"] * 8 / it["duration"] / 1000 if it["duration"] else None
        bucket = bucket_of(it["height"])
        rows.append({"item": it, "bitrate": bitrate, "bucket": bucket})
    # 参考码率：默认固定值，或借用群组基准（见 choose_baseline）。
    # 不用当前池子的中位做基准，避免同一条视频在不同池子结论不同。
    reference = reference or DEFAULT_REFERENCE
    for r in rows:
        med = reference.get(r["bucket"], DEFAULT_REFERENCE[r["bucket"]])
        r["median"] = med
        r["ratio"] = (r["bitrate"] / med) if (r["bitrate"] and med) else None
        if not r["item"]["duration"]:
            r["flag"] = "无时长信息"
        elif r["bitrate"] is not None and r["bitrate"] < 100:
            r["flag"] = "高度可疑"
        elif r["ratio"] is not None and r["ratio"] < 0.3:
            r["flag"] = "高度可疑"
        elif r["ratio"] is not None and r["ratio"] < 0.5:
            r["flag"] = "可疑"
        else:
            r["flag"] = "正常范围"
    for rank, r in enumerate(sorted(rows, key=lambda r: r["item"]["message_id"]), 1):
        r["rank"] = rank
    rows.sort(key=lambda r: (r["ratio"] is None, r["ratio"] or 0))
    suffix = f"-{abs(chat_id)}" if chat_id else ""
    csv_path = APP_DIR / f"screen{suffix}.csv"
    html_path = APP_DIR / f"screen-report{suffix}.html"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["标记", "序号", "消息ID", "日期", "文件名", "说明文字", "大小MB", "时长", "分辨率",
                    "码率kbps", "参考码率", "码率比", "格式", "可流式播放", "缩略图数",
                    "发送者ID", "相册组ID", "浏览量", "转发量", "是否转发", "编辑日期", "文档ID", "DC", "链接"])
        for r in rows:
            it = r["item"]
            if chat_id and chat_id < -1000000000000:
                link = f"https://t.me/c/{abs(chat_id) - 1000000000000}/{it['message_id']}"
            elif chat_id:
                link = f"tg://openmessage?chat_id={chat_id}&message_id={it['message_id']}"
            else:
                link = f"tg://openmessage?user_id={me_id}&message_id={it['message_id']}"
            w.writerow([r["flag"], r.get("rank", ""), it["message_id"], it["date"], it["filename"], it["caption"],
                        round(it["size"] / 1048576, 1), fmt_duration(it["duration"]),
                        f"{it['width']}x{it['height']}" if it["width"] else "",
                        round(r["bitrate"]) if r["bitrate"] else "",
                        round(r["median"]) if r["median"] else "",
                        round(r["ratio"], 2) if r["ratio"] is not None else "",
                        it.get("mime", ""), it.get("streaming", ""), it.get("thumbs", ""),
                        it.get("sender_id", ""), it.get("grouped_id", ""), it.get("views", ""),
                        it.get("forwards", ""), it.get("forwarded", ""), it.get("edit_date", ""),
                        it.get("document_id", ""), it.get("dc_id", ""), link])
    counts = {}
    for r in rows:
        counts[r["flag"]] = counts.get(r["flag"], 0) + 1
    trs = []
    for r in rows:
        if r["flag"] == "正常范围":
            continue
        it = r["item"]
        if chat_id and chat_id < -1000000000000:
            link = f"https://t.me/c/{abs(chat_id) - 1000000000000}/{it['message_id']}"
        elif chat_id:
            link = f"tg://openmessage?chat_id={chat_id}&message_id={it['message_id']}"
        else:
            link = f"tg://openmessage?user_id={me_id}&message_id={it['message_id']}"
        trs.append(
            f"<tr><td>{html.escape(r['flag'])}</td><td>{r.get('rank','')}</td><td>{it['message_id']}</td>"
            f"<td>{html.escape(it['date'])}</td><td>{html.escape(it['filename'])}</td>"
            f"<td>{html.escape(it['caption'])}</td><td>{it['size']/1048576:.0f}MB</td>"
            f"<td>{fmt_duration(it['duration'])}</td>"
            f"<td>{it['width']}x{it['height']}</td>"
            f"<td>{round(r['bitrate']) if r['bitrate'] else ''}</td>"
            f"<td>{round(r['ratio'], 2) if r['ratio'] is not None else ''}</td>"
            f"<td><a href='{html.escape(link)}'>打开</a> "
            f"<button onclick=\"navigator.clipboard.writeText('{html.escape(link)}')\">复制链接</button></td></tr>")
    html_path.write_text(
        "<!doctype html><meta charset='utf-8'><title>元数据快筛报告</title>"
        "<style>body{font-family:sans-serif}table{border-collapse:collapse}"
        "td,th{border:1px solid #ccc;padding:4px 8px;font-size:13px}</style>"
        f"<h2>{html.escape(title)} 元数据快筛</h2><p>共 {len(rows)} 条；"
        + "，".join(f"{k} {v}" for k, v in counts.items())
        + "。码率比 = 本条码率 / 同分辨率固定参考码率，越低越可疑。"
          "快筛只能抓码率明显异常的，不能证明其余正常。</p>"
          "<p><input id='q' placeholder='搜索文件名/说明文字/消息ID' style='width:320px;padding:6px'> "
          "<select id='f'><option value=''>全部标记</option><option>高度可疑</option><option>可疑</option><option>无时长信息</option></select></p>"
          "<table id='t'><tr><th>标记</th><th>序号</th><th>消息ID</th><th>日期</th><th>文件名</th><th>说明文字</th>"
          "<th>大小</th><th>时长</th><th>分辨率</th><th>码率kbps</th><th>码率比</th><th>定位</th></tr>"
        + "".join(trs) + "</table>"
          "<script>const q=document.getElementById('q'),f=document.getElementById('f');"
          "function upd(){const s=q.value.toLowerCase(),v=f.value;"
          "document.querySelectorAll('#t tr').forEach((tr,i)=>{if(!i)return;"
          "tr.style.display=(!v||tr.cells[0].textContent===v)&&tr.textContent.toLowerCase().includes(s)?'':'none'})}"
          "q.oninput=upd;f.onchange=upd;</script>", encoding="utf-8")
    print("\n快筛完成：" + "，".join(f"{k} {v}" for k, v in counts.items()))
    print(f"报告：{html_path}")
    print(f"表格：{csv_path}")
    return rows


async def choose_group(client, prompt="输入序号"):
    print("正在列出群组/频道……")
    dialogs = []
    async for dialog in client.iter_dialogs():
        if dialog.is_group or dialog.is_channel:
            dialogs.append(dialog)
        if len(dialogs) >= 100:
            break
    if not dialogs:
        print("没找到群组/频道。")
        return None, None, None
    for i, d in enumerate(dialogs, 1):
        kind = "频道" if d.is_channel and not d.is_group else "群组"
        print(f"  {i}. [{kind}] {d.name}")
    while True:
        text = input(f"{prompt} 1-{len(dialogs)}: ").strip()
        if text.isdigit() and 1 <= int(text) <= len(dialogs):
            d = dialogs[int(text) - 1]
            return d.entity, d.name or "群组", d.id
        print("序号不对，再输一次。")


async def choose_target(client):
    print("\n筛查哪里？")
    print("  1. 我的收藏（Saved Messages）")
    print("  2. 群组 / 频道")
    choice = input("输入 1 或 2（直接回车 = 1）: ").strip() or "1"
    if choice != "2":
        return "me", "收藏", None
    entity, title, chat_id = await choose_group(client)
    if entity is None:
        print("改查收藏。")
        return "me", "收藏", None
    return entity, title, chat_id


async def inventory(client, entity, filters):
    seen, items = set(), []
    for msg_filter in filters:
        async for message in client.iter_messages(entity, filter=msg_filter):
            if message.id in seen:
                continue
            item = extract_item(message)
            if item is None:
                continue
            seen.add(message.id)
            items.append(item)
        print(f"盘点中：已找到 {len(items)} 条视频")
        await asyncio.sleep(1)
    return items


async def choose_baseline(client, filters):
    """返回参考码率 dict：默认固定值 / 借用某群组全量中位 / 已保存的借用基准。"""
    saved = None
    if BASELINE_PATH.exists():
        try:
            saved = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
        except Exception:
            saved = None
    print("\n基准用哪套？")
    print("  1. 固定参考码率（默认）")
    print("  2. 借用群组基准（选一个群组，盘点它算中位并保存）")
    if saved:
        print(f"  3. 已保存的借用基准（{saved.get('total', '?')} 条算出，{saved.get('saved_at', '')}）")
    choice = input("输入 1/2" + ("/3" if saved else "") + "（直接回车 = 1）: ").strip() or "1"
    if choice == "3" and saved:
        ref = {**DEFAULT_REFERENCE, **saved.get("reference", {})}
        print("已用保存的借用基准：" + "，".join(f"{k}={v}" for k, v in ref.items()))
        return ref
    if choice != "2":
        return dict(DEFAULT_REFERENCE)
    entity, title, chat_id = await choose_group(client, prompt="选基准群组序号")
    if entity is None:
        print("没选到群组，改用固定参考码率。")
        return dict(DEFAULT_REFERENCE)
    print("正在盘点基准群组（不下载视频）……")
    items = await inventory(client, entity, filters)
    reference, counts = compute_reference(items)
    from datetime import datetime
    BASELINE_PATH.write_text(json.dumps({
        "source_chat_id": chat_id, "total": len(items), "counts": counts,
        "reference": reference, "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"基准已保存（{len(items)} 条）：" + "，".join(
        f"{k}={v}（{counts[k]}条）" for k, v in reference.items()))
    return reference


async def run():
    try:
        from telethon import TelegramClient
        from telethon.tl.types import InputMessagesFilterDocument, InputMessagesFilterVideo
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
        app_version="TG Metadata Screen 1.0", flood_sleep_threshold=0,
    )
    print("正在登录 Telegram（验证码只在本机输入）...")
    await client.start(phone=str(config["phone"]))
    me = await client.get_me()
    reference = await choose_baseline(client, (InputMessagesFilterVideo, InputMessagesFilterDocument))
    entity, title, chat_id = await choose_target(client)
    mode = input("方式？1=单条测试（先拿一条已知坏视频验证） 2=全量快筛 直接回车=1: ").strip() or "1"
    if mode == "1":
        text = input("粘贴视频链接或输入消息ID: ").strip().rstrip("/")
        parts = [x for x in text.split("/") if x]
        mid = parts[-1] if parts else ""
        if not mid.isdigit():
            print("看不懂这个链接/ID。")
            await client.disconnect()
            return 1
        # 链接形如 t.me/c/<群组ID>/<消息ID> 时，直接定位到那个群组，不用手动选
        if len(parts) >= 3 and parts[-2].isdigit() and "t.me" in text:
            try:
                entity = await client.get_entity(int("-100" + parts[-2]))
                title = getattr(entity, "title", title)
                chat_id = int("-100" + parts[-2])
                print(f"已从链接定位到群组「{title}」。")
            except Exception as exc:
                print(f"从链接定位群组失败（{type(exc).__name__}），改用你刚选的位置。")
        msg = await client.get_messages(entity, ids=int(mid))
        item = extract_item(msg) if msg else None
        if item is None:
            print("这条不是视频，或不在所选群组/收藏里。")
            await client.disconnect()
            return 1
        print("正在抽样同群组视频（最多 300 条）……")
        sample, seen_ids = [], set()
        async for message in client.iter_messages(entity, filter=InputMessagesFilterVideo, limit=300):
            if message.id in seen_ids:
                continue
            it = extract_item(message)
            if it and it["duration"]:
                seen_ids.add(message.id)
                sample.append(it)
        print(f"抽样 {len(sample)} 条，开始判断……")
        rows = screen(sample + [item], title, chat_id, getattr(me, "id", None), reference)
        r = next(r for r in rows if r["item"]["message_id"] == item["message_id"])
        print(f"\n测试条目 消息{item['message_id']}: 标记={r['flag']} 时长={fmt_duration(item['duration'])} "
              f"大小={item['size']/1048576:.0f}MB 分辨率={item['width']}x{item['height']} "
              f"码率={round(r['bitrate']) if r['bitrate'] else '?'}kbps "
              f"参考码率={round(r['median']) if r['median'] else '?'}kbps "
              f"码率比={round(r['ratio'], 2) if r['ratio'] is not None else '?'}")
        if r["flag"] in ("高度可疑", "可疑"):
            print("结论：这条坏视频元数据露了马脚，快筛能抓到，值得全量跑。")
        else:
            print("结论：这条坏视频元数据看着正常，快筛抓不到这一类。")
        await client.disconnect()
        return 0
    print(f"已登录。开始盘点「{title}」视频元数据（不下载视频）……")
    items = await inventory(client, entity, (InputMessagesFilterVideo, InputMessagesFilterDocument))
    print(f"「{title}」视频共 {len(items)} 条，开始快筛……")
    rows = screen(items, title, chat_id, getattr(me, "id", None), reference)
    by_id = {r["item"]["message_id"]: r for r in rows}
    while True:
        text = input("\n输入已知坏视频的消息ID（链接最后的数字，多个用逗号隔开，直接回车结束）: ").strip()
        if not text:
            break
        for part in text.replace("，", ",").split(","):
            part = part.strip().rstrip("/")
            mid = part.rsplit("/", 1)[-1]
            if not mid.isdigit():
                print(f"  {part}: 看不懂，跳过")
                continue
            r = by_id.get(int(mid))
            if r is None:
                print(f"  消息 {mid}: 不在本次盘点里（可能不是视频或不在这个群组）")
            else:
                it = r["item"]
                print(f"  消息 {mid}: 标记={r['flag']} 时长={fmt_duration(it['duration'])} "
                      f"大小={it['size']/1048576:.0f}MB 码率={round(r['bitrate']) if r['bitrate'] else '?'}kbps "
                      f"码率比={round(r['ratio'], 2) if r['ratio'] is not None else '?'}")
    await client.disconnect()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
tdl 转发便携版外壳
账号 A 收藏 -> 共有群组 -> 账号 B 收藏
底层转发由开源工具 tdl (https://github.com/iyear/tdl) 完成，本脚本只负责：
登录引导、选群组、导出清单、按原顺序分批转发、断点续跑。
所有数据（登录会话、配置、进度、导出清单）都保存在本文件夹的 data 目录里，不上传。
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
LOGS = BASE / "logs"
TDL = Path(os.environ.get("TDL_EXE", BASE / "tdl.exe"))
CONFIG_FILE = DATA / "config.json"
CHUNK = 100
TEST_N = 10

SEGMENTS = {
    "A": {
        "ns": "accA",
        "title": "第一段：账号 A 收藏 -> 共有群组",
        "export": DATA / "A-saved-export.json",
        "state": DATA / "state-A.json",
        "group_key": "group_id_a",
        "group_name_key": "group_name_a",
    },
    "B": {
        "ns": "accB",
        "title": "第二段：共有群组 -> 账号 B 收藏",
        "export": DATA / "B-group-export.json",
        "state": DATA / "state-B.json",
        "group_key": "group_id_b",
        "group_name_key": "group_name_b",
    },
}


def ensure_dirs():
    DATA.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def load_config():
    cfg = load_json(CONFIG_FILE, {})
    cfg.setdefault("proxy", "")
    cfg.setdefault("delay_ms", 500)
    cfg.setdefault("include_text", False)
    return cfg


def save_config(cfg):
    save_json(CONFIG_FILE, cfg)


def log_line(segment, text):
    ensure_dirs()
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [{segment}] {text}\n"
    with open(LOGS / f"segment-{segment}.log", "a", encoding="utf-8") as f:
        f.write(line)


def ask(prompt, default=""):
    try:
        v = input(prompt).strip()
    except EOFError:
        return default
    return v if v else default


def confirm(prompt, default_no=True):
    suffix = " [y/N] " if default_no else " [Y/n] "
    v = ask(prompt + suffix).lower()
    if not v:
        return not default_no
    return v in ("y", "yes")


def global_args(cfg, ns):
    args = [str(TDL), "--storage", f"type=bolt,path={DATA / 'tdl-data'}",
            "-n", ns, "--pool", "2", "--limit", "1", "--disable-progress-ps"]
    if cfg.get("proxy"):
        args += ["--proxy", cfg["proxy"]]
    return args


def run_tdl(cfg, ns, sub_args, capture=False):
    """运行 tdl。capture=True 时捕获输出并返回 (exit_code, text)，否则直通控制台。"""
    cmd = global_args(cfg, ns) + sub_args
    print("\n> tdl " + " ".join(sub_args))
    try:
        if capture:
            p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               text=True, encoding="utf-8", errors="replace")
            return p.returncode, p.stdout or ""
        p = subprocess.run(cmd)
        return p.returncode, ""
    except FileNotFoundError:
        print(f"找不到 tdl 程序：{TDL}\n请确认压缩包已完整解压，不要只拿出 start.bat 单独运行。")
        return 127, ""
    except KeyboardInterrupt:
        print("\n已中断。")
        return 130, ""


# ---------------- 登录与设置 ----------------

def do_login(cfg, segment):
    ns = SEGMENTS[segment]["ns"]
    print(f"\n登录账号 {segment}（会话只保存在本机 data 文件夹）")
    print("1. 扫码登录（推荐：手机 TG 里切换到该账号，设置 -> 设备 -> 扫码）")
    print("2. 手机号 + 验证码登录")
    choice = ask("选 1 或 2（直接回车=1）：", "1")
    mode = "qr" if choice != "2" else "code"
    code, _ = run_tdl(cfg, ns, ["login", "-T", mode])
    if code == 0:
        print(f"账号 {segment} 登录完成。")
    else:
        print(f"登录未完成（退出码 {code}）。常见原因：代理没填对、扫码时手机上是另一个账号、验证码过期。")
    return code == 0


def set_proxy(cfg):
    cur = cfg.get("proxy", "")
    print("\n代理设置")
    print("电脑开着代理软件才能上 TG 的话，填代理地址，例如 socks5://127.0.0.1:7890（端口换成你的）。")
    print("不用代理就直接回车清空。")
    if cur:
        # 不回显完整代理（可能含密码）
        shown = cur.split("@")[-1]
        print(f"当前代理：...@{shown}" if "@" in cur else f"当前代理：{cur}")
    v = ask("代理地址：")
    if v and not v.startswith(("socks5://", "http://", "https://")):
        print("格式不对，应以 socks5:// 或 http:// 开头，未保存。")
        return
    cfg["proxy"] = v
    save_config(cfg)
    print("已保存。" if v else "已清空代理。")


def set_delay(cfg):
    print(f"\n每条消息之间的间隔，当前 {cfg['delay_ms']} 毫秒。")
    print("间隔越大越不容易触发限流，但总时长越长。4140 条时：500ms 约多 35 分钟，1000ms 约多 69 分钟。")
    v = ask("输入毫秒数（200-3000，直接回车不改）：")
    if not v:
        return
    try:
        ms = int(v)
    except ValueError:
        print("不是数字，未保存。")
        return
    if not 200 <= ms <= 3000:
        print("超出范围，未保存。")
        return
    cfg["delay_ms"] = ms
    save_config(cfg)
    print(f"已保存：{ms} 毫秒/条。")


def toggle_text(cfg):
    cfg["include_text"] = not cfg.get("include_text", False)
    save_config(cfg)
    state = "包含纯文字消息" if cfg["include_text"] else "只转媒体消息（视频/图片/文件等）"
    print(f"\n已切换为：{state}。")
    print("注意：切换后需要重新导出清单，进度会重置（已转的可能重复），请在开始转发前定好。")


# ---------------- 选群组 ----------------

def pick_group(cfg, segment):
    seg = SEGMENTS[segment]
    print(f"\n正在用账号 {segment} 读取聊天列表，找共有群组……")
    code, out = run_tdl(cfg, seg["ns"], ["chat", "ls", "-o", "json"], capture=True)
    if code != 0:
        print("读取失败。先确认账号已登录、代理正确。输出如下：")
        print(out[-2000:])
        return None
    start, end = out.find("["), out.rfind("]")
    if start < 0 or end < start:
        print("没读到聊天列表，输出如下：")
        print(out[-2000:])
        return None
    try:
        chats = json.loads(out[start:end + 1])
    except Exception as e:
        print(f"聊天列表解析失败：{e}")
        return None
    groups = [c for c in chats if c.get("type") in ("group", "channel")]
    if not groups:
        print("没找到群组/频道。确认共有群组已建好、该账号已加入。")
        return None
    for i, c in enumerate(groups, 1):
        name = c.get("visible_name") or "-"
        print(f"{i:3d}. [{c.get('type')}] {name}  (ID {c.get('id')})")
    v = ask("输入共有群组的序号（直接回车取消）：")
    if not v:
        return None
    try:
        chosen = groups[int(v) - 1]
    except (ValueError, IndexError):
        print("序号不对。")
        return None
    cfg[seg["group_key"]] = str(chosen["id"])
    cfg[seg["group_name_key"]] = chosen.get("visible_name") or str(chosen["id"])
    save_config(cfg)
    print(f"已选：{cfg[seg['group_name_key']]} (ID {cfg[seg['group_key']]})")
    return cfg[seg["group_key"]]


def ensure_group(cfg, segment):
    seg = SEGMENTS[segment]
    gid = cfg.get(seg["group_key"])
    if gid:
        print(f"共有群组：{cfg.get(seg['group_name_key'], gid)} (ID {gid})（要换群组用主菜单 11）")
        return gid
    return pick_group(cfg, segment)


# ---------------- 导出与分批转发 ----------------

def do_export(cfg, segment, group_id, force=False):
    seg = SEGMENTS[segment]
    export_file = seg["export"]
    if export_file.exists() and not force:
        data = load_json(export_file, {})
        n = len(data.get("messages", []))
        print(f"使用已有导出清单：{n} 条（{export_file.name}）。要更新清单用主菜单 12。")
        return True
    if force:
        # 重新导出则清进度，避免清单变化后错位重复/漏转
        save_json(seg["state"], {"done": 0, "total": 0})
    args = ["chat", "export", "-o", str(export_file), "--with-content"]
    if segment == "B":
        args += ["-c", str(group_id)]
    if cfg.get("include_text"):
        args.append("--all")
    print("正在导出清单（只导消息列表，不下载视频文件）……")
    code, _ = run_tdl(cfg, seg["ns"], args)
    if code != 0 or not export_file.exists():
        print("导出失败。先确认已登录、代理正确，再重试。")
        return False
    data = load_json(export_file, {})
    print(f"导出完成：共 {len(data.get('messages', []))} 条。")
    return True


def load_messages(segment):
    seg = SEGMENTS[segment]
    data = load_json(seg["export"], {})
    msgs = data.get("messages", [])
    # tdl 导出是新->旧，倒过来按原顺序（旧->新）转发
    msgs = list(reversed(msgs))
    return data.get("id"), msgs


def record_skipped(segment, msgs_by_id, skipped_ids, failed_ids):
    """把跳过/失败的消息追加到 data/skipped-<段>.csv，按消息 ID 去重。"""
    if not skipped_ids and not failed_ids:
        return 0
    path = DATA / f"skipped-{segment}.csv"
    existing = set()
    if path.exists():
        try:
            with open(path, encoding="utf-8-sig", newline="") as f:
                for row in csv.DictReader(f):
                    existing.add(row.get("message_id", ""))
        except Exception:
            pass
    rows = []
    for mid, reason in [(i, "受保护（禁止转发），已跳过") for i in skipped_ids] + \
                       [(i, "转发失败") for i in failed_ids]:
        if str(mid) in existing:
            continue
        existing.add(str(mid))
        m = msgs_by_id.get(mid, {})
        date = ""
        if m.get("date"):
            date = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m["date"]))
        rows.append({
            "message_id": mid,
            "date": date,
            "file": m.get("file", ""),
            "text": (m.get("text") or "").replace("\n", " ")[:200],
            "reason": reason,
        })
    if rows:
        new_file = not path.exists()
        with open(path, "a", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["message_id", "date", "file", "text", "reason"])
            if new_file:
                w.writeheader()
            w.writerows(rows)
    return len(rows)


def forward_chunk(cfg, segment, chat_id, chunk, group_id, dry_run=False):
    """返回 (exit_code, skipped_ids, failed_ids)。只直转，受保护的由 tdl 跳过并报 SKIPPED_PROTECTED。"""
    seg = SEGMENTS[segment]
    batch_file = DATA / f"batch-{segment}-current.json"
    save_json(batch_file, {"id": chat_id, "messages": chunk})
    args = ["--delay", f"{cfg['delay_ms']}ms", "forward",
            "--from", str(batch_file), "--silent", "--mode", "direct"]
    if segment == "A":
        args += ["--to", str(group_id)]
    # B 段不带 --to，默认转发到自己的收藏
    if dry_run:
        args.append("--dry-run")
    # --delay 是全局参数，必须放在子命令前面
    cmd = global_args(cfg, seg["ns"]) + args
    print("\n> tdl " + " ".join(args))
    skipped, failed = [], []
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", bufsize=1)
    except FileNotFoundError:
        print(f"找不到 tdl 程序：{TDL}")
        return 127, skipped, failed
    try:
        for line in proc.stdout:
            print(line, end="")
            m = re.search(r"SKIPPED_PROTECTED msg=(\d+)", line)
            if m:
                skipped.append(int(m.group(1)))
                continue
            m = re.search(r":(\d+)\s*->.*error:", line)
            if m:
                failed.append(int(m.group(1)))
        proc.wait()
        return proc.returncode, skipped, failed
    except KeyboardInterrupt:
        proc.terminate()
        print("\n已中断。")
        return 130, skipped, failed


def run_segment(cfg, segment, test=False):
    seg = SEGMENTS[segment]
    print(f"\n==== {seg['title']} ====")
    group_id = ensure_group(cfg, segment)
    if not group_id:
        return
    if not do_export(cfg, segment, group_id):
        return
    chat_id, msgs = load_messages(segment)
    total = len(msgs)
    if total == 0:
        print("清单是空的，没有可转的消息。")
        return
    state = load_json(seg["state"], {"done": 0, "total": 0})
    done = int(state.get("done", 0))
    if done > total:
        print("进度记录与清单对不上（可能重新导出过），进度已重置为 0。")
        done = 0
    print(f"共 {total} 条，已完成 {done} 条，还剩 {total - done} 条。")
    if done >= total:
        print("本段已全部转完。如需重转，先在主菜单重置本段进度（会重复发送）。")
        return

    if test:
        chunk = msgs[done:done + TEST_N]
        print(f"\n试转：先 dry-run 预览接下来 {len(chunk)} 条（不真发）……")
        code, _, _ = forward_chunk(cfg, segment, chat_id, chunk, group_id, dry_run=True)
        if code != 0:
            print("dry-run 失败，先别真转，把上面的报错发我看。")
            return
        if not confirm(f"dry-run 没问题。真转发这 {len(chunk)} 条试试吗？（会计入进度，不会重复）"):
            return
        code, skipped, failed = forward_chunk(cfg, segment, chat_id, chunk, group_id)
        if code != 0:
            print("试转失败，进度未推进。检查群组里是否已收到部分，确认后再重试，避免重复。")
            log_line(segment, f"TEST FAIL ids={chunk[0]['id']}..{chunk[-1]['id']} exit={code}")
            return
        n_skip = record_skipped(segment, {m["id"]: m for m in msgs}, skipped, failed)
        done += len(chunk)
        save_json(seg["state"], {"done": done, "total": total})
        log_line(segment, f"TEST OK done={done}/{total} skipped={len(skipped)} failed={len(failed)}")
        if skipped or failed:
            print(f"本批跳过受保护 {len(skipped)} 条、失败 {len(failed)} 条，清单在 data\\skipped-{segment}.csv（新增 {n_skip} 条）。")
        print(f"\n试转完成，进度 {done}/{total}。去{'群组' if segment == 'A' else 'B 收藏'}里确认顺序、说明文字是否正常。")
        return

    if not confirm(f"开始转发剩余 {total - done} 条吗？中途可 Ctrl+C 停，下次从断点继续。"):
        return
    started = time.time()
    done_at_start = done
    total_skipped = 0
    while done < total:
        chunk = msgs[done:done + CHUNK]
        print(f"\n--- 第 {done // CHUNK + 1} 批：{done + 1}-{done + len(chunk)} / {total} ---")
        code, skipped, failed = forward_chunk(cfg, segment, chat_id, chunk, group_id)
        if code != 0:
            print(f"\n本批未完成（退出码 {code}），进度停在 {done}/{total}。")
            print("重试前先去目标里看这批收到多少，整批重跑可能重复已收到的部分。")
            log_line(segment, f"FAIL at {done} ids={chunk[0]['id']}..{chunk[-1]['id']} exit={code}")
            save_json(seg["state"], {"done": done, "total": total})
            return
        n_skip = record_skipped(segment, {m["id"]: m for m in msgs}, skipped, failed)
        total_skipped += len(skipped) + len(failed)
        if skipped or failed:
            print(f"本批跳过受保护 {len(skipped)} 条、失败 {len(failed)} 条，已记入 data\\skipped-{segment}.csv（新增 {n_skip} 条）。")
        done += len(chunk)
        save_json(seg["state"], {"done": done, "total": total})
        log_line(segment, f"OK done={done}/{total} skipped={len(skipped)} failed={len(failed)}")
        elapsed = time.time() - started
        processed = done - done_at_start
        eta = ""
        if processed > 0 and done < total:
            remain_sec = elapsed / processed * (total - done)
            eta = f"，预计还需约 {remain_sec / 60:.0f} 分钟"
        print(f"进度 {done}/{total}（{done * 100 // total}%）{eta}")
        if done < total:
            time.sleep(3)
    print(f"\n本段处理完：共 {total} 条，本次跳过/失败 {total_skipped} 条。")
    if total_skipped:
        print(f"跳过清单：data\\skipped-{segment}.csv（可用 Excel 打开，含日期、文件名、说明文字）。")
    if segment == "A":
        print("确认群组里数量无误后，再跑第二段。")
    else:
        print("去 B 收藏里核对数量和顺序，确认无误前别删群组和 A 原收藏。")


def show_status(cfg):
    print("\n==== 当前状态 ====")
    print(f"代理：{'已设置' if cfg.get('proxy') else '未设置（直连）'}")
    print(f"每条间隔：{cfg['delay_ms']} 毫秒")
    print(f"范围：{'包含纯文字消息' if cfg.get('include_text') else '只转媒体消息'}")
    for segment in ("A", "B"):
        seg = SEGMENTS[segment]
        state = load_json(seg["state"], {"done": 0, "total": 0})
        group = cfg.get(seg["group_name_key"], "未选")
        print(f"{seg['title']}：群组={group}，进度 {state.get('done', 0)}/{state.get('total', 0)}")


def reset_progress():
    print("\n重置哪段进度？重置后重跑会重复发送已转过的消息。")
    print("1. 第一段 A  2. 第二段 B  3. 两段都重置  0. 取消")
    v = ask("选择：")
    targets = {"1": ["A"], "2": ["B"], "3": ["A", "B"]}.get(v, [])
    for segment in targets:
        if confirm(f"确认重置{SEGMENTS[segment]['title']}的进度？"):
            save_json(SEGMENTS[segment]["state"], {"done": 0, "total": 0})
            print("已重置。")


def main():
    ensure_dirs()
    cfg = load_config()
    print("=" * 56)
    print("tdl 转发便携版：A 收藏 -> 共有群组 -> B 收藏")
    print("底层工具 tdl v0.20.4（开源，https://github.com/iyear/tdl）")
    print("登录会话、配置、进度都在本文件夹 data 里，不上传。")
    print("验证码只在本窗口输入，不要发给任何人。")
    print("=" * 56)
    while True:
        show_status(cfg)
        print("""
1. 登录账号 A
2. 登录账号 B
3. 设置代理
4. 试转第一段（先预览，再真转 10 条）
5. 转发第一段（A 收藏 -> 群组，断点续跑）
6. 试转第二段（先预览，再真转 10 条）
7. 转发第二段（群组 -> B 收藏，断点续跑）
8. 设置每条间隔
9. 切换范围（只转媒体 / 包含纯文字）
10. 重置进度
11. 重新选择群组
12. 重新导出清单（会重置该段进度）
0. 退出""")
        try:
            choice = input("选择：").strip()
        except EOFError:
            return
        try:
            if choice == "1":
                do_login(cfg, "A")
            elif choice == "2":
                do_login(cfg, "B")
            elif choice == "3":
                set_proxy(cfg)
            elif choice == "4":
                run_segment(cfg, "A", test=True)
            elif choice == "5":
                run_segment(cfg, "A")
            elif choice == "6":
                run_segment(cfg, "B", test=True)
            elif choice == "7":
                run_segment(cfg, "B")
            elif choice == "8":
                set_delay(cfg)
            elif choice == "9":
                toggle_text(cfg)
            elif choice == "10":
                reset_progress()
            elif choice == "12":
                seg_choice = ask("重新导出哪段清单？1=第一段(A收藏) 2=第二段(群组)：")
                if seg_choice in ("1", "2"):
                    segment = "A" if seg_choice == "1" else "B"
                    gid = ensure_group(cfg, segment)
                    if gid and confirm("重新导出会重置该段进度，已转的可能重复，确认？"):
                        do_export(cfg, segment, gid, force=True)
            elif choice == "11":
                seg_choice = ask("重新选哪段的群组？1=第一段(A) 2=第二段(B)：")
                if seg_choice in ("1", "2"):
                    pick_group(cfg, "A" if seg_choice == "1" else "B")
            elif choice == "0":
                print("已退出。进度和登录都保存在 data 文件夹，下次双击 start.bat 继续。")
                return
            else:
                print("输入不对，选菜单里的数字。")
        except KeyboardInterrupt:
            print("\n已中断，回到菜单。进度已按批保存。")


if __name__ == "__main__":
    main()

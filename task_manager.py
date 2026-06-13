#!/usr/bin/env python3
"""Task Manager - 后台任务守护进程

单文件实现，包含 daemon 守护进程 + CLI 接口。
纯 Python3 标准库，无第三方依赖。
"""

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

# --- Constants ---
BASE_DIR = Path.home() / ".task-manager"
TASKS_FILE = BASE_DIR / "tasks.json"
NOTIFY_FILE = BASE_DIR / "notify.json"
DAEMON_PID_FILE = BASE_DIR / "daemon.pid"
LOGS_DIR = BASE_DIR / "logs"
CHECK_INTERVAL = 30


# --- Directory setup ---

def ensure_dirs():
    BASE_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)


# --- JSON I/O ---

def read_tasks():
    if not TASKS_FILE.exists():
        return []
    try:
        with open(TASKS_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def write_tasks(tasks):
    with open(TASKS_FILE, 'w') as f:
        json.dump(tasks, f, indent=2, ensure_ascii=False)


def read_notifications():
    if not NOTIFY_FILE.exists():
        return []
    try:
        with open(NOTIFY_FILE) as f:
            return json.load(f)
    except (json.JSONDecodeError, IOError):
        return []


def write_notifications(notifications):
    with open(NOTIFY_FILE, 'w') as f:
        json.dump(notifications, f, indent=2, ensure_ascii=False)


# --- Helpers ---

def next_id(tasks):
    return max((t["id"] for t in tasks), default=0) + 1


def build_notification(task, status):
    elapsed_secs = None
    if task.get("started_at") and task.get("finished_at"):
        elapsed_secs = task["finished_at"] - task["started_at"]

    if elapsed_secs is None:
        elapsed_str = ""
    elif elapsed_secs < 60:
        elapsed_str = f"{elapsed_secs:.0f}秒"
    else:
        elapsed_str = f"{elapsed_secs / 60:.1f}分"

    return {
        "id": task["id"],
        "status": status,
        "command": task["command"],
        "message": f"任务 #{task['id']} {status} | 耗时 {elapsed_str} | {task['command']}",
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def update_elapsed(task):
    if not task.get("started_at"):
        return
    now = task.get("finished_at") or time.time()
    elapsed = now - task["started_at"]
    if elapsed < 60:
        task["elapsed_display"] = f"{elapsed:.0f}秒"
    elif elapsed < 3600:
        task["elapsed_display"] = f"{elapsed / 60:.1f}分"
    else:
        task["elapsed_display"] = f"{elapsed / 3600:.1f}时"


def write_log(task_id, message):
    log_path = LOGS_DIR / f"task_{task_id}.log"
    try:
        with open(log_path, 'a') as f:
            f.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}\n")
    except IOError:
        pass


# --- Commands ---

def cmd_start(args):
    ensure_dirs()
    tasks = read_tasks()
    tid = next_id(tasks)
    log_path = LOGS_DIR / f"task_{tid}.log"

    log_file = open(log_path, 'w')
    log_file.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting: {args.command}\n")
    log_file.flush()

    proc = subprocess.Popen(
        args.command,
        shell=True,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        preexec_fn=os.setsid,
    )

    task = {
        "id": tid,
        "command": args.command,
        "pid": proc.pid,
        "status": "running",
        "started_at": time.time(),
        "elapsed_display": "0秒",
        "timeout": args.timeout,
        "no_push": args.no_push,
        "exit_code": None,
        "finished_at": None,
    }

    log_file.write(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] PID: {proc.pid}\n")
    log_file.close()

    tasks.append(task)
    write_tasks(tasks)

    print(f"任务 #{tid} 已启动 (PID: {proc.pid})")


def cmd_list(args):
    tasks = read_tasks()
    if not tasks:
        print("暂无任务")
        return

    print(f"{'ID':<4} {'状态':<12} {'已运行':<10} {'命令':<40}")
    print("-" * 70)
    for t in sorted(tasks, key=lambda x: x["id"], reverse=True):
        print(f"{t['id']:<4} {t['status']:<12} {t.get('elapsed_display', '-'):<10} {t['command'][:40]}")


def cmd_status(args):
    tasks = read_tasks()
    task = next((t for t in tasks if t["id"] == args.id), None)
    if not task:
        print(f"任务 #{args.id} 不存在")
        return

    print(f"ID:          {task['id']}")
    print(f"命令:        {task['command']}")
    print(f"PID:         {task.get('pid', '-')}")
    print(f"状态:        {task['status']}")
    print(f"超时:        {task.get('timeout', '不限')}")

    if task.get("started_at"):
        started = datetime.fromtimestamp(task["started_at"]).strftime("%Y-%m-%d %H:%M:%S")
        print(f"开始时间:    {started}")

    if task.get("finished_at"):
        finished = datetime.fromtimestamp(task["finished_at"]).strftime("%Y-%m-%d %H:%M:%S")
        print(f"结束时间:    {finished}")

    print(f"已运行:      {task.get('elapsed_display', '-')}")

    if task.get("exit_code") is not None:
        print(f"退出码:      {task['exit_code']}")


def cmd_cancel(args):
    tasks = read_tasks()
    task = next((t for t in tasks if t["id"] == args.id), None)
    if not task:
        print(f"任务 #{args.id} 不存在")
        return

    if task["status"] != "running":
        print(f"任务 #{args.id} 当前状态: {task['status']}，无法取消")
        return

    pid = task["pid"]
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        try:
            os.kill(pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass

    task["status"] = "cancelled"
    task["finished_at"] = time.time()
    task["exit_code"] = -1
    update_elapsed(task)
    write_tasks(tasks)

    notifications = read_notifications()
    notifications.append(build_notification(task, "cancelled"))
    write_notifications(notifications)

    write_log(args.id, "Cancelled by user")
    print(f"任务 #{args.id} 已取消")


def cmd_notifications(args):
    notifications = read_notifications()
    if not notifications:
        print("暂无待通知")
        return

    for n in notifications:
        print(f"[{n['id']}] {n['message']}")


def cmd_ack(args):
    notifications = read_notifications()
    if not notifications:
        print("暂无待通知")
        return

    if args.id == "all":
        write_notifications([])
        print(f"已确认 {len(notifications)} 条通知")
    else:
        try:
            nid = int(args.id)
        except ValueError:
            print("参数错误: id 应为数字或 'all'")
            return

        before = len(notifications)
        notifications = [n for n in notifications if n["id"] != nid]
        if len(notifications) < before:
            write_notifications(notifications)
            print(f"已确认通知 #{nid}")
        else:
            print(f"通知 #{nid} 不存在")


def cmd_log(args):
    log_path = LOGS_DIR / f"task_{args.id}.log"
    if not log_path.exists():
        print(f"任务 #{args.id} 的日志不存在")
        return

    try:
        with open(log_path) as f:
            lines = f.readlines()

        if args.lines and len(lines) > args.lines:
            lines = lines[-args.lines:]

        sys.stdout.write("".join(lines))
    except IOError as e:
        print(f"读取日志失败: {e}")


# --- Daemon ---

def daemon_check():
    tasks = read_tasks()
    notifications = read_notifications()
    changed = False

    for task in tasks:
        if task["status"] != "running":
            continue

        pid = task["pid"]

        alive = True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            alive = False
        except PermissionError:
            alive = True

        now = time.time()
        update_elapsed(task)

        if not alive:
            exit_code = 0
            try:
                _, status = os.waitpid(pid, os.WNOHANG)
                exit_code = status
            except ChildProcessError:
                pass

            status_label = "completed" if exit_code == 0 else "failed"
            task["status"] = status_label
            task["finished_at"] = now
            task["exit_code"] = exit_code if exit_code != 0 else 0
            update_elapsed(task)

            notifications.append(build_notification(task, status_label))
            write_log(task["id"], f"Finished: {status_label} (exit: {exit_code})")
            push_meow(task, status_label)
            changed = True

        else:
            timeout = task.get("timeout")
            if timeout is not None and (now - task["started_at"]) > timeout:
                try:
                    os.killpg(os.getpgid(pid), signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    try:
                        os.kill(pid, signal.SIGTERM)
                    except (ProcessLookupError, PermissionError):
                        pass

                task["status"] = "timeout"
                task["finished_at"] = now
                task["exit_code"] = -9
                update_elapsed(task)

                notifications.append(build_notification(task, "timeout"))
                write_log(task["id"], f"Timeout after {task['timeout']}s, sent SIGTERM")
                push_meow(task, "timeout")
                changed = True

    if changed:
        write_tasks(tasks)
        write_notifications(notifications)


def push_meow(task, status_label):
    """通过 MeoW 推送通知到鸿蒙手机（非阻塞，失败不影响主流程）"""
    if task.get("no_push"):
        return
    tid = task["id"]
    cmd_preview = task.get("command", "")[:40]
    elapsed = task.get("elapsed_display", "")
    emoji = "✅" if status_label == "completed" else ("⏰" if status_label == "timeout" else "❌")
    msg = f"{emoji} 任务 #{tid} {status_label}！耗时 {elapsed} | {cmd_preview}"
    try:
        meow_url = os.environ.get("MEOW_PUSH_URL")
        if not meow_url:
            return  # 没配推送就不推
        import urllib.request
        encoded = urllib.request.quote(msg, safe='')
        url = f"{meow_url}/{encoded}"
        urllib.request.urlopen(url, timeout=5)
    except Exception:
        pass  # 推送失败不影响主流程


def daemon_loop():
    print(f"Task Manager daemon started (PID: {os.getpid()})", flush=True)
    while True:
        try:
            daemon_check()
        except Exception as e:
            print(f"Daemon error: {e}", flush=True)
        time.sleep(CHECK_INTERVAL)


def cmd_daemon(args):
    ensure_dirs()

    if DAEMON_PID_FILE.exists():
        try:
            old_pid = int(DAEMON_PID_FILE.read_text().strip())
            try:
                os.kill(old_pid, 0)
                print(f"Daemon 已在运行 (PID: {old_pid})")
                return
            except ProcessLookupError:
                print(f"清理残留 PID 文件 (旧 PID: {old_pid})")
        except (ValueError, IOError):
            pass
        DAEMON_PID_FILE.unlink(missing_ok=True)

    pid = os.fork()
    if pid > 0:
        print(f"Daemon 已启动 (PID: {pid})")
        return

    os.setsid()

    pid = os.fork()
    if pid > 0:
        os._exit(0)

    DAEMON_PID_FILE.write_text(str(os.getpid()))

    sys.stdin.close()
    daemon_log = LOGS_DIR / "daemon.log"
    try:
        log_fd = open(daemon_log, 'a')
        sys.stdout = log_fd
        sys.stderr = log_fd
    except IOError:
        pass

    daemon_loop()


def cmd_stop(args):
    if not DAEMON_PID_FILE.exists():
        print("Daemon 未在运行")
        return

    try:
        pid = int(DAEMON_PID_FILE.read_text().strip())
        try:
            os.kill(pid, signal.SIGTERM)
            print(f"已发送停止信号到 daemon (PID: {pid})")
        except ProcessLookupError:
            print("Daemon 进程不存在")
    except (ValueError, IOError) as e:
        print(f"停止 daemon 失败: {e}")
    finally:
        DAEMON_PID_FILE.unlink(missing_ok=True)


# --- CLI entry point ---

def main():
    ensure_dirs()

    parser = argparse.ArgumentParser(description="Task Manager - 后台任务守护进程")
    sub = parser.add_subparsers(dest="subcmd", help="可用命令")

    sub.add_parser("daemon", help="启动守护进程")
    sub.add_parser("stop", help="停止守护进程")

    p_start = sub.add_parser("start", help="启动新任务")
    p_start.add_argument("command", help="要执行的命令")
    p_start.add_argument("--timeout", type=int, default=None, help="超时时间（秒）")
    p_start.add_argument("--no-push", action="store_true", help="不推送 QQ 通知")

    sub.add_parser("list", help="列出所有任务")

    p_status = sub.add_parser("status", help="查看任务详情")
    p_status.add_argument("id", type=int, help="任务 ID")

    p_cancel = sub.add_parser("cancel", help="终止任务")
    p_cancel.add_argument("id", type=int, help="任务 ID")

    sub.add_parser("notifications", help="查看待通知")

    p_ack = sub.add_parser("ack", help="确认通知")
    p_ack.add_argument("id", help="通知 ID 或 'all'")

    p_log = sub.add_parser("log", help="查看任务日志")
    p_log.add_argument("id", type=int, help="任务 ID")
    p_log.add_argument("--lines", type=int, default=None, help="显示最近的行数（默认全部）")

    args = parser.parse_args()

    dispatch = {
        "daemon": cmd_daemon,
        "stop": cmd_stop,
        "start": cmd_start,
        "list": cmd_list,
        "status": cmd_status,
        "cancel": cmd_cancel,
        "notifications": cmd_notifications,
        "ack": cmd_ack,
        "log": cmd_log,
    }

    handler = dispatch.get(args.subcmd)
    if handler:
        handler(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()

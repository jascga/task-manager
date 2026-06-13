# Task Manager 🔨

> 后台任务守护进程 —— 启动任务 → 后台跑 → 完事推送手机

## 一句话
常驻守护进程 + CLI 工具，统一管理后台任务生命周期。
任务完成后通过 **MeoW** 推送到鸿蒙手机通知栏。

## 快速开始

```bash
# 1. 启动守护进程
python3 task_manager.py daemon

# 2. 启动任务
python3 task_manager.py start "你的命令" --timeout 600

# 3. 查看任务
python3 task_manager.py list

# 4. 等通知（MeoW 自动推送到手机）
```

## 功能

| 命令 | 说明 |
|------|------|
| `daemon` | 启动守护进程（后台常驻） |
| `start <cmd>` | 启动后台任务 |
| `list` | 列出所有任务 |
| `status <id>` | 查看任务详情 |
| `cancel <id>` | 终止任务 |
| `notifications` | 查看待通知 |
| `ack <id\|all>` | 确认通知 |
| `log <id>` | 查看任务日志 |
| `stop` | 停止守护进程 |

## 特性

- ✅ **纯 Python3** — 标准库实现，零依赖
- ✅ **守护进程** — 双 fork 守护化，持久运行
- ✅ **MeoW 推送** — 任务完成直接推送到鸿蒙手机
- ✅ **超时管理** — 支持任务超时自动终止
- ✅ **日志记录** — 每个任务独立日志文件
- ✅ **高可靠** — notify.json 兜底 + 推送双保险

## 架构

```
daemon (常驻 30秒轮询)
  ├─→ tasks.json (任务注册表)
  ├─→ notify.json (通知队列)
  └─→ MeoW API → 手机通知栏
```

## 数据目录

所有数据在 `~/.task-manager/` 下：
```
~/.task-manager/
├── task_manager.py    ← 主程序
├── daemon.pid         ← PID 文件
├── tasks.json         ← 任务注册表
├── notify.json        ← 通知队列
└── logs/
    └── task_<id>.log  ← 任务日志
```

## 依赖

- Python 3.10+
- MeoW 推送需要：鸿蒙手机 + MeoW 应用（[应用市场搜索"MeoW"](https://api.chuckfang.com)）

## License

MIT

## MeoW 推送配置（可选）

任务完成时推送到鸿蒙手机：

```bash
# 设置推送地址（你的 MeoW 专属链接）
export MEOW_PUSH_URL=https://api.chuckfang.com/你的昵称

# 启动任务
python3 task_manager.py start "命令" --timeout 600
```

不配置则不推送，不影响正常使用。

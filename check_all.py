# -*- coding: utf-8 -*-
"""冷链两段溯源监测系统 —— 一键校验汇总脚本。

整合项目全部静态校验与自动化测试，按顺序执行并汇总结果：
    1. ruff      静态检查（--no-cache，规避缓存目录权限问题）
    2. black     格式检查（--check）
    3. isort     导入排序检查（--check-only）
    4. pytest    自动化测试
    5. eslint    Web 前端 JS 静态校验
    6. htmlhint  Web 模板 HTML 静态校验

设计目标（课设答辩友好）：
    - 单条命令跑完全部门禁；退出码 0 表示全绿、1 表示存在失败
    - 逐项彩色输出 PASS / FAIL 与耗时，失败项打印末尾输出便于定位
    - 自动探测 cold_chain/venv 与根目录 .venv，无需手工激活环境
    - 支持 --only / --skip 定制范围，便于答辩现场演示单项

用法：
    python check_all.py                  # 跑全部 6 项
    python check_all.py --only ruff      # 只跑 ruff
    python check_all.py --skip pytest    # 跳过 pytest（快速演示）
    python check_all.py --list           # 列出全部检查项
    python check_all.py --no-color       # 禁用颜色（写日志 / 截图）
"""

import argparse
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

# 仓库根目录：本脚本所在目录
ROOT = Path(__file__).resolve().parent

# 虚拟环境候选路径（按优先级排列，Windows 优先）
VENV_CANDIDATES = (
    ROOT / "cold_chain" / "venv" / "Scripts",
    ROOT / ".venv" / "Scripts",
    ROOT / "cold_chain" / "venv" / "bin",
    ROOT / ".venv" / "bin",
)

# ANSI 颜色码
COLOR_RESET = "\033[0m"
COLOR_GREEN = "\033[32m"
COLOR_RED = "\033[31m"
COLOR_CYAN = "\033[36m"


@dataclass
class CheckItem:
    """一个可执行的校验项。"""

    key: str
    name: str
    desc: str
    argv: Optional[List[str]]


@dataclass
class CheckResult:
    """单个检查项的执行结果。"""

    key: str
    name: str
    passed: bool
    seconds: float
    detail: str


def find_tool(name: str, executable: Optional[str] = None) -> Optional[str]:
    """在虚拟环境或 PATH 中查找可执行工具，返回路径字符串或 None。"""
    filename = executable or name
    for directory in VENV_CANDIDATES:
        # Windows 可执行文件带 .exe 后缀，需同时尝试两种文件名
        for candidate_name in (filename, filename + ".exe"):
            candidate = directory / candidate_name
            if candidate.exists():
                return str(candidate)
    return shutil.which(name)


def build_check_items() -> List[CheckItem]:
    """构造全部校验项；工具缺失时该项 argv 为 None，执行时判为失败。"""
    ruff = find_tool("ruff")
    black = find_tool("black")
    isort = find_tool("isort")
    npm = find_tool("npm")
    python = find_tool("python") or sys.executable
    return [
        CheckItem(
            "ruff",
            "Ruff 静态检查",
            "代码风格 / 命名 / 错误检查",
            [ruff, "check", "--no-cache", "."] if ruff else None,
        ),
        CheckItem(
            "black", "Black 格式检查", "格式一致性", [black, "--check", "."] if black else None
        ),
        CheckItem(
            "isort",
            "isort 导入排序",
            "导入分组与排序",
            [isort, "--check-only", "."] if isort else None,
        ),
        CheckItem(
            "pytest", "pytest 自动化测试", "单元 / 接口 / 业务规则", [python, "-m", "pytest", "-q"]
        ),
        CheckItem(
            "eslint",
            "ESLint 前端脚本",
            "static/js 静态校验",
            [npm, "run", "lint:js"] if npm else None,
        ),
        CheckItem(
            "htmlhint",
            "htmlhint 模板校验",
            "templates 静态校验",
            [npm, "run", "lint:html"] if npm else None,
        ),
    ]


def run_check(item: CheckItem, verbose: bool) -> CheckResult:
    """执行单个校验项，返回执行结果（含失败时的输出摘要）。"""
    if not item.argv:
        return CheckResult(
            item.key,
            item.name,
            False,
            0.0,
            "工具未找到：请先运行 python init_env.py 安装 Python 依赖，"
            "并在仓库根目录运行 npm install 安装前端依赖。",
        )

    started = time.time()
    try:
        proc = subprocess.run(
            item.argv,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        seconds = time.time() - started
        output = proc.stdout.strip()
        passed = proc.returncode == 0
    except subprocess.TimeoutExpired:
        seconds = time.time() - started
        output = "执行超时（超过 600 秒）"
        passed = False
    except OSError as exc:
        seconds = time.time() - started
        output = f"无法执行：{exc}"
        passed = False

    detail = output if (verbose or not passed) else ""
    return CheckResult(item.key, item.name, passed, seconds, detail)


def paint(text: str, color: str, enabled: bool) -> str:
    """按需给文本着色，--no-color 或重定向输出时自动关闭。"""
    return f"{color}{text}{COLOR_RESET}" if enabled else text


def main() -> int:
    """命令入口：按参数筛选并执行校验项，汇总结果并返回退出码。"""
    parser = argparse.ArgumentParser(description="冷链两段溯源监测系统 · 一键校验汇总")
    parser.add_argument("--only", help="只执行指定项，逗号分隔，如 ruff,black")
    parser.add_argument("--skip", help="跳过指定项，逗号分隔，如 pytest")
    parser.add_argument("--list", action="store_true", help="列出全部检查项后退出")
    parser.add_argument("--no-color", action="store_true", help="禁用彩色输出")
    parser.add_argument("--verbose", action="store_true", help="打印每项完整输出")
    args = parser.parse_args()

    items = build_check_items()
    if args.list:
        print("可用检查项：")
        for item in items:
            print(f"  {item.key:10s} {item.name} —— {item.desc}")
        return 0

    only = set(args.only.split(",")) if args.only else None
    skip = set(args.skip.split(",")) if args.skip else set()
    selected = [
        item
        for item in items
        if (only is None or item.key in only) and item.key not in skip
    ]

    color = not args.no_color and sys.stdout.isatty()
    print("=" * 66)
    print(paint("冷链两段溯源监测系统 · 一键校验汇总", COLOR_CYAN, color))
    print("=" * 66)
    print(f"仓库根目录：{ROOT}")
    print(f"检查项数量：{len(selected)}")
    print("-" * 66)

    results = []
    for index, item in enumerate(selected, 1):
        result = run_check(item, args.verbose)
        results.append(result)
        tag = (
            paint("PASS", COLOR_GREEN, color)
            if result.passed
            else paint("FAIL", COLOR_RED, color)
        )
        print(
            f"[{index}/{len(selected)}] {item.name:14s} {tag} ({result.seconds:.1f}s)"
        )
        if result.detail:
            for line in result.detail.splitlines()[-20:]:
                print(f"    | {line}")

    passed_count = sum(1 for result in results if result.passed)
    print("-" * 66)
    print(f"汇总：{passed_count}/{len(results)} 项通过")
    failed = [result for result in results if not result.passed]
    if failed:
        print(
            paint("失败项：" + ", ".join(result.key for result in failed), COLOR_RED, color)
        )
        print("请按上方输出定位问题（失败项已打印末尾 20 行输出）。")
        print("=" * 66)
        return 1
    print(paint("结果：全部通过，可以提交。", COLOR_GREEN, color))
    print("=" * 66)
    return 0


if __name__ == "__main__":
    sys.exit(main())

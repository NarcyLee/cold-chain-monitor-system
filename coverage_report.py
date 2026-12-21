# -*- coding: utf-8 -*-
"""冷链两段溯源监测系统 —— 测试覆盖率报告生成脚本。

封装 pytest-cov，单条命令生成三种交付物：
    1. 终端摘要：term-missing 明细，逐文件显示未覆盖行号
    2. coverage.xml：供 CI / 报告引用的机器可读结果
    3. htmlcov/index.html：可截图、可写进课设报告的可视化覆盖率页面

覆盖率统计范围由根目录 pyproject.toml 的 [tool.coverage.*] 统一配置：
以 cold_chain/ 为统计根，排除 venv、tests、缓存与报告产物。

用法：
    python coverage_report.py                    # 生成全部报告
    python coverage_report.py --fail-under 80    # 低于 80% 时退出码 1
    python coverage_report.py --no-html          # 不生成 HTML（仅终端 + XML）
    python coverage_report.py --no-color         # 禁用彩色输出（写日志 / 截图）
"""

import argparse
import subprocess
import sys
from pathlib import Path
from typing import List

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


def find_python() -> str:
    """定位含 pytest-cov 的虚拟环境解释器，找不到则返回当前解释器。"""
    for directory in VENV_CANDIDATES:
        for candidate_name in ("python", "python.exe"):
            candidate = directory / candidate_name
            if candidate.exists():
                return str(candidate)
    return sys.executable


def build_command(python: str, args: argparse.Namespace) -> List[str]:
    """构造 pytest-cov 命令：始终输出 term-missing + XML，按需输出 HTML。"""
    command = [
        python,
        "-m",
        "pytest",
        "-q",
        "--cov=cold_chain",
        "--cov-report=term-missing",
        "--cov-report=xml",
    ]
    if not args.no_html:
        command.append("--cov-report=html")
    if args.fail_under is not None:
        command.append(f"--cov-fail-under={args.fail_under}")
    return command


def main() -> int:
    """命令入口：生成覆盖率报告并返回 pytest 退出码。"""
    parser = argparse.ArgumentParser(description="冷链两段溯源监测系统 · 测试覆盖率报告")
    parser.add_argument(
        "--fail-under", type=int, default=None, help="覆盖率低于该百分比时以退出码 1 结束，如 80"
    )
    parser.add_argument("--no-html", action="store_true", help="不生成 HTML 报告")
    parser.add_argument("--no-color", action="store_true", help="禁用彩色输出")
    args = parser.parse_args()

    python = find_python()
    command = build_command(python, args)
    color = not args.no_color and sys.stdout.isatty()

    print("=" * 66)
    print(
        f"{COLOR_CYAN}冷链两段溯源监测系统 · 测试覆盖率报告{COLOR_RESET}"
        if color
        else "冷链两段溯源监测系统 · 测试覆盖率报告"
    )
    print("=" * 66)
    print(f"解释器：{python}")
    print(f"命令：{' '.join(command)}")
    print("-" * 66)

    # pytest-cov 输出直接透传，便于答辩现场截图与定位未覆盖行
    # 先刷缓冲，保证标题横幅在子进程输出之前显示
    sys.stdout.flush()
    proc = subprocess.run(command, cwd=str(ROOT), check=False)
    print("-" * 66)

    if proc.returncode == 0:
        message = "结果：覆盖率报告生成成功。"
        print(f"{COLOR_GREEN}{message}{COLOR_RESET}" if color else message)
        if not args.no_html:
            print("HTML 报告：htmlcov/index.html")
        print("XML 报告：coverage.xml")
    else:
        message = "结果：pytest 未通过或覆盖率未达阈值，请查看上方明细。"
        print(f"{COLOR_RED}{message}{COLOR_RESET}" if color else message)
    print("=" * 66)
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())

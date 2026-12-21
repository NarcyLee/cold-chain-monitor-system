"""批量仿真数据脚本：按批次生成温湿度时序数据并写库，固定种子可复现。

设计约束：
1. 独立进程按需运行，不驻留、不对外提供 Web 服务；
2. 原始数据仅由仿真脚本写入，Web 端只读；
3. 重复 (batch_no, recorded_at) 由 INSERT IGNORE + 联合唯一索引幂等忽略；
4. 随机种子与采样间隔取自配置，不在代码中硬编码。
"""

import argparse
import logging
import random
from datetime import datetime, timedelta

from config.config import get_simulator_config
from model import temp_model

logger = logging.getLogger(__name__)

# 演示基准时间：仅在未显式指定起始时间时使用，不写死本机路径或密钥
_DEFAULT_START = datetime(2026, 12, 1, 10, 0, 0)


def generate_samples(batch_no, count, start_time=None, seed=None):
    """生成 count 条仿真数据；相同种子与起始时间下结果可复现。"""
    config = get_simulator_config()
    actual_seed = config["seed"] if seed is None else seed
    interval = config["interval_seconds"]
    rng = random.Random(actual_seed)
    base = datetime.fromisoformat(start_time) if start_time else _DEFAULT_START

    samples = []
    for index in range(count):
        recorded = base + timedelta(seconds=interval * index)
        samples.append(
            {
                "batch_no": batch_no,
                "temperature": round(6.0 + rng.uniform(0.0, 3.0), 2),
                "humidity": round(78.0 + rng.uniform(0.0, 8.0), 2),
                "recorded_at": recorded.strftime("%Y-%m-%dT%H:%M:%S"),
                "source": "simulate",
            }
        )
    return samples


def run_batch(batch_no, count, start_time=None, seed=None):
    """生成并写入批量数据，返回 (实际写入条数, 生成条数)。"""
    samples = generate_samples(batch_no, count, start_time, seed)
    written = temp_model.insert_env_records(samples)
    ignored = len(samples) - written
    logger.info(
        "批量仿真完成：batch_no=%s 生成=%d 写入=%d 忽略=%d",
        batch_no,
        len(samples),
        written,
        ignored,
    )
    return written, len(samples)


def main(argv=None):
    """命令行入口：python -m scripts.batch_simulate --batch-no B1 --count 100。"""
    parser = argparse.ArgumentParser(description="批量生成温湿度仿真数据")
    parser.add_argument("--batch-no", required=True, help="批次编号")
    parser.add_argument("--count", type=int, default=100, help="生成条数")
    parser.add_argument("--start-time", default=None, help="起始时间 YYYY-MM-DDTHH:MM:SS")
    parser.add_argument("--seed", type=int, default=None, help="随机种子（默认取配置）")
    args = parser.parse_args(argv)

    written, total = run_batch(args.batch_no, args.count, args.start_time, args.seed)
    print("批量仿真完成：生成 %d 条，实际写入 %d 条，忽略 %d 条" % (total, written, total - written))
    return written


if __name__ == "__main__":
    main()

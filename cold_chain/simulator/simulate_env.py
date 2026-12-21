"""独立温湿度仿真脚本：固定种子、按需运行、不驻留、不对外服务。

数据写入 t_env_data，告警由通用滞环判定函数写入 t_alarm。阈值与采样间隔
全部取自 config，异常遵循 error_spec.md，不新增路由、不写前端代码。
"""

import configparser
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

# 兼容直接以脚本方式运行（python simulator/simulate_env.py）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymysql.err import MySQLError  # noqa: E402

from common.constants import (  # noqa: E402
    ALARM_TYPE_HUMIDITY,
    ALARM_TYPE_TEMP,
    DECISION_RELEASE,
    DECISION_TRIGGER,
    SOURCE_SIMULATE,
    STATE_ALARM,
    STATE_NORMAL,
)
from common.exception import BusinessError  # noqa: E402
from common.resp import fail, success  # noqa: E402
from config.config import get_simulator_config, get_threshold_defaults  # noqa: E402
from model import temp_model  # noqa: E402
from model.db import execute_query  # noqa: E402
from service.monitor_service import evaluate_hysteresis  # noqa: E402

# 演示批次标识：仓储段与转运段各一批，对应两段冷链链路
STORAGE_BATCH_NO = "SIM-B20260001"
TRANSIT_BATCH_NO = "SIM-B20260002"

# 仿真数据起始时间：固定值保证 recorded_at 可复现，不是本机私有信息
SIM_START_TIME = datetime(2026, 12, 1, 9, 0, 0)

# 一次运行每段生成的时序点数量（仿真生成参数，非业务阈值）
SAMPLE_COUNT = 40

# 波形振幅系数：由 config 阈值区间宽度放大，使数据覆盖滞环带并偶发越限，
# 用于演示触发/解除；属于仿真波形参数，业务告警阈值一律从 config 读取
WAVE_AMPLITUDE_FACTOR = 1.25


def generate_value(base, amplitude, seed):
    """按固定种子生成单条采集值，保留两位小数。"""
    rng = random.Random(seed)
    return round(base + rng.uniform(-amplitude, amplitude), 2)


def build_profile(upper, lower):
    """由 config 阈值推导波形基线与振幅，不在代码中写死阈值数值。"""
    return (upper + lower) / 2.0, (upper - lower) * WAVE_AMPLITUDE_FACTOR


def simulate_batch(batch_no, temp_profile, humidity_profile, count, interval, seed):
    """按间隔生成时序数据，温度与湿度各用独立随机序列，固定种子保证可复现。"""
    records = []
    for index in range(count):
        recorded_at = SIM_START_TIME + timedelta(seconds=index * interval)
        records.append(
            {
                "batch_no": batch_no,
                "temperature": generate_value(
                    temp_profile[0], temp_profile[1], seed + index
                ),
                "humidity": generate_value(
                    humidity_profile[0], humidity_profile[1], seed + 1000 + index
                ),
                "recorded_at": recorded_at,
                "source": SOURCE_SIMULATE,
            }
        )
    return records


def write_samples(records):
    """按 (batch_no, recorded_at) 去重后写库；返回实际写入记录与忽略条数。"""
    if not records:
        return [], 0
    batch_no = records[0]["batch_no"]
    start = min(record["recorded_at"] for record in records)
    end = max(record["recorded_at"] for record in records)
    existing = {
        row["recorded_at"]
        for row in execute_query(
            "SELECT recorded_at FROM t_env_data WHERE batch_no = %s "
            "AND recorded_at BETWEEN %s AND %s",
            (batch_no, start, end),
        )
    }
    fresh = [record for record in records if record["recorded_at"] not in existing]
    ignored = len(records) - len(fresh)
    if fresh:
        try:
            temp_model.insert_env_records(fresh)
        except MySQLError as exc:
            # 唯一索引兜底：并发下重复键导致整批失败时记运行日志并继续
            print(f"[仿真运行日志] 批次 {batch_no} 写入失败：{exc}")
            return [], ignored + len(fresh)
    if ignored:
        print(f"[仿真运行日志] 批次 {batch_no} 重复数据已忽略 {ignored} 条")
    return fresh, ignored


def evaluate_batch(batch_no, records, temp_upper, temp_lower, hum_upper, hum_lower):
    """逐条判定：温度、湿度各维护独立状态机，命中触发时由判定函数写入告警。"""
    states = {ALARM_TYPE_TEMP: STATE_NORMAL, ALARM_TYPE_HUMIDITY: STATE_NORMAL}
    triggered = 0
    for record in records:
        metrics = (
            (ALARM_TYPE_TEMP, record["temperature"], temp_upper, temp_lower),
            (ALARM_TYPE_HUMIDITY, record["humidity"], hum_upper, hum_lower),
        )
        for alarm_type, value, upper, lower in metrics:
            decision, _ = evaluate_hysteresis(
                value, upper, lower, states[alarm_type], alarm_type, batch_no
            )
            if decision == DECISION_TRIGGER:
                states[alarm_type] = STATE_ALARM
                triggered += 1
            elif decision == DECISION_RELEASE:
                states[alarm_type] = STATE_NORMAL
    return triggered


def main():
    """入口：读配置 -> 生成两段数据 -> 去重写库 -> 滞环判定入库，不驻留。"""
    try:
        sim_cfg = get_simulator_config()
        defaults = get_threshold_defaults()
        seed = sim_cfg["seed"]
        interval = sim_cfg["interval_seconds"]
        segments = (
            ("仓储段", STORAGE_BATCH_NO, defaults["cold_temp"], defaults["cold_humidity"]),
            (
                "转运段",
                TRANSIT_BATCH_NO,
                defaults["vehicle_temp"],
                defaults["vehicle_humidity"],
            ),
        )

        written_total = 0
        ignored_total = 0
        alarm_total = 0
        for name, batch_no, temp_group, hum_group in segments:
            records = simulate_batch(
                batch_no,
                build_profile(*temp_group),
                build_profile(*hum_group),
                SAMPLE_COUNT,
                interval,
                seed,
            )
            fresh, ignored = write_samples(records)
            written_total += len(fresh)
            ignored_total += ignored
            try:
                alarm_total += evaluate_batch(
                    batch_no,
                    fresh,
                    temp_group[0],
                    temp_group[1],
                    hum_group[0],
                    hum_group[1],
                )
            except MySQLError as exc:
                # 告警写入失败记运行日志并继续后续批次，不中断仿真
                print(f"[仿真运行日志] 批次 {batch_no} 告警写入失败：{exc}")
            print(f"{name}（{batch_no}）：写入 {len(fresh)} 条，忽略 {ignored} 条")

        data = {
            "written": written_total,
            "ignored": ignored_total,
            "alarm": alarm_total,
        }
        print(
            f"仿真完成：seed={seed}, interval={interval}s, "
            f"写入={written_total}, 忽略={ignored_total}, 告警={alarm_total}"
        )
        return success(data, "仿真完成")
    except BusinessError as exc:
        print(f"[仿真失败] {exc.code} {exc.message}")
        return fail(exc.code, exc.message)
    except (RuntimeError, MySQLError, configparser.Error) as exc:
        print(f"[仿真失败] {exc}")
        return fail(1005, str(exc))


if __name__ == "__main__":
    main()

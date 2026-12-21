"""独立仿真脚本单元测试：可复现生成、去重写库、滞环判定与入口汇总。"""


from common.constants import DECISION_RELEASE, DECISION_TRIGGER
from simulator import simulate_env


def test_generate_value_reproducible():
    """固定种子生成相同数值，保留两位小数。"""
    assert simulate_env.generate_value(
        7.0, 1.0, 20261201
    ) == simulate_env.generate_value(7.0, 1.0, 20261201)
    value = simulate_env.generate_value(7.0, 1.0, 1)
    assert round(value, 2) == value


def test_build_profile():
    """波形基线取中值，振幅由阈值区间推导。"""
    assert simulate_env.build_profile(8.0, 6.0) == (7.0, 2.5)


def test_simulate_batch_reproducible():
    """相同参数生成完全相同的数据，时间按间隔递增。"""
    first = simulate_env.simulate_batch("B1", (7.0, 2.5), (82.0, 6.25), 3, 5, 1)
    second = simulate_env.simulate_batch("B1", (7.0, 2.5), (82.0, 6.25), 3, 5, 1)
    assert first == second
    assert len(first) == 3
    assert first[1]["recorded_at"] - first[0]["recorded_at"] == __import__(
        "datetime"
    ).timedelta(seconds=5)
    assert all(item["source"] == "simulate" for item in first)


def test_write_samples_deduplicates(monkeypatch):
    """已存在时间点的记录被忽略，仅新记录写库。"""
    records = [
        {"batch_no": "B1", "recorded_at": "t1", "temperature": 7.0, "humidity": 80.0},
        {"batch_no": "B1", "recorded_at": "t2", "temperature": 7.1, "humidity": 81.0},
    ]
    monkeypatch.setattr(
        simulate_env,
        "execute_query",
        lambda sql, params: [{"recorded_at": "t1"}],
    )
    written = []
    monkeypatch.setattr(
        "model.temp_model.insert_env_records",
        lambda fresh: written.extend(fresh) or len(fresh),
    )

    fresh, ignored = simulate_env.write_samples(records)

    assert [item["recorded_at"] for item in fresh] == ["t2"]
    assert ignored == 1
    assert len(written) == 1


def test_write_samples_empty():
    """空记录列表不写库，返回 (空, 0)。"""
    assert simulate_env.write_samples([]) == ([], 0)


def test_evaluate_batch_counts_triggers(monkeypatch):
    """逐条判定统计触发次数，温湿度各用独立状态机。"""
    sequence = [DECISION_TRIGGER, DECISION_RELEASE, DECISION_TRIGGER, None]
    calls = {"n": 0}

    def fake_evaluate(x, upper, lower, state, alarm_type, batch_no):
        decision = sequence[calls["n"] % len(sequence)]
        calls["n"] += 1
        return decision, None

    monkeypatch.setattr(simulate_env, "evaluate_hysteresis", fake_evaluate)
    records = [
        {"temperature": 9.0, "humidity": 90.0},
        {"temperature": 7.0, "humidity": 82.0},
    ]
    triggered = simulate_env.evaluate_batch("B1", records, 8.0, 6.0, 85.0, 80.0)
    assert triggered >= 1


def test_main_success(monkeypatch):
    """入口汇总写入/忽略/告警计数，返回成功响应。"""
    monkeypatch.setattr(
        simulate_env,
        "get_simulator_config",
        lambda: {"seed": 1, "interval_seconds": 5},
    )
    monkeypatch.setattr(
        simulate_env,
        "get_threshold_defaults",
        lambda: {
            "cold_temp": (8.0, 6.0),
            "cold_humidity": (85.0, 80.0),
            "vehicle_temp": (8.0, 6.0),
            "vehicle_humidity": (85.0, 80.0),
        },
    )
    monkeypatch.setattr(
        simulate_env, "simulate_batch", lambda *args: [{"recorded_at": "t1"}]
    )
    monkeypatch.setattr(simulate_env, "write_samples", lambda records: (records, 0))
    monkeypatch.setattr(simulate_env, "evaluate_batch", lambda *args: 1)

    result = simulate_env.main()
    assert result["code"] == 0
    assert result["data"]["written"] == 2
    assert result["data"]["alarm"] == 2


def test_simulate_batch_value_within_profile():
    """温湿度取值落在波形基线±振幅范围内，且保留两位小数。"""
    base, amplitude = simulate_env.build_profile(8.0, 6.0)
    records = simulate_env.simulate_batch(
        "B1", (base, amplitude), (base, amplitude), 20, 5, 20261201
    )
    for item in records:
        assert base - amplitude <= item["temperature"] <= base + amplitude
        assert base - amplitude <= item["humidity"] <= base + amplitude
        assert round(item["temperature"], 2) == item["temperature"]
        assert round(item["humidity"], 2) == item["humidity"]


def test_evaluate_batch_real_hysteresis(monkeypatch):
    """用真实滞环判定：越限触发一次并进入告警，回落至阈值下解除。"""
    inserted = []
    monkeypatch.setattr(
        "model.alert_model.insert_alarm",
        lambda record: inserted.append(record) or 1,
    )
    # 触发会同步推送站内通知，仿真单测不关心通知，拦截掉避免访问用户表
    monkeypatch.setattr(
        "service.notification_service.push_alarm_notification", lambda record: 1
    )
    records = [
        {"temperature": 9.5, "humidity": 82.0},  # 温度越限 -> 触发
        {"temperature": 5.0, "humidity": 82.0},  # 温度回落 -> 解除
    ]
    triggered = simulate_env.evaluate_batch("B1", records, 8.0, 6.0, 85.0, 80.0)
    assert triggered == 1
    assert len(inserted) == 1
    assert inserted[0]["alarm_type"] == "temp"
    assert inserted[0]["batch_no"] == "B1"


def test_write_samples_mysql_error(monkeypatch):
    """写库抛 MySQLError 时记运行日志并返回空写入、计入忽略。"""
    from pymysql.err import MySQLError

    records = [
        {"batch_no": "B1", "recorded_at": "t1", "temperature": 7.0, "humidity": 80.0}
    ]
    monkeypatch.setattr(simulate_env, "execute_query", lambda sql, params: [])

    def boom(fresh):
        raise MySQLError("duplicate key")

    monkeypatch.setattr("model.temp_model.insert_env_records", boom)
    fresh, ignored = simulate_env.write_samples(records)
    assert fresh == []
    assert ignored == 1

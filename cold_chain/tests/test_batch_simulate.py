"""批量仿真脚本单元测试：可复现性、时间递增、写库计数与命令行参数。"""

import pytest
from scripts import batch_simulate


@pytest.fixture(autouse=True)
def stub_config(monkeypatch):
    """固定配置中的种子与采样间隔。"""
    monkeypatch.setattr(
        batch_simulate,
        "get_simulator_config",
        lambda: {"seed": 20261201, "interval_seconds": 5},
    )


def test_generate_samples_reproducible():
    """相同种子与起始时间生成完全相同的数据。"""
    first = batch_simulate.generate_samples("B1", 5, "2026-12-01T10:00:00", 42)
    second = batch_simulate.generate_samples("B1", 5, "2026-12-01T10:00:00", 42)
    assert first == second


def test_generate_samples_shape():
    """生成条数、时间递增与来源字段正确。"""
    samples = batch_simulate.generate_samples("B1", 3, "2026-12-01T10:00:00", 1)
    assert len(samples) == 3
    assert samples[0]["recorded_at"] == "2026-12-01T10:00:00"
    assert samples[1]["recorded_at"] == "2026-12-01T10:00:05"
    assert samples[2]["recorded_at"] == "2026-12-01T10:00:10"
    assert all(item["batch_no"] == "B1" for item in samples)
    assert all(item["source"] == "simulate" for item in samples)
    assert all(0 <= item["temperature"] <= 10 for item in samples)
    assert all(70 <= item["humidity"] <= 90 for item in samples)


def test_run_batch_counts(monkeypatch):
    """写入条数取 insert_env_records 返回值，忽略条数由此派生。"""
    monkeypatch.setattr(
        "model.temp_model.insert_env_records", lambda records: len(records) - 1
    )
    written, total = batch_simulate.run_batch("B1", 4, "2026-12-01T10:00:00", 7)
    assert total == 4
    assert written == 3


def test_main_parses_args(monkeypatch):
    """命令行参数解析并转发给 run_batch。"""
    seen = {}

    def fake_run(batch_no, count, start_time=None, seed=None):
        seen.update(
            {
                "batch_no": batch_no,
                "count": count,
                "start_time": start_time,
                "seed": seed,
            }
        )
        return (count, count)

    monkeypatch.setattr(batch_simulate, "run_batch", fake_run)
    assert (
        batch_simulate.main(["--batch-no", "B9", "--count", "12", "--seed", "3"]) == 12
    )
    assert seen["batch_no"] == "B9"
    assert seen["count"] == 12
    assert seen["seed"] == 3

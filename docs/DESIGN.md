# Coldlanes 设计文档

## 1. 项目定位与核心目标

- 应用领域：AI Infra 与底层算法 - 无提示统计不变量排障
- 工程定位：保存同一时段的双探头配对证据，按线路计算温度偏置，并在完整证据成熟后签发整单放行凭证。
- 目标场景：医药冷链仓储人员核对线路温度记录，质量人员审阅偏置证据，放行岗位领取对应货物。

## 2. 系统模块划分与调用入口

| 子系统模块 | 核心职责 | 对外入口 | 核心实现 | 测试套件 |
|---|---|---|---|---|
| `pair_intake` | 配对解析、有效性三态、修订去重 | `POST /v1/pairs` | `src/coldlanes/pair_intake/` | `tests/test_pair_intake.py` |
| `paired_bias` | 按线路计算配对差值统计 | `GET /v1/report` | `src/coldlanes/paired_bias/` | `tests/test_paired_bias.py` |
| `calibration_policy` | 结合门槛判断整单是否成熟 | `demo` | `src/coldlanes/calibration_policy/` | `tests/test_calibration_policy.py` |
| `lane_registry` | 规则版本、线路集合与门槛持久化 | `POST /v1/configure` | `src/coldlanes/lane_registry/` | `tests/test_lane_registry.py` |
| `release_ledger` | 配对、校准、凭证和领取记录事务 | SQLite | `src/coldlanes/release_ledger/` | `tests/test_release_ledger.py` |
| `release_gateway` | 完整凭证签发、读回和领取校验 | `/v1/release/complete` | `src/coldlanes/release_gateway/` | `tests/test_release_gateway.py` |
| `release_probe` | 平移、乱序、重放对拍与线性基线 | `bench` / `fuzz` | `src/coldlanes/release_probe/` | `tests/test_release_probe.py` |

## 3. 关键边界条件与防错设计

| 边界场景 | 潜在风险 | 本项目设计策略 | 代码实现 | 验证测试 |
|---|---|---|---|---|
| 两路探头同幅平移 | 绝对温度变化被误当偏置 | 只统计同一配对的差值 | `src/coldlanes/paired_bias/estimator.py` | `tests/test_paired_bias.py` |
| 常数列差值为零 | 方差为零导致失败 | 偏置计算不依赖方差，零离散度正常完成 | `src/coldlanes/paired_bias/estimator.py` | `tests/test_paired_bias.py` |
| 相同编号重送 | 重复证据抬高样本数 | 同修订同内容只保留一次 | `src/coldlanes/pair_intake/normalizer.py` | `tests/test_pair_intake.py` |
| 旧修订晚到 | 旧值覆盖新值 | 修订号单调选择并记录替代原因 | `src/coldlanes/pair_intake/normalizer.py` | `tests/test_pair_intake.py` |
| 规则换版 | 旧证据进入新报告 | 报告固定规则版本并隔离其他版本 | `src/coldlanes/paired_bias/estimator.py` | `tests/test_paired_bias.py` |
| 进程重开 | 已签发凭证改变或消失 | SQLite 事务保存凭证和领取状态 | `src/coldlanes/release_ledger/repository.py` | `tests/test_release_ledger.py` |

## 4. 核心一致性与工程不变式

- 配对编号、修订号、规则版本和有效标记共同确定证据集合。
- 单条、分批、乱序和完全重送得到相同线路偏置。
- 两条探头同时增加任意常数不改变偏置。
- 整单凭证只在全部预期线路达到证据门槛后签发。
- 凭证保存规则版本、线路范围和证据摘要，重开后可原样读回。
- 领取动作只接受覆盖目标线路且规则版本一致的凭证。

## 5. 当前范围与运行边界

- 纯 Python 3.11 标准库运行，不使用外部中间件。
- 当前产品支持完整整单凭证；单线路先行凭证和共同等待窗口属于后续业务扩展。
- 温度值为同一工况下的配对读数，暂不处理多工况桥接。


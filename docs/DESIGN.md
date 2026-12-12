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
| `release_gateway` | 线路先行凭证签发、读回和领取校验 | `POST /v1/release` | `src/coldlanes/release_gateway/` | `tests/test_release_gateway.py`、`tests/test_lane_first_release.py` |
| `release_probe` | 平移、乱序、重放对拍与线性基线 | `bench` / `fuzz` | `src/coldlanes/release_probe/` | `tests/test_release_probe.py` |
| `strategy` | 持久化放行策略选择 | `GET /v1/config` | `src/coldlanes/strategy.py` | `tests/test_lane_first_release.py` |

## 3. 关键边界条件与防错设计

| 边界场景 | 潜在风险 | 本项目设计策略 | 代码实现 | 验证测试 |
|---|---|---|---|---|
| 两路探头同幅平移 | 绝对温度变化被误当偏置 | 只统计同一配对的差值 | `src/coldlanes/paired_bias/estimator.py` | `tests/test_paired_bias.py` |
| 常数列差值为零 | 方差为零导致失败 | 偏置计算不依赖方差，零离散度正常完成 | `src/coldlanes/paired_bias/estimator.py` | `tests/test_paired_bias.py` |
| 相同编号重送 | 重复证据抬高样本数 | 同修订同内容只保留一次，跨批次同样生效 | `src/coldlanes/pair_intake/normalizer.py`、`src/coldlanes/workbench.py` | `tests/test_pair_intake.py`、`tests/test_lane_first_release.py` |
| 旧修订晚到 | 旧值覆盖新值 | 修订号单调选择并记录替代原因；跨批次合并已持久化证据 | `src/coldlanes/pair_intake/normalizer.py`、`src/coldlanes/workbench.py` | `tests/test_pair_intake.py`、`tests/test_lane_first_release.py` |
| 同修订不同内容 | 静默覆盖已存证据 | 识别为 `revision-conflict` 并隔离，不写入 | `src/coldlanes/pair_intake/normalizer.py` | `tests/test_lane_first_release.py` |
| 规则换版 | 旧证据进入新报告 | 报告固定规则版本并隔离其他版本 | `src/coldlanes/paired_bias/estimator.py` | `tests/test_paired_bias.py` |
| 进程重开 | 已签发凭证改变或消失 | SQLite 事务保存凭证、证据快照、策略与领取状态 | `src/coldlanes/release_ledger/repository.py` | `tests/test_release_ledger.py`、`tests/test_lane_first_release.py` |
| 借用他线路凭证 | 未成熟线路提前领取 | 凭证 `lanes` 只含单线路，越界返回 `lane-not-covered` | `src/coldlanes/release_gateway/service.py` | `tests/test_lane_first_release.py` |
| 补证改写旧凭证 | 旧凭证随新样本漂移 | 凭证 ID 与内容由证据快照确定且不可改写 | `src/coldlanes/release_gateway/service.py` | `tests/test_lane_first_release.py` |
| 旧证据被替代后领取 | 用过期证据放行 | 领取校验绑定修订并与账本比对，返回 `evidence-superseded`/`evidence-conflict` | `src/coldlanes/release_gateway/service.py` | `tests/test_lane_first_release.py` |

## 4. 核心一致性与工程不变式

- 配对编号、修订号、规则版本和有效标记共同确定证据集合。
- 单条、分批、乱序和完全重送得到相同线路偏置；归一化在同一事务口径下合并已存证据。
- 两条探头同时增加任意常数不改变偏置。
- 按线路先行策略：线路自身达到门槛即签发只覆盖该线路的凭证，未成熟线路留置。
- 凭证保存策略、规则版本、线路范围、偏置、证据快照摘要，重开后可原样读回。
- 已签发凭证不可改写；补证只产生新线路凭证。
- 领取动作只接受覆盖目标线路、规则版本一致、偏置来源可核对且未被替代的凭证。
- 查看报告、预览放行不写凭证；只有领取写回执。

## 5. 当前范围与运行边界

- 纯 Python 3.11 标准库运行，不使用外部中间件。
- 本部署实现**按线路先行**策略并持久化选择；整单凭证签发作为保留旧契约继续可用。
- 共同窗口等待策略未实现（策略值会被明确拒绝）。
- 温度值为同一工况下的配对读数，暂不处理多工况桥接。


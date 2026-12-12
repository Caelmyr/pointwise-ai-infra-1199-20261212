# Coldlanes 冷链线路校准

## 本机测试与探测

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m coldlanes demo
PYTHONPATH=src python3 -m coldlanes bench --pairs 1200 --runs 3
PYTHONPATH=src python3 -m coldlanes fuzz --pairs 60 --rounds 12 --seed 17
```

服务方式：

```bash
PYTHONPATH=src python3 -m coldlanes --db /tmp/coldlanes.db serve --port 24363
curl http://127.0.0.1:24363/healthz
curl http://127.0.0.1:24363/routes
```

## 放行策略：按线路先行（lane-first）

本部署实现并持久化一种策略：**按线路先行**。策略名保存在 SQLite 的
`release_strategy` 设置中，报告、正式放行动作、领取校验和进程重开都读取同一
值，因此三者始终一致；不支持其它值（重开遇到未知值会明确报错）。

按线路先行的后果与义务：

- 某条线路自身证据达到配对门槛即可签发**只覆盖该线路**的凭证；未成熟线路继续
  留置。
- 每张线路凭证绑定线路、规则版本、偏置和本次使用的配对证据快照
  （`pair_id`、配对差值、修订号，见 `lane_evidence`）。
- 已签发凭证不可改写。补证只让新成熟线路获得自己的凭证，旧凭证逐字节不变。
- 未成熟线路不能借用其它线路的凭证领取货物（`lane-not-covered`）。
- 正式领取会校验凭证状态、线路覆盖范围、规则版本、偏置来源（凭证所记证据的均值
  必须等于凭证偏置）以及是否已领取；错线路、重复领取、用旧窗口覆盖新证据均拒绝。

## 业务流程

线路操作员导入车载记录器与独立参考探头的配对读数。系统按配对编号和修订保存证据，
排除无效槽位和旧规则读数，再用配对差值计算各线路偏置。归一化会把已持久化证据与
本次提交放在一起处理，因此重送去重、修订替代和同修订冲突隔离在**跨批次**同样成立。

`demo` 按按线路先行策略演示：

1. 初始 `lane-1` 三对差值 `2,2,2`（偏置 `2`），`lane-2` 只有一对 `0`，另有
   `lane-1` 完全重送和一个无效占位。
2. 正式放行只签发 `lane-1` 凭证；`lane-1` 领取成功（偏置 `2`），`lane-2` 领取因
   无凭证覆盖被拒绝。
3. 补证后 `lane-2` 取得自己的凭证（偏置 `0`），`lane-1` 凭证内容不变。
4. 两条线路各自领取；错线路、重复领取、规则不一致均产生可观察的拒绝原因。

## 主要入口

| 动作 | HTTP |
|---|---|
| 查看报告 | `GET /v1/report` |
| 读取策略与规则历史 | `GET /v1/config` |
| 导入配对 | `POST /v1/pairs` |
| 预览正式放行（不写凭证、不领取） | `POST /v1/release/prepare` |
| 正式放行（按策略签发凭证） | `POST /v1/release` |
| 签发整单凭证（保留的旧契约） | `POST /v1/release/complete` |
| 领取货物 | `POST /v1/claims` |
| 读回凭证 | `GET /v1/certificates/{id}` |

查看报告、预览放行、导入配对都不会消耗凭证；只有 `POST /v1/claims` 会写领取回执。
所有写操作使用 SQLite 事务。凭证读回与领取检查使用同一持久化账本。

## 配置

首次启动会登记线路 `lane-1`、`lane-2` 和规则版本 `3`，规则要求每条线路至少两对
有效读数。可用 `POST /v1/configure` 发布后续规则版本和新的线路集合。新规则不重写
旧凭证；旧凭证在领取时会因规则版本不一致被拒绝，但仍可按编号原样读回。

## 可选容器部署

```bash
docker compose up --build
```



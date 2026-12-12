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

## 业务流程

线路操作员导入车载记录器与独立参考探头的配对读数。系统按配对编号和修订保存证据，排除无效槽位和旧规则读数，再用配对差值计算各线路偏置。

`demo` 先导入一条已满足门槛的线路和一条证据不足的线路，此时没有整单凭证；补充第二条线路的第二对证据后，两条线路都满足证据门槛，系统签发覆盖两条线路的完整放行凭证。

## 主要入口

| 动作 | HTTP |
|---|---|
| 查看报告 | `GET /v1/report` |
| 导入配对 | `POST /v1/pairs` |
| 签发完整凭证 | `POST /v1/release/complete` |
| 领取货物 | `POST /v1/claims` |
| 读回凭证 | `GET /v1/certificates/{id}` |

所有写操作使用 SQLite 事务。凭证读回与领取检查使用同一持久化账本。

## 配置

首次启动会登记线路 `lane-1`、`lane-2` 和规则版本 `3`，规则要求每条线路至少两对有效读数。可用 `POST /v1/configure` 发布后续规则版本和新的线路集合。

## 可选容器部署

```bash
docker compose up --build
```


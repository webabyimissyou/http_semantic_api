# 测试说明

本文档说明如何在不接入任何外部系统的情况下测试 `http_semantic_api`。

## 测试目标

建议分 3 层来测：

1. 服务能否正常启动
2. API 推理链路是否正常
3. 模型检测能力是否符合预期

## 1. 启动测试

请使用已经安装 `torch`、`fastapi`、`uvicorn` 的 Python 环境。

示例命令：

```bash
cd /path/to/http_semantic_api
PYTHONPATH=./src \
python -m uvicorn http_semantic_api.main:app --host 127.0.0.1 --port 8000
```

如果 `8000` 端口被占用，可以换成 `18000`。

预期结果：

- 进程能正常启动
- 模型文件能被正确加载
- 启动阶段没有抛异常

说明：

- `config/settings.example.toml` 是模板文件
- `config/settings.toml` 是本地实际运行文件
- 开源使用时不建议把本地 `settings.toml` 提交到仓库

健康检查：

```bash
curl http://127.0.0.1:8000/healthz
```

重点看这些字段：

- `ok: true`
- `loaded: true`
- `memory_enabled`
- `feedback_enabled`

## 2. API 推理测试

仓库里已经带了一个请求示例：

- [predict-example.json](examples/predict-example.json)

执行：

```bash
cd /path/to/http_semantic_api
curl -X POST http://127.0.0.1:8000/v1/http/score \
  -H 'Content-Type: application/json' \
  --data @examples/predict-example.json
```

重点看这些返回字段：

- `verdict`
- `score`
- `margin`
- `normalized_http`
- `struct_key`

预期行为：

- HTTP 状态码是 `200`
- 返回是合法 JSON
- `normalized_http` 不为空
- `score` 在 `0` 到 `1` 之间
- `margin > 0` 表示判攻击
- `margin <= 0` 表示判正常

返回示例见：

- [predict-response-example.json](examples/predict-response-example.json)

## 3. 检测能力测试

这一层才是真正评估模型效果的重点。

建议准备你自己的标注样本，然后逐条打 `/v1/http/score`。

最少准备这几类：

1. 正常页面访问
2. SQL 注入
3. XSS
4. 路径穿越
5. 命令执行类 payload

建议记录：

- 样本的真实标签
- 模型返回的 `verdict`
- 模型返回的 `score`
- 模型返回的 `margin`

然后统计：

- TP：攻击样本判攻击
- TN：正常样本判正常
- FP：正常样本被误报为攻击
- FN：攻击样本被漏报

## 4. 结构记忆测试

结构记忆会基于历史结构统计对模型 margin 做轻微修正。

先查某个结构：

```bash
curl "http://127.0.0.1:8000/v1/memory/lookup?method=POST&host=example.local&url=/api/login?redirect=%2Fadmin"
```

重点看：

- `struct_key`
- `memory.total_w`
- `memory.attack_rate`
- `memory.confidence`

然后再次打分同一请求，观察：

- `memory_delta`
- `memory_total`
- `memory_attack_rate`
- `memory_confidence`

如果 `memory_total` 还没到配置中的最小阈值，`memory_delta` 可能还是 `0`。

## 5. 人工反馈测试

先写入一条人工反馈：

```bash
curl -X POST http://127.0.0.1:8000/v1/feedback \
  -H 'Content-Type: application/json' \
  -d '{"http_method":"POST","http_host":"example.local","http_url":"/api/login?redirect=%2Fadmin","label":1,"weight":24.0,"note":"manual confirm"}'
```

查看当前反馈记录：

```bash
curl http://127.0.0.1:8000/v1/feedback
```

再对同一请求重新调用 `/v1/http/score`，看：

- `feedback_used`
- `feedback_label`
- `feedback_weight`

预期行为：

- `feedback_used` 变成 `true`
- 返回里会体现人工反馈带来的加权结果

把反馈标记为已学习：

```bash
curl -X POST http://127.0.0.1:8000/v1/feedback/commit \
  -H 'Content-Type: application/json' \
  -d '{"struct_keys":["POST|example.local|/api/login|q:redirect"],"cleanup":false,"model_version":"test","learned_note":"manual review"}'
```

## 6. 常见问题

### `ModuleNotFoundError: No module named 'torch'`

说明你当前 Python 环境没有安装 PyTorch。请换一个已经带 `torch` 的环境，或者先安装 PyTorch。

### 应用能初始化，但绑定端口失败

这通常是运行环境限制，不一定是服务代码问题。先换一个端口再试。

### `loaded: false`

说明应用启动没有完整完成。重点检查：

- 本地 `config/settings.toml` 里的模型路径
- `models/http_semantic_model.pt` 是否存在
- 当前 Python 环境依赖是否齐全

### `memory_delta` 一直是 `0`

常见原因：

- 没开启 memory
- 记忆文件是空的
- 当前请求对应的结构键累计权重太小
- `min_count` 配置过高

### `feedback_used` 一直是 `false`

常见原因：

- 没开启 feedback
- 反馈文件为空
- 写入的 `struct_key` 跟当前请求不一致
- 反馈记录状态不是 `pending`

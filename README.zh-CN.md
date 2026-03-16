# http_semantic_api

详细测试说明见 [TESTING.zh-CN.md](TESTING.zh-CN.md)。

## 总体说明

现在包含 3 层运行能力：

1. 模型推理层
2. 可选的结构记忆层
3. 可选的人工反馈覆盖层

最终判定流程是：

1. 把输入 HTTP 规范化成模型可用文本
2. 用 step6 checkpoint 输出 `score` 和 `margin`
3. 根据方法、主机、路径、查询参数签名生成 `struct_key`
4. 当历史结构统计足够时，用结构记忆对 margin 做轻微修正
5. 当存在待生效的人工反馈时，用人工反馈覆盖统计结果

## 目录

- `src/http_semantic_api/`: 服务代码
- `config/settings.example.toml`: 配置模板
- `examples/`: 请求与返回示例
- `data/`: 本地结构记忆与人工反馈文件
- `models/`: 放置导出的模型文件

## 快速开始

1. 创建 Python 3.11+ 环境。
2. 安装依赖：

```bash
pip install -e .
```

3. 复制配置文件：

```bash
cp config/settings.example.toml config/settings.toml
```

`config/settings.toml` 仅作为本地运行配置使用，不建议提交到版本库。

4. 放入模型文件：

```bash
mkdir -p models
cp /path/to/your_model.pt models/http_semantic_model.pt
```

5. 启动服务：

```bash
python3 -m http_semantic_api.main
```

也可以直接用 `uvicorn`：

```bash
uvicorn http_semantic_api.main:app --host 0.0.0.0 --port 8000
```

## 运行环境要求

- Python 3.11+
- `torch`
- `fastapi`
- `uvicorn`

如果系统默认 `python3` 没有安装 `torch`，请改用其他带 `torch` 的 Python 环境。

## 接口

### 健康检查

```bash
curl http://127.0.0.1:8000/healthz
```

### 推理接口

```bash
curl -X POST http://127.0.0.1:8000/v1/http/score \
  -H 'Content-Type: application/json' \
  --data @examples/predict-example.json
```

请求示例见 [predict-example.json](examples/predict-example.json)。

返回示例见 [predict-response-example.json](examples/predict-response-example.json)。

推荐使用方式：

- 如果你已经有完整原始 HTTP 报文，就直接传 `raw_http`
- 如果你是在应用层接入，就传结构化字段 `method/url/headers/body`

### 结构记忆查询

```bash
curl "http://127.0.0.1:8000/v1/memory/lookup?method=POST&host=example.local&url=/api/login?redirect=%2Fadmin"
```

### 人工反馈写入

```bash
curl -X POST http://127.0.0.1:8000/v1/feedback \
  -H 'Content-Type: application/json' \
  -d '{"http_method":"POST","http_host":"example.local","http_url":"/api/login?redirect=%2Fadmin","label":1,"weight":24.0,"note":"manual confirm"}'
```

## Docker

构建镜像：

```bash
docker build -t http-semantic-api .
```

启动容器：

```bash
docker run --rm -p 8000:8000 \
  -v $(pwd)/config/settings.toml:/app/config/settings.toml:ro \
  -v $(pwd)/models:/app/models:ro \
  http-semantic-api
```

## 配置

运行参数模板见 `config/settings.example.toml`。本地运行时，请自行复制生成 `config/settings.toml`。

主要配置段说明：

- `[app]`：API 监听地址与端口
- `[model]`：模型路径、阈值、设备、CPU 线程参数
- `[memory]`：结构记忆开关、存储路径、学习阈值
- `[feedback]`：人工反馈开关、存储路径、重载周期

完整模板见 [settings.example.toml](config/settings.example.toml)。

## 检测能力评估

如果你要评估模型效果，不要只测一条样例。

建议至少准备这些类型的标注样本：

- 正常请求
- SQL 注入
- XSS
- 路径穿越
- 命令执行类请求

更详细的本地测试步骤见 [TESTING.zh-CN.md](TESTING.zh-CN.md)。

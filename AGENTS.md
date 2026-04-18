<!-- From: d:\git\generali\netboxmanager\AGENTS.md -->
# AGENTS.md — NetboxManager

> **状态：已初始化** — Python CLI 项目，使用 Click + httpx + pydantic-settings。

## 项目概览

- **项目名称：** NetboxManager（`netboxmanager`）
- **用途：** 将 SmartX CloudTower 的集群和虚拟机同步到 NetBox
- **技术栈：** Python 3.11+, Click, httpx, pydantic-settings, rich
- **入口命令：** `netboxmanager`

## 构建与运行

```bash
# 安装（开发模式）
pip install -e .

# 运行测试
pytest

# 运行 lint
ruff check src

# 运行同步（需配置 .env）
netboxmanager sync

# 验证连通性
netboxmanager validate-config
```

## 目录结构

```
netboxmanager/
├── pyproject.toml
├── .env.example
├── src/netboxmanager/
│   ├── __init__.py
│   ├── cli.py              # Click CLI 入口
│   ├── config.py           # pydantic-settings 配置
│   ├── models.py           # SmartX/NetBox 数据模型与字段映射
│   ├── smartx_client.py    # SmartX CloudTower API 客户端
│   ├── netbox_client.py    # NetBox REST API 客户端
│   └── sync.py             # 同步引擎
└── tests/
    ├── test_models.py
    └── test_smartx_client.py
```

## 代码约定

- 使用类型注解（`from __future__ import annotations`）
- 函数和类使用 docstrings
- 日志通过标准 `logging` 模块，CLI 使用 `rich` 美化输出
- 所有 API 客户端支持上下文管理器 (`with`)
- NetBox 外键字段优先使用 `name` 而非 `id`（REST API 兼容）

## 测试

- 使用 `pytest` + `respx` 进行 HTTP mock 测试
- 运行：`pytest tests -v`

## 注意事项

- NetBox 需预先创建 `custom_fields`（见 README.md）
- SmartX API 使用 token 认证（`Authorization: <token>` header）
- NetBox API 使用 token 认证（`Authorization: Token <token>` header）

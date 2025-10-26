# Prompt Management Platform

一个高性能的提示词管理平台，基于FastAPI构建，支持语义搜索、版本控制和角色管理。

## 🚀 核心特性

- **智能语义搜索**: 基于向量嵌入的高精度提示词搜索
- **版本控制**: 完整的提示词版本管理和历史追踪
- **角色管理**: 支持多种角色类型的提示词分类
- **模板渲染**: 动态变量替换和模板渲染功能
- **高性能**: 基于SQLAlchemy和Redis的优化存储方案
- **完整测试**: 81%测试覆盖率，176个测试用例
- **生产就绪**: 完整的日志、监控和异常处理

## 📋 技术栈

- **后端框架**: FastAPI 0.120.0+
- **数据库**: SQLite/PostgreSQL + SQLAlchemy 2.0.44
- **缓存**: Redis 7.0.0
- **向量搜索**: sqlite-vec 0.1.6+
- **嵌入模型**: 支持Ollama、OpenAI、HuggingFace
- **日志**: Loguru 0.7.3
- **测试**: Pytest 8.4.2 + pytest-cov

## 🛠️ 安装部署

### 环境要求

- Python 3.11+
- Redis Server
- SQLite 或 PostgreSQL

### 快速开始

1. **克隆项目**
```bash
git clone https://gitee.com/kirky-x/prompts.git
cd prompts
```

2. **安装依赖**
```bash
pip install -e .
```

3. **配置环境变量**
```bash
cp .env.example .env
# 编辑 .env 文件配置数据库和Redis连接
```

4. **启动服务**
```bash
python -m app.run
```

服务将在 `http://localhost:8000` 启动

## 📖 API文档

启动服务后访问：
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

### 主要API端点

#### 提示词管理
- `POST /api/v1/prompts/` - 创建提示词
- `GET /api/v1/prompts/{id}` - 获取提示词详情
- `POST /api/v1/prompts/search` - 语义搜索
- `POST /api/v1/prompts/{id}/render` - 渲染模板
- `PUT /api/v1/prompts/{id}/versions` - 创建新版本
- `DELETE /api/v1/prompts/{id}` - 删除提示词

#### 角色管理
- `GET /api/v1/roles/` - 获取角色列表
- `POST /api/v1/roles/` - 创建角色
- `PUT /api/v1/roles/{id}` - 更新角色
- `DELETE /api/v1/roles/{id}` - 删除角色

#### 健康检查
- `GET /health` - 服务健康状态
- `GET /stats` - 系统统计信息

## 🔧 配置说明

### 数据库配置
```env
DATABASE_URL=sqlite:///./prompts.db
# 或使用PostgreSQL
DATABASE_URL=postgresql://user:password@localhost/prompts
```

### Redis配置
```env
REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
```

### 嵌入模型配置
```env
EMBEDDING_PROVIDER=ollama  # ollama/openai/huggingface
EMBEDDING_MODEL=nomic-embed-text
OLLAMA_BASE_URL=http://localhost:11434
```

## 🧪 测试

运行完整测试套件：
```bash
python -m pytest tests/ -v --cov=app --cov-report=html
```

查看覆盖率报告：
```bash
open htmlcov/index.html
```

## 📊 项目结构

```
prompts/
├── app/                    # 主应用代码
│   ├── api/               # API路由
│   │   ├── prompts.py     # 提示词API
│   │   └── roles.py       # 角色API
│   ├── config.py          # 配置管理
│   ├── database.py        # 数据库连接
│   ├── dependencies.py    # 依赖注入
│   ├── embedding.py       # 向量嵌入服务
│   ├── exceptions.py      # 自定义异常
│   ├── logger.py          # 日志配置
│   ├── main.py           # FastAPI应用
│   ├── models.py         # 数据模型
│   ├── schemas.py        # Pydantic模式
│   ├── services.py       # 业务逻辑
│   └── run.py            # 启动脚本
├── tests/                 # 测试用例
└── pyproject.toml        # 项目配置
```

## 🔍 使用示例

### 创建提示词
```python
import requests

response = requests.post("http://localhost:8000/api/v1/prompts/", json={
    "name": "code_review",
    "description": "代码审查提示词",
    "role_name": "system",
    "content": "请审查以下代码：{code}",
    "tags": ["code", "review"]
})
```

### 语义搜索
```python
response = requests.post("http://localhost:8000/api/v1/prompts/search", json={
    "query": "代码审查",
    "limit": 10
})
```

### 模板渲染
```python
response = requests.post("http://localhost:8000/api/v1/prompts/1/render", json={
    "variables": {"code": "def hello(): print('world')"}
})
```

## 📈 性能特性

- **高并发**: 支持异步处理，优化数据库连接池
- **智能缓存**: Redis缓存热点数据，提升响应速度
- **向量搜索**: 基于sqlite-vec的高效语义搜索
- **资源优化**: 连接池管理，内存使用优化

## 🛡️ 安全特性

- **输入验证**: Pydantic模式严格验证
- **异常处理**: 统一异常处理和错误响应
- **日志审计**: 完整的请求日志和操作追踪
- **CORS配置**: 可配置的跨域访问控制

## 📝 开发指南

### 代码规范
- 遵循PEP 8编码规范
- 使用Black进行代码格式化
- 使用isort进行导入排序
- 类型注解覆盖率100%

### 测试规范
- 单元测试覆盖核心业务逻辑
- 集成测试验证API端点
- 边界条件和异常情况测试
- 并发安全性测试

## 🤝 贡献指南

1. Fork项目
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启Pull Request

## 📄 许可证

本项目采用MIT许可证 - 查看 [LICENSE](LICENSE) 文件了解详情

## 🔗 相关链接

- [FastAPI文档](https://fastapi.tiangolo.com/)
- [SQLAlchemy文档](https://docs.sqlalchemy.org/)
- [Pydantic文档](https://docs.pydantic.dev/)

---

**版本**: 0.1.0  
**维护者**: Kirky-X  
**最后更新**: 2024年
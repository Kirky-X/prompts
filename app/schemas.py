"""
Pydantic模型定义
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, model_serializer, validator

# ============= 角色相关 =============


class RoleBase(BaseModel):
    name: str
    description: Optional[str] = None


class RoleCreate(RoleBase):
    pass


class RoleResponse(RoleBase):
    id: int
    is_system: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ============= 占位符相关 =============


class Placeholder(BaseModel):
    """占位符定义"""

    name: str
    required: bool = False
    description: Optional[str] = None
    default: Optional[str] = None
    type: str = "string"  # "string", "number", "boolean"


# ============= LLM配置相关 =============


class LLMConfigBase(BaseModel):
    config_name: str = "default"
    model: Optional[str] = None
    temperature: Optional[float] = Field(None, ge=0, le=2)
    max_tokens: Optional[int] = Field(None, gt=0)
    top_p: Optional[float] = Field(None, ge=0, le=1)
    top_k: Optional[int] = Field(None, gt=0)
    frequency_penalty: Optional[float] = Field(None, ge=0, le=2)
    presence_penalty: Optional[float] = Field(None, ge=0, le=2)
    stop: Optional[Union[str, List[str]]] = None
    other_params: Optional[Dict[str, Any]] = None

    class Config:
        extra = "allow"  # 允许额外字段


class LLMConfigCreate(LLMConfigBase):
    pass


class LLMConfigResponse(LLMConfigBase):
    id: int
    prompt_version_id: int
    created_at: datetime

    class Config:
        from_attributes = True
        extra = "allow"  # 允许额外字段

    @validator("other_params", pre=True)
    def parse_other_params(cls, v):
        """将 JSON 字符串转换为字典"""
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return {}
        return v

    @model_serializer
    def serialize_model(self):
        """自定义序列化，将 other_params 中的字段展开到顶层"""
        data = {
            "id": self.id,
            "prompt_version_id": self.prompt_version_id,
            "config_name": self.config_name,
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
            "top_k": self.top_k,
            "frequency_penalty": self.frequency_penalty,
            "presence_penalty": self.presence_penalty,
            "stop": self.stop,
            "created_at": self.created_at,
        }

        # 将 other_params 中的字段展开到顶层
        if self.other_params and isinstance(self.other_params, dict):
            data.update(self.other_params)

        return data


# ============= Prompt版本相关 =============


class PromptVersionBase(BaseModel):
    content: str
    change_log: Optional[str] = None
    placeholders: Optional[List[str]] = []

    @validator("placeholders", pre=True)
    def parse_placeholders(cls, v):
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return parsed
                elif isinstance(parsed, dict):
                    return list(parsed.keys())
                return []
            except json.JSONDecodeError:
                return []
        elif isinstance(v, dict):
            return list(v.keys())
        return v if isinstance(v, list) else []


class PromptVersionCreate(BaseModel):
    content: str
    change_log: str = "Version update"  # 提供默认值
    placeholders: Optional[List[str]] = []
    version_type: str = "minor"  # 'minor' or 'major' or specific version like '2.0'
    llm_config: Optional[LLMConfigCreate] = None
    target_client_id: Optional[int] = None
    current_version_number: Optional[int] = None  # 用于乐观锁

    @validator("placeholders", pre=True)
    def parse_placeholders_create(cls, v):
        if isinstance(v, str):
            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return parsed
                elif isinstance(parsed, dict):
                    return list(parsed.keys())
                return []
            except json.JSONDecodeError:
                return []
        elif isinstance(v, dict):
            return list(v.keys())
        return v if isinstance(v, list) else []


class PromptVersionResponse(PromptVersionBase):
    id: int
    prompt_id: int
    version: str
    is_active: bool
    is_latest: bool
    target_client_id: Optional[int] = None
    created_by: Optional[str] = None
    version_number: int
    llm_configs: List[LLMConfigResponse] = []

    class Config:
        from_attributes = True


class PromptVersionUpdate(BaseModel):
    content: Optional[str] = None
    change_log: Optional[str] = None
    version_type: Optional[str] = "minor"
    llm_config: Optional[LLMConfigCreate] = None
    current_version_number: Optional[int] = None  # 乐观锁字段


# ============= Prompt相关 =============


class PromptCreate(BaseModel):
    name: str
    description: Optional[str] = None
    role_name: str
    content: str
    change_log: str = "Initial version"
    tags: Optional[List[str]] = None
    target_client_id: Optional[int] = None
    created_by: Optional[str] = None


class PromptResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    role: str  # 返回角色名称
    tags: List[str] = []  # 返回标签名称列表
    latest_version: PromptVersionResponse
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ============= 标签相关 =============


class TagBase(BaseModel):
    name: str
    description: Optional[str] = None


class TagCreate(TagBase):
    pass


class TagResponse(TagBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ============= 客户端相关 =============


class LLMClientBase(BaseModel):
    name: str
    description: Optional[str] = None
    api_format: str = "openai"


class LLMClientCreate(LLMClientBase):
    pass


class LLMClientResponse(LLMClientBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# ============= 原则关联相关 =============


class PrincipleAssociationCreate(BaseModel):
    principle_prompt_id: int
    priority: int = 0


class PrincipleAssociationResponse(BaseModel):
    id: int
    client_id: int
    principle_prompt_id: int
    priority: int
    is_active: bool
    principle_name: Optional[str] = None

    class Config:
        from_attributes = True


class ClientWithPrinciples(LLMClientResponse):
    """带原则列表的客户端"""

    principles: List[PrincipleAssociationResponse] = []


# ============= OpenAI标准格式 =============


class OpenAIMessage(BaseModel):
    role: str
    content: str
    name: Optional[str] = None
    function_call: Optional[Dict[str, Any]] = None
    tool_calls: Optional[List[Dict[str, Any]]] = None


class OpenAIRequest(BaseModel):
    """OpenAI聊天API格式的请求"""

    model: str
    messages: List[OpenAIMessage]
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    max_tokens: Optional[int] = None
    stream: Optional[bool] = False
    stop: Optional[Union[str, List[str]]] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None


class OpenAIResponse(BaseModel):
    """OpenAI聊天API格式的响应"""

    model: str
    messages: List[OpenAIMessage]
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    max_tokens: Optional[int] = None
    stream: Optional[bool] = None
    stop: Optional[Union[str, List[str]]] = None
    frequency_penalty: Optional[float] = None
    presence_penalty: Optional[float] = None


# ============= 搜索相关 =============


class SearchQuery(BaseModel):
    query: str
    tags: Optional[List[str]] = None
    role: Optional[str] = None
    limit: int = Field(20, ge=1, le=100)


class SearchResult(BaseModel):
    """搜索结果模型"""

    id: int
    name: str
    description: Optional[str] = None
    role: str
    tags: List[str] = []
    latest_version: str
    score: float

    class Config:
        from_attributes = True


# ============= 渲染相关 =============


class RenderRequest(BaseModel):
    """渲染请求"""

    version: Optional[str] = None
    variables: Optional[Dict[str, str]] = {}
    client_name: Optional[str] = None
    include_principles: bool = True
    output_format: str = "string"  # "openai" or "string"
    config_name: str = "default"


class RenderResponse(BaseModel):
    """渲染响应"""

    rendered_content: Union[str, OpenAIRequest]  # 支持字符串或OpenAI请求


# ============= 批量操作 =============


class BatchPromptResponse(BaseModel):
    """批量操作响应"""

    success: List[int] = []
    failed: List[Dict[str, Any]] = []


# ============= 统计相关 =============


class Statistics(BaseModel):
    """统计信息"""

    total_prompts: int
    total_versions: int
    total_tags: int
    total_clients: int
    prompts_by_role: Dict[str, int]


class SearchResponse(BaseModel):
    """搜索响应"""

    total: int
    prompts: List[SearchResult]

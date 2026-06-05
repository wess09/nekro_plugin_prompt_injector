"""
Nekro Agent 提示词注入插件

允许用户在非人设部分自定义注入提示词，提供WebUI管理界面。
"""

import json
from typing import Dict, List, Optional
from datetime import datetime

from pathlib import Path as FilePath

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from nekro_agent.api.plugin import NekroPlugin, SandboxMethodType, ConfigBase, ExtraField
from nekro_agent.api.schemas import AgentCtx

# 创建插件实例
plugin = NekroPlugin(
    name="提示词注入器",
    module_name="prompt_injector",
    description="允许用户在非人设部分自定义注入提示词，提供WebUI管理界面进行无限添加和管理。",
    author="wess09",
    version="1.0.0",
    url="https://github.com/wess09/nekro-plugin-prompt-injector",
)

# ========== 数据模型 ==========

class PromptItem(BaseModel):
    """单个提示词条目"""
    id: str = Field(..., description="提示词唯一ID")
    content: str = Field(..., min_length=1, description="提示词内容")
    enabled: bool = Field(True, description="是否启用")
    created_at: str = Field(..., description="创建时间")
    updated_at: str = Field(..., description="更新时间")
    tags: List[str] = Field(default_factory=list, description="标签列表")
    priority: int = Field(0, description="优先级，数字越大优先级越高")

class CreatePromptRequest(BaseModel):
    """创建提示词请求"""
    content: str = Field(..., min_length=1, description="提示词内容")
    enabled: bool = Field(True, description="是否启用")
    tags: List[str] = Field(default_factory=list, description="标签列表")
    priority: int = Field(0, description="优先级")

class UpdatePromptRequest(BaseModel):
    """更新提示词请求"""
    content: Optional[str] = Field(None, min_length=1, description="提示词内容")
    enabled: Optional[bool] = Field(None, description="是否启用")
    tags: Optional[List[str]] = Field(None, description="标签列表")
    priority: Optional[int] = Field(None, description="优先级")

class BatchUpdateRequest(BaseModel):
    """批量更新请求"""
    prompt_ids: List[str] = Field(..., description="提示词ID列表")
    enabled: bool = Field(..., description="启用状态")

# ========== 辅助函数 ==========

def generate_id() -> str:
    """生成唯一ID"""
    import uuid
    return str(uuid.uuid4())[:8]

def get_current_time() -> str:
    """获取当前时间字符串"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

async def get_all_prompts(chat_key: str) -> Dict[str, PromptItem]:
    """获取所有提示词"""
    raw = await plugin.store.get(
        chat_key=chat_key,
        store_key="prompts"
    )
    if not raw:
        return {}
    try:
        items = json.loads(raw) if isinstance(raw, str) else raw
        return {k: PromptItem(**v) for k, v in items.items()}
    except (json.JSONDecodeError, KeyError, TypeError):
        return {}

async def save_all_prompts(chat_key: str, prompts: Dict[str, PromptItem]):
    """保存所有提示词"""
    # 将PromptItem对象转换为字典
    prompts_data = {
        k: v.model_dump() for k, v in prompts.items()
    }
    await plugin.store.set(
        chat_key=chat_key,
        store_key="prompts",
        value=json.dumps(prompts_data, ensure_ascii=False)
    )

# ========== 配置类 ==========

@plugin.mount_config()
class PromptInjectorConfig(ConfigBase):
    """提示词注入器配置"""

    inject_position: str = Field(
        default="before_system",
        title="注入位置",
        description="提示词注入的位置：before_system(系统提示词前) / after_system(系统提示词后)",
        json_schema_extra=ExtraField().model_dump()
    )

    separator: str = Field(
        default="\n\n",
        title="分隔符",
        description="多个提示词之间的分隔符",
        json_schema_extra=ExtraField().model_dump()
    )

    max_inject_length: int = Field(
        default=10000,
        title="最大注入长度",
        description="注入提示词的最大字符数限制",
        json_schema_extra=ExtraField().model_dump()
    )

    enable_global_prompts: bool = Field(
        default=True,
        title="启用全局提示词",
        description="是否启用全局提示词（对所有会话生效）",
        json_schema_extra=ExtraField().model_dump()
    )

# ========== 提示词注入方法 ==========

@plugin.mount_prompt_inject_method(
    name="custom_prompts",
    description="注入用户自定义的提示词到AI上下文中"
)
async def inject_custom_prompts(_ctx: AgentCtx) -> str:
    """注入用户自定义的提示词"""
    config: PromptInjectorConfig = plugin.get_config(PromptInjectorConfig)

    all_prompts_text = []

    # 获取全局提示词（如果启用）
    if config.enable_global_prompts:
        global_prompts = await get_all_prompts(chat_key="__global__")
        for prompt in global_prompts.values():
            if prompt.enabled and prompt.content.strip():
                all_prompts_text.append((prompt.priority, prompt.content))

    # 获取当前会话的提示词
    session_prompts = await get_all_prompts(chat_key=_ctx.from_chat_key)
    for prompt in session_prompts.values():
        if prompt.enabled and prompt.content.strip():
            all_prompts_text.append((prompt.priority, prompt.content))

    if not all_prompts_text:
        return ""

    # 按优先级排序（降序）
    all_prompts_text.sort(key=lambda x: x[0], reverse=True)

    # 合并提示词
    combined_text = config.separator.join([p[1] for p in all_prompts_text])

    # 检查长度限制
    if len(combined_text) > config.max_inject_length:
        combined_text = combined_text[:config.max_inject_length] + "...(已截断)"

    return combined_text

# ========== WebUI路由 ==========

@plugin.mount_router()
def create_router() -> APIRouter:
    """创建WebUI路由"""
    router = APIRouter()

    # ---------- WebUI页面 ----------

    @router.get("/", summary="WebUI管理界面", include_in_schema=False)
    async def serve_webui():
        """提供WebUI管理界面的HTML页面"""
        html_path = FilePath(__file__).parent / "webui.html"
        if not html_path.exists():
            raise HTTPException(status_code=404, detail="WebUI文件不存在")
        return FileResponse(str(html_path), media_type="text/html")

    # ---------- 提示词CRUD接口 ----------

    @router.get("/prompts/{chat_key}", summary="获取指定会话的提示词列表")
    async def get_prompts(chat_key: str):
        """获取指定会话的所有提示词"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)
            return {
                "success": True,
                "data": [p.model_dump() for p in prompts.values()]
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.post("/prompts/{chat_key}", summary="创建新提示词")
    async def create_prompt(chat_key: str, request: CreatePromptRequest):
        """创建新的提示词"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            prompt_id = generate_id()
            now = get_current_time()

            new_prompt = PromptItem(
                id=prompt_id,
                content=request.content,
                enabled=request.enabled,
                created_at=now,
                updated_at=now,
                tags=request.tags,
                priority=request.priority
            )

            prompts[prompt_id] = new_prompt
            await save_all_prompts(chat_key, prompts)

            return {
                "success": True,
                "data": new_prompt.model_dump(),
                "message": "提示词创建成功"
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.put("/prompts/{chat_key}/{prompt_id}", summary="更新提示词")
    async def update_prompt(chat_key: str, prompt_id: str, request: UpdatePromptRequest):
        """更新指定提示词"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            if prompt_id not in prompts:
                raise HTTPException(status_code=404, detail="提示词不存在")

            prompt = prompts[prompt_id]

            if request.content is not None:
                prompt.content = request.content
            if request.enabled is not None:
                prompt.enabled = request.enabled
            if request.tags is not None:
                prompt.tags = request.tags
            if request.priority is not None:
                prompt.priority = request.priority

            prompt.updated_at = get_current_time()

            await save_all_prompts(chat_key, prompts)

            return {
                "success": True,
                "data": prompt.model_dump(),
                "message": "提示词更新成功"
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.delete("/prompts/{chat_key}/{prompt_id}", summary="删除提示词")
    async def delete_prompt(chat_key: str, prompt_id: str):
        """删除指定提示词"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            if prompt_id not in prompts:
                raise HTTPException(status_code=404, detail="提示词不存在")

            deleted_prompt = prompts.pop(prompt_id)
            await save_all_prompts(chat_key, prompts)

            return {
                "success": True,
                "data": deleted_prompt.model_dump(),
                "message": "提示词删除成功"
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # ---------- 批量操作接口 ----------

    @router.post("/prompts/{chat_key}/batch-toggle", summary="批量切换启用状态")
    async def batch_toggle_prompts(chat_key: str, request: BatchUpdateRequest):
        """批量切换提示词的启用状态"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            updated_count = 0
            for prompt_id in request.prompt_ids:
                if prompt_id in prompts:
                    prompts[prompt_id].enabled = request.enabled
                    prompts[prompt_id].updated_at = get_current_time()
                    updated_count += 1

            await save_all_prompts(chat_key, prompts)

            return {
                "success": True,
                "message": f"已更新 {updated_count} 个提示词",
                "updated_count": updated_count
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.delete("/prompts/{chat_key}/batch-delete", summary="批量删除提示词")
    async def batch_delete_prompts(chat_key: str, prompt_ids: List[str]):
        """批量删除提示词"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            deleted_count = 0
            for prompt_id in prompt_ids:
                if prompt_id in prompts:
                    prompts.pop(prompt_id)
                    deleted_count += 1

            await save_all_prompts(chat_key, prompts)

            return {
                "success": True,
                "message": f"已删除 {deleted_count} 个提示词",
                "deleted_count": deleted_count
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # ---------- 全局提示词接口 ----------

    @router.get("/global-prompts", summary="获取全局提示词列表")
    async def get_global_prompts():
        """获取所有全局提示词"""
        try:
            prompts = await get_all_prompts(chat_key="__global__")
            return {
                "success": True,
                "data": [p.model_dump() for p in prompts.values()]
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.post("/global-prompts", summary="创建全局提示词")
    async def create_global_prompt(request: CreatePromptRequest):
        """创建新的全局提示词"""
        try:
            prompts = await get_all_prompts(chat_key="__global__")

            prompt_id = generate_id()
            now = get_current_time()

            new_prompt = PromptItem(
                id=prompt_id,
                content=request.content,
                enabled=request.enabled,
                created_at=now,
                updated_at=now,
                tags=request.tags,
                priority=request.priority
            )

            prompts[prompt_id] = new_prompt
            await save_all_prompts("__global__", prompts)

            return {
                "success": True,
                "data": new_prompt.model_dump(),
                "message": "全局提示词创建成功"
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.put("/global-prompts/{prompt_id}", summary="更新全局提示词")
    async def update_global_prompt(prompt_id: str, request: UpdatePromptRequest):
        """更新指定全局提示词"""
        try:
            prompts = await get_all_prompts(chat_key="__global__")

            if prompt_id not in prompts:
                raise HTTPException(status_code=404, detail="全局提示词不存在")

            prompt = prompts[prompt_id]

            if request.content is not None:
                prompt.content = request.content
            if request.enabled is not None:
                prompt.enabled = request.enabled
            if request.tags is not None:
                prompt.tags = request.tags
            if request.priority is not None:
                prompt.priority = request.priority

            prompt.updated_at = get_current_time()

            await save_all_prompts("__global__", prompts)

            return {
                "success": True,
                "data": prompt.model_dump(),
                "message": "全局提示词更新成功"
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.delete("/global-prompts/{prompt_id}", summary="删除全局提示词")
    async def delete_global_prompt(prompt_id: str):
        """删除指定全局提示词"""
        try:
            prompts = await get_all_prompts(chat_key="__global__")

            if prompt_id not in prompts:
                raise HTTPException(status_code=404, detail="全局提示词不存在")

            deleted_prompt = prompts.pop(prompt_id)
            await save_all_prompts("__global__", prompts)

            return {
                "success": True,
                "data": deleted_prompt.model_dump(),
                "message": "全局提示词删除成功"
            }
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    # ---------- 工具接口 ----------

    @router.get("/chat-keys", summary="获取所有会话键列表")
    async def get_chat_keys():
        """获取所有存储过提示词的会话键"""
        try:
            # 注意：这里需要访问底层存储来获取所有chat_key
            # 由于plugin.store的限制，我们返回一个提示
            return {
                "success": True,
                "message": "请通过会话管理页面查看可用的会话",
                "data": []
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.post("/prompts/{chat_key}/reorder", summary="重新排序提示词")
    async def reorder_prompts(chat_key: str, prompt_ids: List[str]):
        """重新排序提示词（按传入的顺序设置优先级）"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            for index, prompt_id in enumerate(prompt_ids):
                if prompt_id in prompts:
                    prompts[prompt_id].priority = len(prompt_ids) - index
                    prompts[prompt_id].updated_at = get_current_time()

            await save_all_prompts(chat_key, prompts)

            return {
                "success": True,
                "message": "提示词排序已更新"
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.get("/export/{chat_key}", summary="导出提示词")
    async def export_prompts(chat_key: str):
        """导出指定会话的所有提示词"""
        try:
            prompts = await get_all_prompts(chat_key=chat_key)

            export_data = {
                "chat_key": chat_key,
                "exported_at": get_current_time(),
                "prompts": [p.model_dump() for p in prompts.values()]
            }

            return {
                "success": True,
                "data": export_data
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @router.post("/import/{chat_key}", summary="导入提示词")
    async def import_prompts(chat_key: str, prompts_data: List[CreatePromptRequest]):
        """导入提示词到指定会话"""
        try:
            existing_prompts = await get_all_prompts(chat_key=chat_key)

            imported_count = 0
            for request in prompts_data:
                prompt_id = generate_id()
                now = get_current_time()

                new_prompt = PromptItem(
                    id=prompt_id,
                    content=request.content,
                    enabled=request.enabled,
                    created_at=now,
                    updated_at=now,
                    tags=request.tags,
                    priority=request.priority
                )

                existing_prompts[prompt_id] = new_prompt
                imported_count += 1

            await save_all_prompts(chat_key, existing_prompts)

            return {
                "success": True,
                "message": f"成功导入 {imported_count} 个提示词",
                "imported_count": imported_count
            }
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    return router

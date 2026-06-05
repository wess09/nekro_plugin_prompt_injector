# 提示词注入器插件 (Prompt Injector)

一个强大的NekroAgent插件，允许用户在非人设部分自定义注入提示词，并提供WebUI管理界面进行无限添加和管理。

## 功能特性

### 核心功能
- **自定义提示词注入**：在AI处理消息时自动注入用户定义的提示词
- **会话级和全局级支持**：可以为特定会话或所有会话设置提示词
- **优先级控制**：通过优先级数字控制提示词的注入顺序
- **启用/禁用控制**：可以临时禁用某些提示词而不删除它们
- **标签管理**：为提示词添加标签便于分类管理

### WebUI管理界面
- **完整的CRUD操作**：创建、读取、更新、删除提示词
- **批量操作**：支持批量启用/禁用和批量删除
- **导入/导出功能**：支持提示词的导入和导出
- **实时预览**：实时查看当前会话的提示词状态

### 高级功能
- **长度限制**：可配置的最大注入长度，防止提示词过长
- **分隔符配置**：自定义多个提示词之间的分隔符
- **注入位置配置**：可选择在系统提示词前或后注入

## 安装方法

1. 将 `prompt_injector` 文件夹复制到NekroAgent的插件目录：
   - 本地插件目录：`DATA_DIR/plugins/workdir/`
   - 或内置插件目录：`plugins/builtin/`

2. 重启NekroAgent或通过WebUI重新加载插件

3. 在插件管理页面启用"提示词注入器"插件

## 配置说明

在插件配置页面可以设置以下选项：

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| inject_position | before_system | 注入位置：before_system(系统提示词前) / after_system(系统提示词后) |
| separator | \n\n | 多个提示词之间的分隔符 |
| max_inject_length | 10000 | 注入提示词的最大字符数限制 |
| enable_global_prompts | true | 是否启用全局提示词（对所有会话生效） |

## API接口

插件提供完整的REST API接口，访问路径为：`/plugins/wess09.prompt_injector/`

### 提示词管理

#### 获取会话提示词
```
GET /prompts/{chat_key}
```

#### 创建提示词
```
POST /prompts/{chat_key}
Content-Type: application/json

{
  "content": "你的提示词内容",
  "enabled": true,
  "tags": ["标签1", "标签2"],
  "priority": 0
}
```

#### 更新提示词
```
PUT /prompts/{chat_key}/{prompt_id}
Content-Type: application/json

{
  "content": "更新后的提示词内容",
  "enabled": true,
  "tags": ["新标签"],
  "priority": 1
}
```

#### 删除提示词
```
DELETE /prompts/{chat_key}/{prompt_id}
```

### 批量操作

#### 批量切换启用状态
```
POST /prompts/{chat_key}/batch-toggle
Content-Type: application/json

{
  "prompt_ids": ["id1", "id2", "id3"],
  "enabled": false
}
```

#### 批量删除
```
DELETE /prompts/{chat_key}/batch-delete
Content-Type: application/json

["id1", "id2", "id3"]
```

### 全局提示词

#### 获取全局提示词
```
GET /global-prompts
```

#### 创建全局提示词
```
POST /global-prompts
Content-Type: application/json

{
  "content": "全局提示词内容",
  "enabled": true,
  "tags": ["全局"],
  "priority": 0
}
```

### 导入导出

#### 导出提示词
```
GET /export/{chat_key}
```

#### 导入提示词
```
POST /import/{chat_key}
Content-Type: application/json

[
  {
    "content": "提示词1",
    "enabled": true,
    "tags": ["标签1"],
    "priority": 0
  },
  {
    "content": "提示词2",
    "enabled": true,
    "tags": ["标签2"],
    "priority": 1
  }
]
```

## 使用示例

### 1. 创建会话级提示词
```bash
curl -X POST "http://localhost:8000/plugins/wess09.prompt_injector/prompts/chat_123" \
  -H "Content-Type: application/json" \
  -d '{"content": "请用中文回复，保持专业和友好。", "enabled": true, "tags": ["语言", "风格"]}'
```

### 2. 创建全局提示词
```bash
curl -X POST "http://localhost:8000/plugins/wess09.prompt_injector/global-prompts" \
  -H "Content-Type: application/json" \
  -d '{"content": "你是一个 helpful AI 助手。", "enabled": true, "tags": ["人设"]}'
```

### 3. 批量禁用提示词
```bash
curl -X POST "http://localhost:8000/plugins/wess09.prompt_injector/prompts/chat_123/batch-toggle" \
  -H "Content-Type: application/json" \
  -d '{"prompt_ids": ["id1", "id2"], "enabled": false}'
```

## 注意事项

1. **性能考虑**：注入方法每轮对话都会被调用，请避免在提示词中包含过多内容
2. **长度限制**：默认最大注入长度为10000字符，可在配置中调整
3. **全局提示词**：全局提示词会对所有会话生效，请谨慎使用
4. **数据存储**：提示词数据存储在NekroAgent的插件存储中，会随插件数据一起备份

## 开发信息

- **作者**：wess09
- **版本**：1.0.0
- **仓库**：https://github.com/wess09/nekro-plugin-prompt-injector
- **许可证**：MIT

## 更新日志

### v1.0.0 (2026-06-05)
- 初始版本发布
- 实现提示词注入功能
- 提供WebUI管理界面
- 支持会话级和全局级提示词
- 实现批量操作和导入导出功能

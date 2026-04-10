# ITJuzi Data Service

独立存放 IT 桔子公司/候选人数据的轻量服务。

目标：
- 与 `ai_headhunter` 解耦
- 单独维护 `companies` / `candidates` / `educations` / `work_experiences`
- 提供导入 API 和查询 API
- 可先本地初始化，再部署到独立服务器

默认数据库：
- `sqlite:///./data/itjuzi_data.db`

默认端口：
- `8101`

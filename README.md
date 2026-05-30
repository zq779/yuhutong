# 语护通护理记录与交接系统

语护通是一套面向养老院试用场景的护理记录与交接辅助系统。系统支持长者信息管理、护理体征录入、护理记录时间线、患者备忘录、班次交接文档、家属同步内容和试用概况统计。

系统定位明确：不替代养老院原有护理流程，不作为医疗诊断依据，只用于护理记录整理、班次交接辅助和家属信息同步。

## 主要功能

- 长者信息管理：支持新增、修改长者基础信息。
- 护理记录录入：支持体温、血压、血氧、心率、血糖和观察记录。
- 语音上传：支持护理现场语音上传并整理为记录。
- 护理记录时间线：按时间展示长者护理记录。
- 重点关注事项：根据记录整理本班次需要交接的事项。
- 患者备忘录：护理员可记录临时待办事项。
- 交接文档：支持生成、复制和下载班次交接文档。
- 家属同步：生成护理人员确认后的家属端日报内容。
- 试用概况：统计在试长者、护理记录、交接文档和家属同步内容。
- 安全与隐私：支持权限隔离、家属端最小展示、上传限制、操作留痕和试用数据清理。

## 技术栈

```text
前端：HTML + CSS + JavaScript
后端：FastAPI
数据库：SQLite（试用默认）/ PostgreSQL（正式部署推荐）
认证：JWT
部署：本地运行 / systemd / Nginx / Docker Compose
```

## 本地运行

```bash
cd yuhutong_secure_trial_project/backend
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
python3 -m pip install -r requirements.txt
cp ../.env.example .env
python3 run.py
```

浏览器访问：

```text
http://127.0.0.1:8000
```

## 演示账号

```text
护理员：nurse / 123456
院方管理员：admin / 123456
家属：family_zhang / 123456
家属：family_li / 123456
```

## 安全配置

`.env.example`中提供了安全与隐私相关配置：

```env
PRIVACY_TRIAL_MODE=true
ALLOW_FAMILY_RAW_RECORDS=false
MAX_AUDIO_UPLOAD_MB=20
DATA_RETENTION_DAYS=30
CORS_ORIGINS=*
TRUSTED_HOSTS=*
```

正式部署时建议：

1. 将`SECRET_KEY`替换为随机长字符串。
2. 将`CORS_ORIGINS`改为正式域名。
3. 启用HTTPS。
4. 不开放后端8000端口到公网。
5. 使用Nginx反向代理访问系统。
6. 将`.env`权限设置为600。

## 敏感文件保护

项目已通过`.gitignore`排除以下文件：

```gitignore
backend/.env
backend/.venv/
*.db
*.db-wal
*.db-shm
backend/app/uploads/*
```

不要将真实老人数据、数据库文件、语音文件和服务密钥提交到公开仓库。

## 安全与隐私说明

详细内容见：

- `SECURITY.md`
- `docs/security_privacy_protocol.md`

## 部署建议

试用阶段可以使用SQLite。正式部署建议使用：

```text
Ubuntu服务器 + systemd后台服务 + Nginx反向代理 + HTTPS证书 + PostgreSQL数据库
```

后端服务只监听：

```text
127.0.0.1:8000
```

对外访问通过：

```text
https://你的域名
```

## 许可证

本项目采用 MIT License。

## 个性化本地差分隐私保护

系统增加了个性化本地差分隐私保护模块。该模块用于数据发送到外部文本整理服务前的本地保护处理，不改变院内数据库中由护理人员确认的原始记录。

处理方式包括：

1. 身份替换：老人姓名、床位、联系方式等直接标识在出站请求中替换为临时编号。
2. 类别泛化：疾病标签、风险标签和症状描述按护理业务类别进行泛化。
3. 数值扰动：体温、血压、心率、血糖等体征数值在本地加入拉普拉斯噪声。
4. 个性化预算：不同字段使用不同隐私预算，身份标识和健康标签保护更强，体征数据保留更高可用性。
5. 本地还原：交接文档和家属同步内容在本地生成最终展示文本，外部服务不接收真实姓名和床位。

相关配置见 `.env.example`：

```env
PERSONALIZED_LDP_ENABLED=true
LDP_EPSILON_IDENTIFIER=0.8
LDP_EPSILON_HEALTH_TAG=1.0
LDP_EPSILON_VITAL=3.0
LDP_EPSILON_TEXT=2.0
LDP_EPSILON_REPORT=2.5
```

说明：该机制主要保护发送到外部文本整理服务的副本数据。本地数据库仍保存护理人员确认后的原始护理记录，便于养老院内部追溯和交接。

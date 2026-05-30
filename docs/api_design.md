# API设计说明

本系统接口面向养老院场景，主要覆盖登录认证、长者信息管理、护理记录、重点关注事项、交接文档、家属同步内容和安全管理。

## 1. 登录认证

```http
POST /api/auth/login
```

请求：

```json
{
  "username": "nurse",
  "password": "123456"
}
```

返回：

```json
{
  "access_token": "...",
  "token_type": "bearer",
  "user": {
    "id": 1,
    "username": "nurse",
    "full_name": "王护工",
    "role": "nurse"
  }
}
```

## 2. 长者信息

```http
GET /api/residents
POST /api/residents
PUT /api/residents/{resident_id}
GET /api/residents/{resident_id}
```

长者信息支持新增和修改。

## 3. 护理记录

```http
GET /api/records
POST /api/records/text
POST /api/records/audio
```

文本记录请求示例：

```json
{
  "resident_id": 1,
  "raw_text": "下午张阿姨血压150/95，午餐只吃了半碗粥，已联系值班医生。",
  "confirm_after_ai": true
}
```

说明：`confirm_after_ai`为历史字段名，表示保存后是否直接归档。前端显示为“是否直接归档”。

## 4. 重点关注事项

```http
GET /api/abnormal-events
POST /api/abnormal-events/{id}/status
```

重点关注事项支持确认或忽略，便于交接前复核。

## 5. 交接文档

```http
POST /api/reports/shift/generate
GET /api/reports/shift
```

交接文档根据本班次护理记录、重点关注事项和已处理事项整理生成。

## 6. 家属同步内容

```http
POST /api/reports/family/generate
GET /api/reports/family
```

家属端只展示绑定老人且已确认的同步内容。

## 7. 安全管理

```http
GET /api/security/status
GET /api/security/protocol
POST /api/security/trial/clear
```

安全管理接口用于查看隐私保护配置、读取保护说明、清理试用数据。清理试用数据接口仅管理员可用。

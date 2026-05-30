# 数据库设计说明

系统默认使用SQLite，正式部署可切换至PostgreSQL。数据库主要表结构如下。

## users

用户表，保存护理员、院方管理员和家属账号。

主要字段：

- id
- username
- password_hash
- full_name
- role
- institution_id
- is_active

## residents

长者信息表。

主要字段：

- id
- institution_id
- name
- age
- gender
- room_no
- diseases
- allergy_history
- family_user_id
- care_level
- note

## resident_profiles

长者个人基线和关注标签表。

主要字段：

- resident_id
- baseline_json
- risk_tags
- summary

## nursing_records

护理记录表。

主要字段：

- resident_id
- nurse_id
- raw_text
- audio_path
- source
- record_time
- confirmed

## structured_records

结构化护理记录表，用于保存体温、血压、心率、血糖、进食、睡眠、情绪、症状和处理措施等字段。

## abnormal_events

重点关注事项表。

主要字段：

- resident_id
- record_id
- risk_level
- reason
- suggestion_json
- requires_handover
- status

## shift_reports

交接文档表。

## family_reports

家属同步内容表。

## audit_logs

操作日志表，用于记录登录、护理记录新增、长者信息修改、交接文档生成、家属同步内容生成和数据清理等关键操作。

## 隐私保护原则

- 家属端默认不读取完整护理记录。
- 上传文件不公开访问。
- 数据库文件不进入代码仓库。
- 试用数据可由管理员清理。

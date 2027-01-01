# 东南大学 CVS 接口手册

本文整理 `cvs.seu.edu.cn` 云课堂与课程回放相关接口。内容来自东大开源项目源码、接口文档和同平台其他学校项目的交叉验证；**未使用真实校园账号实时请求的条目会明确标注**。

## 基础信息

- 平台入口：`https://cvs.seu.edu.cn/jy-application-resourcemanage-ui/`
- API 前缀：`https://cvs.seu.edu.cn/jy-application-resourcemanage`
- 视频 CDN：`https://dncvsvod.seu.edu.cn`
- 常见认证：Cookie + `jwt-token` 请求头
- JWT 存储键：`jy-application-resourcemanage-ui_STORAGE_KEY_JWT_TOKEN`

不同项目对“字幕接口是否必须带 JWT”的说法不一致。本工具统一同时发送 Cookie 和 JWT，避免依赖单一认证结论。

## 认证与用户

| 方法 | 路径 | 用途 | 证据 |
|---|---|---|---|
| GET | `/oauth2/authorize` | OAuth 授权入口 | 东大项目代码 |
| GET | `/oauth2/token` | 获取 JWT | 东大项目代码 |
| GET | `/authority/me` | 当前用户权限、登录探针 | 多个东大项目 |
| GET | `/v1/app/info` | 应用元信息 | 多个东大项目 |

## 学期与课程

| 方法 | 路径 | 关键参数 | 返回重点 |
|---|---|---|---|
| GET | `/v1/list/termYear` | 无 | 裸数组 `{id, acyeCode, acteTerm, currentTerm}` |
| GET | `/v1/group_subject_vod_list/t-1` | `page.pageIndex`, `page.pageSize`, `acteId` | `data.records[]` |
| GET | `/v1/union/vod_live_new` | `unionName`, `courStatus=1`, `acteId`, `page.*` | 统一检索结果 |
| GET | `/v1/myself/curriculum` | `acteId`, `courBeginTime`, `courEndTime`, `page.*` | 我的课表/课次 |

`t-1` 是固定路径段，不是可变的学期 ID。学期过滤参数名是 `acteId`；写成 `termId` 会被平台静默忽略。

课程列表常见字段：

```text
id / courId
teclId
teclCode
subjName
teacNames[]
acyeBeginYear
acyeEndYear
acteId
acteName
clroName
courTimes
```

## 课次与播放

| 方法 | 路径 | 关键参数 | 返回重点 |
|---|---|---|---|
| GET | `/v1/subject_vod_list_new` | `teclIds`, `page.*` | `data.records[]` |
| GET | `/v1/course_vod_urls_new` | `courseId` | `data.courseVodViewList[]` |
| GET | `/v1/getVodCourseVideo` | `teclId` | 课程/课次元信息 |
| GET | `/v1/course_vod_videoinfos` | `courseId`, `playType` | 设备流与课程详情，同平台常见 |
| GET | `/v1/vod/playCount` | `id` | 播放计数 |
| POST | `/v1/vod/keepAlive` | `{"courId": ...}` | 播放心跳 |

`subject_vod_list_new` 常见字段：

```text
id                 课次 ID，后续字幕/播放接口的 courseId
teclId             教学班 ID
subjName
teacNames[]
letiNumber
courBeginTime
courEndTime
clroName
vodStatus
vodDisplayStatus
courTransferFlag
transcriptOptimizeTaskStatus
coursePptSliceStatus
```

`transcriptOptimizeTaskStatus`：

| 值 | 含义 |
|---|---|
| 0 / 1 | 未开始或转写中 |
| 3 | 转写完成 |
| 4 | 转写失败 |
| 6 | 优化版完成 |
| 缺失 | 旧数据，通常已完成 |

`course_vod_urls_new` 返回：

```json
{
  "data": {
    "courName": "课程名",
    "classRoomName": "教室",
    "courseVodViewList": [
      {"url": "https://dncvsvod.seu.edu.cn/...mp4?auth_key=...", "vodId": 123, "viewNum": 1}
    ]
  }
}
```

`viewNum` 在不同学校、课程和录播配置中可能代表不同画面或音轨，不能写死。本工具会逐路尝试提取音轨。

## 官方字幕与 AI 转写

| 方法 | 路径 | 关键参数 | 返回重点 |
|---|---|---|---|
| GET | `/v1/course_vod_subtitle` | `courseId` | `data[]{bg, ed, res, courId, transferType}` |
| GET | `/v1/course/ai/translate/{courseId}` | `useOriginal=false` | `data.afterAssemblyList[]` |
| POST | `/v1/course/ai/getAiFunctionShow` | `{"courseId": ...}` | AI 功能开关 |
| GET | `/v1/course/ai/textSummary/{courseId}` | 无 | AI 文本总结 |
| GET | `/v1/course/ai/summary/search/{courseId}` | 无 | 分段总结、课堂提纲 |

字幕字段：

```text
bg / ed    毫秒时间戳
res        字幕文本
transferType  1 通常表示 AI 语音识别
```

官方字幕为空时，可能是尚未转写完成，不一定是接口错误。应结合 `transcriptOptimizeTaskStatus` 判断。

## PPT 与资源下载

| 方法 | 路径 | 关键参数 | 用途 |
|---|---|---|---|
| GET | `/v1/course/ai/ppt` | `courseId` | PPT 图片列表 |
| GET | `/v1/course/ai/ppt/download/pdf` | `courseId` | 课件 PDF 导出 |
| GET | `/v1/resource/downLoad` | `id`, `vodId`, `fileName` | 单资源下载 |
| GET | `/v1/resource/pack/downLoad` | `ids`, `vodIds`, `courName` | 打包下载 |
| GET | `/v1/courseware/upload/list` | 视平台而定 | 课件列表，同平台常见 |
| GET | `/v1/courseware/downLoad` | 视平台而定 | 课件下载，同平台常见 |

## 观看记录与配置

| 方法 | 路径 | 用途 | 证据 |
|---|---|---|---|
| POST | `/v1/list/recentWatchRecord` | 最近观看记录 | 同平台实测 |
| POST | `/v1/list/watchRecord` | 观看记录分页 | 同平台实测 |
| POST | `/v1/vod/addVodWatchRecord` | 写入观看记录 | 东大项目历史记录 |
| GET | `/v1/config/vodNmediaConfigInfo` | 媒体服务器配置 | 东大与同平台项目 |
| GET | `/resource/resources_tree_me` | 菜单/权限树 | 东大与同平台项目 |

## 已确认未采用或仅备用的接口

以下接口在东大项目历史记录中出现，但当前工具不依赖它们：

- `/v1/course/rec/{lessonId}`：旧项目保留的课时详情接口，正常课程流程已改走 `subject_vod_list_new`。
- `/v1/vod/getList`、`/v1/vod/lastPlayInfoById`：旧项目未试对参数，改走播放页 DOM；新工具使用 `course_vod_urls_new`。
- `/v1/course/verify?courId=...`：访问校验，部分项目仅用于诊断。

## 推荐调用顺序

```text
/v1/list/termYear
  → /v1/group_subject_vod_list/t-1 或 /v1/union/vod_live_new
  → /v1/subject_vod_list_new
  → /v1/course_vod_subtitle
  → /v1/course/ai/translate/{courseId}
  → /v1/course_vod_urls_new
  → /v1/course/ai/ppt/download/pdf
```

## 参考资料

- https://github.com/Eon-cui/seu-cloud-classroom
- https://github.com/miunerofrade/SEUdaily
- https://github.com/Verayi2007/cvs-replay-notes-skill
- https://github.com/U1traVeno/hducourse
- https://github.com/liyimil/NUAA-course-skills
- https://github.com/Aspirin0000/sjtu-canvas-assistant

# SEU CrazyWeek

一个轻量的东南大学云课堂命令行工具：

- 搜索课程、按老师/学期筛选、列出课次
- 优先使用官方字幕和官方 AI 转写
- 没有官方字幕时调用 StepFun 或 MiMo 云 ASR
- 从转写稿中提取带老师原话和时间戳的期末考点
- 支持断点续跑，避免重复 ASR 计费

不做 Electron、不做桌面 UI、不运行本地语音模型。

## 安装

需要 Python 3.9+ 和 ffmpeg（包含 ffprobe）。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

Windows：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e .
```

## 配置

复制环境变量示例：

```bash
cp .env.example .env
```

至少配置一个 ASR Key：

```bash
STEPFUN_API_KEY=...
STEPFUN_ASR_MODEL=stepaudio-3-asr-max
```

或：

```bash
MIMO_API_KEY=...
MIMO_ASR_MODEL=mimo-v2.5-asr
```

可选 LLM：

```bash
LLM_API_KEY=...
LLM_BASE_URL=https://api.stepfun.ai/v1
LLM_MODEL=...
```

## 使用

直接运行交互式向导：

```bash
seu-crazyweek
```

向导会依次询问：

1. 学期范围
2. 课程关键词
3. 老师
4. 具体课程
5. 单节课、周次、日期或全部课次
6. 是否允许下载音轨并调用付费 ASR
7. 是否保留音频
8. 课程术语和易错词
9. 是否调用 LLM 整理考点

其他命令：

```bash
seu-crazyweek auth
seu-crazyweek courses --query 机器人
seu-crazyweek lessons 159915
seu-crazyweek run --tecl-id 159915 1690625 --allow-asr --asr stepfun
```

`run` 的 `--allow-asr` 是显式同意调用付费 ASR；不加该参数时，只使用官方字幕。

## 输出

```text
output/
└── 课程名/
    ├── course-summary.md
    └── 第3节/
        └── 2026-09-28-第3节-1690625/
            ├── lesson.json
            ├── transcript.txt
            ├── transcript.json
            ├── exam-points.md
            ├── exam-points.json
            └── asr/
                ├── chunk-0000.json
                └── asr-usage.json
```

## 文档

- [CVS 接口手册](docs/api.md)
- [云 ASR Provider](docs/asr-providers.md)
- [考点提取方法](docs/exam-extraction.md)
- [数据流与用户确认点](docs/data-flow.md)
- [第三方参考](THIRD_PARTY.md)

## 安全与隐私

- CVS 会话保存在 `~/.config/seu-crazyweek/session.json`，权限为 `0600`
- API Key 只从环境变量或本地 `.env` 读取
- 视频直链不写日志、不进仓库
- 音频默认转写后删除
- 云端 ASR 和 LLM 只处理用户本人有权限访问的课程

## License

MIT

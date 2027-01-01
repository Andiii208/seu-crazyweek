# 云 ASR Provider

本工具不运行本地语音模型。没有官方字幕时，调用云端 ASR。

## StepFun（默认）

- 接口：`POST https://api.stepfun.ai/v1/audio/asr/sse`
- 模型：`stepaudio-3-asr-max` 或 `stepaudio-2.5-asr`
- 输入：Base64 音频，支持 `mp3/wav/ogg/m4a/pcm`
- 输出：SSE 增量文本与最终文本
- 长音频：官方 StepAudio 2.5 支持单次最长约 30 分钟；本工具默认 30 分钟内整段提交，超过才按静音边界切片
- 费用：以 StepFun 控制台实时价格为准；可设置 `STEPFUN_ASR_PRICE_PER_HOUR` 显示估算

必要环境变量：

```bash
export STEPFUN_API_KEY=...
export STEPFUN_ASR_MODEL=stepaudio-3-asr-max
export STEPFUN_ASR_BASE_URL=https://api.stepfun.ai
```

## MiMo（备选）

- 接口：`POST https://api.xiaomimimo.com/v1/chat/completions`
- 模型：默认 `mimo-v2.5-asr`，可通过环境变量覆盖
- 输入：WAV/MP3，Base64 后不超过 10 MB
- 输出：`choices[0].message.content`
- 长音频：先转单声道 16 kHz MP3，再按 Base64 后约 8 MB 切片，优先靠近静音边界

必要环境变量：

```bash
export MIMO_API_KEY=...
export MIMO_ASR_MODEL=mimo-v2.5-asr
export MIMO_ASR_BASE_URL=https://api.xiaomimimo.com/v1
```

模型 ID 和价格可能随平台调整，本工具不把模型 ID 写死在 Provider 逻辑中。

## 为什么不是 60 秒切片

- 本地 Whisper 需要 30–60 秒滑窗，是因为模型内部实现。
- StepFun 支持长上下文，30 分钟内整段提交更连贯。
- MiMo 的瓶颈是 10 MB 请求大小，不是 60 秒。
- 本工具只在超过 Provider 限制时切片，并记录每段全局时间偏移。

## 断点续跑

每个切片结果保存为：

```text
asr/chunk-0000.json
asr/chunk-0001.json
```

重新运行会跳过已有成功结果，避免重复计费。

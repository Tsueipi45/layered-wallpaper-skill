# 从 live2d-skill 复用 Nano Banana 调用

绘图模块改编自 [FlowerMaster/live2d-skill](https://github.com/FlowerMaster/live2d-skill) 的 `scripts/nb3.py`。保留了 [MIT 许可](../scripts/vendor/LICENSE)。本 Skill 随附 [客户端](../scripts/vendor/nb3.py) 和 [单项调度脚本](../scripts/nb3_job.py)，不依赖另装上游 Skill。只复用局部补画所需的图像调用，横幅原构图保持不变。

## 选择调用路径

先核对用户指定的绘图服务、项目约束和本轮授权。沿用已有工程时，优先用项目自己的调度器、账本和缓存。项目有历史调用时，不能换用这个独立脚本绕过它的计数。脚本支持读取兼容的任务清单做离线预演。新项目缺少调度器时才用它发送。它只保护本目录中的单项尝试，不汇总跨目录预算。

CloudHug 使用的上游接口形如以下代码。此处只用于识别旧工程。上游的 `retries=1` 表示总共尝试一次。

```python
output = nb3.call(prompt, images, image_size="2K", thinking="medium",
                  tag=job_id, log_dir=work_dir, retries=1)
```

随附变体仅从环境变量 `GEMINI_API_KEY` 读取密钥，移除了文件回退、原始异常正文、重定向和内部重试。任务标识和收据由外层脚本管理，模型显式传入。不要直接调用底层函数跳过预演。请求依次包含三组标签与 PNG 字节，然后是完整提示词。调用采用本案例的 Interactions 请求结构、API 修订号和默认模型，复用前核实项目可用型号、计费与端点兼容性。离线测试不能确认当前服务可用或实际单价。

## 准备单项任务

需要 Python 3.10+ 和 Pillow。建议在项目虚拟环境内运行 `python -m pip install Pillow`。命令从本 Skill 的目录执行，实际任务目录放在工作项目内。目录名与任务 ID 相同，下面以 A 为例。

| 文件 | 用途 |
| --- | --- |
| `crop.png` | 母版局部方形裁片 |
| `mask.png` | 同尺寸二值灰度图，白色可改，黑色保护。没有白色像素时跳过 |
| `ref.png` | 同画面相邻纹理，可小于裁片 |
| `map.json` | 任务 ID、裁片在母版中的位置和逆变换。可用 sha256 对象记录前三个文件按文件名索引的摘要 |
| `prompt.txt` | 完整提示词。使用 `--config` 时改读相应任务的 prompt |

示例提示词可写为「保持图一构图，只在图二白区移除遮挡物，按图三延续云层的明暗和方向。黑区保持原像素。返回一张方形 PNG。」模型可能改动黑区，回贴时仍需恢复保护区。

## 先预演

```sh
python scripts/nb3_job.py /project/work/jobs/A
```

也可读取已有的兼容清单。顶层可提供 `model`、`image_size`、`thinking` 和 `max_attempts_per_job`。数组 `jobs` 每项需有唯一的 `id` 和 `prompt`。若指定 `files`，顺序必须为 crop、mask、ref 三个 PNG。

```sh
python scripts/nb3_job.py /project/work/jobs/A --config /project/config/jobs.json
```

不提供 `--send-once` 时不会发请求、读取密钥或写入任务记录。核对 `skip`、图片和映射摘要、提示词、请求规格及 `fingerprint`。将预演交给用户并按[分项授权流程](inpainting.md)核对数量、费用和剩余授权。指纹只标识参数和文件，不能替代用户确认。

## 已获得该次授权后

在运行进程的环境中提供密钥，不打印值，不在命令行、仓库或聊天中填写。保留预演时全部参数，仅追加 `--send-once` 和该次指纹。下面的 FINGERPRINT 是占位符。

```sh
python scripts/nb3_job.py /project/work/jobs/A --send-once FINGERPRINT
```

脚本发送前独占创建 `nb3-runs/attempt-0001/` 并同步写入预留记录。同一任务目录不能重放已预留的尝试号。若收到唯一方形 PNG，结果保存为 `candidate.png`，收据标为待审。检查尺寸、前景残留和笔触，再按映射逆变换回贴。脚本不会自动覆盖工程图层。

出现中断、空回复、异常数量、损坏的 PNG 或 HTTP 错误时，先看预留记录和服务状态，保留现场。仅在核定前次状态、总预算及该次授权后，才可用新的 `--attempt 2` 等序号重新预演并使用新指纹。不要删除尝试目录来重试。绘图依赖、输入和日志均不进入壁纸运行包。

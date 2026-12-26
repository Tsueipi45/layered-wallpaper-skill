# Layered Wallpaper · 分层动态壁纸

一个中文 Codex Skill，用于把插画做成可循环的 2D 动态壁纸，也可以接手已有的 PixiJS / WebGL 工程，定位运动中的接缝、错位和局部僵硬。

[工作流程](skills/layered-wallpaper/SKILL.md) · [CloudHug 复盘](skills/layered-wallpaper/references/cloudhug.md) · [接缝诊断](skills/layered-wallpaper/references/rigging.md) · [离线验收](skills/layered-wallpaper/references/qa.md)

## 安装

在 Codex 中发送下面的请求，安装后新开会话。

```text
使用 $skill-installer 从 https://github.com/Tsueipi45/layered-wallpaper-skill/tree/main/skills/layered-wallpaper 安装 layered-wallpaper。
```

也可以克隆仓库，把 [skills/layered-wallpaper](skills/layered-wallpaper) 整个目录复制到 `$CODEX_HOME/skills/`。未设置 CODEX_HOME 时使用 `~/.codex/skills/`。已有同名目录时先核对版本。

## 三种用法

**从插画开始**

> 使用 $layered-wallpaper 读取工程说明和配置，完成预检与补图预演。给我看蒙版、提示词和费用清单，先不发送图片。

**从中断处继续**

> 使用 $layered-wallpaper 检查暂停记录和已验收的补片。保留成功结果，先处理不用付费的绑定问题。

**修复现有成片**

> 使用 $layered-wallpaper 按最新改进清单修复第 2 项。保留上一版，交付同帧对比和离线验证结果，不更换当前桌布。

## 包含什么

- 从 S0 预检、补图规划和样片到分层、动画、验收的工作流程。
- [按项授权与断点恢复](skills/layered-wallpaper/references/inpainting.md)，覆盖重复请求、收图中断和生成结果不合格。
- 一个可独立运行的 [Python 验收脚本](skills/layered-wallpaper/scripts/wallpaper_qa.py)，用 FFmpeg 完整检查静音定帧视频，或生成指定帧的左右对比图。
- 可选的 [Nano Banana 局部补图调用](skills/layered-wallpaper/references/nb3.md)，移植自 [FlowerMaster/live2d-skill](https://github.com/FlowerMaster/live2d-skill)，保留[上游 MIT 许可](skills/layered-wallpaper/scripts/vendor/LICENSE)。含离线预演、请求指纹、单次调用和防重复发送记录。
- 脱敏案例与实测指标。项目素材、密钥、播放器和成片均由使用者自行提供或在制作过程中创建。

视频检查使用 Python 3.10+ 和 FFmpeg。示例中的 4K、60 帧和 48 秒均可替换。

绘图脚本另需 Pillow，默认只做本地预演。实际发送会把指定的三张图片和提示词提交给 Gemini，可能产生费用。需先确认授权，并在环境中提供 `GEMINI_API_KEY`。仓库内的 `python -m unittest discover -s tests` 使用模拟响应，不需要密钥。

# DYVideo2Text 使用说明

这个项目用于把抖音视频批量下载到本地，自动识别视频音频文案，并导出为固定格式的 Markdown 文档。

## 一句话流程

```bash
cd /Users/liweiye/Documents/批量抽取抖音视频
source .venv/bin/activate
python run.py -c config.yml
python scripts/transcribe_and_export.py
```

第一句下载 `config.yml` 中的抖音链接。第二句扫描新视频，跳过已转写视频，生成同名 `.txt`，再导出 `.md`。

## 目录结构

主要代码目录：

```text
run.py                         项目入口
cli/                           命令行下载入口
core/                          抖音接口、下载器、转写管理等核心逻辑
storage/                       SQLite、文件和元数据保存逻辑
config/                        YAML 配置加载
scripts/export_markdown.py     把数据库/元数据/字幕导出为 Markdown
scripts/transcribe_and_export.py 扫描视频、转写、导出 Markdown
tests/test_export_markdown.py  Markdown 导出测试
tests/test_transcribe_and_export.py 转写导出测试
```

本地运行时目录：

```text
/Users/liweiye/Downloads/视频素材/渣男语录素材
```

视频、封面、音乐、JSON 元数据、同名转写 `.txt` 都保存在这里。项目配置已开启 `folderstyle: true`，每个视频会单独创建一个文件夹。

Markdown 输出目录：

```text
/Users/liweiye/IdeaProjects/MD/知识库/抖音文案库/渣男语录
```

## 安装

推荐使用项目内虚拟环境，不污染系统 Python：

```bash
cd /Users/liweiye/Documents/批量抽取抖音视频
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

如果要用浏览器自动获取 Cookie，还需要：

```bash
pip install playwright
python -m playwright install chromium
```

本机已有 Google Chrome 时，也可以用系统 Chrome 完成登录 Cookie 获取。

## 模型和磁盘占用

当前使用本地 `faster-whisper-small` 模型做语音转文字。脚本会用 `local_files_only=True` 加载模型，优先复用已有 Hugging Face 缓存，不会静默重新下载模型。

已检测到的模型缓存路径：

```text
~/.cache/huggingface/hub/models--Systran--faster-whisper-small
```

预估磁盘占用：

```text
项目源码：几十 MB
.venv 运行环境：约 600 MB 到 1 GB
faster-whisper-small 模型缓存：约数百 MB 到 1 GB
每条视频素材：取决于视频大小，短视频通常几十 MB，高清视频可能数百 MB
Markdown 和 txt：通常很小，KB 级
```

如果磁盘紧张，优先清理旧视频目录，不要删 `config.yml`、`config/cookies.json` 或模型缓存。

## 配置文件

本地配置文件：

```text
config.yml
```

它不会上传到 GitHub，因为里面可能包含 Cookie。

关键配置：

```yaml
link:
  - https://v.douyin.com/kDZreuQ-TS4/

path: /Users/liweiye/Downloads/视频素材/渣男语录素材

folderstyle: true

number:
  post: 1

database: true
database_path: dy_downloader.db
```

常用调整：

```text
link                 改成你要下载的抖音链接，可以放多个
path                 视频素材保存目录
folderstyle          true 表示每个视频单独建文件夹
number.post          下载主页作品数量，1 表示只下 1 条，0 表示不限
thread               并发数，默认 5
proxy                需要代理时填写，例如 http://127.0.0.1:7890
database             true 表示开启 SQLite 去重
database_path        SQLite 数据库文件位置
```

Cookie 配置：

```yaml
cookies:
  msToken: ""
  ttwid: ""
  odin_tt: ""
  passport_csrf_token: ""
  sid_guard: ""
```

Cookie 失效时重新登录获取：

```bash
python -m tools.cookie_fetcher --config config.yml
```

## 从链接到 Markdown

第一步，修改 `config.yml`：

```yaml
link:
  - 你的抖音链接
```

第二步，下载视频：

```bash
python run.py -c config.yml
```

第三步，转写并导出：

```bash
python scripts/transcribe_and_export.py
```

输出结果：

```text
/Users/liweiye/Downloads/视频素材/渣男语录素材/作者名/视频文件夹/xxx.mp4
/Users/liweiye/Downloads/视频素材/渣男语录素材/作者名/视频文件夹/xxx_data.json
/Users/liweiye/Downloads/视频素材/渣男语录素材/作者名/视频文件夹/xxx.txt
/Users/liweiye/IdeaProjects/MD/知识库/抖音文案库/渣男语录/视频标题_作品ID.md
```

## Markdown 格式

每个文档固定为：

```markdown
# 视频标题

话题：#标签1 #标签2

识别出来的视频文案内容

---

来源链接：xxx
作者：xxx
发布时间：xxx
本地视频：xxx
```

没有转写文本时会写：

```text
文案待转写
```

## 已转写跳过机制

`scripts/transcribe_and_export.py` 会检查视频同目录是否存在同名 `.txt`：

```text
xxx.mp4
xxx.txt
```

如果 `.txt` 存在且非空，就认为已经转写过，直接跳过。这样定时任务重复运行也不会重复消耗时间。

## 转写和简体中文

`faster-whisper` 有时会输出繁体。项目已接入 OpenCC，在写入 `.txt` 前自动繁转简。

相关依赖：

```text
faster-whisper
opencc-python-reimplemented
```

## 手动只转写少量视频

测试时可以限制本次最多转写多少个新视频：

```bash
python scripts/transcribe_and_export.py --limit 1
```

定时任务建议不要加 `--limit`，让它自动处理所有新视频。

## 定时任务建议

定时任务只需要跑：

```bash
cd /Users/liweiye/Documents/批量抽取抖音视频 && .venv/bin/python scripts/transcribe_and_export.py
```

如果你希望定时任务同时下载最新链接，可以先跑下载，再跑转写导出：

```bash
cd /Users/liweiye/Documents/批量抽取抖音视频 && .venv/bin/python run.py -c config.yml && .venv/bin/python scripts/transcribe_and_export.py
```

## 不会上传到 GitHub 的本地文件

这些文件会被 `.gitignore` 忽略：

```text
.venv/
config.yml
config/cookies.json
.cookies.json
Downloaded/
exports/
dy_downloader.db
*.db
```

因此上传仓库时不会包含你的 Cookie、数据库、下载视频、转写文本和本地导出文档。

## 测试

只跑新增功能测试：

```bash
python -m pytest tests/test_export_markdown.py tests/test_transcribe_and_export.py -q
```

当前验证结果：

```text
8 passed
```

如果看到 `pytest-asyncio` 配置警告，是因为当前环境只安装了基础 `pytest`，不影响这两个新增测试。

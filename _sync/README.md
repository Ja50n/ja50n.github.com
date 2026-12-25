# GitHub Pages 的观影与阅读

站点仍由 Jekyll 生成，网址是 /movie/ 和 /books/。两页分别使用 data/douban/movies.json、books.json，共用 covers.json。脚本和抓取的网页不会作为页面发布。页面打开时读取静态文件，保持打开时每 15 分钟检查一次，切回页面时若超过 15 分钟也会检查。加载失败时保留当前内容和筛选条件。

## 一次性配置

1. 把项目变更合入默认分支 master。GitHub 仓库需要启用 Actions，分支规则需允许 github-actions[bot] 提交数据变更。
2. 在 Settings → Pages 中保留 **Deploy from a branch → master → /(root)**，或选 **GitHub Actions**。工作流读取当前模式，不会改仓库设置。前者在数据提交后显式请求 Pages 构建。后者用官方 Jekyll 构建、上传和部署流程，普通 master 推送也会部署。
3. 非商业博客可按 [TMDB 说明](https://developer.themoviedb.org/docs/faq)申请 API 访问。在 [API 设置](https://www.themoviedb.org/settings/api) 复制 **API Read Access Token**，到 [仓库 Actions Secrets](https://github.com/Ja50n/ja50n.github.com/settings/secrets/actions) 新建 `TMDB_READ_TOKEN`。不要提交令牌、Cookie 或豆瓣登录信息。没有令牌也能更新记录和书封。
4. 在 Actions → Sync public Douban lists → Run workflow 选择 master 手动运行，查看汇总和部署结果。之后每天北京时间 05:23 计划运行，GitHub 排队时可能推迟。[公开仓库连续 60 天没有活动，GitHub 可能停用定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)，届时可在 Actions 中重新启用。

## 记录和封面

- 六个分类各自校验账号、列表名、分页、条目编号、日期及总数，失败时尝试无登录的浏览器读取。每个分类的更新时间为上次内容变动的北京时间日期。原始 HTML 仅保存在运行器临时目录，历史快照可从 Git 恢复。
- 任务摘要中 `list` 表示解析到列表，`kept` 表示沿用上次快照，`preview` 表示根据主页可验证的新增条目补充列表。只有新增数与总数变化相符、且与之前的条目顺序连续才补入。没有公开的日期、评分、短评留空，待完整列表恢复后补齐。影视有少量统计与可见数差异，差距扩大时保留原记录。无法从主页推断删除或历史评分变更。
- 新书只需查一次 ISBN，保存在 _sync/isbn.json。书封按版本使用 [Open Library](https://openlibrary.org/dev/docs/api/covers)。缺图时，浏览器在隔离的 iframe 中按 ISBN 批量请求 [Google Books 缩略图](https://developers.google.com/books/docs/dynamic-links)，只提交书号，不发送用户编号、评分或短评。影视用 TMDB 同时查询电影和剧集，只有标题与首映年份一致且匹配唯一才用图。匹配失败 30 天后再查。每次最多匹配约 8 分钟，未处理的项目下次继续。没有海报时显示文字卡片。
- 有权使用的本地图片放在 img/shelf/book/ 或 img/shelf/movie/，以豆瓣编号命名，例如 img/shelf/book/35596032.webp。支持 webp、jpg、png，按此顺序优先。运行 covers.py 后生效。脚本仅保存第三方图片引用，不复制外站图片。
- 同步摘要只代表本轮读到的记录。连续出现 kept 时先查看豆瓣公开页面是否可访问，再按下方步骤导入可公开的记录。
- 更换模板时保留 _layouts/shelf.html 中的 TMDB 标识和声明。外站图片访问可能因网络而异。

## 本地复查

在博客根目录使用 PowerShell 7 和 Python 3.13。使用独立虚拟环境，或使用工作区现有工具目录。

```powershell
$env:PYTHONPATH = (Resolve-Path ../.tools/douban-libs).Path
python -m unittest discover -s _sync -b
$folder = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
./_sync/fetch.ps1 -Folder $folder
python _sync/update.py $folder --browser --channel msedge
./_sync/isbn.ps1
python _sync/covers.py
python _sync/check.py
git diff -- data/douban _sync/isbn.json _sync/unmatched.json
```

在全新环境中将第一行改为 `python -m pip install -r _sync/requirements.txt`。安装了 Chrome 的环境可用 `--channel chrome`。若只需验证本地数据，直接运行 check.py 即可。

也可把本人愿意公开的豆瓣网格列表 HTML 保存到站点外的空目录，按 book-collect-0.html、book-collect-1.html 等命名，从 0 连续编号。影视用 movie 前缀，在读或在看用 do，愿望清单用 wish。执行 `python _sync/update.py 目录路径` 后再更新 ISBN 和封面。只导入确认要发布的记录，请勿提交原始网页。

[GitHub Pages 分支发布](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site) · [构建 API](https://docs.github.com/en/rest/pages/pages#request-a-github-pages-build) · [Actions 部署](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)

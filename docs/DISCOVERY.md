# 外链发现自动化

Python 3.11+，仅使用标准库，无需安装依赖。候选库和报告独立保存，不修改已有 826 条正式资源。没有自动注册、提交或发布功能。

## 快速开始

在仓库根目录执行：

```sh
cp config/example.json config/local.json
python main.py discover --keyword "AI Agents"
python main.py discover --competitor example.com
python main.py discover --keyword "Football Quiz" --seed https://directory.example/list
python main.py import --provider ahrefs --file backlinks.csv
python main.py analyze --keyword "AI Agents"
python main.py export --format csv --output .runtime/candidates.csv
python main.py export --format json --output .runtime/candidates.json
python main.py export --format markdown --output .runtime/candidates.md
python -m unittest discover -s tests -v
```

机器默认命令若为 `python3`，请将 `python` 替换为 `python3`。全局参数放在子命令前，例如 `python main.py --db .runtime/project.sqlite3 analyze --limit 20`。

首次 discover 默认拒绝请求所有域名，这是因为网站条款需要人工核对。运行前阅读目标站条款，确认允许此用途后，为每个需要抓取的主机填写配置（下面是占位示例，不代表已审核）：

```json
{
  "keyword": "AI Agents",
  "seeds": ["https://directory.example/ai-agents"],
  "approved_hosts": {
    "directory.example": {
      "terms_url": "https://directory.example/terms",
      "terms_reviewed_at": "YYYY-MM-DD"
    }
  },
  "delay_seconds": 3,
  "max_requests": 40
}
```

Toolify、Futurepedia 已列为可配置种子示例，**并未确认其条款允许抓取**。审核后才加入 approved_hosts。主机键小写，去掉 www；子域名需单独授权。每个请求检查公开 IP、域名许可和 robots；robots 获取失败时停止该主机；403、429、验证码不重试、不绕过。跳转目标重新验证，最多 3 次。请求之间至少 2 秒，遵守更长 crawl-delay，15 秒超时，页面最多 1 MB，每次运行默认至多 40 个请求。每个命令有独立预算；Actions 有总超时。无需登录，无法读取客户端渲染内容，不会点击提交按钮。

发现模块只提取种子页面中**链接文本包含完整关键词**的外部 URL，保存域名、来源页面和 UTC 时间。为避免误认导航链接，范围刻意保守；它不覆盖分页、站内产品详情跳转和 JavaScript 页面。域名输入支持直接保存竞品。关键词不是互联网全网搜索。发现的竞品不会自动产生外链数据，仍需导出并导入 CSV。

## CSV Provider

从你有权使用的 Ahrefs 账号导出**页面级外链** CSV。支持 UTF-8/BOM、UTF-16 BOM，以及逗号、制表符、分号；必需列：`Referring page URL` 和 `Target URL`，也接受 `source_url,target_url`。原始行（包括 DR、流量、链接属性等存在的指标）作为 metrics JSON 原样保存。只有引用域名而没有来源页面的汇总表会报错，不能凭域名虚构来源页面。测试样本见 tests/fixtures/ahrefs.csv，所有 .example 域名均为离线虚构数据。

CSV 全部校验成功后一次事务导入；重复行以来源 URL、目标 URL、竞品、Provider 去重。导入不连接 Ahrefs。`ahrefs-api` 当前明确报未启用：需付费账号权限、凭证及官方 API 实现，不能当作可用集成。扩展 Provider 实现 `records(path)`，返回 source_url、target_url、competitor、metrics，再注册到 PROVIDERS 即可。

## 数据与判定

SQLite 表：competitors 保存发现关系；backlinks 保存导入来源关系及 metrics；candidates 保存候选；candidate_sources 保留候选与各竞品外链的关系；checks 记录访问失败和检查时间。URL 去 fragment、规范主机/IDNA、去 www、去末尾斜线；保留路径大小写与查询参数。不将所有子域合并到主域，避免错误合并托管平台。候选按规范域名与提交入口去重。

分类覆盖 AI Tools Directory、SaaS Directory、Startup Directory、Product Submission、Community、Forum、Guest Post、Editorial Mention、Paid Placement、Other，通过可见文本启发式判断，允许人工纠正。提交入口只能来自实际 HTML 链接及其标签；不拼接 /submit 等猜测地址。外部表单会记录，但不自动认定可信。链接属性保持 Unknown：CSV 中某个竞品的 nofollow/dofollow 不代表未来用户提交后的链接属性，原始值保留在 metrics。

评分范围 0–100，是机会审核优先级，不是 SEO 权重：正常页面 10，关键词相关 20，已访问同域提交入口 15，明确免费提交 10，正文至少 100 词 10，出现编辑审核说明 15，提交入口同域且已访问 20，明显垃圾外链文案扣 60。编辑审核是页面自述，未独立核验；正文长度只能作粗略信号。无法确认时为 Unknown，不因缺少收费文案就判定免费。confidence 为 Low/Medium，没有自动 High；status 始终为 Pending Review。

候选的 evidence_url、checked_at 和 details 保存检查证据，包括入口证据、风险、编辑审核信号。失败只写 checks/报告，不把历史成功结果替换成错误信息：需要关注历史 checked_at，旧数据可能过时。来源网页内容变化可能产生新的提交入口，旧入口保留待审核，不自动删除。

每次 analyze 默认检查前 30 个不同来源页面，可用 --limit 调整。当前按域名及 URL 排序；大数据量时需要提高 limit，尚无增量队列/轮转游标。报告统计分析范围内的竞品、引用域、新增候选，候选免费数量/待审/风险列表为数据库累计快照，附 Top 20 与失败原因。报告输出 .runtime/report.json 和 report.md。所有列表都需要人工审核，Top 20 排除已标高风险项。

## GitHub Actions

工作流每周一 UTC 03:20（上海时间 11:20）执行，也可手动触发。在仓库 Settings → Secrets and variables → Actions → Variables 新增 `DISCOVERY_CONFIG`，内容为审核后的配置 JSON。将有权保存的真实 CSV 放入 imports/，不要上传敏感数据到公开仓库。默认没有 CSV/许可时会生成零结果或访问拒绝报告，不声称获取完整 Ahrefs 数据。

Actions 依次测试、恢复上次成功运行的 SQLite artifact、发现竞品、幂等导入 imports/*.csv、分析、导出和上传报告。contents 只读，不提交回正式清单。数据库 artifact 保留 90 天；每周成功运行可延续状态。第一次没有历史运行时创建空库；有历史运行但 artifact 丢失/下载失败则工作流失败，避免静默丢失状态。长期停跑、artifact 到期或手动删除时需从备份恢复；生产场景建议额外做持久备份。下载 artifacts 可读取完整候选库和来源关系。

没有任何 API 密钥要求。未来启用官方 API 时再用 Actions Secrets 配置密钥，不应写入配置或代码。

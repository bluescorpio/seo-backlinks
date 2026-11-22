# 开发报告

## 仓库检查与实施方案

原仓库只有 README、826 条 name/url 格式 CSV、Markdown 清单及原始 XLSX，无既有程序、依赖和测试。方案是在独立 SQLite 与 .runtime 目录保存候选，不迁移、不覆盖原资源；CSV 优先，Provider 接口预留 API 扩展；新增保守公开抓取、分类评分、人工审核报告、Actions。

## 已完成

- Python 标准库 CLI：discover、import、analyze、export，SQLite 存储。
- 关键词匹配种子链接发现竞品，支持直接域名与多个种子 URL，保存发现时间和页面。
- Ahrefs 页面级 CSV，支持编码及分隔符变体、原始指标、事务导入和幂等去重。
- 10 类资源文本分类、真实 HTML 提交链接提取、提交页面访问验证、费用证据、风险识别。
- 0–100 机会评分、Unknown 字段、证据 URL、检查时间和候选来源关系，全部 Pending Review。
- robots、条款审核许可、访问频率、跳转重新检查、公开 IP 限制、页面大小/超时/请求预算。
- CSV/JSON/Markdown 导出、每次 JSON/Markdown 报告、Top 20、人工审核与风险列表。
- Actions 定时和手动运行、历史数据库 artifact 恢复、增量 CSV 导入与报告 artifacts。
- 原有 CSV、Markdown 清单和 Excel 未变更，README 仅追加自动化入口。

## 验证

`python3 -m unittest discover -s tests -v`：7 项通过。覆盖导入、两家竞品同源去重、重复执行、来源关系、分类、费用、三种导出、恶意 URL、默认拒绝、robots 与跳转重新检查、私网地址、请求预算、失败入口、垃圾风险、事务回滚。

CLI 冒烟：测试 CSV 的三行输入导入两条唯一外链；未配置审核许可时 analyze 检查失败并输出原因，新增候选 0；CSV 导出成功。离线完整链路中同一引用域产生一个 Pending Review 候选、保留两家竞品关系，再运行新增 0。

测试使用 .example 虚构域名和内存页面，不代表发现任何真实免费机会。没有抓取 Toolify/Futurepedia，没有实际运行 GitHub 托管 Actions，没有获取 Ahrefs 完整数据。`compileall` 检查通过。

## 未完成与限制

- Ahrefs Official API 仅预留显式禁用适配器；实际接入需账号权限、API 凭证和按官方文档实现及测试。Future Provider 只定义扩展接口。
- 无浏览器渲染、全网搜索、目录专用抓取器、分页遍历；竞品发现依赖种子外链标签包含关键词，召回率有限。
- 分类/风险/质量是透明启发式，并非模型或人工结论；免费声明与审核声明需要人工确认，链接属性未知。
- 未实现增量检查队列和过期入口清理；analyze 默认前 30 个页面，大批量需要提升 limit。
- 公共 IP 检查后 urllib 会再解析 DNS，未实现连接层 IP 固定；生产环境应使用网络出口策略禁止访问内部网络，避免 DNS 重绑定。抓取 URL 是外部不可信数据。
- Artifact 存储存在保留期限，不是永久数据库服务；需要长期独立备份。
- 没有自动注册、提交、发布或候选转正式目录功能，符合第一版范围。

## 用户配置

1. 核对目标站条款，填写 config/local.json 或 Actions Variable DISCOVERY_CONFIG 的 approved_hosts。
2. 提供合法 Ahrefs 页面级 CSV；本地 --file 导入，自动运行放 imports/*.csv。
3. 推送后启用 GitHub Actions，首次手动运行检查 artifacts 和报告。无许可/CSV 时零结果是预期行为。
4. 人工审核 Pending Review 候选，核对网站内容、收费、入口、链接属性和条款；自行决定是否纳入正式资源库。

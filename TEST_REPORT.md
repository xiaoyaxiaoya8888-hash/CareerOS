# TEST_REPORT — CareerOS 真实环境测试报告

**测试日期**: 2026-08-14 · **测试人**: Claude (AI 编程助手) · **状态**: ✅ 通过（阻塞级 Bug = 0）

本报告覆盖一次完整的**真实环境端到端测试**：真实 LLM API（用户提供的 DeepSeek Key）、真实引擎流水线、真实看板服务、真实状态机与安全边界。所有结果均可复现；未伪造任何数据。测试中发现的每个 Bug 均已定位、修复并补回归测试。

---

## 1. 测试环境

| 项目 | 值 |
|---|---|
| 操作系统 | Windows 11 Home China (10.0.26200) |
| Python | 3.13.4（引擎零第三方依赖，仅 stdlib） |
| Node.js | v24.18.0（看板，零 npm 依赖） |
| Shell | Git Bash（注意：中文 CLI 参数/输出有 GBK 编码坑，见 §8） |
| LLM API | DeepSeek，base `https://api.deepseek.com` |
| 模型 | `deepseek-chat` → 服务端解析为 `deepseek-v4-flash` |
| API Key | 用户提供，**有效**（连通性探测 HTTP 200，1.1s） |
| 网络 | 本机直连 DeepSeek 可用；github.com 需走本地代理（与测试无关） |
| 测试数据 | 全部**合成数据**（虚构候选人"王小明"、虚构公司"星辉科技"等），未使用任何真实个人信息 |

## 2. 测试规模

| 类别 | 数量 | 结果 |
|---|---|---|
| 单元/集成测试（pytest） | **128**（本次新增 5 个回归测试） | 128/128 ✅ |
| 真实 API 全流程 E2E | 12 步完整工作流 | ✅ |
| 真实 API 数据矩阵 | M1–M9 共 15+ 次真实请求 | ✅ |
| 状态机/人在环路 | T1–T14 | ✅ |
| 看板 HTTP E2E | 18 个请求（读/写/异常/越权） | ✅ |
| 安全专项 | 密钥扫描 / XSS / 未授权 API / 审计链 | ✅ |
| 评估套件 | 4 套（合成黄金集，可复现，非 benchmark） | 数值与发布前一致 |

## 3. 真实 API 全流程 E2E（核心业务链路）

按 SKILL.md 的 12 步工作流，用真实 API 跑通全部关键步骤：

| 步骤 | 命令 | 结果 |
|---|---|---|
| 1 | `agent profile`（NL 目标 → Job Profile） | ✅ 2.1s；goal 原文逐字保留、方向/地点/薪资下限解析正确、`confirmed_by` 强制为空 |
| 2 | `profile validate` + `profile audit` | ✅ 引擎校验通过；正确提示"尚未经用户确认" |
| 3 | 事件 `goal_set` / `profile_confirmed` | ✅ 追加式事件日志，actor=user |
| 4 | `agent jd`（JD → 结构化分析） | ✅ 8.3s；6 条要求 kind/must_have 判断正确、经验年限正确为 null |
| 5 | `jd validate` | ✅ 通过 |
| 6 | `agent match`（匹配裁决） | ✅ 4.8s；6 条裁决合理；**分数 84.2/Strong 由引擎从裁决计算盖章，模型写的分数被丢弃** |
| 7 | `queue add-lead → set-match → review` | ✅ 队列进入 Review 批次，按分数排序展示 |
| 8 | `queue decide`（用户批准） | ✅ 仅 actor=user 可通过（见 Bug #1） |
| 9 | `Filling → AwaitingSubmit` | ✅ 引擎状态机放行 |
| 10 | **确认关口** `AwaitingSubmit → Submitted` | ✅ 见 §5，三层强制全部生效 |
| 11 | `memory events / funnel / sync / gaps / strategy` | ✅ 8 事件审计链完整；CSV 与事件日志一致；缺口分析与策略报告为纯规则输出 |
| 12 | `eval all` | ✅ 数值与发布前完全一致 |

**AI 输出质量结论**：15+ 次真实 JSON-mode 调用**全部一次解析成功**（零 bad_response）；重复请求（M7）产出一致；结构化输出可靠。

## 4. 数据矩阵（M1–M9，真实 API / 真实 HTTP）

| # | 场景 | 输入 | 预期 | 实测 | 状态 |
|---|---|---|---|---|---|
| M1 | 空 goal | `--goal ""` | 干净报错 | `error: goal must not be empty`，exit 2 | ✅ |
| M2 | 错误 Key | `sk-deadbeef...` | auth 报错 + 脱敏 | `auth: authentication rejected (HTTP 401)`；消息中仅 DeepSeek 官方掩码 `****beef`（4 位尾部），无完整 Key | ✅ |
| M3 | 网络异常 | base_url 指向不可达端口 | network 报错、重试有上限 | 4 次尝试封顶（2+1 重试），~6s 退出，无死循环 | ✅ |
| M4 | API 超时 | `CAREOS_LLM_TIMEOUT=0.001` | timeout 报错 | 修复前误报 network（Bug #4），修复后 `timeout: request timed out: ...` | ✅ |
| M5 | 超长 JD | 30,500 字符 | 截断至 12,000 后成功 | ✅ 成功产出分析（合成重复文本使提取数变少，属正常） | ✅ |
| M6 | 空 JD 文件 | 0 字节 | 干净报错 | `error: jd_text must not be empty`，exit 2 | ✅ |
| M7 | 重复请求 | 同一 goal 两次 | 结果一致、无状态污染 | goal_text/role_families/locations/compensation/hard_constraints 全部相同 | ✅ |
| M8 | 并发请求 | 10 路并行 profile | 全部成功、无共享状态损坏 | **10/10 成功**，1.6–2.0s/请求 | ✅ |
| M9 | AI 返回异常 | 本地桩后端 5 种畸形 200 响应（HTML 错误页/空 content/结构错误/坏 JSON/空 choices） | bad_response 干净报错、不重试、不崩溃 | 5/5 `bad_response: ...`，exit 2 | ✅ |

> M8 首次运行失败（0/10）——排查后是**测试环境问题**而非项目缺陷：①测试脚本子进程丢失系统环境变量导致 DNS 失效（11003）；②Clash 代理在 10 路并发 TLS 突发下重置连接（WinError 10053/10054）。用完整环境 + 直连（`no_proxy=*`）重测通过。详见 §8。

## 5. 状态机与人在环路（T1–T14）

| # | 场景 | 预期 | 实测 |
|---|---|---|---|
| T1 | add-lead 正常 | 成功 | ✅ Pending |
| T2 | 重复 add-lead | 拒绝 | ✅ `lead already exists`，exit 1 |
| T3 | set-match → Review | 成功 | ✅ |
| T4 | **agent 越权 decide** | **引擎拒绝** | ✅ `only the user may approve or reject a lead — the engine refuses actor=agent`，exit 2（Bug #1 修复后） |
| T5 | decide 非法值 | 拒绝 | ✅ exit 2 |
| T6 | user approve | 成功 | ✅ Approved |
| T7 | 非法跳转 Pending→AwaitingSubmit | 拒绝 | ✅ exit 2 |
| T8/T9 | Approved→Filling→AwaitingSubmit（agent） | 成功 | ✅ |
| T10 | **确认关口：agent 提交** | **拒绝** | ✅ `requires actor=user (human)`，exit 2 |
| T11 | **确认关口：user 但 decision 非 confirmed** | **拒绝** | ✅ `decision must be 'confirmed' by the user`，exit 2 |
| T12 | **确认关口：user + confirmed** | 成功 | ✅ Submitted，事件 actor=user |
| T13 | **重复提交** | 拒绝 | ✅ `job is at 'Submitted'`，exit 2 |
| T14 | Submitted 后非法回退 | 拒绝 | ✅ `illegal transition ... legal targets: ['NeedsUser', 'Offer', 'Rejected']` |

**人在环路结论**：`Submitted` 仅可从 `AwaitingSubmit` 到达，仅 actor=user，仅 decision=confirmed——三层强制全部由确定性引擎执行并在事件日志留痕。agent 无法伪造任何批准或提交。

补充：`Approved→Review` 等回边在转移表中**有意允许**（ADR-0005 授权表即契约）——所有回边都降级到需要用户重新决策的阶段，agent 只能放弃进度、不能伪造进度，安全性质成立。

## 6. 看板 E2E（真实服务，合成数据）

启动 `CAREEROS_DATA_DIR=<测试数据> PORT=8422 node dashboard/server.js`（仅绑定 127.0.0.1）：

| 请求 | 预期 | 实测 |
|---|---|---|
| GET /dashboard.html、/job_pool.csv、/follow_up.csv | 200 | ✅ |
| GET /../secret（路径穿越）、/missing.csv | 拒绝 | ✅ 404（穿越被规范化拦截） |
| GET /api/update-status | 不存在 | ✅ 404（诚实语义） |
| POST 未知路由 /api/hack | 405 | ✅ |
| POST update-status 非法 status | 400 | ✅ |
| POST update-status 未提交岗位改 Offer | 409 | ✅（状态机守卫延伸到看板） |
| POST update-status 越界 rowIndex | 409 | ✅ |
| POST update-status Submitted→Offer（UTF-8 body） | 200 | ✅ 行正确更新 |
| POST calendar/add 对已 Offer 岗位 | 409 | ✅（仅 Submitted 岗位可加日历） |
| POST calendar/add 非法日期 | 400 | ✅ |
| POST calendar/update、delete 不存在/不匹配事件 | 409 | ✅ |

## 7. 安全专项

| 检查项 | 方法 | 结果 |
|---|---|---|
| 日志/报错不泄露 Key | 错误 Key 实测（M2）+ 离线 redact 测试 | ✅ 无完整 Key；`sk-` 令牌被 `redact()` 掩码 |
| 前端不暴露 Key | 全仓库扫描 `dashboard/`、`*.js/*.html` | ✅ 零引用；Key 仅经 CLI 环境变量 |
| 仓库无真实密钥 | `git grep sk-[a-z0-9]{20,}` 工作树+HEAD | ✅ 仅测试中 2 个**假** Key（有意保留） |
| XSS（esc） | 4 种属性逃逸/脚本负载行为验证 | ✅ 4/4 裸 `< > " '` 清零 |
| XSS（safeUrl） | javascript:/data: 协议链接 | ✅ 2/2 拒绝，仅放行 http(s) |
| 未授权 API | 方法/路由/载荷/状态校验矩阵 | ✅ 见 §6 |
| 审计链真实性 | 8 事件日志逐条核对 actor | ✅ agent 事件即 agent、user 事件即 user（Bug #1 修复后） |
| 注入 | CSV 严格方言（QUOTE_ALL + CRLF）+ demo validate | ✅ |
| 浏览器自动化 | 未实现自动化绕过；CAPTCHA/2FA 策略为"停止并移交用户"（SKILL.md 硬边界） | ✅ 按政策未测试绕过 |

## 8. 本次发现并修复的 Bug（定位 → 修改 → 回归测试）

### Bug #1【严重·安全】`queue decide` 把 agent 的决定伪造记录为用户决定
- **定位**: [careeros/cli.py](careeros/cli.py) decide 分支硬编码 `actor="user"`，完全忽略 `--actor` 参数。
- **影响**: 引擎合同（SKILL.md 第 7 步："the engine refuses actor=agent"）被绕过；agent 的越权批准不仅生效，还在事件日志里**伪造 actor=user**，破坏审计链。
- **修复**: decide 分支前置守卫——`--actor` 非 user 直接拒绝（exit 2），事件以验证后的 actor 记录。
- **回归测试**: `test_decide_refuses_agent_actor`（agent decide → 拒绝 + 状态未变 + 错误信息断言）；既有 2 个 decide 用例补上 `--actor user`（对齐 SKILL.md 合同）。

### Bug #2【文档-代码不一致】`positioning check` 文档命令不存在
- **定位**: SKILL.md / demo/README.md / resume_routing.template.md 均文档化 `careeros positioning check --file ...`，但 CLI 的 positioning 子命令不接受 `check` 位置参数（CLI 家族其他命令都有 action 位置参数，唯独它没有）。
- **修复**: 增加可选位置参数 `action`（choices=["check"]，nargs="?"），新旧两种写法均可用。
- **回归测试**: `test_positioning_accepts_documented_check_form`（两种形式都断言 exit 0）。

### Bug #3【文档-代码不一致】`--data-dir/--workspace` 放在子命令后无法解析
- **定位**: SKILL.md 全部文档命令把这两个参数放在子命令之后（`queue add-lead ... --data-dir dashboard --workspace workspace`），但 argparse 只有顶层解析器定义了它们——放在子命令后报 "unrecognized arguments"。
- **修复**: 在 `queue`/`memory` 子解析器上以 `default=argparse.SUPPRESS` 增加同名参数。SUPPRESS 很关键：普通默认值会**覆盖**父解析器已解析的值（修复过程中这一坑真实发生了一次——失败测试把测试行写进了仓库真实 `dashboard/job_pool.csv`，已还原）。
- **回归测试**: `test_data_dir_workspace_after_subcommand`（add-lead + memory events 后置参数形式）。

### Bug #4【分类错误】URLError 包裹的超时被误报为 network
- **定位**: urllib 将 TLS 握手/连接超时包成 `URLError(reason=TimeoutError)`；`_http_transport` 把 URLError 转成普通 OSError 再抛出，`_once` 的 `socket.timeout` 分支永远看不到它 → 超时被归为 network。
- **修复**: transport 原样上抛 URLError；`_once` 检查 `e.reason` 是否为 `(socket.timeout, TimeoutError)` → 归为 `timeout`。
- **回归测试**: `test_urlerror_wrapping_timeout_is_timeout_kind`（真实 API 复验：M4 现在正确报 `timeout: request timed out: ...`）。

### Bug #5【文案质量】错误信息重复前缀
- **定位**: transport 与 `_once` 各加一次 "network error:"，实测输出 `network: network error: network error: <urlopen error ...>`。
- **修复**: 前缀只在 LlmError 的 kind 里出现一次。
- **回归测试**: `test_network_message_has_no_double_prefix`。

## 9. 已知问题 / 局限（如实记录）

1. **本机网络特性**：Windows 下 urllib 自动读取系统代理（Clash 7897）。单请求无碍；10 路并发 TLS 突发会被代理重置连接。DeepSeek 为国内服务，建议直连（`no_proxy=*`），直连下并发 10/10 成功且更快。这属环境特性，非项目缺陷。
2. **修复轮（repair round）未在真实 API 上触发**：15+ 次真实调用全部一次通过引擎校验，未观察到第二轮修复。该逻辑由离线故障注入测试覆盖（FakeClient 脚本化拒绝 → 断言第二轮 prompt 包含引擎拒绝信息）。
3. **DeepSeek 401 报错自带 Key 尾部 4 位**（`****beef`）：服务端行为，客户端 `redact()` 已掩码完整 `sk-` 令牌；尾部 4 位不足以构成泄露风险。
4. **`tests/ai_api/` 独立门控套件未建立**：真实 API 测试目前是手工 E2E 流程；README Roadmap 已列入 `tests/ai_api/`（`CAREOS_LLM_API_KEY` 门控的自动化真实 API 套件），默认测试套件保持离线。
5. 浏览器表单填写未做真实浏览器测试（按安全边界，不测试 CAPTCHA/Cloudflare/登录绕过）；Filling 步骤由状态机与 SOP 文档覆盖。

## 10. 最终状态

| 判定项 | 结论 |
|---|---|
| 阻塞级 Bug | **0** |
| 关键工作流 | 12 步全部跑通（真实 API + 真实引擎） |
| AI API 稳定性 | 15+ 次真实调用，零解析失败，错误分类/重试上限/脱敏全部验证 |
| 项目可正常启动 | ✅ `pip install -e .` 后 CLI/看板/评估全部可运行 |
| 回归测试 | 128/128 通过（新增 5 个针对本次 Bug 的回归测试） |
| 状态机与人机边界 | ✅ 确认关口三层强制 + agent 越权拒绝 |
| 数据安全 | ✅ 无真实凭据进入仓库、无日志泄露、无数据丢失（追加式日志 + 原子 JSON 写入） |
| 发布关联 | 本报告的 Bug 修复已包含在本地提交中（详见 commit 信息），GitHub 仓库已同步 |

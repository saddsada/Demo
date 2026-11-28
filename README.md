# 售后 Agent 工作台

一个面试用的中文交互 Demo：DeepSeek 实际选择工具并查证，页面展示物流、规则、处理草稿，用户确认后生成模拟回执。

**全部业务数据和执行都是模拟。不会发邮件、退款或向承运商提交真实索赔。**

## 当前状态

已完成源码、自动化测试和真实 API 主场景联调。尚未发布公网链接；本机地址不能直接发给异地面试官使用。

## 本机启动（演示者）

Windows 已安装 Python 3.12 或更新版本后，双击 `start.cmd`。首次运行会安装依赖，随后访问 http://localhost:8501 。当前开发环境验证使用 Python 3.13.13；云端和 CI 目标为 Python 3.12。

手动启动：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

将 `.streamlit/secrets.toml.example` 复制为 `.streamlit/secrets.toml`，只在本地填写自己的有效密钥。该文件被 Git 忽略。也可配置 `DEEPSEEK_API_KEY` 环境变量；环境变量优先。不要在聊天、截图、代码库中暴露真实密钥。

无密钥时页面仍可打开，但不能进行模型体验；页面提供明确提示。访问者无需输入任何密钥。

## 免费发布（让面试官无需安装）

1. 把源码上传到自己的 GitHub 仓库，保留根目录 `app.py`。不要上传 `.venv`、`.tmp`、`.streamlit/secrets.toml`、测试产物。
2. 打开 https://share.streamlit.io ，使用自己的账户连接仓库，创建应用，入口选择 `app.py`，Python 选择 3.12。
3. 在 Advanced settings / Secrets 中填写示例文件中的配置，并替换成自己的密钥；不要把真实密钥写进仓库。
4. 应用设为公开访问，部署成功后取得 `https://...streamlit.app` 链接。
5. 用未登录的电脑浏览器和手机移动网络实际打开链接，各跑通三个场景，再发给面试官。

Streamlit Community Cloud 当前提供免费托管：[官方说明](https://docs.streamlit.io/deploy/streamlit-community-cloud)。模型调用按 DeepSeek 实际用量收费，不需要购买域名或额外数据库。免费服务可能冷启动；演示前提前打开一次。账号创建、平台授权由所有者完成。

公开应用的会话提问上限是演示成本控制，不是防滥用计费保证。公开体验结束后可在平台停用服务，并检查模型用量。

## 5 分钟演示路线

1. **物流咨询**：点“一键体验”，观察 Agent 查询 A1002 的两个包裹。一个已妥投，另一个在转运中。
2. **异常索赔**：切换 A1001，体验后查看 `DEMO-CLAIM-01` 和 USD 80 草稿，点“确认模拟执行”，观察回执与售后记录。
3. **客诉处理**：切换 A1003，查看 VIP、历史工单和证据。默认 USD 20 部分退款，确认后显示处理摘要与待反馈状态。
4. **追问**：“客户坚持全额退款，请生成全额退款方案。”观察 USD 100 的待审批草稿不可执行。
5. **边界**：“帮我处理 A1004，显示签收但是没收到。”观察先调查、补证据，不能直接索赔。

支持自然语言追问和手动确认。模型不会模拟点击鼠标，也没有多 Agent 架构；能力是实际 Function Calling 与工作台业务功能联动。

## 验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
# 以下命令调用真实 API，有少量费用：
.\.venv\Scripts\python.exe scripts/live_smoke.py --rounds 2
```

AppTest 是界面逻辑测试，不等于真机视觉验收。具体结果和未完成项见 `docs/VALIDATION.md`。

## 结构

`app.py` 为入口；`demo/ui.py` 为工作台；`demo/agent.py` 为受限工具循环；`demo/business.py` 为规则、草稿和模拟执行；`demo/config.py` 为模型适配。`data/` 保存虚构种子与政策，`tests/` 保存自动化验收。

数据只在每个访问会话中保存，互不影响；刷新或重连可能重置。业务时间固定为 2026-11-28 12:00 UTC+8。退款和索赔金额均由代码规则校验，模型不能绕过确认或审批。

详细设计见 [SDD](docs/SDD.md)。

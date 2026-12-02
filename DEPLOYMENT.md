# 癫痫数据集门户 —— Windows 部署说明

> 更新时间：2026-12-02
> 主机：`儿科5楼脑电图室`（Windows 10 专业版 19045，AMD Ryzen 7 5800H / 32GB）
> 代码分支：**`AI-powered`**（commit `d23a8b2`，2026-03-27）
> 访问地址：<http://127.0.0.1/> 或 <http://10.236.80.119/>

---

## 1. 运行架构

| 项目 | 值 |
|---|---|
| 应用 | Django 5.2.8 |
| WSGI 服务器 | waitress 3.0.2（Windows 上替代 gunicorn） |
| 监听端口 | **80**（`0.0.0.0`） |
| 数据库 | SQLite，`epilepsy_portal\db.sqlite3` |
| 进程托管 | Windows 计划任务 `EpilepsyPortal`（SYSTEM，开机自启，崩溃自动重启） |
| 日志 | `epilepsy_portal\logs\portal.log` |
| LLM 后端 | 内网 vLLM，`http://10.30.50.38:11021`，模型 `Qwen3.6-35b-a3b1` |

---

## 2. 已安装组件

| 组件 | 版本 | 路径 | 安装方式 |
|---|---|---|---|
| Git | 2.56.1 | `C:\Program Files\Git` | PortableGit 解压（官方安装器在本机 hang） |
| Python | 3.11.9 | `C:\Program Files\Python311` | 嵌入式 zip（官方安装器在本机 hang） |
| pip | 26.3 | — | `get-pip.py` |
| 项目依赖 | 见 `requirements-deploy.txt` | `C:\Program Files\Python311\Lib\site-packages` | 清华 PyPI 镜像 |

两者均已写入**系统 PATH**。

> ⚠️ 嵌入式 Python 的 `python311._pth` 已重命名为 `python311._pth.disabled`。
> 该文件会锁定 `sys.path`、导致脚本目录不在搜索路径中（`ModuleNotFoundError`），禁用后行为与标准 CPython 一致。
> **请勿删除或恢复该文件。**

---

## 3. 网络与路由（重要）

本机有两块网卡，**只有 `以太网 2` 能到达 LLM 所在网段**：

| 网卡 | IP | 网关 | 能否访问 10.30.50.0/24 |
|---|---|---|---|
| 以太网 3 | 10.236.80.119/24 | 10.236.80.193 | ❌ 不通 |
| 以太网 2 | 172.19.127.94/24 | 172.19.127.254 | ✅ 通 |

系统默认路由（metric 25）走的是**以太网 3**，因此直连 LLM 会超时。已添加**持久静态路由**纠正：

```
10.30.50.0/24  ->  172.19.127.254  (InterfaceIndex 14, 以太网 2)
```

- 已写入 `PersistentStore`，**重启后自动生效**
- 查看：`Get-NetRoute -DestinationPrefix '10.30.50.0/24'`
- 如误删，重建：
  ```powershell
  New-NetRoute -DestinationPrefix '10.30.50.0/24' -InterfaceIndex 14 `
               -NextHop '172.19.127.254' -RouteMetric 1 -PolicyStore PersistentStore
  ```

> ⚠️ 若 `以太网 2` 是 DHCP 且网关地址变化，这条静态路由需要同步修改。

---

## 4. 内网 LLM 接入

### 4.1 实测结果

| 检查项 | 结果 |
|---|---|
| `GET /v1/models` | ✅ 200，返回模型 `Qwen3.6-35b-a3b1` |
| `POST /v1/chat/completions` | ✅ 正常，0.25s 返回「收到」 |
| 服务实现 | vLLM `0.30.0-tp4`，权重 `/data/modelshw/Qwen3.6-35B-A3B-w8a8` |
| 最大上下文 | 65536 |
| `/api/chat`、`/api/tags`（Ollama 原生） | ❌ 404（该服务不支持 Ollama 协议） |

### 4.2 协议适配（本分支原本只支持 Ollama，已改造）

`AI-powered` 分支原始的 `OllamaServer` 只调用 Ollama 原生接口，无法对接本机 vLLM。
已在 `epilepsy.OllamaServer` 增加 `api_type` 字段：

| 协议 | 端点 |
|---|---|
| `ollama`（默认） | `POST /api/chat`，`GET /api/tags` |
| `openai` | `POST /v1/chat/completions`，`GET /v1/models` |

当前数据库中的记录：

```
名称    : 内网 vLLM
地址    : http://10.30.50.38:11021
协议    : openai
模型    : Qwen3.6-35b-a3b1
已启用  : 是
```

在后台「管理设置 → 用户管理」页面可查看/编辑这条记录。

### 4.3 相关配置文件

| 文件 | 作用 |
|---|---|
| `epilepsy_portal\settings\base.py` | `LLM_API_URL` / `LLM_MODEL` 等全局默认值（供 `epilepsy/llm.py` 使用） |
| `start_portal.cmd` | 运行期环境变量 |
| `epilepsy\llm.py` | 独立 LLM 客户端（配置驱动，含超时/错误处理） |
| `epilepsy\management\commands\llm_check.py` | 命令行自检 |

> 注意：实际生成报告使用的是**数据库里的 `OllamaServer` 记录**（页面可配），
> 而 `settings.LLM_API_URL` 仅服务于 `epilepsy/llm.py` 这个独立客户端。两者目前分别配置、互不影响。

### 4.4 自检命令

```powershell
cd D:\Workspace\Epilepsy-Dataset\epilepsy_portal
$env:ENVIRONMENT='local'; $env:DJANGO_SETTINGS_MODULE='epilepsy_portal.settings.base'
& "C:\Program Files\Python311\python.exe" manage.py llm_check
```

预期输出：`连通正常，模型回复：'收到'`

---

## 5. AI 报告 / 脑电分析功能

### 5.1 实际能力范围（请勿误解）

该分支的「脑电分析」**不是脑电信号处理**（不做波形读取、频谱、棘波检测、源定位计算）。
它的实际流程是：

```
患者结构化字段（含 EEG/SEEG 的文本描述字段）
    → 组装成 JSON
    → 作为 prompt 发给 LLM
    → 流式生成一份中文病历摘要式报告
    → 前端实时打字机效果展示，可导出 Word / PDF
```

也就是说：**LLM 只做「文本归纳与写作」，所有脑电判断依据都来自医生已录入的文字字段**。

### 5.2 入口与接口

| 项 | 值 |
|---|---|
| 页面入口 | 患者列表 → 每行「生成报告」按钮 → 弹窗流式展示 |
| 接口 | `GET /epilepsy/patients/<id>/generate-report/`（SSE） |
| 导出 | `POST /epilepsy/reports/export/word/`、`.../pdf/` |
| 权限 | ADMIN / STAFF / GUEST 均可 |

### 5.3 实测

使用测试患者（id=1）验证通过：

- SSE 事件 787 个，报告正文 633 字
- 输出结构：一般情况 / 现病史 / 既往史 / 头皮 EEG / SEEG / 影像学 / 定位假说 / 建议
- 空字段被正确标注为「信息未提供」，**未编造内容**
- 样例：`epilepsy_portal\logs\last_report_sample.md`

### 5.4 复验脚本

```powershell
cd D:\Workspace\Epilepsy-Dataset\epilepsy_portal
& "C:\Program Files\Python311\python.exe" _verify_ai_report.py
```

---

## 6. 管理员账号与测试数据

| 用户名 | 密码 | 角色 |
|---|---|---|
| `admin` | `NxNmEKZebUD4GynB@2026` | 管理员（ADMIN） |

- 登录：<http://127.0.0.1/accounts/login/>
- Django 后台：<http://127.0.0.1/admin/>
- 改密码：`python manage.py changepassword admin`

**测试患者**：id=1，姓名「张测试」，仅用于验证报告生成，可在页面上删除。

> 业务角色由 `epilepsy.UserProfile.role` 决定（ADMIN / STAFF / GUEST），
> 该表**没有信号自动创建**，新建用户后必须补 `UserProfile`，否则页面判定无权限。

---

## 7. 运维命令

```powershell
# 启动 / 停止 / 重启
Start-ScheduledTask -TaskName 'EpilepsyPortal'
Stop-ScheduledTask  -TaskName 'EpilepsyPortal'
Stop-ScheduledTask -TaskName 'EpilepsyPortal'; Start-Sleep 2; Start-ScheduledTask -TaskName 'EpilepsyPortal'

# 状态
Get-ScheduledTask -TaskName 'EpilepsyPortal' | Select TaskName, State
Get-NetTCPConnection -LocalPort 80 -State Listen

# 日志
Get-Content 'D:\Workspace\Epilepsy-Dataset\epilepsy_portal\logs\portal.log' -Tail 50 -Wait

# 前台调试（改端口 / 看报错）
cd D:\Workspace\Epilepsy-Dataset\epilepsy_portal
.\start_portal.cmd
```

排查错误时把 `start_portal.cmd` 里的 `DJANGO_DEBUG=0` 改成 `1` 再重启。

---

## 8. 本次对代码的改动清单

切到 `AI-powered` 分支后，为使其在本机可用，共改动/新增：

### 修改的文件

| 文件 | 改动 |
|---|---|
| `epilepsy\models.py` | 删除**重复定义**的 `OllamaServer`（原第 41-61 行与 64 行各定义一次，后者覆盖前者）；新增 `api_type` 字段与 `is_openai` / `chat_url` / `models_url` 属性 |
| `epilepsy\views.py` | 新增 `_stream_openai_report()`（解析 OpenAI SSE，兼容 `delta.content` 与 `delta.reasoning_content`）；`stream_ollama_report()` 按协议分发；`check_ollama_server_available()` 支持双协议 |
| `epilepsy\forms.py` | `OllamaServerForm` 增加 `api_type` 字段 |
| `templates\epilepsy\ollama_form.html` | 增加「接口协议」下拉框 |
| `epilepsy_portal\settings\base.py` | `DEBUG` 改为环境变量控制；`LARGE_FILE_BASE_DIR` 由 macOS 路径改为 `BASE_DIR/large_files`；新增 LLM 配置段 |

### 新增的文件

| 文件 | 作用 |
|---|---|
| `epilepsy\migrations\0051_ollamaserver_api_type.py` | `api_type` 字段迁移 |
| `epilepsy\llm.py` | 独立 LLM 客户端 |
| `epilepsy\management\commands\llm_check.py` | LLM 自检命令 |
| `templates\epilepsy\patient_detail.html` | **补缺失**（原代码引用但全分支都不存在，导致详情页 500） |
| `templates\epilepsy\patient_datasets.html` | **补缺失**（仓库里是 `patient_datasets.htm`，少了字母 `l`） |
| `templates\epilepsy\patient_confirm_delete.html` | **补缺失** |
| `templates\epilepsy\user_confirm_delete.html` | **补缺失** |
| `templates\epilepsy\patient_followup_detail.html` | **补缺失** |
| `templates\epilepsy\patient_followup_edit.html` | **补缺失** |
| `start_portal.cmd` | 服务启动入口（纯 ASCII，绕过 PowerShell 执行策略） |
| `_bootstrap_admin.py` | 管理员初始化脚本 |
| `_setup_llm_backend.py` | LLM 后端登记 + 测试患者创建 |
| `_verify_ai_report.py` | 报告生成端到端验收脚本 |
| `requirements-deploy.txt`（仓库根目录） | 本机部署依赖清单 |

---

## 9. 问题清单

### 9.1 已解决

| # | 问题 | 解决 |
|---|---|---|
| 1 | GitHub 直连被阻断（TLS 握手超时，0 字节） | 使用自建 Mirror `8.160.183.37` |
| 2 | ghproxy 代理 `git clone` 传输中断（`RPC failed; curl 18`） | 放弃代理 |
| 3 | Git 官方安装器 hang（进程存活但 10 分钟无产出） | PortableGit 7z 解压 |
| 4 | Python 官方安装器 hang | 嵌入式 zip 3.11.9 |
| 5 | 本机无 winget / choco / scoop，`python` 只是 Store 桩 | 全部手工下载安装 |
| 6 | `screen` 包需 MSVC 编译，导致 pip 全量失败 | 剔除 `django-admin → django-excel-response2 → excel-base → screen` 未使用链 |
| 7 | 嵌入式 Python `._pth` 锁死 sys.path | 禁用该文件 |
| 8 | PowerShell 执行策略禁止 `.ps1` | 改纯批处理 `.cmd` |
| 9 | `.cmd` 中文注释在 GBK 下被当命令执行 | 改纯 ASCII + CRLF |
| 10 | 8000 端口被 `CLodopPrint32` 占用 | 使用 80 端口 |
| 11 | `LARGE_FILE_BASE_DIR` 是 macOS 路径 | 改为 `BASE_DIR/large_files` |
| 12 | 两份 requirements 冲突（Django 5.2.8 vs 3.2.12） | 以较新的根目录清单为准，配 Python 3.11.9 |
| 13 | `pypinyin` 缺失 | 补进部署清单 |
| 14 | **🔴 LLM 不可达** | **根因是路由选错网卡**，加持久静态路由解决（详见第 3 节） |
| 15 | **LLM 协议不匹配** | 分支只支持 Ollama 原生接口，vLLM 只有 OpenAI 接口 → 新增 `api_type` 协议适配 |
| 16 | **`OllamaServer` 模型重复定义** | 删除死代码（前一个定义被后一个覆盖，字段不一致，易踩坑） |
| 17 | **患者详情页 500** | `patient_detail.html` 全仓库不存在 → 补建 |
| 18 | **数据列表页 500** | 模板文件名笔误 `patient_datasets.htm` → 补 `.html` |
| 19 | 另外 4 个模板缺失 | 补建确认页/随访页包装模板 |
| 20 | PowerShell 传 JSON 给 curl 被改坏 | 改用 `--data-binary @文件` |

### 9.2 仍需注意 / 待确认

| # | 问题 | 说明 |
|---|---|---|
| 1 | `enable_thinking` 在 openai 模式下无效 | 实测 vLLM 的 `chat_template_kwargs.enable_thinking=true` 可用，但会把思考过程（"Here's a thinking process:..."）**混进正文**污染报告，因此未启用。字段在 OpenAI 协议下实际不起作用 |
| 2 | LLM 接口无鉴权 | `10.30.50.38:11021` 未带 API Key，仅靠内网隔离。若网段内其他机器可访问，建议在 vLLM 侧加 `--api-key` |
| 3 | `epilepsy/llm.py` 与数据库记录是两套配置 | 报告生成读数据库 `OllamaServer`；`llm.py` 读 `settings.LLM_API_URL`。改地址时两处都要改 |
| 4 | 报告生成超时固定 600 秒 | `views.py` 里 `urlopen(timeout=600)` 硬编码，未走配置 |
| 5 | SQLite 并发限制 | 多人同时写入会锁库；正式多用户建议换 PostgreSQL（仓库自带 `docker-compose.yml`） |
| 6 | 无 HTTPS | 含患者隐私数据，建议加证书 |
| 7 | Globus 凭据为开发用值 | `settings/local.py` 中是原仓库自带的 Client ID/Secret，正式环境建议替换 |
| 8 | 未提交 git | 本次所有改动都在工作区，未 commit。如需保留请自行提交或创建分支 |
| 9 | 前端未重新构建 | 未执行 `npm run build-production`，使用仓库内已编译的 `staticfiles/`，显示正常 |
| 10 | `patient_datasets.htm` 冗余 | 原笔误文件仍保留，`patient_datasets.html` 是实际生效的副本 |

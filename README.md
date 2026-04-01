# 病历自述式质控报告生成器

**EMR Self-Confession QA Reporter** — 让电子病历"自己说话"的质控工具

*当病历会自述：我在哪些地方让自己困惑，哪些地方自相矛盾，哪些地方我自己也拿不准*

---

## 项目背景与痛点

电子病历质量控制是医院管理的重要组成部分。传统的质控方式通常依赖：

- **规则引擎**：硬性检查（时间倒置、必填项缺失、逻辑互斥等）
- **人工抽查**：费时费力，覆盖面有限
- **模板匹配**：只能发现已知类型的问题

然而，**软性问题**（如诊断修改的前后矛盾、用词不一致、表述模糊等）往往难以被传统方法发现。这类问题虽然不会直接触发规则报警，但可能反映：

- 诊疗思路不清晰
- 病历书写不规范
- 潜在医疗纠纷隐患

**本工具的定位**：作为传统质控的补充，以"协办、解释、说明"的姿态，用 LLM 让电子病历以第一人称"自述"自己的困惑、矛盾和不确定点，帮助质控人员发现规则引擎无法捕捉的软性问题。

> **设计理念**：不是"AI 判你有罪"，而是"病历自述困惑，质控人员辅助判断"

### 核心特性

- **自述式质控**：LLM 生成病历"自我陈述"，发现传统规则无法捕捉的不确定性
- **规则引擎兜底**：硬性质量问题（时间倒置、逻辑互斥）由确定性规则先行检测
- **多维报告**：困惑点、矛盾点、不确定点分类呈现
- **混合技术栈**：Python（数据处理 + LLM）+ TypeScript/Node.js（CLI）
- **中式 B 端风格**：符合国内医院信息科、质控科使用习惯

### 技术架构

#### 数据流架构图（ASCII）

```
输入数据（病历修改历史 JSONL）
    ↓
数据加载器（loader.py）
    ↓
语义节点提取器（extractor.py）
    ↓
    ├→ 规则引擎兜底（rule_engine.py）→ 硬性问题
    └→ LLM 自述生成器（llm_generator.py）→ 软性问题
    ↓
报告生成器（reporter.py）
    ↓
输出（Markdown / JSON / HTML / PDF 报告）
```

#### 模块关系图（Mermaid）

```mermaid
flowchart TB
    subgraph Input["输入层"]
        A[病历修改历史 JSONL]
    end

    subgraph Process["处理层"]
        B[数据加载器<br/>loader.py]
        C[语义节点提取器<br/>extractor.py]
        D[规则引擎<br/>rule_engine.py]
        E[LLM 自述生成器<br/>llm_generator.py]
        F[报告生成器<br/>reporter.py]
    end

    subgraph Output["输出层"]
        G[Markdown 报告]
        H[JSON 报告]
        I[HTML 报告]
        J[PDF 报告]
    end

    A --> B
    B --> C
    C --> D
    C --> E
    D --> F
    E --> F
    F --> G
    F --> H
    F --> I
    F --> J

    style D fill:#ffcccc
    style E fill:#ccffcc
```

#### 核心模块说明

| 模块 | 文件 | 功能 |
|------|------|------|
| 数据模型 | `src/models.py` | 定义病历记录、修改历史、语义节点、自述报告等数据结构 |
| 数据加载器 | `src/loader.py` | 读取 JSONL 格式的病历修改历史，支持批量加载 |
| 语义节点提取器 | `src/extractor.py` | 从修改历史中提取诊断、用药、手术、时间等语义节点 |
| 规则引擎 | `src/rule_engine.py` | 检测硬性问题（时间倒置、逻辑互斥、关键字段缺失） |
| LLM 生成器 | `src/llm_generator.py` | 调用 LLM API 生成病历"自述"内容 |
| 报告生成器 | `src/reporter.py` | 整合规则引擎和 LLM 结果，生成可读报告 |
| CLI 入口 | `src/cli.py` / `cli/src/index.ts` | 命令行交互界面 |

#### 技术栈

- **Python**：数据处理、LLM 调用、规则引擎、API 服务
- **TypeScript/Node.js**：跨平台 CLI 界面
- **Pydantic**：数据验证
- **OpenAI / Anthropic**：LLM 驱动自述生成

### 安装

#### 前置要求

- Python 3.10+
- Node.js 18+（用于 CLI）
- LLM API 密钥（OpenAI 或 Anthropic）

#### Python 依赖

```bash
# 克隆项目
cd emr-self-confession-qa

# 安装 Python 依赖（开发模式）
pip install -e .

# 或安装运行时依赖
pip install openai anthropic pydantic python-dotenv tqdm rich
```

#### Node.js CLI

```bash
# 进入 CLI 目录
cd cli

# 安装依赖
npm install

# 编译 TypeScript
npm run build
```

### 快速开始

#### 1. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env，填入您的 API Key
nano .env
```

`.env` 文件示例：

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-xxxxx
OPENAI_MODEL=gpt-4o-mini
MAX_CONCURRENT=3
LOG_LEVEL=INFO
```

#### 2. 准备数据

病历修改历史数据应为 JSONL 格式，每行一条病历记录：

```json
{"emr_id": "EMR20240115001", "patient_id": "P001", "admission_time": "2024-01-15T08:30:00", "department": "心内科", "modifications": [...]}
```

示例数据位于 `data/sample_emr_history.jsonl`，包含 5 条脱敏病历。

#### 3. 运行分析

**Python CLI**

```bash
# 单病历分析（Markdown 输出）
python -m src.cli --input data/sample_emr_history.jsonl --output report.md

# JSON 格式输出
python -m src.cli --input data/sample_emr_history.jsonl --format json --output report.json

# 导出为 HTML 格式（需安装：pip install markdown）
python -m src.cli --input data/sample_emr_history.jsonl --export html --output report.html

# 导出为 PDF 格式（需安装：pip install weasyprint markdown）
python -m src.cli --input data/sample_emr_history.jsonl --export pdf --output report.pdf

# 指定分析深度
python -m src.cli --input data/sample_emr_history.jsonl --style all

# DRY-RUN 模式（不调用 API，仅生成提示词）
python -m src.cli --input data/sample_emr_history.jsonl --dry-run
```

**Node.js CLI**

```bash
# 分析病历
node dist/index.js analyze --input data/sample_emr_history.jsonl --output ./reports

# 生成批量报告
node dist/index.js report --input data/sample_emr_history.jsonl --output ./reports

# 指定输出格式
node dist/index.js report --input data/sample_emr_history.jsonl --format json --output ./reports

# 显示详细调试信息
node dist/index.js analyze --input data/sample_emr_history.jsonl --verbose
```

#### FastAPI Web 服务

```bash
# 进入 api 目录
cd api

# 安装 API 依赖
pip install -r requirements.txt

# 启动 API 服务（默认端口 8000）
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 或使用 Python 直接运行
python main.py
```

**API 文档**（启动服务后访问）：
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

**API 调用示例**：

```bash
# 健康检查
curl http://localhost:8000/health

# 分析病历
curl -X POST http://localhost:8000/analyze \
  -H "Content-Type: application/json" \
  -d '{
    "record": {
      "record_id": "EMR20240115001",
      "patient_id": "P001",
      "admission_time": "2024-01-15T08:30:00",
      "department": "心内科",
      "diagnosis_list": ["冠状动脉粥样硬化性心脏病"],
      "modification_history": [
        {
          "version": 1,
          "timestamp": "2024-01-15T09:00:00",
          "modifier": "张三",
          "content": "创建病历",
          "modification_type": "create"
        }
      ]
    },
    "provider": "openai",
    "model": "gpt-4o-mini"
  }'
```

### 环境配置

创建 `.env` 文件：

```env
OPENAI_API_KEY=your_api_key_here
# 或使用 Claude
ANTHROPIC_API_KEY=your_api_key_here
LLM_PROVIDER=openai  # 或 anthropic
```

### 示例输出

#### 病历自述报告示例

以下是基于示例数据 `data/sample_emr_history.jsonl` 生成的完整报告片段：

**EMR20240115001 报告（心内科）**：

```markdown
# 病历号：EMR20240115001

_报告生成时间：2026-04-01 20:58:01_

## 我的困惑

**困惑点 1**（置信度：30%）
_关联节点：入院记录：主诉'胸闷心悸3天'，现病史'3天前无明显诱因出现胸闷，伴心悸，无胸痛'_
> 【DRY-RUN 模式】这是一个模拟的自述输出。在配置真实的 API 密钥后，将生成真实的 LLM 自述内容。

**困惑点 2**（置信度：30%）
_关联节点：修改既往史：补充'否认糖尿病史'，添加'父亲有冠心病史'_
> 【DRY-RUN 模式】这是一个模拟的自述输出...

**困惑点 3**（置信度：30%）
_关联节点：首次病程记录：诊断'冠状动脉粥样硬化性心脏病 不稳定性心绞痛 心功能II级'_
> 【DRY-RUN 模式】这是一个模拟的自述输出...

**困惑点 4**（置信度：30%）
_关联节点：修改诊断：'不稳定性心绞痛'改为'急性冠脉综合征'，补充'心脏增大'描述_
> 【DRY-RUN 模式】这是一个模拟的自述输出...

**困惑点 5**（置信度：30%）
_关联节点：入院记录：主诉'胸闷心悸3天'，现病史..._
> 【DRY-RUN 模式】这是一个模拟的自述输出...

## 规则引擎检测结果

以下问题由规则引擎自动检测：

- [关键字段缺失] 诊断列表为空
```

> **注意**：由于是 DRY-RUN 模式，LLM 自述内容为模拟输出。配置真实的 API 密钥后，将生成真实的 LLM 自述内容。

#### 示例数据说明

`data/sample_emr_history.jsonl` 包含 5 条脱敏病历，覆盖以下场景：

| 病历号 | 科室 | 特点 |
|--------|------|------|
| EMR20240115001 | 心内科 | 诊断修改（不稳定性心绞痛 → 急性冠脉综合征） |
| EMR20240116002 | 内分泌科 | 用药调整（胰岛素用量修正、低血糖事件） |
| EMR20240118003 | 神经内科 | 时间修正（入院时间修正、病程时间笔误） |
| EMR20240120004 | 呼吸内科 | 突击补写（补录 1月24日病程记录） |
| EMR20240122005 | 消化内科 | 输血撤销、诊断修正（胃溃疡？→ 胃角溃疡良性） |

完整示例报告位于 `output_sample/` 目录。

### 适用场景

| 场景 | 说明 |
|------|------|
| **质控科** | 发现传统规则无法捕捉的软性问题（诊断表述不一致、修改逻辑不清晰等） |
| **信息科** | 病历修改历史溯源与分析，生成可视化报告 |
| **医保办** | 识别可能的过度医疗或不足医疗痕迹 |
| **等级评审准备** | 系统性自检病历质量，生成整改清单 |
| **教学培训** | 用作病历书写规范的反面教材 |

### 项目结构

```
emr-self-confession-qa/
├── src/                        # Python 源代码
│   ├── __init__.py
│   ├── models.py               # 数据模型（Pydantic）
│   ├── loader.py               # 数据加载器（JSONL）
│   ├── extractor.py            # 语义节点提取器
│   ├── rule_engine.py          # 规则引擎（硬性问题检测）
│   ├── llm_generator.py        # LLM 自述生成器
│   ├── reporter.py             # 报告生成器
│   ├── cli.py                  # Python CLI 入口
│   ├── cli_client.py           # CLI 调用封装
│   └── prompts/                # 提示词模板
│       ├── __init__.py
│       └── self_confession_prompt.py
├── api/                        # FastAPI Web 服务
│   ├── __init__.py
│   ├── main.py                 # API 主入口
│   └── requirements.txt        # API 依赖
├── cli/                        # TypeScript/Node.js CLI
│   ├── src/
│   │   ├── index.ts            # 主入口
│   │   ├── commands/           # 子命令
│   │   │   ├── analyze.ts      # 分析命令
│   │   │   └── report.ts       # 报告命令
│   │   └── utils/              # 工具函数
│   │       └── file.ts
│   ├── README.md               # CLI 使用说明
│   ├── package.json
│   └── tsconfig.json
├── data/                       # 示例数据
│   ├── sample_emr_history.jsonl # 5 条脱敏病历
│   └── README.md
├── output_sample/               # 示例输出（测试结果）
├── tests/                      # 测试
│   ├── test_models.py
│   ├── test_extractor.py
│   ├── test_rule_engine.py
│   ├── test_reporter.py
│   ├── test_llm_generator.py
│   └── test_integration.py
├── .env.example                # 环境变量模板
├── .gitignore
├── pyproject.toml
├── Makefile
└── README.md
```

### 注意事项

- 本工具生成的自述内容为 LLM 推断，**仅供参考**，不能替代人工判断
- 使用前请确保已获得相关数据使用授权
- 建议结合规则引擎结果和 LLM 自述综合分析
- DRY-RUN 模式可在不消耗 API 配额的情况下验证流程

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |

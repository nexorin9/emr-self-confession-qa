# EMR Self-Confession CLI

病历自述式质控报告生成器命令行工具（Node.js/TypeScript）

## 安装

```bash
npm install
npm run build
```

## 使用方法

### 全局安装（可选）

```bash
npm link
# 然后即可使用：
emr-confession analyze --input <file>
emr-confession report --input <file>
```

### analyze 命令

分析单条病历修改历史：

```bash
# 基本用法
node dist/index.js analyze --input data/sample_emr_history.jsonl

# 指定输出格式
node dist/index.js analyze --input data/sample_emr_history.jsonl --format json

# 显示详细调试信息
node dist/index.js analyze --input data/sample_emr_history.jsonl --verbose
```

### report 命令

批量生成自述报告：

```bash
# 基本用法
node dist/index.js report --input data/sample_emr_history.jsonl --output ./reports

# 指定自述风格
node dist/index.js report --input data/ --output ./reports --style diagnosis

# 流式输出
node dist/index.js report --input data/sample_emr_history.jsonl --output ./reports --stream
```

### interactive 命令

交互式模式，逐步引导用户完成分析（适合不熟悉命令行的用户）：

```bash
# 启动交互式分析
node dist/index.js interactive

# 在开发模式运行
npm run dev -- interactive
```

交互式模式会依次询问：
1. 选择病历数据文件（可选择示例数据或手动输入路径）
2. 选择分析深度（全面分析 or 诊断/用药/时间/不确定点专项）
3. 选择输出格式（Markdown / JSON / HTML / PDF）
4. 选择是否显示详细调试信息
5. 选择是否启用流式输出
6. 确认执行

按 `Ctrl+C` 可随时退出。

## 命令选项

| 选项 | 说明 | 默认值 |
|------|------|--------|
| `--input, -i` | 输入文件或目录路径 | 必需 |
| `--output, -o` | 输出目录路径 | ./output |
| `--format, -f` | 输出格式：markdown, json | markdown |
| `--style, -s` | 自述风格：diagnosis, medication, time, uncertainty, base | base |
| `--verbose, -v` | 显示详细调试信息 | false |
| `--stream` | 启用流式输出 | false |

## 开发

```bash
# 开发模式（热重载）
npm run dev

# 运行测试
npm test

# TypeScript 类型检查
npx tsc --noEmit
```

## 故障排除

### npm install 失败

如果 npm install 因网络问题失败，可尝试：

```bash
# 使用国内镜像
npm install --registry=https://registry.npmmirror.com

# 或使用淘宝镜像
npm install --registry=https://registry.npmmirror.com
```

### Node.js 版本问题

本项目需要 Node.js >= 18.0.0

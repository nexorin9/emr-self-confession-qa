import { Command } from 'yargs';
import chalk from 'chalk';
import ora from 'ora';
import prompts from 'prompts';
import { spawn } from 'child_process';
import { readdirSync, existsSync } from 'fs';
import { join, basename, dirname } from 'path';
import { fileURLToPath } from 'url';
import { validateInputFile } from '../utils/file.js';

// 获取项目根目录路径
const getProjectRoot = (): string => {
  const currentFile = fileURLToPath(import.meta.url);
  const cliDir = dirname(currentFile); // .../cli/src/commands
  const srcDir = dirname(cliDir); // .../cli/src
  const cliRoot = dirname(srcDir); // .../cli
  const projectRoot = dirname(cliRoot); // .../emr-self-confession-qa
  return projectRoot;
};

// 递归搜索目录下所有 JSON/JSONL 文件
function findJsonFiles(dir: string, files: string[] = []): string[] {
  if (!existsSync(dir)) return files;
  const entries = readdirSync(dir, { withFileTypes: true });
  for (const entry of entries) {
    const fullPath = join(dir, entry.name);
    if (entry.isDirectory()) {
      findJsonFiles(fullPath, files);
    } else if (entry.name.endsWith('.json') || entry.name.endsWith('.jsonl')) {
      files.push(fullPath);
    }
  }
  return files;
}

// 交互式问答：选择输入文件
async function selectInputFile(): Promise<string | null> {
  const projectRoot = getProjectRoot();
  const dataDir = join(projectRoot, 'data');

  const choices: { title: string; value: string }[] = [];

  // 添加示例数据选项
  if (existsSync(dataDir)) {
    const sampleFiles = readdirSync(dataDir)
      .filter((f) => f.endsWith('.json') || f.endsWith('.jsonl'))
      .map((f) => join(dataDir, f));

    if (sampleFiles.length > 0) {
      choices.push({ title: '📁 示例数据文件', value: '__sample__' });
      for (const f of sampleFiles) {
        choices.push({ title: `   ${basename(f)}`, value: f });
      }
      choices.push({ title: '---', value: '__divider__' });
    }
  }

  // 添加手动输入选项
  choices.push({ title: '📝 手动输入文件路径', value: '__manual__' });

  const answer = await prompts(
    {
      type: 'select',
      name: 'inputType',
      message: '请选择病历数据来源：',
      choices,
    },
    {
      onCancel: () => {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      },
    }
  );

  if (answer.inputType === '__sample__') {
    // 让用户选择具体示例文件
    const sampleFiles = existsSync(dataDir)
      ? readdirSync(dataDir)
          .filter((f) => f.endsWith('.json') || f.endsWith('.jsonl'))
          .map((f) => ({ title: basename(f), value: join(dataDir, f) }))
      : [];

    if (sampleFiles.length === 0) {
      console.log(chalk.red('未找到示例数据文件'));
      return null;
    }

    const sampleAnswer = await prompts(
      {
        type: 'select',
        name: 'file',
        message: '请选择示例文件：',
        choices: sampleFiles,
      },
      {
        onCancel: () => {
          console.log(chalk.yellow('\n已取消操作'));
          process.exit(0);
        },
      }
    );
    return sampleAnswer.file;
  } else if (answer.inputType === '__manual__') {
    const pathAnswer = await prompts(
      {
        type: 'text',
        name: 'path',
        message: '请输入文件路径：',
        validate: (val) =>
          validateInputFile(val).valid || validateInputFile(val).error || true,
      },
      {
        onCancel: () => {
          console.log(chalk.yellow('\n已取消操作'));
          process.exit(0);
        },
      }
    );
    return pathAnswer.path || null;
  }

  return null;
}

// 交互式问答：选择分析深度
async function selectAnalysisDepth(): Promise<string> {
  const answer = await prompts(
    {
      type: 'select',
      name: 'style',
      message: '请选择分析深度：',
      choices: [
        {
          title: '🔍 全面分析（所有维度）',
          value: 'base',
          description: '分析所有类型的语义节点',
        },
        {
          title: '💊 诊断专项',
          value: 'diagnosis',
          description: '仅分析诊断相关的困惑和矛盾',
        },
        {
          title: '💉 用药专项',
          value: 'medication',
          description: '仅分析用药相关的困惑和矛盾',
        },
        {
          title: '⏰ 时间专项',
          value: 'time',
          description: '仅分析时间异常（倒填、突击补写等）',
        },
        {
          title: '❓ 不确定点专项',
          value: 'uncertainty',
          description: '仅分析修改频率高、不确定的节点',
        },
      ],
    },
    {
      onCancel: () => {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      },
    }
  );
  return answer.style;
}

// 交互式问答：选择输出格式
async function selectOutputFormat(): Promise<{
  format: string;
  exportFormat: string | null;
}> {
  const answer = await prompts(
    {
      type: 'select',
      name: 'format',
      message: '请选择输出格式：',
      choices: [
        { title: '📄 Markdown', value: 'markdown' },
        { title: '📋 JSON', value: 'json' },
        { title: '🌐 HTML（可浏览器打开）', value: 'html' },
        { title: '📑 PDF（适合打印归档）', value: 'pdf' },
      ],
    },
    {
      onCancel: () => {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      },
    }
  );

  let exportFormat: string | null = null;
  let format = answer.format;

  if (answer.format === 'html') {
    exportFormat = 'html';
    format = 'markdown';
  } else if (answer.format === 'pdf') {
    exportFormat = 'pdf';
    format = 'markdown';
  }

  return { format, exportFormat };
}

// 交互式问答：是否显示详细输出
async function selectVerbose(): Promise<boolean> {
  const answer = await prompts(
    {
      type: 'confirm',
      name: 'verbose',
      message: '是否显示详细调试信息？',
      initial: false,
    },
    {
      onCancel: () => {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      },
    }
  );
  return answer.verbose;
}

// 交互式问答：是否启用流式输出
async function selectStream(): Promise<boolean> {
  const answer = await prompts(
    {
      type: 'confirm',
      name: 'stream',
      message: '是否启用流式输出（实时显示 LLM 生成进度）？',
      initial: false,
    },
    {
      onCancel: () => {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      },
    }
  );
  return answer.stream;
}

// 交互式问答：确认开始分析
async function confirmStart(): Promise<boolean> {
  const answer = await prompts(
    {
      type: 'confirm',
      name: 'confirm',
      message: chalk.blue('确认开始分析？'),
      initial: true,
    },
    {
      onCancel: () => {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      },
    }
  );
  return answer.confirm;
}

export const interactiveCommand: Command = {
  command: 'interactive',
  describe: '交互式模式 - 逐步引导分析病历',
  builder: (yargs) => yargs,
  handler: async () => {
    console.log(chalk.blue('\n🩺 EMR Self-Confession QA - 交互式分析模式'));
    console.log(chalk.gray('=' .repeat(50)));
    console.log(chalk.gray('按 Ctrl+C 可随时退出\n'));

    try {
      // Step 1: 选择输入文件
      console.log(chalk.cyan('【步骤 1/5】选择病历数据'));
      const inputFile = await selectInputFile();
      if (!inputFile) {
        console.log(chalk.red('未选择有效的输入文件'));
        process.exit(1);
      }

      const validation = validateInputFile(inputFile);
      if (!validation.valid) {
        console.error(chalk.red(`✗ ${validation.error}`));
        process.exit(1);
      }

      // Step 2: 选择分析深度
      console.log(chalk.cyan('\n【步骤 2/5】选择分析深度'));
      const style = await selectAnalysisDepth();

      // Step 3: 选择输出格式
      console.log(chalk.cyan('\n【步骤 3/5】选择输出格式'));
      const { format, exportFormat } = await selectOutputFormat();

      // Step 4: 选择是否详细输出
      console.log(chalk.cyan('\n【步骤 4/5】输出选项'));
      const verbose = await selectVerbose();
      const stream = await selectStream();

      // Step 5: 确认开始
      console.log(chalk.cyan('\n【步骤 5/5】确认执行'));
      console.log(chalk.gray('-'.repeat(50)));
      console.log(chalk.gray(`📂 输入文件: ${inputFile}`));
      console.log(chalk.gray(`🔍 分析深度: ${style}`));
      console.log(
        chalk.gray(
          `📄 输出格式: ${format}${exportFormat ? ` (${exportFormat.toUpperCase()} 导出)` : ''}`
        )
      );
      console.log(chalk.gray(`🔧 调试模式: ${verbose ? '开启' : '关闭'}`));
      console.log(chalk.gray(`📡 流式输出: ${stream ? '开启' : '关闭'}`));
      console.log(chalk.gray('-'.repeat(50)));

      const confirmed = await confirmStart();
      if (!confirmed) {
        console.log(chalk.yellow('\n已取消操作'));
        process.exit(0);
      }

      // 构建 Python CLI 参数
      const pythonArgs = [
        '-m',
        'src.cli',
        '--input',
        inputFile,
        '--format',
        format,
        '--style',
        style,
      ];

      if (verbose) {
        pythonArgs.push('--verbose');
      }
      if (stream) {
        pythonArgs.push('--stream');
      }
      if (exportFormat) {
        pythonArgs.push('--export', exportFormat);
      }

      // 调用 Python 后端
      console.log(chalk.blue('\n🚀 启动分析...'));
      const spinner = ora(chalk.cyan('正在处理...')).start();

      const projectRoot = getProjectRoot();
      const pythonProcess = spawn('python', pythonArgs, {
        cwd: projectRoot,
        stdio: verbose ? 'inherit' : ['pipe', 'pipe', 'pipe'],
      });

      let output = '';
      let errorOutput = '';

      if (!verbose) {
        pythonProcess.stdout?.on('data', (data) => {
          const text = data.toString();
          output += text;
          process.stdout.write(text);
        });

        pythonProcess.stderr?.on('data', (data) => {
          errorOutput += data.toString();
        });
      }

      pythonProcess.on('close', (code) => {
        spinner.stop();

        if (code === 0) {
          console.log(chalk.green('\n✓ 分析完成！'));
        } else {
          console.error(chalk.red(`\n✗ 分析失败 (退出码: ${code})`));
          if (errorOutput) {
            console.error(chalk.gray(errorOutput));
          }
          process.exit(code || 1);
        }
      });

      pythonProcess.on('error', (err) => {
        spinner.stop();
        console.error(chalk.red(`\n✗ 启动 Python 进程失败: ${err.message}`));
        console.error(
          chalk.yellow('提示：请确保已安装 Python 依赖：pip install -e .')
        );
        process.exit(1);
      });
    } catch (error) {
      if (error instanceof Error && error.message.includes('interrupted')) {
        console.log(chalk.yellow('\n\n操作已取消'));
        process.exit(0);
      }
      throw error;
    }
  },
};
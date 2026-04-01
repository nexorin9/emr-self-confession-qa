import { Command } from 'yargs';
import chalk from 'chalk';
import ora from 'ora';
import { spawn } from 'child_process';
import { readFileSync } from 'fs';
import { dirname, join } from 'path';
import { fileURLToPath } from 'url';
import { validateInputFile } from '../utils/file.js';

// 获取项目根目录路径
const getProjectRoot = (): string => {
  // 当运行编译后的 JS 时: emr-self-confession-qa/cli/dist/commands/analyze.js
  // 当运行 tsx/src 时: emr-self-confession-qa/cli/src/commands/analyze.ts
  const currentFile = fileURLToPath(import.meta.url);
  const cliDir = dirname(currentFile); // .../cli/src/commands
  const srcDir = dirname(cliDir); // .../cli/src
  const cliRoot = dirname(srcDir); // .../cli
  const projectRoot = dirname(cliRoot); // .../emr-self-confession-qa
  return projectRoot;
};

export const analyzeCommand: Command = {
  command: 'analyze <input>',
  describe: '分析单条病历修改历史',
  builder: (yargs) =>
    yargs
      .positional('input', {
        describe: '病历修改历史文件路径（JSON/JSONL 格式）',
        type: 'string',
        demandOption: true,
      })
      .option('output', {
        alias: 'o',
        describe: '输出文件路径',
        type: 'string',
      })
      .option('format', {
        alias: 'f',
        describe: '输出格式',
        type: 'string',
        choices: ['markdown', 'json'],
        default: 'markdown',
      })
      .option('style', {
        alias: 's',
        describe: '自述风格',
        type: 'string',
        choices: ['base', 'diagnosis', 'medication', 'time', 'uncertainty'],
        default: 'base',
      })
      .option('verbose', {
        alias: 'V',
        describe: '显示详细调试信息',
        type: 'boolean',
        default: false,
      })
      .option('stream', {
        describe: '启用流式输出',
        type: 'boolean',
        default: false,
      }),
  handler: async (argv) => {
    const inputFile = argv.input as string;
    const outputFile = argv.output as string | undefined;
    const format = argv.format as string;
    const style = argv.style as string;
    const verbose = argv.verbose as boolean;
    const stream = argv.stream as boolean;

    // 验证输入文件
    const validation = validateInputFile(inputFile);
    if (!validation.valid) {
      console.error(chalk.red(`✗ ${validation.error}`));
      process.exit(1);
    }

    console.log(chalk.blue('📋 EMR Self-Confession QA'));
    console.log(chalk.gray('=' .repeat(50)));
    console.log(chalk.gray(`输入文件: ${inputFile}`));
    console.log(chalk.gray(`输出格式: ${format}`));
    console.log(chalk.gray(`自述风格: ${style}`));
    console.log(chalk.gray('=' .repeat(50)));

    const spinner = ora(chalk.cyan('正在启动 Python 后端分析...')).start();

    // 构建 Python CLI 参数
    const pythonArgs = [
      '-m', 'src.cli',
      '--input', inputFile,
      '--format', format,
      '--style', style,
    ];

    if (outputFile) {
      pythonArgs.push('--output', outputFile);
    }
    if (verbose) {
      pythonArgs.push('--verbose');
    }
    if (stream) {
      pythonArgs.push('--stream');
    }

    // 调用 Python 后端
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
        console.log(chalk.green('\n✓ 分析完成'));
        if (outputFile) {
          console.log(chalk.gray(`报告已保存至: ${outputFile}`));
        }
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
      console.error(chalk.yellow('提示：请确保已安装 Python 依赖：pip install -e .'));
      process.exit(1);
    });
  },
};

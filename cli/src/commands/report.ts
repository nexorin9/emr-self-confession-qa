import { Command } from 'yargs';
import chalk from 'chalk';
import ora from 'ora';
import { spawn } from 'child_process';
import { readdirSync, mkdirSync, existsSync } from 'fs';
import { join, basename, dirname } from 'path';
import { fileURLToPath } from 'url';
import { validateInputFile } from '../utils/file.js';

// 获取项目根目录路径
const getProjectRoot = (): string => {
  // 当运行编译后的 JS 时: emr-self-confession-qa/cli/dist/commands/report.js
  // 当运行 tsx/src 时: emr-self-confession-qa/cli/src/commands/report.ts
  const currentFile = fileURLToPath(import.meta.url);
  const cliDir = dirname(currentFile); // .../cli/src/commands
  const srcDir = dirname(cliDir); // .../cli/src
  const cliRoot = dirname(srcDir); // .../cli
  const projectRoot = dirname(cliRoot); // .../emr-self-confession-qa
  return projectRoot;
};

export const reportCommand: Command = {
  command: 'report <input>',
  describe: '批量生成自述报告',
  builder: (yargs) =>
    yargs
      .positional('input', {
        describe: '病历修改历史文件或目录路径',
        type: 'string',
        demandOption: true,
      })
      .option('output', {
        alias: 'o',
        describe: '输出目录路径',
        type: 'string',
        default: './output',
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
      }),
  handler: async (argv) => {
    const inputPath = argv.input as string;
    const outputDir = argv.output as string;
    const format = argv.format as string;
    const style = argv.style as string;
    const verbose = argv.verbose as boolean;

    // 确定输入文件列表
    let inputFiles: string[] = [];

    if (existsSync(inputPath)) {
      const stat = require('fs').statSync(inputPath);
      if (stat.isDirectory()) {
        // 读取目录下所有 JSON/JSONL 文件
        const files = readdirSync(inputPath)
          .filter((f: string) => f.endsWith('.json') || f.endsWith('.jsonl'))
          .map((f: string) => join(inputPath, f));
        inputFiles = files;
      } else if (stat.isFile()) {
        inputFiles = [inputPath];
      }
    }

    if (inputFiles.length === 0) {
      console.error(chalk.red(`✗ 未找到输入文件: ${inputPath}`));
      process.exit(1);
    }

    // 确保输出目录存在
    if (!existsSync(outputDir)) {
      mkdirSync(outputDir, { recursive: true });
    }

    console.log(chalk.blue('📋 EMR Self-Confession QA - 批量报告生成'));
    console.log(chalk.gray('=' .repeat(50)));
    console.log(chalk.gray(`输入文件数: ${inputFiles.length}`));
    console.log(chalk.gray(`输出目录: ${outputDir}`));
    console.log(chalk.gray(`输出格式: ${format}`));
    console.log(chalk.gray(`自述风格: ${style}`));
    console.log(chalk.gray('=' .repeat(50)));

    const spinner = ora(chalk.cyan('正在批量处理...')).start();
    let processed = 0;
    let failed = 0;

    // 逐个处理文件
    for (const inputFile of inputFiles) {
      const validation = validateInputFile(inputFile);
      if (!validation.valid) {
        if (verbose) {
          console.error(chalk.yellow(`跳过无效文件: ${inputFile}`));
        }
        failed++;
        continue;
      }

      const fileName = basename(inputFile, '.jsonl').replace('.json', '');
      const outputFile = join(outputDir, `${fileName}_${format}_${Date.now()}.${format}`);

      // 构建 Python CLI 参数
      const pythonArgs = [
        '-m', 'src.cli',
        '--input', inputFile,
        '--output', outputFile,
        '--format', format,
        '--style', style,
      ];

      if (verbose) {
        pythonArgs.push('--verbose');
      }

      const projectRoot = getProjectRoot();
      const pythonProcess = spawn('python', pythonArgs, {
        cwd: projectRoot,
        stdio: verbose ? 'inherit' : ['pipe', 'pipe', 'pipe'],
      });

      await new Promise<void>((resolve) => {
        pythonProcess.on('close', (code) => {
          if (code === 0) {
            processed++;
            if (verbose) {
              console.log(chalk.green(`✓ 已处理: ${inputFile}`));
            }
          } else {
            failed++;
            if (verbose) {
              console.error(chalk.red(`✗ 处理失败: ${inputFile}`));
            }
          }
          resolve();
        });

        pythonProcess.on('error', () => {
          failed++;
          resolve();
        });
      });

      // 更新进度
      spinner.text = chalk.cyan(`处理进度: ${processed}/${inputFiles.length}`);
    }

    spinner.stop();

    console.log(chalk.gray('=' .repeat(50)));
    console.log(chalk.green(`✓ 处理完成: ${processed} 个文件`));
    if (failed > 0) {
      console.log(chalk.red(`✗ 失败: ${failed} 个文件`));
    }
    console.log(chalk.gray(`输出目录: ${outputDir}`));
    console.log(chalk.gray('=' .repeat(50)));

    // 生成汇总报告
    const summaryFile = join(outputDir, `summary_${Date.now()}.md`);
    const summaryContent = `# 批量分析汇总报告

生成时间: ${new Date().toLocaleString('zh-CN')}

## 统计

- 总文件数: ${inputFiles.length}
- 成功: ${processed}
- 失败: ${failed}

## 文件列表

${inputFiles.map((f: string) => `- ${basename(f)}`).join('\n')}
`;

    require('fs').writeFileSync(summaryFile, summaryContent, 'utf-8');
    console.log(chalk.gray(`汇总报告: ${summaryFile}`));
  },
};

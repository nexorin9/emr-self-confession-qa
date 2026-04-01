#!/usr/bin/env node

import yargs from 'yargs';
import { hideBin } from 'yargs/helpers';
import { analyzeCommand } from './commands/analyze.js';
import { reportCommand } from './commands/report.js';
import { interactiveCommand } from './commands/interactive.js';

const argv = yargs(hideBin(process.argv))
  .scriptName('emr-confession')
  .usage('$0 <command> [options]')
  .command(analyzeCommand)
  .command(reportCommand)
  .command(interactiveCommand)
  .demandCommand(1, '请指定一个命令：analyze、report 或 interactive')
  .alias('h', 'help')
  .alias('v', 'version')
  .version('0.1.0')
  .describe('v', '显示版本号')
  .help()
  .epilog('病历自述式质控报告生成器 - 用 LLM 让电子病历以第一人称叙述自己的质量问题')
  .argv;

export default argv;

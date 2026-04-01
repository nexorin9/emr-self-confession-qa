import { existsSync, statSync, readFileSync } from 'fs';
import { extname } from 'path';

export interface ValidationResult {
  valid: boolean;
  error?: string;
}

/**
 * 验证输入文件是否有效
 */
export function validateInputFile(filePath: string): ValidationResult {
  // 检查文件是否存在
  if (!existsSync(filePath)) {
    return {
      valid: false,
      error: `文件不存在: ${filePath}`,
    };
  }

  // 检查是否为文件
  const stat = statSync(filePath);
  if (!stat.isFile()) {
    return {
      valid: false,
      error: `不是有效的文件: ${filePath}`,
    };
  }

  // 检查文件扩展名
  const ext = extname(filePath).toLowerCase();
  if (ext !== '.json' && ext !== '.jsonl') {
    return {
      valid: false,
      error: `不支持的文件格式: ${ext}，仅支持 .json 和 .jsonl`,
    };
  }

  // 检查文件是否为空
  if (stat.size === 0) {
    return {
      valid: false,
      error: `文件为空: ${filePath}`,
    };
  }

  // 检查文件是否可读
  try {
    readFileSync(filePath, 'utf-8');
  } catch (e) {
    return {
      valid: false,
      error: `文件无法读取: ${filePath}`,
    };
  }

  return { valid: true };
}

/**
 * 读取 JSON 文件
 */
export function readJsonFile<T>(filePath: string): T {
  const content = readFileSync(filePath, 'utf-8');
  return JSON.parse(content) as T;
}

/**
 * 读取 JSONL 文件（每行一个 JSON 对象）
 */
export function readJsonlFile<T>(filePath: string): T[] {
  const content = readFileSync(filePath, 'utf-8');
  const lines = content.trim().split('\n').filter((line) => line.trim());
  return lines.map((line) => JSON.parse(line) as T);
}

/**
 * 确保目录存在，不存在则创建
 */
export function ensureDirectory(dirPath: string): void {
  if (!existsSync(dirPath)) {
    require('fs').mkdirSync(dirPath, { recursive: true });
  }
}

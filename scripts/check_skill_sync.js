#!/usr/bin/env node
/**
 * 确认两份 SKILL.md 字节级一致，避免 Cursor 副本和规范正文走岔。
 * 用法：node scripts/check_skill_sync.js
 */
'use strict';

const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const canonical = path.join(root, 'skills', 'motion-video-pipeline', 'SKILL.md');
const cursorCopy = path.join(root, '.cursor', 'skills', 'motion-video-pipeline', 'SKILL.md');

function read(file) {
  if (!fs.existsSync(file)) {
    console.error(`缺少文件：${file}`);
    process.exit(1);
  }
  return fs.readFileSync(file);
}

const a = read(canonical);
const b = read(cursorCopy);
if (a.equals(b)) {
  console.log('skill ok');
} else {
  console.error('SKILL.md 不一致。以 skills/motion-video-pipeline/SKILL.md 为准，覆盖 .cursor 副本后再提交。');
  process.exit(1);
}

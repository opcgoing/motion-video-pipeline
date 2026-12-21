#!/usr/bin/env node
/**
 * 确认 skills/ 与 .cursor/skills/ 下的 SKILL.md 字节级一致，避免 Cursor 副本和规范正文走岔。
 * 用法：node scripts/check_skill_sync.js
 */
'use strict';

const fs = require('fs');
const path = require('path');

const root = path.resolve(__dirname, '..');
const skills = ['github-video-prep', 'motion-video-pipeline'];

function read(file) {
  if (!fs.existsSync(file)) {
    console.error(`缺少文件：${file}`);
    process.exit(1);
  }
  return fs.readFileSync(file);
}

let failed = false;
for (const name of skills) {
  const canonical = path.join(root, 'skills', name, 'SKILL.md');
  const cursorCopy = path.join(root, '.cursor', 'skills', name, 'SKILL.md');
  const a = read(canonical);
  const b = read(cursorCopy);
  if (a.equals(b)) {
    console.log(`skill ok: ${name}`);
  } else {
    console.error(`SKILL.md 不一致：${name}。以 skills/${name}/SKILL.md 为准，覆盖 .cursor 副本后再提交。`);
    failed = true;
  }
}

if (failed) process.exit(1);
console.log('skill ok');

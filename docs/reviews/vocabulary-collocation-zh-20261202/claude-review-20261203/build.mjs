import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const reportDir = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(reportDir, '../../../..');
const workDir = path.join(root, 'tmp/claude-review-353-20261203');
const require = createRequire(path.join(workDir, 'runtime.cjs'));
const { Workbook, SpreadsheetFile } = require('@oai/artifact-tool');
const outputDir = path.join(root, 'outputs/01a2372f-57bb-7a72-9972-346d75d0f874');
await fs.mkdir(outputDir, { recursive: true });
const { rows, stats } = JSON.parse(await fs.readFile(path.join(workDir, 'build-data.json'), 'utf8'));
const workbook = Workbook.create();
const review = workbook.worksheets.add('待审清单');
const context = workbook.worksheets.add('来源上下文');
const decisions = ['原文可用，仅补中文', '需修正英文及中文', '建议移除补充', '仍无法判断'];
const reviewHeaders = ['词条ID', '显示词条', '当前释义', '原英文补充', '待复核意见（未定论）', '审阅结论', '建议英文（完整）', '建议中文（逐条）', '审阅理由与参考来源', '置信度'];
const reviewRows = rows.map(r => [String(r.word_id), r.word_display, r.meaning_current, r.usage_pattern_original, r.prior_concern_unverified, '', '', '', '', '']);
const contextHeaders = ['词条ID', '词书ID', '原始词条', '可接受答案（原值）', '原始释义', '核心释义（原值）', '原英文补充', '上一轮状态（未定论）', '意见来源', '未采用的候选中英', '来源指纹'];
const contextRows = rows.map(r => [String(r.word_id), String(r.book_id), r.word_raw, r.accepted_answers_raw ?? '', r.translation_raw ?? '', r.core_meaning_zh_raw ?? '', r.usage_pattern_original, r.prior_status, r.concern_origin, r.previous_candidate_unadopted.map(p => `${p.en}\n${p.zh}`).join('\n\n'), r.source_sha256]);
const lastRow = 5 + rows.length;
const colors = { navy: '#243A52', text: '#243443', muted: '#596979', line: '#D5DFE8', alternate: '#F3F6F9', amber: '#FFF5DB' };

function lineCount(value, width) {
  return String(value ?? '').split('\n').reduce((n, line) => n + Math.max(1, Math.ceil([...line].reduce((w, c) => w + (/[^\x00-\xff]/.test(c) ? 13 : /[WMwm]/.test(c) ? 11 : 6.8), 0) / (width - 18))), 0);
}
function formatSheet(sheet, headers, data, widths, tableName) {
  const endCol = String.fromCharCode(64 + headers.length);
  sheet.showGridLines = false;
  const all = sheet.getRange(`A1:${endCol}${lastRow}`);
  all.format.font = { name: 'Arial', size: 10, color: colors.text };
  all.format.verticalAlignment = 'center';
  sheet.getRange(`A5:${endCol}5`).values = [headers];
  sheet.getRange(`A6:${endCol}${lastRow}`).values = data;
  sheet.getRange(`A6:${endCol}${lastRow}`).format.wrapText = true;
  sheet.getRange(`A6:${endCol}${lastRow}`).format.verticalAlignment = 'top';
  sheet.getRange(`A6:${endCol}${lastRow}`).setNumberFormat('@');
  widths.forEach((width, i) => { sheet.getRangeByIndexes(0, i, lastRow, 1).format.columnWidthPx = width; });
  const table = sheet.tables.add(`A5:${endCol}${lastRow}`, true, tableName);
  table.style = 'TableStyleLight1';
  table.showFilterButton = true;
  for (let i = 0; i < data.length; i++) {
    const row = sheet.getRange(`A${i + 6}:${endCol}${i + 6}`);
    row.format.fill = i % 2 === 1 ? colors.alternate : '#FFFFFF';
    const height = Math.max(60, Math.max(...data[i].map((v, j) => lineCount(v, widths[j]))) * 18 + 16);
    row.format.rowHeightPx = height;
  }
  const header = sheet.getRange(`A5:${endCol}5`);
  header.format.fill = colors.navy;
  header.format.font = { name: 'Arial', size: 10, bold: true, color: '#FFFFFF' };
  header.format.horizontalAlignment = 'center';
  header.format.wrapText = true;
  header.format.rowHeightPx = 42;
  header.format.borders = { insideVertical: { style: 'thin', color: '#FFFFFF' } };
  sheet.getRange(`A4:${endCol}4`).format.borders = { bottom: { style: 'thin', color: colors.line } };
  sheet.getRange('A1').format.rowHeightPx = 12;
  sheet.getRange('A2').format.rowHeightPx = 30;
  sheet.getRange('A2').format.font = { name: 'Arial', size: 16, bold: true, color: colors.navy };
  sheet.getRange('A3').format.rowHeightPx = 25;
  sheet.getRange('A3').format.font = { name: 'Arial', size: 10, color: colors.muted };
  sheet.getRange('A4').format.rowHeightPx = 8;
  sheet.freezePanes.freezeRows(5);
  sheet.freezePanes.freezeColumns(2);
}

formatSheet(review, reviewHeaders, reviewRows, [85, 165, 205, 300, 390, 185, 300, 300, 320, 90], 'CollocationReview');
review.tabColor = colors.navy;
review.getRange('A2').values = [['搭配中文补充 · 353 条待审']];
review.getRange('A3').values = [[`2026-12-03 快照，${stats.books} 本词书。A–E 列保留原值，F–J 浅黄色列填写审阅结果。疑点和旧候选均未定论。`]];
review.getRange(`F6:J${lastRow}`).format.fill = colors.amber;
review.getRange(`F5:J5`).format.fill = '#6C5434';
review.getRange(`F6:F${lastRow}`).dataValidation = { rule: { type: 'list', values: decisions } };
review.getRange(`J6:J${lastRow}`).dataValidation = { rule: { type: 'list', values: ['高', '中', '低'] } };
review.getRange(`F6:F${lastRow}`).conditionalFormats.add('cellIs', { operator: 'equal', formula: '"仍无法判断"', format: { fill: '#FBE8E4', font: { color: '#9B3D35' } } });
formatSheet(context, contextHeaders, contextRows, [85, 80, 230, 160, 250, 235, 300, 185, 145, 390, 250], 'CollocationSource');
context.getRange('A2').values = [['词条原始上下文']];
context.getRange('A3').values = [['来源：2026-12-03 搭配补译快照及剩余异常清单。共 353 个词条、351 组来源；空白表示原字段无值。']];
context.getRange(`K6:K${lastRow}`).format.font = { name: 'Arial', size: 10, color: colors.muted };

const csvHeaders = ['word_id', 'book_id', 'word_display', 'meaning_current', 'usage_pattern_original', 'prior_concern_unverified', 'prior_status', 'concern_origin', 'word_raw', 'translation_raw', 'core_meaning_zh_raw', 'accepted_answers_raw', 'previous_candidate_unadopted', 'source_sha256', '审阅结论', '建议英文（完整）', '建议中文（逐条）', '审阅理由与参考来源', '置信度'];
const csvRows = rows.map(r => csvHeaders.map(key => {
  const value = r[key] ?? '';
  return Array.isArray(value) ? JSON.stringify(value) : value;
}));
const csvCell = value => '"' + String(value).replaceAll('"', '""') + '"';
const formulaLike = csvRows.flat().filter(v => /^[=+@\-\t\r]/.test(String(v)));
if (formulaLike.length) throw new Error('CSV source contains formula-like text; review escaping before exporting.');
await fs.writeFile(path.join(outputDir, '搭配中文_353条_Claude审阅.csv'), '\uFEFF' + [csvHeaders, ...csvRows].map(row => row.map(csvCell).join(',')).join('\r\n') + '\r\n');
await fs.copyFile(path.join(reportDir, '给Claude的审阅说明.md'), path.join(outputDir, '给Claude的审阅说明.md'));
workbook.recalculate();
const inspections = [];
for (const sheet of [review, context]) {
  inspections.push((await workbook.inspect({ kind: 'table', range: `${sheet.name}!A5:K8`, include: 'values,formulas', tableMaxRows: 4, tableMaxCols: 11, maxChars: 4500 })).ndjson);
}
inspections.push((await workbook.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!', options: { useRegex: true, maxResults: 20 }, maxChars: 1500 })).ndjson);
await fs.writeFile(path.join(reportDir, 'artifact-inspection.ndjson'), inspections.join('\n') + '\n');
const xlsx = await SpreadsheetFile.exportXlsx(workbook);
await xlsx.save(path.join(outputDir, '搭配中文_353条_Claude审阅.xlsx'));
await fs.rename(path.join(outputDir, '搭配中文_353条_Claude审阅.xlsx.inspect.ndjson'), path.join(reportDir, 'export-inspection.ndjson'));
for (const [sheetName, range, name] of [
  ['待审清单', 'A1:F10', 'review-top.png'],
  ['待审清单', 'F5:J9', 'review-inputs.png'],
  ['来源上下文', 'A1:G9', 'source-top.png'],
  ['来源上下文', 'H5:K9', 'source-candidates.png'],
]) {
  const preview = await workbook.render({ sheetName, range, scale: 1.5, format: 'png' });
  await fs.writeFile(path.join(workDir, name), new Uint8Array(await preview.arrayBuffer()));
}
console.log(JSON.stringify({ outputDir, rows: rows.length, sheets: 2, previewDir: workDir }));

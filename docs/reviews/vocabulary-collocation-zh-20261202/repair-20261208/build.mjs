import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createRequire } from 'node:module';

const report = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(report, '../../../..');
const work = path.join(root, 'tmp/collocation-repair-20261208');
const require = createRequire(path.join(work, 'runtime.cjs'));
const { FileBlob, SpreadsheetFile } = require('@oai/artifact-tool');
const original = path.join(report, '../claude-result-20261204/source/collocation_review_353.xlsx');
const workbook = await SpreadsheetFile.importXlsx(await FileBlob.load(original));
const sheet = workbook.worksheets.getItem('待审清单');
const guide = workbook.worksheets.getItem('审阅说明');
const previewOnly = process.argv.includes('--preview-only');
await fs.mkdir(work, { recursive: true });

async function render(sheetName, range, file) {
  const blob = await workbook.render({ sheetName, range, scale: 1.25, format: 'png' });
  await fs.writeFile(path.join(work, file), new Uint8Array(await blob.arrayBuffer()));
}
if (previewOnly) {
  await render('待审清单', 'F5:J9', 'before-review.png');
  await render('审阅说明', 'A1:E16', 'before-guide.png');
  await fs.writeFile(path.join(work, 'before-inspect.ndjson'), (await workbook.inspect({ kind: 'table', range: '待审清单!F5:J9', tableMaxRows: 5, tableMaxCols: 5, maxChars: 5000 })).ndjson);
  console.log(JSON.stringify({ previewDir: work }));
  process.exit(0);
}

const pack = JSON.parse(await fs.readFile(path.join(report, 'final-review.json'), 'utf8'));
const { rows, summary } = pack;
const output = path.join(root, 'outputs/01a2372f-57bb-7a72-9972-346d75d0f874/repair-20261208');
await fs.mkdir(output, { recursive: true });
const refs = [...new Set(rows.flatMap(r => r.references))];
const refNo = new Map(refs.map((url, i) => [url, i + 1]));
const values = rows.map(r => [r.decision, r.usage_pattern_after || '', r.glosses.map(g => g.zh).join('\n'), r.rationale + (r.references.length ? '\n依据：' + r.references.map(u => `[${refNo.get(u)}]`).join(' ') + '（见审阅说明）' : ''), r.confidence]);
sheet.getRange('F6:J358').values = values;
sheet.getRange('F6:J358').format.wrapText = true;
sheet.getRange('F6:J358').format.verticalAlignment = 'top';
// Only expand affected rows; source values, columns and sheet structure stay intact.
const widths = [85, 165, 205, 300, 390, 185, 300, 300, 320, 90];
const originalColumns = sheet.getRange('A6:E358').values;
const lineCount = (text, width) => String(text ?? '').split('\n').reduce((count, line) => count + Math.max(1, Math.ceil([...line].reduce((w, c) => w + (/[^\x00-\xff]/.test(c) ? 13 : /[WMwm]/.test(c) ? 11 : 6.8), 0) / (width - 18))), 0);
for (let i = 0; i < values.length; i++) {
  const height = Math.max(84, Math.max(...[...originalColumns[i], ...values[i]].map((v, j) => lineCount(v, widths[j]))) * 18 + 16);
  sheet.getRange(`A${i + 6}:J${i + 6}`).format.rowHeightPx = height;
}

guide.getRange('A1:E16').clear({ applyTo: 'contents' });
guide.getRange('A1').values = [['353 条搭配中文回修结果（2026-12-08）']];
guide.getRange('A3:E8').values = [
  ['结论', '数量', '高', '中', '低'],
  ...['原文可用，仅补中文', '需修正英文及中文', '建议移除补充', '仍无法判断'].map(d => [d, summary.decisions[d] || 0, summary.confidence[d]?.高 || 0, summary.confidence[d]?.中 || 0, summary.confidence[d]?.低 || 0]),
  ['合计', rows.length, '', '', ''],
];
guide.getRange('A10').values = [['回修范围与处理说明']];
const notes = [
  '本版保留原始来源列及上下文，只更新审阅结果。原始 Claude 文件已单独归档。',
  `全部 353 条已逐项复核；较 Claude 版 ${summary.changed_content_rows} 条的结论、英文或中文有变化。`,
  '英文未变的条目与英文修订条目分别整理；待定和移除建议保留原数据，建议英文、中文留空。',
  '中文各段在单元格内按换行对应英文分号/换行分段；逗号和斜杠不拆段。',
  '本版是回修后的审阅材料，尚未写入线上。实际导入前需重新核对当前来源指纹。',
  '逐项变化、分组及完整原文见同名 JSON/CSV。以下为实际查阅的公开参考来源。',
];
notes.forEach((note, i) => { guide.getRange(`A${11 + i}`).values = [[`${i + 1}. ${note}`]]; });
// Extend the existing explanatory sheet with a compact reference index.
guide.getRange('A18').values = [['公开参考来源（编号对应审阅理由）']];
guide.getRange('A18').format = { fill: '#243A52', font: { name: 'Arial', size: 10, bold: true, color: '#FFFFFF' }, rowHeight: 28 };
const refRows = refs.map((u, i) => [`[${i + 1}] ${u}`]);
if (refRows.length) {
  guide.getRange(`A19:A${18 + refRows.length}`).values = refRows;
  guide.getRange(`A19:A${18 + refRows.length}`).format.wrapText = true;
  guide.getRange(`A19:A${18 + refRows.length}`).format.verticalAlignment = 'center';
  guide.getRange(`A19:A${18 + refRows.length}`).format.rowHeightPx = 48;
  refRows.forEach((row, i) => { guide.getRange(`A${19 + i}`).format.rowHeightPx = Math.max(48, lineCount(row[0], 900) * 18 + 16); });
}

workbook.recalculate();
const inspection = await workbook.inspect({ kind: 'match', searchTerm: '#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A|#NUM!|#NULL!|#SPILL!|#CALC!', options: { useRegex: true, maxResults: 20 }, maxChars: 1500 });
await fs.writeFile(path.join(report, 'artifact-inspection.ndjson'), inspection.ndjson + '\n');
const filename = path.join(output, '搭配中文_353条_回修完成.xlsx');
await (await SpreadsheetFile.exportXlsx(workbook)).save(filename);
await fs.rename(filename + '.inspect.ndjson', path.join(report, 'export-inspection.ndjson'));
await render('待审清单', 'F5:J9', 'after-review.png');
await render('待审清单', 'F324:J328', 'after-inculcate.png');
await render('审阅说明', 'A1:E16', 'after-guide.png');
await render('审阅说明', 'A18:C23', 'after-references.png');
console.log(JSON.stringify({ output: filename, rows: rows.length, references: refs.length }));

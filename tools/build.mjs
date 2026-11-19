import { mkdir, cp } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const root = fileURLToPath(new URL('../', import.meta.url));
const output = path.join(root, 'dist');
await mkdir(output, { recursive: true });
for (const entry of ['index.html', 'assets', 'styles', 'src']) {
  await cp(path.join(root, entry), path.join(output, entry), { recursive: true });
}
console.log('静态文件已生成至 dist/；未上传或发布。');

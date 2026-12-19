import fs from 'node:fs';
import path from 'node:path';

const rawOrigin = (process.env.API_ORIGIN || '').trim().replace(/\/+$/, '');
if (!rawOrigin) {
  console.log('[set-api-url] API_ORIGIN is empty; keeping default same-origin environment.prod.ts');
  process.exit(0);
}

const targetPath = path.resolve('src/environments/environment.prod.ts');
const content = `// Generated at build time by scripts/set-api-url.mjs for cross-origin static hosting (e.g. Render).
export const environment = {
  production: true,
  apiUrl: '${rawOrigin}/api/v1',
  imageBaseUrl: '${rawOrigin}',
  imageUrl: '${rawOrigin}'
};
`;

fs.writeFileSync(targetPath, content, 'utf8');
console.log(`[set-api-url] Wrote ${targetPath} with API_ORIGIN=${rawOrigin}`);

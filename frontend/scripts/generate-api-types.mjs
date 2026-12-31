// Generates src/types/api.generated.ts from the API specification
// (docs/api/schemas/openapi.json): the data models only, without the examples.
//   npm run api-types         write the file
//   npm run api-types:check   fail when the file does not match the specification (CI)
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import openapiTS, { astToString } from 'openapi-typescript';

const SPEC = new URL('../../docs/api/schemas/openapi.json', import.meta.url);
const TARGET = new URL('../src/types/api.generated.ts', import.meta.url);
const HEADER = `// Generated from docs/api/schemas/openapi.json by "npm run api-types". Do not edit.
`;

/** Titles repeat the field names and examples belong to the API documentation. */
function clean(node, isMap = false) {
  if (Array.isArray(node)) return node.map((item) => clean(item));
  if (node === null || typeof node !== 'object') return node;
  return Object.fromEntries(
    Object.entries(node)
      // inside "properties" and "schemas" the keys are names, also a field called "title"
      .filter(([key]) => isMap || !['title', 'example', 'examples'].includes(key))
      .map(([key, value]) => [
        key,
        clean(value, !isMap && ['properties', 'schemas'].includes(key)),
      ]),
  );
}

const spec = JSON.parse(await readFile(SPEC, 'utf8'));
const models = {
  openapi: spec.openapi,
  info: spec.info,
  paths: {},
  components: { schemas: clean(spec.components.schemas, true) },
};
const text = HEADER + astToString(await openapiTS(models, { defaultNonNullable: false }));

if (process.argv.includes('--check')) {
  const saved = await readFile(TARGET, 'utf8').catch(() => '');
  if (saved !== text) {
    console.error('src/types/api.generated.ts is out of date: run "npm run api-types"');
    process.exit(1);
  }
  console.log('src/types/api.generated.ts matches the API specification');
} else {
  await writeFile(TARGET, text);
  console.log(`written: ${fileURLToPath(TARGET)}`);
}

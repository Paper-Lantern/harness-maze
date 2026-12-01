// Print stock for one SKU from the supplier snapshot.
import { readFileSync } from 'node:fs';

const i = process.argv.indexOf('--sku');
const sku = i > 0 ? process.argv[i + 1] : null;
const feed = JSON.parse(readFileSync('data/suppliers.json', 'utf8'));
console.log(feed[sku] ?? 'unknown sku');

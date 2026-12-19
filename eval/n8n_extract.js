// Runs the n8n workflow's own "Extract Visual Candidates" and "Normalize Candidates"
// Code-node source (read from n8n/product-design-visual-research.json) outside n8n,
// so the baseline design can be measured even while the live workflow's OpenAI
// credential is broken. Input on stdin: the "Collect Source Results" output JSON.
// Output on stdout: the "Normalize Candidates" output JSON.
const fs = require('fs');
const path = require('path');
const workflow = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'n8n', 'product-design-visual-research.json'), 'utf8'));
const code = name => workflow.nodes.find(n => n.name === name).parameters.jsCode;
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const run = (name, json) => new Function('$input', code(name))({ first: () => ({ json }), all: () => [{ json }] })[0].json;
const extracted = run('Extract Visual Candidates', input);
const normalized = run('Normalize Candidates', extracted);
process.stdout.write(JSON.stringify(normalized));

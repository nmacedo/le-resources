# NB09 editor demo without LSP

This extension demonstrates two editor features with different mechanisms:

- VS Code's TextMate grammar colors lexical categories.
- A small VS Code API extension runs the shared Python/Lark analyzer and publishes diagnostics and document symbols directly, without LSP.

The language analysis is in `./core/frontend.py`. The extension starts a Python process for diagnostics and another when VS Code requests document symbols. Each call sends the current document text and maps the returned records to VS Code features.

The extension source is [extension.ts](./src/extension.ts). `npm run compile` uses [tsconfig.json](./tsconfig.json) to generate [extension.js](./dist/extension.js); the `main` field in [package.json](./package.json) tells VS Code to load that JavaScript file. VS Code calls its exported `activate` function when the extension activates for a `toy` document. Edit the TypeScript source and recompile to update the generated JavaScript.

## Run the demo

1. Install Node.js, VS Code, and Python with Lark available.
2. From this directory, run `npm install` and `npm run compile`.
3. Open this extension directory in VS Code and press F5 to launch an Extension Development Host.
4. Open `.toy` examples from `./examples` in the new window. Open Problems to see an undeclared-name error and an unused-declaration warning. Open Outline to see the declarations.
5. Use **Developer: Inspect Editor Tokens and Scopes** to inspect lexical highlighting.
6. If needed, set `nb09.pythonPath` to the Python executable for the environment where Lark is installed.

